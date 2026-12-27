# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/server.py
# Zero-dependency Local Offline WSS/WS Game Server (:18888) + Web GM/Editor API (:18889)

from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import json
import pathlib
import random
import socket
import socketserver
import struct
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

from battle_engine import BattleEngine, ENEMY_PRESETS
from cn_mode import build_profile_components
from config_loader import GameConfig
from handlers.legion_shop import handle_legion_shop
from handlers.pve_arena import handle_pve_arena
from proto_codec import ProtoSchema
from save_manager import SaveManager
from stat_calc import StatCalculator

BASE_DIR = pathlib.Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
WS_PORT = 18888
HTTP_PORT = 18889
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


# ========================== RFC6455 WEBSOCKET SERVER ==========================

def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("EOF")
        buf.extend(chunk)
    return bytes(buf)


def ws_recv_frame(sock: socket.socket) -> tuple[int, bytes]:
    b1, b2 = _recv_exact(sock, 2)
    opcode = b1 & 0x0F
    masked = (b2 >> 7) & 1
    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", _recv_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _recv_exact(sock, 8))[0]
    mask = _recv_exact(sock, 4) if masked else None
    payload = _recv_exact(sock, length)
    if mask:
        payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    return opcode, payload


def ws_send_frame(sock: socket.socket, opcode: int, data: bytes) -> None:
    header = bytearray([0x80 | (opcode & 0x0F)])
    n = len(data)
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    sock.sendall(bytes(header) + data)


# ========================== GAME PACKET ROUTER ==========================

class OfflineGameRouter:
    def __init__(self, schema: ProtoSchema, cfg: GameConfig, save: SaveManager):
        self.schema = schema
        self.cfg = cfg
        self.save = save
        self.stats = StatCalculator(cfg)
        self.engine = BattleEngine(cfg)
        self.recent_packets: list[dict[str, Any]] = []
        self.lock = threading.Lock()
        cleaned = self.save.sanitize_save(self.cfg)
        if any(cleaned.values()):
            print(f"[SANITIZE] Cleaned invalid save entries: {cleaned}")

    def _pick_weighted_combo(self, spec: str) -> list[int]:
        """Parse '107:108_10000' or '3:2_6500#4:2_2000#4:3_1500' and return chosen group list."""
        if not spec or str(spec).strip() in ("", "0"):
            return []
        choices: list[tuple[list[int], int]] = []
        for part in str(spec).split("#"):
            part = part.strip()
            if not part or "_" not in part:
                continue
            g_str, w_str = part.rsplit("_", 1)
            groups = [int(x) for x in g_str.split(":") if x.isdigit()]
            w = int(w_str) if w_str.isdigit() else 1000
            if groups and w > 0:
                choices.append((groups, w))
        if not choices:
            return []
        total = sum(w for _, w in choices)
        r = random.randint(1, total)
        acc = 0
        for groups, w in choices:
            acc += w
            if r <= acc:
                return groups
        return choices[-1][0]

    def _roll_rune(
        self,
        rune_no: int,
        cur_attrs: list[int] | None = None,
        cur_skills: list[int] | None = None,
        lock_attr: list[int] | None = None,
        lock_skill: list[int] | None = None,
        choose_skill_no: int = 0,
    ) -> tuple[list[int], list[int]]:
        """Authentic CSV-weighted roll for TigerPendant attrs & skills, preserving locked entries."""
        rcfg = self.cfg.runes.get(int(rune_no)) or {}
        cur_a = [int(x) for x in (cur_attrs or [])]
        cur_s = [int(x) for x in (cur_skills or [])]
        lk_a = {int(x) for x in (lock_attr or [])}
        lk_s = {int(x) for x in (lock_skill or [])}

        # 1) Roll attributes per group slot
        attr_groups = self._pick_weighted_combo(rcfg.get("attributeGroup", ""))
        new_attrs: list[int] = []
        for idx, grp in enumerate(attr_groups):
            if idx < len(cur_a) and cur_a[idx] in lk_a:
                new_attrs.append(cur_a[idx])
                continue
            pool = [(aid, int(r.get("weight") or 1)) for aid, r in self.cfg.rune_attrs.items() if int(r.get("group") or 0) == grp]
            if pool:
                ids, ws = zip(*pool)
                new_attrs.append(random.choices(ids, weights=ws, k=1)[0])
            elif idx < len(cur_a):
                new_attrs.append(cur_a[idx])

        # 2) Roll skills per group slot (avoiding duplicate skill family)
        skill_groups = self._pick_weighted_combo(rcfg.get("skillGroup", ""))
        new_skills: list[int] = []
        used_families: set[int] = set()
        for idx, grp in enumerate(skill_groups):
            if idx == 0 and choose_skill_no > 0:
                new_skills.append(int(choose_skill_no))
                sr = self.cfg.rune_skills.get(int(choose_skill_no)) or {}
                if str(sr.get("skill_id", "")).isdigit():
                    used_families.add(int(sr["skill_id"]) // 10)
                continue
            if idx < len(cur_s) and cur_s[idx] in lk_s:
                new_skills.append(cur_s[idx])
                sr = self.cfg.rune_skills.get(cur_s[idx]) or {}
                if str(sr.get("skill_id", "")).isdigit():
                    used_families.add(int(sr["skill_id"]) // 10)
                continue
            pool = [
                (sid, int(r.get("weight") or 1))
                for sid, r in self.cfg.rune_skills.items()
                if int(r.get("group") or 0) == grp and (not str(r.get("skill_id", "")).isdigit() or (int(r["skill_id"]) // 10) not in used_families)
            ]
            if not pool:
                pool = [(sid, int(r.get("weight") or 1)) for sid, r in self.cfg.rune_skills.items() if int(r.get("group") or 0) == grp]
            if pool:
                ids, ws = zip(*pool)
                picked = random.choices(ids, weights=ws, k=1)[0]
                new_skills.append(picked)
                sr = self.cfg.rune_skills.get(picked) or {}
                if str(sr.get("skill_id", "")).isdigit():
                    used_families.add(int(sr["skill_id"]) // 10)
        return new_attrs, new_skills

    def _upgrade_rune_skill(self, sid: int) -> int:
        """Upgrade a TigerPendant_Skill ID by +1 level within the same skill_id family."""
        cur = self.cfg.rune_skills.get(int(sid))
        if not cur or not str(cur.get("skill_id", "")).isdigit():
            return sid
        target_sk = int(cur["skill_id"]) + 1
        for cand_id, row in self.cfg.rune_skills.items():
            if str(row.get("skill_id", "")).isdigit() and int(row["skill_id"]) == target_sk:
                return cand_id
        return sid

    def _grant_csv_items(self, raw_str: str | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if not raw_str or str(raw_str).strip() in ("", "0"):
            return out
        for part in str(raw_str).split("#"):
            seg = part.strip().split(":")
            if len(seg) >= 3 and seg[0].isdigit() and seg[1].isdigit() and seg[2].isdigit():
                pt, no, amt = int(seg[0]), int(seg[1]), int(seg[2])
                if amt > 0:
                    self.save.add_prop(pt, no, amt)
                    out.append({"type": pt, "no": no, "num": amt})
        return out

    def _log_pkt(self, direction: str, pid: int, name: str, size: int) -> None:
        with self.lock:
            self.recent_packets.append({
                "ts": time.strftime("%H:%M:%S"),
                "dir": direction,
                "pid": pid,
                "name": name,
                "size": size,
            })
            if len(self.recent_packets) > 120:
                self.recent_packets.pop(0)

    def handle_frame(self, raw: bytes) -> list[bytes]:
        self.save.reload_if_changed()
        pid, send_time, code, req, _ = self.schema.decode_packet(raw)
        mname = self.schema.msg_id_to_name.get(pid, f"Unknown_{pid}")
        if pid != 112:
            self._log_pkt("C->S", pid, mname, len(raw))
        req = req or {}
        replies: list[tuple[int, dict[str, Any]]] = []

        if pid == 1:  # LoginReq -> LoginResp (2) with all FunctionOpen IDs marked seen (no popup spam!)
            replies.append((2, self.save.build_login_resp(sorted(self.cfg.function_open.keys()))))
        elif pid == 70:  # GuideChangeReq -> GuideChangeResp (71)
            g = [int(x) for x in (req.get("guide") or [])]
            prof = self.save.data.setdefault("profile", {})
            cur = set(int(x) for x in (prof.get("guide") or []))
            cur.update(g)
            prof["guide"] = sorted(cur)
            self.save.save()
            replies.append((71, {"guide": prof["guide"]}))
        elif pid == 80:  # StoryInfoReq -> StoryInfoResp (81)
            replies.append((81, {"story_info": []}))
        elif pid == 82:  # StoryUpdateReq -> StoryUpdateResp (83)
            replies.append((83, {
                "func_type": int(req.get("func_type", 0)),
                "story_no": int(req.get("story_no", 0)),
                "finish": True,
            }))
        elif pid == 86:  # GuideStringChangeReq -> GuideStringChangeResp (87)
            gs = str(req.get("guide_string") or "")
            self.save.data.setdefault("profile", {})["guide_string"] = gs
            self.save.save()
            replies.append((87, {"guide_string": gs}))
        elif pid == 88:  # GuideFuncOpenReq -> GuideFuncOpenResp (89)
            ft = [int(x) for x in (req.get("func_type") or [])]
            replies.append((89, {"func_type": ft}))
        elif pid == 112:  # HeartBeatReq -> HeartBeatResp (113)
            replies.append((113, {"time": int(time.time() * 1000)}))
        elif pid == 13841:  # GetStationDataReq -> GetStationDataResp (13842)
            role_id = int(self.save.data["profile"]["id"])
            replies.append((13842, {
                "building_list": [],
                "prosperity": 100,
                "station_role_id": role_id,
                "task_chapter": 1,
                "harvest_time": int(time.time()),
                "worker_ext_cn": 2,
            }))
        elif pid == 257:  # FindAllHeroReq -> FindAllHeroResp (258)
            replies.append((258, self.save.build_all_heroes_resp()))
        elif pid == 259:  # HeroUpLvReq (id, up_to_lv) -> HeroUpLvResp (260: id, up_to_lv, before_lv)
            hid = int(req.get("id", 0) or req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            before_lv = int(h.get("lv", 1)) if h else 1
            up_to = int(req.get("up_to_lv", 0) or (before_lv + 1))
            if up_to <= before_lv:
                up_to = before_lv + 1
            cost_changed = False
            if h:
                for lv_step in range(before_lv, up_to):
                    urow = self.cfg.hero_upgrades.get(lv_step)
                    if urow and self.save.consume_csv_cost(urow.get("consumes")):
                        cost_changed = True
                self.save.upgrade_hero(hid, lv=up_to)
                # Sync any Soul/Linh hero linked to this normal hero
                shid = int(h.get("soul_hero_id", 0) or 0)
                if shid > 0:
                    hs = self.save.get_hero(shid)
                    if hs:
                        hs["sharelv"] = up_to
                        hs["lv"] = up_to
                        self.save.save()
            replies.append((260, {"id": hid, "up_to_lv": up_to, "before_lv": before_lv}))
            if h:
                upd = [h]
                shid = int(h.get("soul_hero_id", 0) or 0)
                if shid > 0 and self.save.get_hero(shid):
                    upd.append(self.save.get_hero(shid))
                replies.append((277, {"hero_list": upd}))
                if cost_changed:
                    replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 261:  # HeroUpToLevelReq (id, level) -> HeroUpToLevelResp (262: id, level)
            hid = int(req.get("id", 0) or req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            cur_lv = int(h.get("lv", 1)) if h else 1
            target_lv = int(req.get("level", 0) or req.get("lv", 0) or (cur_lv + 10))
            cost_changed = False
            if h:
                for lv_step in range(cur_lv, max(cur_lv, target_lv)):
                    urow = self.cfg.hero_upgrades.get(lv_step)
                    if urow and self.save.consume_csv_cost(urow.get("consumes")):
                        cost_changed = True
                self.save.upgrade_hero(hid, lv=target_lv)
                shid = int(h.get("soul_hero_id", 0) or 0)
                if shid > 0:
                    hs = self.save.get_hero(shid)
                    if hs:
                        hs["sharelv"] = target_lv
                        hs["lv"] = target_lv
                        self.save.save()
            replies.append((262, {"id": hid, "level": target_lv}))
            if h:
                upd = [h]
                shid = int(h.get("soul_hero_id", 0) or 0)
                if shid > 0 and self.save.get_hero(shid):
                    upd.append(self.save.get_hero(shid))
                replies.append((277, {"hero_list": upd}))
                if cost_changed:
                    replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 263:  # HeroUpStarReq (id, first_pos, second_pos, third_pos, next_star) -> HeroUpStarResp (264)
            hid = int(req.get("id", 0))
            h = self.save.get_hero(hid)
            old_no = int(h["no"]) if h else 0
            upd = []
            del_ids: list[int] = []
            # Consume food hero UIDs & universal hero souls (type=27)
            food_uids: list[int] = []
            for pos_key in ("first_pos", "second_pos", "third_pos"):
                cdata = req.get(pos_key) or {}
                for u in (cdata.get("id_list") or []):
                    if int(u) != hid:
                        food_uids.append(int(u))
                for cno in (cdata.get("consumes") or []):
                    self.save.add_prop(27, int(cno), -1)
            if food_uids:
                del_ids = self.save.remove_heroes(food_uids)
            if h:
                hrow = self.cfg.heroes.get(old_no) or {}
                nxt = int(hrow.get("next_id") or 0)
                if nxt > 0:
                    h["no"] = nxt
                    h["star_stage"] = []
                    upd.append(h)
                    shid = int(h.get("soul_hero_id", 0) or 0)
                    if shid > 0:
                        hs = self.save.get_hero(shid)
                        if hs:
                            cand_no = (int(hs["no"]) // 100) * 100 + (nxt % 100)
                            if cand_no in self.cfg.heroes:
                                hs["no"] = cand_no
                            upd.append(hs)
                    self.save.save()
            replies.append((264, {"id": hid, "old_hero_no": old_no}))
            if del_ids:
                replies.append((305, {"ids": del_ids}))
            if upd:
                replies.append((277, {"hero_list": upd}))
                replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 292:  # HeroUpStarStageReq (id, stage, first_pos, second_pos) -> HeroUpStarStageResp (293)
            hid = int(req.get("id", 0))
            st_val = int(req.get("stage", 1))
            h = self.save.get_hero(hid)
            old_no = int(h["no"]) if h else 0
            old_st = list(h.get("star_stage", [])) if h else []
            upd: list[dict[str, Any]] = []
            del_ids: list[int] = []
            food_uids: list[int] = []
            for pos_key in ("first_pos", "second_pos"):
                cdata = req.get(pos_key) or {}
                for u in (cdata.get("id_list") or []):
                    if int(u) != hid:
                        food_uids.append(int(u))
                for cno in (cdata.get("consumes") or []):
                    self.save.add_prop(27, int(cno), -1)
            if food_uids:
                del_ids = self.save.remove_heroes(food_uids)
            if h:
                if st_val not in h.setdefault("star_stage", []):
                    h["star_stage"].append(st_val)
                # All 4 star_stage orbs filled -> advance hero to next_id & reset star_stage
                if len(set(int(x) for x in h["star_stage"])) >= 4:
                    hrow = self.cfg.heroes.get(old_no) or {}
                    nxt = int(hrow.get("next_id") or 0)
                    if nxt > 0:
                        h["no"] = nxt
                        h["star_stage"] = []
                        shid = int(h.get("soul_hero_id", 0) or 0)
                        if shid > 0:
                            hs = self.save.get_hero(shid)
                            if hs:
                                cand_no = (int(hs["no"]) // 100) * 100 + (nxt % 100)
                                if cand_no in self.cfg.heroes:
                                    hs["no"] = cand_no
                                upd.append(hs)
                upd.insert(0, h)
                self.save.save()
            replies.append((293, {"id": hid, "old_hero_no": old_no, "old_stage": old_st}))
            if del_ids:
                replies.append((305, {"ids": del_ids}))
            if upd:
                replies.append((277, {"hero_list": upd}))
                replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 273:  # HeroLockReq -> HeroLockResp (274)
            hid = int(req.get("id", 0) or req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            if h:
                h["lock"] = not bool(h.get("lock", False))
                self.save.save()
            replies.append((274, {}))
            if h:
                replies.append((277, {"hero_list": [h]}))
        elif pid == 265:  # HeroResetReq -> HeroResetResp (272)
            hid = int(req.get("id", 0) or req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            if h:
                self.save.upgrade_hero(hid, lv=1)
            replies.append((272, {}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
        elif pid == 314:  # HeroBoundSoulHeroReq -> HeroBoundSoulHeroResp (315) (Liên kết Hồn/Linh hưởng bậc + lv tướng thường)
            hid = int(req.get("hero_id", 0))
            shid = int(req.get("soul_hero_id", 0))
            h_norm = self.save.get_hero(hid)
            h_soul = self.save.get_hero(shid)
            if h_soul and h_norm:
                h_soul["linked_hero_id"] = hid
                h_soul["sharelv"] = int(h_norm.get("lv", 1))
                h_soul["lv"] = int(h_norm.get("lv", 1))
                # Inherit star/tier suffix from normal hero (e.g. 440619 -> suffix 19 -> 460319)
                star_suffix = int(h_norm["no"]) % 100
                cand_no = (int(h_soul["no"]) // 100) * 100 + star_suffix
                if cand_no in self.cfg.heroes:
                    h_soul["no"] = cand_no
                h_norm["soul_hero_id"] = shid
                self.save.save()
            replies.append((315, {"hero_id": hid, "soul_hero_id": shid}))
            if h_soul and h_norm:
                replies.append((277, {"hero_list": [h_norm, h_soul]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
        elif pid == 316:  # HeroLiftSoulHeroReq -> HeroLiftSoulHeroResp (317) (Gỡ liên kết -> về LV 1, 5★ gốc)
            hid = int(req.get("hero_id", 0))
            shid = int(req.get("soul_hero_id", 0))
            h_norm = self.save.get_hero(hid)
            h_soul = self.save.get_hero(shid)
            if h_soul:
                h_soul["linked_hero_id"] = 0
                h_soul["sharelv"] = 0
                h_soul["lv"] = 1
                base_no = (int(h_soul["no"]) // 100) * 100 + 5
                if base_no in self.cfg.heroes:
                    h_soul["no"] = base_no
            if h_norm:
                h_norm["soul_hero_id"] = 0
            self.save.save()
            replies.append((317, {"hero_id": hid, "soul_hero_id": shid}))
            upd = [x for x in (h_norm, h_soul) if x]
            if upd:
                replies.append((277, {"hero_list": upd}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
        elif pid == 1057:  # HeroSpiritLinkReq -> HeroSpiritLinkResp (1058) (Liên kết Linh tướng)
            hid = int(req.get("hero_id", 0))
            main_id = int(req.get("main_link_hero_id", 0))
            sec_id = int(req.get("secondary_link_hero_id", 0))
            h = self.save.get_hero(hid)
            hm = self.save.get_hero(main_id)
            new_lv = int(hm.get("lv", 450)) if hm else (int(h.get("lv", 450)) if h else 450)
            if h:
                h["hyperlink_main_hero_id"] = main_id
                h["hyperlink_secondary_hero_id"] = sec_id
                h["lv"] = max(int(h.get("lv", 1)), new_lv)
                self.save.save()
            attr_resp = self.stats.build_hero_attr_login_resp(self.save.data)
            ce = next((a["power"] for a in attr_resp["attribute_list"] if int(a["id"]) == hid), 0)
            replies.append((1058, {"hero_id": hid, "main_link_hero_id": main_id, "secondary_link_hero_id": sec_id, "lv": new_lv, "ce": ce}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((5122, attr_resp))
        elif pid == 1042:  # HeroSpiritUnlinkReq -> HeroSpiritUnlinkResp (1043)
            hid = int(req.get("hero_id", 0))
            uid_rm = int(req.get("unlink_hero_id", 0))
            h = self.save.get_hero(hid)
            if h:
                if int(h.get("hyperlink_main_hero_id", 0)) == uid_rm:
                    h["hyperlink_main_hero_id"] = 0
                if int(h.get("hyperlink_secondary_hero_id", 0)) == uid_rm:
                    h["hyperlink_secondary_hero_id"] = 0
                self.save.save()
            attr_resp = self.stats.build_hero_attr_login_resp(self.save.data)
            ce = next((a["power"] for a in attr_resp["attribute_list"] if int(a["id"]) == hid), 0)
            replies.append((1043, {
                "hero_id": hid,
                "main_link_hero_id": int(h.get("hyperlink_main_hero_id", 0)) if h else 0,
                "secondary_link_hero_id": int(h.get("hyperlink_secondary_hero_id", 0)) if h else 0,
                "lv": int(h.get("lv", 1)) if h else 1,
                "ce": ce,
            }))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((5122, attr_resp))
        elif pid == 518:  # UseGiftBagReq -> UseGiftBagResp (519) (Mở rương tự chọn / ngẫu nhiên)
            bag_no = int(req.get("gift_bag_no", 0))
            use_num = max(1, int(req.get("use_num", 1)))
            self.save.add_prop(5, bag_no, -use_num)
            granted: list[dict[str, Any]] = []
            grow = self.cfg.item_gifts.get(bag_no) or {}
            content_entries: list[tuple[int, int, int]] = []
            for part in str(grow.get("content") or "").split("#"):
                seg = part.strip().split(":")
                if len(seg) >= 3 and seg[0].isdigit() and seg[1].isdigit() and seg[2].isdigit():
                    content_entries.append((int(seg[0]), int(seg[1]), int(seg[2])))
            chosen = req.get("props") or []
            if chosen:
                by_no = {c[1]: c for c in content_entries}
                for ch in chosen:
                    pno = int(ch.get("prop_no", 0))
                    cnt = max(1, int(ch.get("num", 1)))
                    ce = by_no.get(pno)
                    pt, amt = (ce[0], ce[2] * cnt) if ce else (6, 50 * cnt)
                    self.save.add_prop(pt, pno, amt)
                    granted.append({"type": pt, "no": pno, "num": amt})
            elif content_entries:
                pt, pno, amt = content_entries[0]
                self.save.add_prop(pt, pno, amt * use_num)
                granted.append({"type": pt, "no": pno, "num": amt * use_num})
            self.save.save()
            replies.append((519, {"props": granted}))
            replies.append((514, self.save.build_all_props_resp()))
        elif pid == 520:  # SynthesisHeroPieceReq -> SynthesisHeroPieceResp (521) (Ghép mảnh tướng)
            granted_b: list[dict[str, Any]] = []
            for item in (req.get("choose_piece") or []):
                pno = int(item.get("no", 0))
                amt = max(1, int(item.get("amount", 1)))
                self.save.add_prop(6, pno, -50 * amt)
                hero_no = pno + 5 if (pno + 5) in self.cfg.heroes else pno
                for _ in range(amt):
                    nh = self.save.add_hero(hero_no, lv=1, god_weapon_lv=-1)
                    granted_b.append({"type": 7, "no": hero_no, "num": 1, "id": [nh["id"]]})
            self.save.save()
            replies.append((521, {"base_data": granted_b}))
            replies.append((514, self.save.build_all_props_resp()))
            replies.append((258, self.save.build_all_heroes_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
        elif pid == 513:  # AllPropReq -> AllPropResp (514)
            replies.append((514, self.save.build_all_props_resp()))
        elif pid == 849:  # GetTipsInfoReq -> GetTipsInfoResp (850) (Cẩm nang gắn tướng)
            replies.append((850, self.save.build_tips_info_resp(self.stats)))
        elif pid == 855:  # TipsActiveReq (tips_no) -> TipsActiveResp (856)
            tno = int(req.get("tips_no", 0))
            tips = self.save.data.setdefault("tips", [])
            entry = next((x for x in tips if int(x.get("no", 0)) == tno), None)
            cost_changed = False
            if not entry and tno > 0:
                trow = self.cfg.tips.get(tno) or {}
                if self.save.consume_csv_cost(trow.get("unlock")):
                    cost_changed = True
                entry = {"no": tno, "hero_id": []}
                tips.append(entry)
                self.save.save()
            total_lv = self.stats.calc_tips_total_lv(self.save.data)
            replies.append((856, {"tips_data": entry or {"no": tno, "hero_id": []}, "total_lv": total_lv}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 857:  # TipsUpStarReq (no, cost_data) -> TipsUpStarResp (858)
            old_no = int(req.get("no", 0))
            new_no = old_no + 1 if (not self.cfg.tips or (old_no + 1) in self.cfg.tips) else old_no
            tips = self.save.data.setdefault("tips", [])
            cost_changed = False
            if new_no != old_no:
                # Deduct CSV consume1/consume2/consume3 from target star row (new_no)
                nrow = self.cfg.tips.get(new_no) or {}
                for ck in ("consume1", "consume2", "consume3"):
                    if self.save.consume_csv_cost(nrow.get(ck)):
                        cost_changed = True
                for x in tips:
                    if int(x.get("no", 0)) == old_no:
                        x["no"] = new_no
                # Mirror on heroes and collect updated heroes for 277 push
                upd_heroes = []
                for h in self.save.data.get("heroes", []):
                    tl = h.get("tips_no_list") or []
                    if old_no in tl:
                        h["tips_no_list"] = [new_no if int(v) == old_no else int(v) for v in tl]
                        upd_heroes.append(h)
                self.save.save()
            else:
                upd_heroes = []
            total_lv = self.stats.calc_tips_total_lv(self.save.data)
            replies.append((858, {"no": new_no, "old_no": old_no, "new_no": new_no, "total_lv": total_lv}))
            if upd_heroes:
                replies.append((277, {"hero_list": upd_heroes}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 853:  # TipsDressReq (no, hero_id, index) -> TipsDressResp (854)
            tno = int(req.get("no", 0))
            hid = int(req.get("hero_id", 0))
            idx = max(0, int(req.get("index", 0)))
            tips = self.save.data.setdefault("tips", [])
            h = self.save.get_hero(hid)
            old_tips_no = 0
            if h and tno > 0:
                tl = [int(v) for v in (h.get("tips_no_list") or [])]
                # Pad positional slot array to at least 8 slots (0 = empty slot)
                while len(tl) < max(8, idx + 1):
                    tl.append(0)
                old_tips_no = int(tl[idx])
                # If this tip was already in another slot on the same hero, clear old slot
                for i, v in enumerate(tl):
                    if v == tno and i != idx:
                        tl[i] = 0
                tl[idx] = tno
                h["tips_no_list"] = tl
                # Update tip.hero_id membership
                if old_tips_no and old_tips_no != tno:
                    for x in tips:
                        if int(x.get("no", 0)) == old_tips_no:
                            x["hero_id"] = [u for u in (x.get("hero_id") or []) if int(u) != hid]
                for x in tips:
                    if int(x.get("no", 0)) == tno:
                        if hid not in [int(u) for u in (x.get("hero_id") or [])]:
                            x.setdefault("hero_id", []).append(hid)
                self.save.save()
            replies.append((854, {"no": tno, "hero_id": hid, "index": idx, "old_tips_no": old_tips_no, "old_hero_id": 0}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 851:  # TipsTakeOffReq (no, hero_id) -> TipsTakeOffResp (852)
            tno = int(req.get("no", 0))
            hid = int(req.get("hero_id", 0))
            for x in self.save.data.get("tips", []):
                if int(x.get("no", 0)) == tno:
                    x["hero_id"] = [u for u in (x.get("hero_id") or []) if int(u) != hid]
            h = self.save.get_hero(hid)
            if h:
                tl = [int(v) for v in (h.get("tips_no_list") or [])]
                h["tips_no_list"] = [0 if v == tno else v for v in tl]
            self.save.save()
            replies.append((852, {"no": tno, "hero_id": hid}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 859:  # TipsOneKeyTakeOffReq (hero_id) -> TipsOneKeyTakeOffResp (860)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            for x in self.save.data.get("tips", []):
                x["hero_id"] = [u for u in (x.get("hero_id") or []) if int(u) != hid]
            if h:
                h["tips_no_list"] = [0] * 8
                self.save.save()
            replies.append((860, {"hero_id": hid}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 864:  # TipsStudyInfoReq -> TipsStudyInfoResp (865) (Học Viện Cẩm Nang)
            replies.append((865, self.save.build_tips_study_resp()))
        elif pid == 866:  # TipsStudyGrowthReq (cost_data) -> TipsStudyGrowthResp (867)
            ts = self.save.data.setdefault("tips_study", {"level": 0, "growth_rec": {}})
            grec = ts.setdefault("growth_rec", {})
            cost_changed = False
            for cd in (req.get("cost_data") or []):
                pno = int(cd.get("no", 0) or cd.get("prop_no", 0))
                cnt = max(1, int(cd.get("num", 1) or cd.get("count", 1)))
                if pno > 0:
                    grec[str(pno)] = int(grec.get(str(pno), 0)) + cnt
                    if not self.save.is_free_cost():
                        self.save.add_prop(51, pno, -cnt)
                        cost_changed = True
            self.save.save()
            replies.append((867, self.save.build_tips_study_resp()))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
        elif pid == 868:  # TipsStudyUpLvlReq -> TipsStudyUpLvlResp (869)
            ts = self.save.data.setdefault("tips_study", {"level": 0, "growth_rec": {}})
            cur_lv = int(ts.get("level", ts.get("stage", 0)))
            ts["level"] = cur_lv + 1
            ts["growth_rec"] = {}
            self.save.save()
            replies.append((869, self.save.build_tips_study_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid in (1537, 1558):  # GetLineupInfoReq / GetAllLineupInfoReq
            if pid == 1537:
                ltype = int(req.get("type", 1) or 1)
                replies.append((1538, {"data": self.save.build_lineup_info(ltype)}))
            else:
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 1539:  # SaveLineupReq (type, lineup_info[{lineup_id, hero_id}], array_id, beast_list, stratagem_no) -> SaveLineupResp (1540: {data})
            ltype = int(req.get("type", 1) or 1)
            items = req.get("lineup_info") or []
            pos_dict = {}
            for it in items:
                lid = int(it.get("lineup_id", 0) or it.get("pos", 0))
                hid = int(it.get("hero_id", 0))
                if lid > 0 and hid > 0:
                    pos_dict[str(lid)] = hid
            self.save.set_lineup_positions(pos_dict, lineup_type=ltype, array_id=req.get("array_id"))
            if req.get("beast_list"):
                self.save.set_equipped_beasts([int(x) for x in req["beast_list"]])
            if req.get("stratagem_no"):
                self.save.set_equipped_stratagems([int(x) for x in req["stratagem_no"]])
            attr_resp = self.stats.build_hero_attr_login_resp(self.save.data)
            info = self.save.build_lineup_info(ltype)
            replies.append((1540, {"data": info}))
            replies.append((1559, self.save.build_lineup_resp()))
            replies.append((5122, attr_resp))
        elif pid == 1541:  # DownAllLineupReq (hero_id) -> DownAllLineupResp (1542)
            hid = int(req.get("hero_id", 0))
            pos = (self.save.data.get("lineup") or {}).get("positions") or {}
            for k in list(pos.keys()):
                if int(pos[k]) == hid:
                    del pos[k]
            for lu in (self.save.data.get("lineups_by_type") or {}).values():
                lp = lu.get("positions") or {}
                for k in list(lp.keys()):
                    if int(lp[k]) == hid:
                        del lp[k]
            self.save.save()
            replies.append((1542, {"hero_id": hid}))
            replies.append((1559, self.save.build_lineup_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
        elif pid == 2051:  # WearWeaponReq (hero_id, weapon_no) -> WearWeaponResp (2052)
            hid = int(req.get("hero_id", 0))
            wno = int(req.get("weapon_no", 0))
            h = self.save.get_hero(hid)
            old_wno = 0
            if h and wno > 0 and (not self.cfg.equips or wno in self.cfg.equips):
                part = int((self.cfg.equips.get(wno) or {}).get("part_of_body") or 0)
                wl = list(h.get("weapon_list") or [])
                if part > 0:
                    for ex in list(wl):
                        ex_part = int((self.cfg.equips.get(int(ex)) or {}).get("part_of_body") or 0)
                        if ex_part == part:
                            old_wno = int(ex)
                            wl.remove(ex)
                            self.save.add_prop(8, old_wno, 1)
                            break
                if wno not in wl:
                    wl.append(wno)
                    self.save.add_prop(8, wno, -1)
                h["weapon_list"] = wl[:4]
                self.save.save()
            replies.append((2052, {"hero_id": hid, "weapon_replace": {"new_weapon_no": wno, "old_weapon_no": old_wno}}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 2053:  # TakeOffWeaponReq (hero_id, weapon_no) -> TakeOffWeaponResp (2054)
            hid = int(req.get("hero_id", 0))
            wno = int(req.get("weapon_no", 0))
            h = self.save.get_hero(hid)
            if h and wno > 0:
                wl = [int(x) for x in (h.get("weapon_list") or [])]
                if wno in wl:
                    wl.remove(wno)
                    h["weapon_list"] = wl
                    self.save.add_prop(8, wno, 1)
                    self.save.save()
            replies.append((2054, {"hero_id": hid, "weapon_no": wno}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 2055:  # OneKeyWearWeaponReq (hero_id) -> OneKeyWearWeaponResp (2056)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            replaces: list[dict[str, int]] = []
            if h:
                wl = [int(x) for x in (h.get("weapon_list") or [])]
                worn_by_part: dict[int, int] = {}
                for ex in wl:
                    p = int((self.cfg.equips.get(ex) or {}).get("part_of_body") or 0)
                    if p > 0:
                        worn_by_part[p] = ex
                # Find best equip in bag per part_of_body (1..4)
                best_in_bag: dict[int, tuple[int, int]] = {}
                for pr in self.save.data.get("props", []):
                    if int(pr.get("type", 0)) == 8 and int(pr.get("num", 0)) > 0:
                        eno = int(pr.get("no", 0))
                        erow = self.cfg.equips.get(eno)
                        if not erow:
                            continue
                        p = int(erow.get("part_of_body") or 0)
                        sc = int(erow.get("score") or 0)
                        if p > 0 and (p not in best_in_bag or sc > best_in_bag[p][0]):
                            best_in_bag[p] = (sc, eno)
                for p in (1, 2, 3, 4):
                    if p not in best_in_bag:
                        continue
                    best_sc, best_no = best_in_bag[p]
                    cur_no = worn_by_part.get(p, 0)
                    cur_sc = int((self.cfg.equips.get(cur_no) or {}).get("score") or -1) if cur_no else -1
                    if best_sc > cur_sc:
                        if cur_no:
                            if cur_no in wl:
                                wl.remove(cur_no)
                            self.save.add_prop(8, cur_no, 1)
                        wl.append(best_no)
                        self.save.add_prop(8, best_no, -1)
                        replaces.append({"new_weapon_no": best_no, "old_weapon_no": cur_no})
                h["weapon_list"] = wl[:4]
                self.save.save()
            replies.append((2056, {"hero_id": hid, "weapon_replace_list": replaces}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 2057:  # OneKeyTakeOffWeaponReq (hero_id) -> OneKeyTakeOffWeaponResp (2064)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            removed_nos: list[int] = []
            if h:
                removed_nos = [int(x) for x in (h.get("weapon_list") or [])]
                for eno in removed_nos:
                    self.save.add_prop(8, eno, 1)
                h["weapon_list"] = []
                self.save.save()
            replies.append((2064, {"hero_id": hid, "weapon_no_list": removed_nos}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 2065:  # SnatchWeaponReq (source_hero_id, target_hero_id, weapon_no) -> SnatchWeaponResp (2066)
            src_id = int(req.get("source_hero_id", 0))
            dst_id = int(req.get("target_hero_id", 0))
            wno = int(req.get("weapon_no", 0))
            hs = self.save.get_hero(src_id)
            hd = self.save.get_hero(dst_id)
            old_wno = 0
            if hs and hd and wno > 0:
                if wno in (hs.get("weapon_list") or []):
                    hs["weapon_list"].remove(wno)
                part = int((self.cfg.equips.get(wno) or {}).get("part_of_body") or 0)
                dwl = list(hd.get("weapon_list") or [])
                if part > 0:
                    for ex in list(dwl):
                        if int((self.cfg.equips.get(int(ex)) or {}).get("part_of_body") or 0) == part:
                            old_wno = int(ex)
                            dwl.remove(ex)
                            self.save.add_prop(8, old_wno, 1)
                            break
                dwl.append(wno)
                hd["weapon_list"] = dwl[:4]
                self.save.save()
            replies.append((2066, {"source_hero_id": src_id, "target_hero_id": dst_id, "weapon_no": wno, "weapon_replace": {"new_weapon_no": wno, "old_weapon_no": old_wno}}))
            upd_h = [x for x in (hs, hd) if x]
            if upd_h:
                replies.append((277, {"hero_list": upd_h}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12545:  # UnlockGodWeaponReq (hero_id) -> UnlockGodWeaponResp (12546)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            new_lv = 0
            if h:
                hrow = self.cfg.heroes.get(int(h["no"])) or {}
                gw_row = self.stats.god_weapon_by_hero.get(str(hrow.get("model_id") or ""))
                if gw_row:
                    self.save.consume_csv_cost(gw_row.get("unlock"))
                h["god_weapon_lv"] = max(0, int(h.get("god_weapon_lv", -1)))
                new_lv = h["god_weapon_lv"]
                self.save.save()
            replies.append((12546, {"lv": new_lv, "hero_id": hid}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                if not self.save.is_free_cost():
                    replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12547:  # GodWeaponUpLvReq (hero_id) -> GodWeaponUpLvResp (12548)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            new_lv = 1
            if h:
                cur_lv = int(h.get("god_weapon_lv", -1))
                hrow = self.cfg.heroes.get(int(h["no"])) or {}
                prof = int(hrow.get("profession") or 1)
                urow = self.stats.god_weapon_upg_by_plv.get((prof, max(0, cur_lv)))
                if urow:
                    self.save.consume_csv_cost(urow.get("consume"))
                new_lv = 0 if cur_lv < 0 else min(40, cur_lv + 1)
                h["god_weapon_lv"] = new_lv
                self.save.save()
            replies.append((12548, {"lv": new_lv}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                if not self.save.is_free_cost():
                    replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12549:  # GodWeaponResetReq (hero_id) -> GodWeaponResetResp (12550)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            if h:
                h["god_weapon_lv"] = -1
                self.save.save()
            replies.append((12550, {"hero_id": hid, "pay_back_list": []}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39008:  # StratagemInfoReq -> StratagemInfoResp (39009)
            replies.append((39009, self.save.build_stratagem_info_resp()))
        elif pid == 39010:  # StratagemUnlockReq (stratagem_no) -> StratagemUnlockResp (39011)
            sno = int(req.get("stratagem_no", 0))
            cost_changed = False
            if sno:
                owned = self.save.data.setdefault("stratagems", {}).setdefault("owned", [])
                if not any(int(x.get("stratagem_no", 0)) == sno for x in owned):
                    srow = self.cfg.stratagems.get(sno) or {}
                    if self.save.consume_csv_cost(srow.get("unlock_cost")):
                        cost_changed = True
                    owned.append({"stratagem_no": sno, "model_id": sno // 100, "stage": 0})
                    self.save.save()
            replies.append((39011, {"stratagem_no": sno}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((39009, self.save.build_stratagem_info_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39012:  # StratagemWishReq (wish_id) -> StratagemWishResp (39013)
            wid = int(req.get("wish_id", 0))
            self.save.data.setdefault("stratagems", {})["wish_id"] = wid
            self.save.save()
            replies.append((39013, {"wish_id": wid}))
        elif pid == 39022:  # StratagemHandbookReq (model_id[]) -> StratagemHandbookResp (39023) (Đồ Giám Kỳ Mưu)
            mids = [int(x) for x in (req.get("model_id") or [])]
            hb = self.save.data.setdefault("stratagems", {}).setdefault("handbook", [])
            for m in mids:
                if m > 0 and m not in hb:
                    hb.append(m)
            self.save.save()
            replies.append((39023, {"model_id": mids}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39014:  # StratagemChangeLineUpReq (fight_stratagem_no, line_up_type) -> 39015
            nos = [int(x) for x in (req.get("fight_stratagem_no") or req.get("stratagem_no") or [])]
            ltype = int(req.get("line_up_type", 1))
            self.save.set_equipped_stratagems(nos)
            replies.append((39015, {"fight_stratagem_no": nos, "line_up_type": ltype}))
            replies.append((39009, self.save.build_stratagem_info_resp()))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid in (39016, 39018, 39020):  # StratagemUpLv / UpGrade / UpStar (exact Resp fields + CSV cost)
            st = self.save.data.setdefault("stratagems", {})
            resp_body: dict[str, Any] = {}
            cost_changed = False
            if pid == 39016:
                cur_lv = int(st.get("lv", 1))
                brow = self.cfg.stratagem_bookshelf_lv.get(cur_lv + 1) or self.cfg.stratagem_bookshelf_lv.get(cur_lv) or {}
                if self.save.consume_csv_cost(brow.get("cost")):
                    cost_changed = True
                st["lv"] = cur_lv + 1
                resp_body = {"lv": st["lv"]}
            elif pid == 39018:
                cur_g = int(st.get("grade", 1))
                grow = self.cfg.stratagem_bookshelf.get(cur_g) or {}
                if self.save.consume_csv_cost(grow.get("cost")):
                    cost_changed = True
                st["grade"] = cur_g + 1
                resp_body = {"grade": st["grade"]}
            elif pid == 39020:
                sno = int(req.get("stratagem_no", 0))
                new_stage = 1
                for x in st.get("owned", []):
                    if int(x.get("stratagem_no", 0)) == sno:
                        cur_st = int(x.get("stage", 0))
                        srow = self.cfg.stratagems.get(sno) or {}
                        mid = srow.get("model_id", "")
                        for gr in self.stats.strat_grade_by_model.get(mid, []):
                            if int(gr.get("star_rating") or 0) == cur_st:
                                if self.save.consume_csv_cost(gr.get("cost")):
                                    cost_changed = True
                                break
                        x["stage"] = cur_st + 1
                        new_stage = x["stage"]
                resp_body = {"stratagem_no": sno, "stage": new_stage}
            self.save.save()
            replies.append((pid + 1, resp_body))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((39009, self.save.build_stratagem_info_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12801:  # BeastInfoReq -> BeastInfoResp (12802)
            replies.append((12802, self.save.build_beast_info_resp()))
        elif pid in (12803, 12805, 12819):  # BeastScrollUpLv / UpGrade / BeastUpStar (exact Resp fields + CSV cost)
            bs = self.save.data.setdefault("beasts", {})
            resp_body = {}
            cost_changed = False
            if pid == 12803:
                cur_lv = int(bs.get("scroll_lv", 1))
                srow = self.cfg.beast_scroll_lv.get(cur_lv + 1) or self.cfg.beast_scroll_lv.get(cur_lv) or {}
                if self.save.consume_csv_cost(srow.get("cost")):
                    cost_changed = True
                bs["scroll_lv"] = cur_lv + 1
                resp_body = {"lv": bs["scroll_lv"]}
            elif pid == 12805:
                cur_g = int(bs.get("scroll_grade", 1))
                grow = self.cfg.beast_scroll_class.get(cur_g) or {}
                if self.save.consume_csv_cost(grow.get("cost")):
                    cost_changed = True
                bs["scroll_grade"] = cur_g + 1
                resp_body = {"grade": bs["scroll_grade"]}
            elif pid == 12819:
                bno = int(req.get("no", 0) or req.get("beast_no", 0))
                star, stage = 1, 1
                for x in bs.get("owned", []):
                    if int(x.get("no", 0)) == bno:
                        cur_st = int(x.get("star", 0))
                        brow = self.cfg.beasts.get(bno) or {}
                        mid = brow.get("model_id", "")
                        deducted = False
                        for gr in self.stats.beast_grade_by_model.get(mid, []):
                            if int(gr.get("star_rating") or 0) == cur_st:
                                if self.save.consume_csv_cost(gr.get("cost")):
                                    cost_changed = True
                                deducted = True
                                break
                        if not deducted and self.save.consume_csv_cost(brow.get("cost")):
                            cost_changed = True
                        x["star"] = cur_st + 1
                        star = x["star"]
                        stage = int(x.get("stage", 1))
                resp_body = {"no": bno, "star": star, "stage": stage}
            self.save.save()
            replies.append((pid + 1, resp_body))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((12802, self.save.build_beast_info_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12807:  # BeastChangeLineUpReq (fight_beast, line_up_type) -> 12808
            nos = [int(x) for x in (req.get("fight_beast") or req.get("beast_list") or req.get("beast_no") or [])]
            ltype = int(req.get("line_up_type", 1))
            self.save.set_equipped_beasts(nos)
            replies.append((12808, {"fight_beast": nos, "line_up_type": ltype}))
            replies.append((12802, self.save.build_beast_info_resp()))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12821:  # BeastComposeReq (no) -> BeastComposeResp (12822)
            bno = int(req.get("no", 0))
            cost_changed = False
            if bno:
                owned = self.save.data.setdefault("beasts", {}).setdefault("owned", [])
                if not any(int(x.get("no", 0)) == bno for x in owned):
                    brow = self.cfg.beasts.get(bno) or {}
                    if self.save.consume_csv_cost(brow.get("unlock_cost")):
                        cost_changed = True
                    owned.append({"no": bno, "star": 0, "stage": 1, "resonance_no": 0, "refine_lv": 0})
                    self.save.save()
            replies.append((12822, {"no": bno}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((12802, self.save.build_beast_info_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12809:  # BeastActiveTrammelsReq (no) -> BeastActiveTrammelsResp (12810) (Kích Duyên Thần Thú)
            tno = int(req.get("no", 0))
            tr = self.save.data.setdefault("beasts", {}).setdefault("trammels", {})
            cur_lv = int(tr.get(str(tno), 0))
            nxt_lv = cur_lv + 1 if (tno, cur_lv + 1) in self.stats.beast_trammel_by_tl else max(1, cur_lv)
            tr[str(tno)] = nxt_lv
            self.save.save()
            replies.append((12816, {"no": tno, "lv": nxt_lv}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 12846:  # BeastRefineReq (beast_no) -> BeastRefineResp (12847) (Tinh Luyện Thần Thú)
            bno = int(req.get("beast_no", 0))
            new_ref = 1
            cost_changed = False
            for x in self.save.data.setdefault("beasts", {}).setdefault("owned", []):
                if int(x.get("no", 0)) == bno:
                    cur_ref = int(x.get("refine_lv", 0))
                    rrow = self.stats.beast_ref_by_blv.get((bno, cur_ref + 1)) or {}
                    if self.save.consume_csv_cost(rrow.get("cost") or "2:110022:40"):
                        cost_changed = True
                    x["refine_lv"] = cur_ref + 1
                    new_ref = x["refine_lv"]
                    break
            self.save.save()
            replies.append((12847, {"beast_no": bno, "new_refine_lv": new_ref}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((12802, self.save.build_beast_info_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 5980:  # HumanRoyalInfoReq -> HumanRoyalInfoResp (5981)
            replies.append((5981, self.save.build_human_royal_info_resp()))
        elif pid == 35073:  # WraithsActivateReq (pieces_no) -> WraithsActivateResp (35074)
            pno = int(req.get("pieces_no", 0))
            # Resolve model_id via Item_WraithsPieces or Wraiths_Wraiths (validate against Pack_Config!)
            mid = pno
            prow = self.cfg.wraith_pieces.get(pno)
            if prow and str(prow.get("wraiths_id", "")).isdigit():
                wrow0 = self.cfg.wraiths.get(int(prow["wraiths_id"]))
                if wrow0 and str(wrow0.get("model_id", "")).isdigit():
                    mid = int(wrow0["model_id"])
            if self.cfg.valid_wraith_models and mid not in self.cfg.valid_wraith_models:
                # Reject unknown/non-VN wraith ID to prevent client null-config freeze
                replies.append((35074, {}))
            else:
                if prow and not self.save.is_free_cost():
                    ccnt = int(prow.get("compose_count") or 100)
                    self.save.add_prop(52, pno, -ccnt)
                existing = next((x for x in self.save.data.get("wraiths", []) if int(x.get("model_id", 0)) == mid), None)
                if existing:
                    w_new = existing
                else:
                    w_new = {"id": self.save.alloc_uid(), "model_id": mid, "level": 1, "star": 0, "awake_level": 0, "equip": [], "hero": []}
                    self.save.data.setdefault("wraiths", []).append(w_new)
                self.save.save()
                wlist = self.save.build_wraiths_list_resp(self.stats)["wraiths_info"]
                w_proto = next((x for x in wlist if int(x["id"]) == int(w_new["id"])), None)
                replies.append((35074, {"wraiths_info": w_proto} if w_proto else {}))
                if not self.save.is_free_cost():
                    replies.append((514, self.save.build_all_props_resp()))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 35081:  # WraithsListReq -> WraithsListResp (35082)
            replies.append((35082, self.save.build_wraiths_list_resp(self.stats)))
        elif pid == 35083:  # WraithsUpLineReq (wraiths_id, hero_id[]) -> WraithsUpLineResp (35084) (Đeo Yêu linh lên tướng)
            wid = int(req.get("wraiths_id", 0))
            hids = [int(x) for x in (req.get("hero_id") or [])]
            for w in self.save.data.get("wraiths", []):
                if int(w.get("id", 0)) == wid:
                    w["hero"] = hids
            # Mirror on HeroBaseData.wraiths_list
            upd_heroes = []
            for h in self.save.data.get("heroes", []):
                wl = [int(x) for x in (h.get("wraiths_list") or []) if int(x) != wid]
                if int(h["id"]) in hids:
                    wl.append(wid)
                if wl != h.get("wraiths_list"):
                    h["wraiths_list"] = wl
                    upd_heroes.append(h)
            self.save.save()
            wlist = self.save.build_wraiths_list_resp(self.stats)["wraiths_info"]
            w_proto = next((x for x in wlist if int(x["id"]) == wid), None)
            replies.append((35084, {"wraiths_info": w_proto} if w_proto else {}))
            if upd_heroes:
                replies.append((277, {"hero_list": upd_heroes}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 35085:  # WraithsWearEquipReq (wraiths_id, equip_no[]) -> WraithsWearEquipResp (35086)
            wid = int(req.get("wraiths_id", 0))
            enos = [int(x) for x in (req.get("equip_no") or []) if int(x) > 0]
            cost_changed = False
            for w in self.save.data.get("wraiths", []):
                if int(w.get("id", 0)) == wid:
                    eqs = [int(x) for x in (w.get("equip") or [])]
                    for eno in enos:
                        pos = int((self.cfg.wraith_equips.get(eno) or {}).get("position") or 0)
                        if pos > 0:
                            for ex in list(eqs):
                                if int((self.cfg.wraith_equips.get(ex) or {}).get("position") or 0) == pos:
                                    eqs.remove(ex)
                                    self.save.add_prop(53, ex, 1)
                                    cost_changed = True
                        if eno not in eqs:
                            eqs.append(eno)
                            self.save.add_prop(53, eno, -1)
                            cost_changed = True
                    w["equip"] = eqs
            self.save.save()
            wlist = self.save.build_wraiths_list_resp(self.stats)["wraiths_info"]
            w_proto = next((x for x in wlist if int(x["id"]) == wid), None)
            replies.append((35086, {"wraiths_info": w_proto} if w_proto else {}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 35089:  # WraithsTakeOffEquipReq (wraiths_id, equip_no[]) -> WraithsTakeOffEquipResp (35090)
            wid = int(req.get("wraiths_id", 0))
            enos = [int(x) for x in (req.get("equip_no") or []) if int(x) > 0]
            cost_changed = False
            for w in self.save.data.get("wraiths", []):
                if int(w.get("id", 0)) == wid:
                    eqs = [int(x) for x in (w.get("equip") or [])]
                    for eno in enos:
                        if eno in eqs:
                            eqs.remove(eno)
                            self.save.add_prop(53, eno, 1)
                            cost_changed = True
                    w["equip"] = eqs
            self.save.save()
            wlist = self.save.build_wraiths_list_resp(self.stats)["wraiths_info"]
            w_proto = next((x for x in wlist if int(x["id"]) == wid), None)
            replies.append((35090, {"wraiths_info": w_proto} if w_proto else {}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid in (35075, 35077, 35079):  # WraithsUpLv / UpStar / Awake -> returns WraithsInfo
            wid = int(req.get("id", 0) or req.get("wraiths_id", 0))
            for w in self.save.data.get("wraiths", []):
                if int(w.get("id", 0)) == wid:
                    mid_s = str(w.get("model_id", ""))
                    q = self.stats.wraith_quality_by_model.get(mid_s, 3)
                    if pid == 35075:
                        cur_lv = int(w.get("level", 1))
                        urow = self.stats.wraith_upg_by_qlv.get((q, cur_lv))
                        if urow:
                            self.save.consume_csv_cost(urow.get("consumes"))
                        w["level"] = cur_lv + 1
                    elif pid == 35077:
                        cur_st = int(w.get("star", 0))
                        wrow = self.stats.wraith_by_model_star.get((mid_s, cur_st))
                        if wrow:
                            self.save.consume_csv_cost(wrow.get("cost"))
                        w["star"] = cur_st + 1
                    elif pid == 35079:
                        next_aw = int(w.get("awake_level", 0)) + 1
                        wk = self.stats.wraith_wake_by_mlv.get((mid_s, next_aw))
                        if wk:
                            self.save.consume_csv_cost(wk.get("wake_cost"))
                        w["awake_level"] = next_aw
            self.save.save()
            wlist = self.save.build_wraiths_list_resp(self.stats)["wraiths_info"]
            w_proto = next((x for x in wlist if int(x["id"]) == wid), None)
            replies.append((pid + 1, {"wraiths_info": w_proto} if w_proto else {}))
            if not self.save.is_free_cost():
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 10241:  # RuneInfoReq -> RuneInfoResp (10242) (Hổ Phù)
            replies.append((10242, self.save.build_rune_info_resp()))
        elif pid == 10249:  # RuneDressReq (id, hero_id, index) -> RuneDressResp (10256)
            rid = int(req.get("id", 0))
            hid = int(req.get("hero_id", 0))
            raw_idx = int(req.get("index", 1))
            # Client sends 1-based slot index (1 or 2); map to 0-based [slot0, slot1]
            slot = (raw_idx - 1) if raw_idx >= 1 else 0
            slot = max(0, min(1, slot))
            h = self.save.get_hero(hid)
            upd_h: list[dict[str, Any]] = []
            if h and rid > 0:
                # Remove rid from any other hero first
                for oh in self.save.data.get("heroes", []):
                    if int(oh["id"]) != hid and rid in [int(x) for x in (oh.get("rune_list") or [])]:
                        oh["rune_list"] = [0 if int(x) == rid else int(x) for x in oh["rune_list"]]
                        upd_h.append(oh)
                rl = [int(x) for x in (h.get("rune_list") or [])][:2]
                while len(rl) < 2:
                    rl.append(0)
                for i, v in enumerate(rl):
                    if v == rid and i != slot:
                        rl[i] = 0
                rl[slot] = rid
                h["rune_list"] = rl
                upd_h.append(h)
                self.save.save()
            replies.append((10256, {"id": rid, "hero_id": hid, "index": raw_idx}))
            if upd_h:
                replies.append((277, {"hero_list": upd_h}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 10264:  # RuneTaskOffReq (id, hero_id) -> RuneTaskOffResp (10265)
            rid = int(req.get("id", 0))
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            if h and rid > 0:
                h["rune_list"] = [0 if int(x) == rid else int(x) for x in (h.get("rune_list") or [])]
                self.save.save()
            replies.append((10265, {"id": rid, "hero_id": hid}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 10274:  # RuneHardeningReq (id) -> RuneHardeningResp (10275) (Tôi luyện 10005->10006->10007->10008)
            rid = int(req.get("id", 0))
            robj = next((r for r in self.save.data.get("runes", []) if int(r.get("id", 0)) == rid), None)
            cost_changed = False
            if robj:
                hrow = self.cfg.rune_hardening.get(int(robj.get("no", 0)))
                if hrow:
                    if self.save.consume_csv_cost(hrow.get("cost")):
                        cost_changed = True
                    nxt = int(hrow.get("after_hardening") or 0)
                    if nxt > 0:
                        robj["no"] = nxt
                    htype = int(hrow.get("hardening_type") or 0)
                    if htype == 1:
                        grp_s = str(hrow.get("attributeGroup") or "").split("_")[0]
                        added_aid = 69
                        if grp_s.isdigit():
                            gnum = int(grp_s)
                            pool = [(aid, int(r.get("weight") or 1)) for aid, r in self.cfg.rune_attrs.items() if int(r.get("group") or 0) == gnum]
                            if pool:
                                ids, ws = zip(*pool)
                                added_aid = random.choices(ids, weights=ws, k=1)[0]
                        robj.setdefault("attr_nos", []).append(added_aid)
                    elif htype == 2:
                        sks = list(robj.get("skill_nos") or [])
                        if len(sks) >= 1:
                            sks[0] = self._upgrade_rune_skill(sks[0])
                            robj["skill_nos"] = sks
                    elif htype == 3:
                        sks = list(robj.get("skill_nos") or [])
                        if len(sks) >= 2:
                            sks[1] = self._upgrade_rune_skill(sks[1])
                            robj["skill_nos"] = sks
                    self.save.save()
            replies.append((10275, {"id": rid, "rune": robj} if robj else {"id": rid}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 10247:  # RuneRecastReq (id) -> RuneRecastResp (10248) (Tẩy luyện Hổ Phù chuẩn gốc)
            rid = int(req.get("id", 0))
            robj = next((r for r in self.save.data.get("runes", []) if int(r.get("id", 0)) == rid), None)
            cost_changed = False
            if robj:
                rcfg = self.cfg.runes.get(int(robj.get("no", 0))) or {}
                if self.save.consume_csv_cost(rcfg.get("cost")):
                    cost_changed = True
                lk_a = list(robj.get("lock_attr") or [])
                lk_s = list(robj.get("lock_skill") or [])
                lock_cnt = len(lk_a) + len(lk_s)
                if lock_cnt >= 1 and self.save.consume_csv_cost(rcfg.get("lock_cost")):
                    cost_changed = True
                if lock_cnt >= 2 and self.save.consume_csv_cost(rcfg.get("lock_another_cost")):
                    cost_changed = True
                ra, rs = self._roll_rune(int(robj["no"]), robj.get("attr_nos"), robj.get("skill_nos"), lk_a, lk_s)
                robj["recast_attr_nos"] = ra
                robj["recast_skill_nos"] = rs
                self.save.save()
                replies.append((10248, {"id": rid, "recast_attr_nos": ra, "recast_skill_nos": rs, "awards": [], "lock_attr": lk_a, "lock_skill": lk_s}))
                if cost_changed:
                    replies.append((514, self.save.build_all_props_resp()))
            else:
                replies.append((10248, {"id": rid}))
        elif pid == 10259:  # RuneLuckyRecastReq (id, choose_skill_no) -> RuneLuckyRecastResp (10260)
            rid = int(req.get("id", 0))
            c_sk = int(req.get("choose_skill_no", 0))
            robj = next((r for r in self.save.data.get("runes", []) if int(r.get("id", 0)) == rid), None)
            cost_changed = False
            if robj:
                rcfg = self.cfg.runes.get(int(robj.get("no", 0))) or {}
                if self.save.consume_csv_cost(rcfg.get("cost")):
                    cost_changed = True
                lk_a = list(robj.get("lock_attr") or [])
                lk_s = list(robj.get("lock_skill") or [])
                ra, rs = self._roll_rune(int(robj["no"]), robj.get("attr_nos"), robj.get("skill_nos"), lk_a, lk_s, choose_skill_no=c_sk)
                robj["recast_attr_nos"] = ra
                robj["recast_skill_nos"] = rs
                self.save.save()
                replies.append((10260, {"id": rid, "recast_attr_nos": ra, "recast_skill_nos": rs, "lock_attr": lk_a}))
                if cost_changed:
                    replies.append((514, self.save.build_all_props_resp()))
            else:
                replies.append((10260, {"id": rid}))
        elif pid == 10257:  # RuneSaveRecastResultReq (id) -> RuneSaveRecastResultResp (10258)
            rid = int(req.get("id", 0))
            robj = next((r for r in self.save.data.get("runes", []) if int(r.get("id", 0)) == rid), None)
            if robj:
                if robj.get("recast_attr_nos"):
                    robj["attr_nos"] = list(robj["recast_attr_nos"])
                if robj.get("recast_skill_nos"):
                    robj["skill_nos"] = list(robj["recast_skill_nos"])
                robj["recast_attr_nos"] = []
                robj["recast_skill_nos"] = []
                self.save.save()
                replies.append((10258, {"id": rid, "attr_nos": robj["attr_nos"], "skill_nos": robj["skill_nos"]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
            else:
                replies.append((10258, {"id": rid}))
        elif pid == 10278:  # RuneAbandonRecastResultReq (id) -> RuneAbandonRecastResultResp (10279)
            rid = int(req.get("id", 0))
            robj = next((r for r in self.save.data.get("runes", []) if int(r.get("id", 0)) == rid), None)
            if robj:
                robj["recast_attr_nos"] = []
                robj["recast_skill_nos"] = []
                self.save.save()
            replies.append((10279, {"id": rid, "rune": robj} if robj else {"id": rid}))
        elif pid == 10243:  # RuneComposeReq (ids[]) -> RuneComposeResp (10244) (Ghép nâng bậc Hổ Phù theo TigerPendant_Synthesis)
            ids = [int(x) for x in (req.get("ids") or [])]
            runes = self.save.data.setdefault("runes", [])
            src_runes = [r for r in runes if int(r.get("id", 0)) in ids]
            cost_changed = False
            success = True
            new_rune = None
            fail_ret: list[dict[str, Any]] = []
            if src_runes:
                q = int((self.cfg.runes.get(int(src_runes[0]["no"])) or {}).get("quality") or 1)
                syn = next((r for r in self.cfg.rune_synthesis.values() if int(r.get("quality") or 0) == q and int(r.get("number") or 0) == len(src_runes)), None)
                if syn:
                    if self.save.consume_csv_cost(syn.get("cost")):
                        cost_changed = True
                    rate = int(syn.get("success") or 10000)
                    success = random.randint(1, 10000) <= rate
                    get_no = int(syn.get("get") or (int(src_runes[0]["no"]) + 1))
                else:
                    get_no = min(10005, int(src_runes[0]["no"]) + 1)
                rm_set = set(ids)
                self.save.data["runes"] = [r for r in runes if int(r.get("id", 0)) not in rm_set]
                if success:
                    ra, rs = self._roll_rune(get_no)
                    new_rune = {"id": self.save.alloc_uid(), "no": get_no, "attr_nos": ra, "skill_nos": rs, "status": 0, "recast_attr_nos": [], "recast_skill_nos": [], "lock_attr": [], "lock_skill": []}
                    self.save.data["runes"].append(new_rune)
                else:
                    lucky = int((syn or {}).get("lucky") or 10)
                    self.save.data["rune_compose_value"] = int(self.save.data.get("rune_compose_value", 0)) + lucky
                    fail_ret = self._grant_csv_items((syn or {}).get("returnable"))
                    if fail_ret:
                        cost_changed = True
                self.save.save()
            cv = int(self.save.data.get("rune_compose_value", 0))
            resp_c: dict[str, Any] = {"ids": ids, "success": success, "compose_value": cv, "fail_return": fail_ret}
            if new_rune:
                resp_c["new_rune"] = new_rune
            replies.append((10244, resp_c))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
        elif pid == 10272:  # RuneOneKeyComposeReq (ids[], target_rune_no, target_rune_amount) -> 10273
            ids = [int(x) for x in (req.get("ids") or [])]
            tno = int(req.get("target_rune_no", 10005))
            tamt = max(1, int(req.get("target_rune_amount", 1)))
            rm_set = set(ids)
            self.save.data["runes"] = [r for r in self.save.data.get("runes", []) if int(r.get("id", 0)) not in rm_set]
            added = []
            for _ in range(tamt):
                ra, rs = self._roll_rune(tno)
                nr = {"id": self.save.alloc_uid(), "no": tno, "attr_nos": ra, "skill_nos": rs, "status": 0, "recast_attr_nos": [], "recast_skill_nos": [], "lock_attr": [], "lock_skill": []}
                self.save.data["runes"].append(nr)
                added.append(nr)
            self.save.save()
            replies.append((10273, {"ids": ids, "add_rune_list": added}))
        elif pid == 10261:  # RuneComposeValueExchangeReq -> 10262
            cv = max(0, int(self.save.data.get("rune_compose_value", 0)) - 100)
            self.save.data["rune_compose_value"] = cv
            ra, rs = self._roll_rune(10005)
            nr = {"id": self.save.alloc_uid(), "no": 10005, "attr_nos": ra, "skill_nos": rs, "status": 0, "recast_attr_nos": [], "recast_skill_nos": [], "lock_attr": [], "lock_skill": []}
            self.save.data.setdefault("runes", []).append(nr)
            self.save.save()
            replies.append((10262, {"compose_value": cv, "rune": nr}))
        elif pid == 10245:  # RuneDecomposeReq (id) -> RuneDecomposeResp (10246)
            rid = int(req.get("id", 0))
            runes = self.save.data.get("runes", [])
            robj = next((r for r in runes if int(r.get("id", 0)) == rid), None)
            ret: list[dict[str, Any]] = []
            if robj:
                rcfg = self.cfg.runes.get(int(robj.get("no", 0))) or {}
                ret = self._grant_csv_items(rcfg.get("decomposes"))
                self.save.data["runes"] = [r for r in runes if int(r.get("id", 0)) != rid]
                self.save.save()
            replies.append((10246, {"id": rid, "return_resources": ret}))
            if ret:
                replies.append((514, self.save.build_all_props_resp()))
        elif pid == 10276:  # RuneLockReq (id, lock_attr, lock_skill) -> RuneLockResp (10277)
            rid = int(req.get("id", 0))
            la = [int(x) for x in (req.get("lock_attr") or [])]
            ls = [int(x) for x in (req.get("lock_skill") or [])]
            robj = next((r for r in self.save.data.get("runes", []) if int(r.get("id", 0)) == rid), None)
            if robj:
                robj["lock_attr"] = la
                robj["lock_skill"] = ls
                self.save.save()
            replies.append((10277, {"id": rid, "lock_attr": la, "lock_skill": ls}))
        elif pid == 26883:  # GetAllTreasureDataReq -> GetAllTreasureDataResp (26884) (Bảo Vật)
            replies.append((26884, self.save.build_treasure_info_resp()))
        elif pid == 26881:  # UnlockTreasureReq (treasure_no) -> UnlockTreasureResp (26882)
            tno = int(req.get("treasure_no", 0))
            base_no = (tno // 1000) * 1000 if tno >= 500000 else tno
            trow = self.cfg.treasures.get(base_no) or self.cfg.treasures.get(tno) or {}
            cost_changed = False
            if trow and self.save.consume_csv_cost(trow.get("unlock_cost")):
                cost_changed = True
            existing = next((t for t in self.save.data.get("treasures", []) if (int(t.get("no", 0)) // 1000) * 1000 == base_no), None)
            if existing:
                existing["no"] = base_no
                tobj = existing
            else:
                tobj = {"id": self.save.alloc_uid(), "no": base_no, "lv": 1, "star": 0, "hero_id": 0, "resonance_id": 0}
                self.save.data.setdefault("treasures", []).append(tobj)
            self.save.save()
            replies.append((26882, {"treasure": tobj}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 26885:  # TreasureLvUpReq (id) -> TreasureLvUpResp (26886)
            tid = int(req.get("id", 0))
            tobj = next((t for t in self.save.data.get("treasures", []) if int(t.get("id", 0)) == tid), None)
            new_lv = 1
            cost_changed = False
            if tobj:
                cur_lv = int(tobj.get("lv", 1))
                trow = self.cfg.treasures.get(int(tobj.get("no", 0))) or {}
                tmid = int(trow.get("model_id") or (int(tobj.get("no", 0)) // 1000 * 1000))
                tu = self.stats.treasure_up_by_mlv.get((tmid, cur_lv + 1))
                if tu and self.save.consume_csv_cost(tu.get("upcost")):
                    cost_changed = True
                tobj["lv"] = cur_lv + 1
                new_lv = tobj["lv"]
                self.save.save()
            replies.append((26886, {"id": tid, "lv": new_lv}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 26887:  # TreasureStarUpReq (id) -> TreasureStarUpResp (26888)
            tid = int(req.get("id", 0))
            tobj = next((t for t in self.save.data.get("treasures", []) if int(t.get("id", 0)) == tid), None)
            new_star = 1
            cost_changed = False
            if tobj:
                base_no = (int(tobj.get("no", 0)) // 1000) * 1000
                tobj["no"] = base_no  # Client always expects base model_id in Treasure.no!
                cur_star = int(tobj.get("star", 0))
                if (base_no + cur_star + 1) in self.cfg.treasures:
                    trow = self.cfg.treasures.get(base_no + cur_star) or {}
                    if self.save.consume_csv_cost(trow.get("cost")):
                        cost_changed = True
                    tobj["star"] = cur_star + 1
                new_star = int(tobj["star"])
                self.save.save()
            replies.append((26888, {"id": tid, "star": new_star, "trammel_map": self.save.build_treasure_trammel_resp()["trammels"]}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 26903:  # TreasureTrammelQueryReq -> TreasureTrammelQueryResp (26904) (Đồ giám Bảo Vật)
            replies.append((26904, self.save.build_treasure_trammel_resp()))
        elif pid == 26905:  # TreasureTrammelUnlockReq (trammels_type) -> TreasureTrammelUnlockResp (26912)
            ttype = int(req.get("trammels_type", 0))
            tr = self.save.data.setdefault("treasure_trammels", {})
            tr[str(ttype)] = max(1, int(tr.get(str(ttype), 0)))
            self.save.save()
            replies.append((26912, {"trammels_type": ttype, "lv": tr[str(ttype)]}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 26914:  # TreasureTrammelUpLvReq (trammels_type) -> TreasureTrammelUpLvResp (26915)
            ttype = int(req.get("trammels_type", 0))
            tr = self.save.data.setdefault("treasure_trammels", {})
            cur_lv = int(tr.get(str(ttype), 0))
            nxt_lv = cur_lv + 1 if (ttype, cur_lv + 1) in self.stats.treasure_trammel_by_tl else cur_lv
            tr[str(ttype)] = max(1, nxt_lv)
            self.save.save()
            replies.append((26915, {"trammels_type": ttype, "lv": tr[str(ttype)]}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 21761:  # SealQueryReq -> SealQueryResp (21762) (Tướng Ấn)
            replies.append((21762, self.save.build_seal_query_resp()))
        elif pid == 21763:  # SealActivateReq (hero_id, no, pos) -> SealActivateResp (21764)
            hid = int(req.get("hero_id", 0))
            sno = int(req.get("no", 0))
            pos = int(req.get("pos", 0))
            slot = pos if pos in (0, 1) else max(0, min(1, pos - 1))
            h = self.save.get_hero(hid)
            srow = self.cfg.seals.get(sno) or {}
            cost_changed = bool(self.save.consume_csv_cost(srow.get("activate")))
            sobj = {"id": self.save.alloc_uid(), "no": sno}
            self.save.data.setdefault("seals", []).append(sobj)
            if h:
                sl = [int(x) for x in (h.get("seal_list") or [])][:2]
                while len(sl) < 2:
                    sl.append(0)
                sl[slot] = sobj["id"]
                h["seal_list"] = sl
            self.save.save()
            replies.append((21764, {"seal": sobj}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 21765:  # SealLvUpReq (id, hero_id) -> SealLvUpResp (21766)
            sid = int(req.get("id", 0))
            hid = int(req.get("hero_id", 0))
            sobj = next((s for s in self.save.data.get("seals", []) if int(s.get("id", 0)) == sid), None)
            old_no = int(sobj.get("no", 0)) if sobj else 0
            cost_changed = False
            if sobj:
                srow = self.cfg.seals.get(old_no) or {}
                nxt = int(srow.get("next") or 0)
                if nxt > 0 and nxt in self.cfg.seals:
                    nrow = self.cfg.seals.get(nxt) or {}
                    if self.save.consume_csv_cost(nrow.get("uplifted") or srow.get("uplifted")):
                        cost_changed = True
                    sobj["no"] = nxt
                    self.save.save()
            replies.append((21766, {"seal": sobj, "old_no": old_no} if sobj else {"old_no": old_no}))
            h = self.save.get_hero(hid)
            if h:
                replies.append((277, {"hero_list": [h]}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 21781:  # SealSnatchReq (id, source_hero_id, target_hero_id, pos) -> SealSnatchResp (21782)
            sid = int(req.get("id", 0))
            src_id = int(req.get("source_hero_id", 0))
            dst_id = int(req.get("target_hero_id", 0))
            pos = int(req.get("pos", 0))
            slot = pos if pos in (0, 1) else max(0, min(1, pos - 1))
            hs = self.save.get_hero(src_id)
            hd = self.save.get_hero(dst_id)
            upd_h = []
            if hs:
                hs["seal_list"] = [0 if int(x) == sid else int(x) for x in (hs.get("seal_list") or [])]
                upd_h.append(hs)
            if hd:
                sl = [int(x) for x in (hd.get("seal_list") or [])][:2]
                while len(sl) < 2:
                    sl.append(0)
                sl[slot] = sid
                hd["seal_list"] = sl
                upd_h.append(hd)
            self.save.save()
            replies.append((21782, {"id": sid, "source_hero_id": src_id, "target_hero_id": dst_id, "pos": pos}))
            if upd_h:
                replies.append((277, {"hero_list": upd_h}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid in (21767, 21769):  # SealForgetReq (21767->21768) / SealResetReq (21769->21776)
            hid = int(req.get("hero_id", 0))
            sid = int(req.get("id", 0))
            seals = self.save.data.get("seals", [])
            sobj = next((s for s in seals if int(s.get("id", 0)) == sid), None)
            rewards: list[dict[str, Any]] = []
            cost_changed = False
            if sobj:
                srow = self.cfg.seals.get(int(sobj.get("no", 0))) or {}
                if pid == 21767:
                    if self.save.consume_csv_cost(srow.get("forgetting")):
                        cost_changed = True
                    rewards = self._grant_csv_items(srow.get("forgettingGet"))
                else:
                    if self.save.consume_csv_cost(srow.get("reset")):
                        cost_changed = True
                    rewards = self._grant_csv_items(srow.get("resetGet"))
                self.save.data["seals"] = [s for s in seals if int(s.get("id", 0)) != sid]
            h = self.save.get_hero(hid)
            if h:
                h["seal_list"] = [0 if int(x) == sid else int(x) for x in (h.get("seal_list") or [])]
            self.save.save()
            rpid = 21768 if pid == 21767 else 21776
            replies.append((rpid, {"del_id": sid, "rewards": rewards}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            if cost_changed or rewards:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 26889:  # TreasureResetReq (id) -> TreasureResetResp (26896)
            tid = int(req.get("id", 0))
            tobj = next((t for t in self.save.data.get("treasures", []) if int(t.get("id", 0)) == tid), None)
            if tobj:
                tobj["lv"] = 1
                self.save.save()
            replies.append((26896, {"treasure": tobj, "awards": []} if tobj else {"awards": []}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 26897:  # HeroWearTreasureReq (hero_id, treasure_id) -> HeroWearTreasureResp (26898)
            hid = int(req.get("hero_id", 0))
            tid = int(req.get("treasure_id", 0))
            h = self.save.get_hero(hid)
            changed_t: list[dict[str, Any]] = []
            upd_h: list[dict[str, Any]] = []
            if h:
                old_tid = int(h.get("treasure_id", 0) or 0)
                if old_tid and old_tid != tid:
                    old_t = next((t for t in self.save.data.get("treasures", []) if int(t.get("id", 0)) == old_tid), None)
                    if old_t:
                        old_t["hero_id"] = 0
                        changed_t.append(old_t)
                if tid > 0:
                    tobj = next((t for t in self.save.data.get("treasures", []) if int(t.get("id", 0)) == tid), None)
                    if tobj:
                        prev_hid = int(tobj.get("hero_id", 0) or 0)
                        if prev_hid and prev_hid != hid:
                            ph = self.save.get_hero(prev_hid)
                            if ph:
                                ph["treasure_id"] = 0
                                upd_h.append(ph)
                        tobj["hero_id"] = hid
                        changed_t.append(tobj)
                h["treasure_id"] = tid
                upd_h.append(h)
                self.save.save()
            replies.append((26898, {"change_treasure": changed_t}))
            if upd_h:
                replies.append((277, {"hero_list": upd_h}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 29193:  # WarpathQueryReq -> WarpathQueryResp (29200) (Chiến Pháp)
            replies.append((29200, self.save.build_warpath_query_resp()))
        elif pid == 29185:  # WarpathWearReq (hero_id, wear_info[{part, warpath_id}]) -> WarpathWearResp (29186)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            changed_w: list[dict[str, Any]] = []
            upd_h: list[dict[str, Any]] = []
            if h:
                wmap = {int(k): int(v) for k, v in (h.get("warpath") or {}).items() if int(v) > 0}
                for wi in (req.get("wear_info") or []):
                    part = int(wi.get("part", 0))
                    wid = int(wi.get("warpath_id", 0))
                    if part <= 0:
                        continue
                    old_wid = wmap.get(part, 0)
                    if old_wid and old_wid != wid:
                        old_w = next((w for w in self.save.data.get("warpaths", []) if int(w.get("warpath_id", 0)) == old_wid), None)
                        if old_w:
                            old_w["hero_id"] = 0
                            changed_w.append(old_w)
                    if wid == 0:
                        wmap.pop(part, None)
                    else:
                        wobj = next((w for w in self.save.data.get("warpaths", []) if int(w.get("warpath_id", 0)) == wid), None)
                        if wobj:
                            prev_hid = int(wobj.get("hero_id", 0) or 0)
                            if prev_hid and prev_hid != hid:
                                ph = self.save.get_hero(prev_hid)
                                if ph and ph.get("warpath"):
                                    ph["warpath"] = {k: v for k, v in ph["warpath"].items() if int(v) != wid}
                                    upd_h.append(ph)
                            wobj["hero_id"] = hid
                            changed_w.append(wobj)
                            wmap[part] = wid
                h["warpath"] = wmap
                upd_h.append(h)
                self.save.save()
            replies.append((29186, {"hero_id": hid, "warpath_info": (h.get("warpath") or {}) if h else {}, "change_warpath_info": changed_w}))
            if upd_h:
                replies.append((277, {"hero_list": upd_h}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 29189:  # WarpathUpgradeReq (warpath_id) -> WarpathUpgradeResp (29190)
            wid = int(req.get("warpath_id", 0))
            wobj = next((w for w in self.save.data.get("warpaths", []) if int(w.get("warpath_id", 0)) == wid), None)
            cost_changed = False
            if wobj:
                cur_lv = int(wobj.get("lv", 1))
                urow = self.cfg.warpath_upgrades.get(cur_lv) or {}
                if self.save.consume_csv_cost(urow.get("coin")):
                    cost_changed = True
                wobj["lv"] = cur_lv + 1
                self.save.save()
            replies.append((29190, {"warpath_info": wobj} if wobj else {}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 29205:  # WarpathPieceSynthesisReq (info[{piece_no, count}]) -> WarpathPieceSynthesisResp (29206)
            spawned: list[dict[str, Any]] = []
            cost_changed = False
            for it in (req.get("info") or []):
                pno = int(it.get("piece_no", 0))
                cnt = max(1, int(it.get("count", 1)))
                prow = self.cfg.warpath_pieces.get(pno) or {}
                ccnt = int(prow.get("compose_count") or 50)
                if not self.save.is_free_cost():
                    self.save.add_prop(19, pno, -ccnt * cnt)
                    cost_changed = True
                for _ in range(cnt):
                    wnew = {
                        "warpath_id": self.save.alloc_uid(),
                        "warpath_no": 2010101,
                        "lv": 1,
                        "main_attr_id": 10001,
                        "main_up_attr_id": [],
                        "vice_attr_id": [10002],
                        "vice_up_attr_id": [],
                        "is_lock": False,
                        "hero_id": 0,
                        "top_lib_id": 0,
                    }
                    self.save.data.setdefault("warpaths", []).append(wnew)
                    spawned.append(wnew)
            self.save.save()
            replies.append((29206, {"warpath_info": spawned}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
        elif pid == 29201:  # WarpathLockReq (warpath_id[]) -> WarpathLockResp (29202)
            lstate = {}
            for wid in (req.get("warpath_id") or []):
                wobj = next((w for w in self.save.data.get("warpaths", []) if int(w.get("warpath_id", 0)) == int(wid)), None)
                if wobj:
                    wobj["is_lock"] = not bool(wobj.get("is_lock", False))
                    lstate[int(wid)] = wobj["is_lock"]
            self.save.save()
            replies.append((29202, {"lock_state": lstate}))
        elif pid == 5121:  # FindHeroAttributeListLoginReq -> FindHeroAttributeListLoginResp (5122)
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
        elif pid == 318:  # HeroSoulSkillUpReq -> HeroSoulSkillUpResp (319)
            hid = int(req.get("soul_hero_id", 0))
            h = self.save.get_hero(hid)
            new_lv = 6
            if h:
                new_lv = min(10, int(h.get("soul_skill_lv", 0)) + 1)
                h["soul_skill_lv"] = new_lv
                self.save.save()
            replies.append((319, {"soul_hero_id": hid, "soul_skill_lv": new_lv}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 1036:  # HeroLifeStarUpReq (hero_id, consume_data, lv) -> HeroLifeStarUpResp (1037) (Thức Tỉnh Tướng)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            new_lv = 1
            cost_changed = False
            if h:
                cur_lv = int(h.get("life_star_lvl", 0))
                req_lv = int(req.get("lv", 0))
                new_lv = req_lv if req_lv > cur_lv else (cur_lv + 1)
                hrow = self.cfg.heroes.get(int(h["no"])) or {}
                prof = str(hrow.get("profession") or "1")
                arow = next((r for r in self.cfg.hero_awakenings.values() if str(r.get("profession")) == prof and int(r.get("awakening_level") or 0) == new_lv), None)
                if arow and self.save.consume_csv_cost(arow.get("consume")):
                    cost_changed = True
                h["life_star_lvl"] = new_lv
                self.save.save()
            replies.append((1037, {"hero_id": hid, "return_resource": [], "lv": new_lv}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 1038:  # HeroLifeStarResetReq (hero_id) -> HeroLifeStarResetResp (1039)
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            if h:
                h["life_star_lvl"] = 0
                self.save.save()
            replies.append((1039, {"hero_id": hid, "return_resource": []}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 8449:  # BookQueryReq -> BookQueryResp (8450) (Đồ Giám Tướng)
            replies.append((8450, self.save.build_hero_book_resp(self.cfg)))
        elif pid == 8451:  # HeroBookAwardReq (hero_no) -> HeroBookAwardResp (8452)
            hno = int(req.get("hero_no", 0))
            mid = (hno // 100) * 100
            if hno in self.cfg.heroes and str(self.cfg.heroes[hno].get("model_id", "")).isdigit():
                mid = int(self.cfg.heroes[hno]["model_id"])
            claimed = self.save.data.setdefault("hero_book_claimed", [])
            awards = []
            if mid not in claimed:
                claimed.append(mid)
                self.save.add_prop(1, 100002, 100)
                awards.append({"type": 1, "no": 100002, "num": 100})
                self.save.save()
            replies.append((8452, {"hero_book": {"hero_no": hno, "model_id": mid, "is_get_award": 1}, "awards": awards}))
            if awards:
                replies.append((514, self.save.build_all_props_resp()))
        elif pid == 22785:  # GetOfficialDataReq -> GetOfficialDataResp (22786) (Quan Chức)
            replies.append((22786, self.save.build_official_resp()))
        elif pid == 22787:  # UpOfficialLvReq -> UpOfficialLvResp (22788)
            off = self.save.data.setdefault("official", {"id": 1, "received_ids": []})
            cur_id = int(off.get("id", 1))
            if (cur_id + 1) in self.cfg.officials:
                off["id"] = cur_id + 1
                self.save.save()
            replies.append((22788, {"id": int(off["id"])}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 22789:  # GetOfficialRewardReq (id) -> GetOfficialRewardResp (22790)
            oid = int(req.get("id", 0))
            off = self.save.data.setdefault("official", {"id": 1, "received_ids": []})
            rec = off.setdefault("received_ids", [])
            granted = []
            if oid > 0 and oid not in rec:
                rec.append(oid)
                orow = self.cfg.officials.get(oid) or {}
                granted = self._grant_csv_items(orow.get("reward"))
                self.save.save()
            replies.append((22790, {"id": oid}))
            if granted:
                replies.append((514, self.save.build_all_props_resp()))
        elif pid == 39169:  # JadeSealInfoReq -> JadeSealInfoResp (39170) (Ngọc Tỷ)
            replies.append((39170, self.save.build_jade_seal_info_resp()))
        elif pid == 39171:  # JadeSealUpgradeReq -> JadeSealUpgradeResp (39172)
            js = self.save.data.setdefault("jade_seal", {"lv": 0, "wear_list": [], "talent_tree_infos": [], "total_cost_point": 0, "remain_pint": 0})
            cur_lv = int(js.get("lv", 0))
            cost_changed = False
            jrow = self.cfg.jade_seal_ups.get(cur_lv) or {}
            if self.save.consume_csv_cost(jrow.get("cost")):
                cost_changed = True
            if (cur_lv + 1) in self.cfg.jade_seal_ups:
                js["lv"] = cur_lv + 1
                js["remain_pint"] = int(js.get("remain_pint", 0)) + 1
                self.save.save()
            replies.append((39172, {"lv": int(js["lv"]), "talent_tree_infos": js.get("talent_tree_infos", []), "remain_pint": int(js.get("remain_pint", 0))}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39173:  # JadeSealWearReq (wear_list, line_up_type, seal_ribbon_attach_map) -> 39174
            wl = [int(x) for x in (req.get("wear_list") or [])]
            ltype = int(req.get("line_up_type", 1))
            smap = req.get("seal_ribbon_attach_map") or {}
            js = self.save.data.setdefault("jade_seal", {"lv": 0, "wear_list": [], "talent_tree_infos": [], "total_cost_point": 0, "remain_pint": 0})
            js["wear_list"] = wl
            self.save.save()
            replies.append((39174, {"wear_list": wl, "line_up_type": ltype, "seal_ribbon_attach_map": smap}))
        elif pid == 39193:  # TalentActivateReq (no) -> TalentActivateResp (39200) (Thiên Phú Ngọc Tỷ)
            tno = int(req.get("no", 0))
            js = self.save.data.setdefault("jade_seal", {"lv": 0, "wear_list": [], "talent_tree_infos": [], "total_cost_point": 0, "remain_pint": 0})
            tinfos = js.setdefault("talent_tree_infos", [])
            node = next((x for x in tinfos if int(x.get("no", 0)) == tno), None)
            cur_lv = int(node["level"]) if node else 0
            cost_changed = False
            trow = self.stats.jade_talent_by_tl.get((tno, cur_lv)) or {}
            if self.save.consume_csv_cost(trow.get("cost")):
                cost_changed = True
            new_lv = cur_lv + 1
            if node:
                node["level"] = new_lv
            else:
                tinfos.append({"no": tno, "level": new_lv})
            js["total_cost_point"] = int(js.get("total_cost_point", 0)) + 1
            js["remain_pint"] = max(0, int(js.get("remain_pint", 0)) - 1)
            self.save.save()
            replies.append((39200, {
                "no": tno,
                "level": new_lv,
                "total_cost_point": int(js["total_cost_point"]),
                "remain_pint": int(js["remain_pint"]),
                "talent_tree_infos": tinfos,
                "wear_list": list(js.get("wear_list", [])),
            }))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39201:  # TalentResetReq -> TalentResetResp (39202)
            js = self.save.data.setdefault("jade_seal", {"lv": 0, "wear_list": [], "talent_tree_infos": [], "total_cost_point": 0, "remain_pint": 0})
            pts = int(js.get("total_cost_point", 0)) + int(js.get("remain_pint", 0))
            js["talent_tree_infos"] = []
            js["total_cost_point"] = 0
            js["remain_pint"] = pts
            self.save.save()
            replies.append((39202, {"rewards": [], "total_cost_point": 0, "remain_pint": pts, "wear_list": list(js.get("wear_list", []))}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39206:  # TalentInfoReq (role_id) -> TalentInfoResp (39207)
            js = self.save.data.get("jade_seal") or {}
            replies.append((39207, {"role_id": int(req.get("role_id", self.save.data["profile"]["id"])), "talent_tree_infos": list(js.get("talent_tree_infos", []))}))
        elif pid == 18695:  # HeroSkinQueryReq (hero_id) -> HeroSkinQueryResp (18696) (Trang Phục Tướng)
            hid = int(req.get("hero_id", 0))
            replies.append((18696, self.save.build_hero_skin_query_resp(hid)))
        elif pid == 18707:  # HeroSkinUnlockReq (skin_no) -> HeroSkinUnlockResp (18708)
            sno = int(req.get("skin_no", 0))
            skins = self.save.data.setdefault("hero_skins", [])
            cost_changed = False
            if sno > 0 and not any(int(x.get("no", 0)) == sno for x in skins):
                srow = self.cfg.hero_skins.get(sno) or {}
                if self.save.consume_csv_cost(srow.get("cost")):
                    cost_changed = True
                skins.append({"id": self.save.alloc_uid(), "no": sno, "level": 1})
                self.save.save()
            replies.append((18708, {"skin_no": sno}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 18705:  # HeroSkinWearReq (hero_id, id) -> HeroSkinWearResp (18706)
            hid = int(req.get("hero_id", 0))
            sid = int(req.get("id", 0))
            h = self.save.get_hero(hid)
            wear_no = 0
            if sid > 0:
                sk = next((x for x in self.save.data.get("hero_skins", []) if int(x.get("id", 0)) == sid or int(x.get("no", 0)) == sid), None)
                if sk:
                    wear_no = int(sk["no"])
            if h:
                h["skin_no"] = wear_no
                self.save.save()
            replies.append((18706, {"hero_id": hid, "wear_skin_no": wear_no}))
            if h:
                replies.append((277, {"hero_list": [h]}))
        elif pid == 18697:  # HeroSkinLevelUpReq (id) -> HeroSkinLevelUpResp (18698)
            sid = int(req.get("id", 0))
            sk = next((x for x in self.save.data.get("hero_skins", []) if int(x.get("id", 0)) == sid), None)
            if sk:
                sk["level"] = int(sk.get("level", 1)) + 1
                self.save.save()
            replies.append((18704, {"skin": sk} if sk else {}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        # ==================== CLUSTER 1: ASTROLABE / TINH ĐỒ (33537..33560) ====================
        elif pid == 33537:  # ActiveHeroAstrolabeReq (hero_id, use_book_id) -> 33538
            hid = int(req.get("hero_id", 0))
            bid = int(req.get("use_book_id", 0))
            h = self.save.get_hero(hid)
            astro = {"id": self.save.alloc_uid(), "diamond_map": {}, "attr_list": [], "recast_attr_list": [], "recast_attr_count": 0, "level": 1, "skill_list": []}
            if h:
                if isinstance(h.get("astrolabe_data"), dict) and int(h["astrolabe_data"].get("id", 0)) > 0:
                    astro = h["astrolabe_data"]
                else:
                    h["astrolabe_data"] = astro
                    self.save.save()
            replies.append((33538, {"hero_id": hid, "astrolabe_data": astro, "use_book_id": bid}))
            if h:
                replies.append((277, {"hero_list": [h]}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 33539:  # AstrolabeUpLvReq (id, target_lv) -> 33540
            aid = int(req.get("id", 0))
            tlv = int(req.get("target_lv", 0))
            owner = next((h for h in self.save.data.get("heroes", []) if isinstance(h.get("astrolabe_data"), dict) and int(h["astrolabe_data"].get("id", 0)) == aid), None)
            if owner:
                ad = owner["astrolabe_data"]
                cur = int(ad.get("level", 1))
                ad["level"] = tlv if tlv > cur else (cur + 1)
                self.save.save()
                replies.append((33540, {"id": aid, "astrolabe_data": ad, "hero_id": int(owner["id"])}))
                replies.append((277, {"hero_list": [owner]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
            else:
                replies.append((33540, {"id": aid}))
        elif pid == 33541:  # AstrolabeResetReq (id) -> 33542
            aid = int(req.get("id", 0))
            owner = next((h for h in self.save.data.get("heroes", []) if isinstance(h.get("astrolabe_data"), dict) and int(h["astrolabe_data"].get("id", 0)) == aid), None)
            if owner:
                owner["astrolabe_data"]["level"] = 1
                self.save.save()
                replies.append((33542, {"id": aid, "return_resource": [], "hero_id": int(owner["id"])}))
                replies.append((277, {"hero_list": [owner]}))
                replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
                replies.append((1559, self.save.build_lineup_resp()))
            else:
                replies.append((33542, {"id": aid, "return_resource": []}))
        elif pid == 33559:  # AstrolabeChooseSkillReq (id, hole, skill_no) -> 33560
            aid = int(req.get("id", 0))
            hole = max(0, int(req.get("hole", 0)))
            sno = int(req.get("skill_no", 0))
            owner = next((h for h in self.save.data.get("heroes", []) if isinstance(h.get("astrolabe_data"), dict) and int(h["astrolabe_data"].get("id", 0)) == aid), None)
            if owner:
                sks = list(owner["astrolabe_data"].get("skill_list") or [])
                while len(sks) <= hole:
                    sks.append(0)
                sks[hole] = sno
                owner["astrolabe_data"]["skill_list"] = sks
                self.save.save()
                replies.append((33560, {"id": aid, "hole": hole, "skill_no": sno, "hero_id": int(owner["id"])}))
                replies.append((277, {"hero_list": [owner]}))
            else:
                replies.append((33560, {"id": aid, "hole": hole, "skill_no": sno}))
        # ==================== CLUSTER 2: CROWN / VƯƠNG MIỆN (38993..39002) ====================
        elif pid == 38993:  # CrownQueryReq -> 38994
            replies.append((38994, self.save.build_crown_query_resp()))
        elif pid == 38995:  # CrownWearReq (crown_info: map<part, crown_id>) -> 38996
            cr = self.save.data.setdefault("crown", {"list": [], "up_info": {}, "refine_info": {}})
            changed = []
            for part_s, cid in (req.get("crown_info") or {}).items():
                part, cid_i = int(part_s), int(cid)
                for c in cr.get("list", []):
                    cpart = int((self.cfg.crowns.get(int(c.get("crown_no", 0))) or {}).get("part") or 1)
                    if cpart == part and int(c["crown_id"]) != cid_i and int(c.get("wear", 0)) > 0:
                        c["wear"] = 0
                        changed.append(c)
                    elif int(c["crown_id"]) == cid_i:
                        c["wear"] = part
                        changed.append(c)
            self.save.save()
            replies.append((38996, {"crown_info": changed}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 38997:  # CrownUpgradeReq (part[]) -> 38998
            cr = self.save.data.setdefault("crown", {"list": [], "up_info": {}, "refine_info": {}})
            uinfo = cr.setdefault("up_info", {})
            cost_changed = False
            for p in (req.get("part") or [1]):
                ps = str(int(p))
                cur = int(uinfo.get(ps, 0))
                urow = self.cfg.crown_upgrades.get(cur + 1) or {}
                if self.save.consume_csv_cost(urow.get("consume") or "1:200501:18500#1:100001:37700"):
                    cost_changed = True
                uinfo[ps] = cur + 1
            self.save.save()
            replies.append((38998, {"up_info": {int(k): int(v) for k, v in uinfo.items() if str(k).isdigit()}}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 38999:  # CrownRefineReq (part) -> 39000
            cr = self.save.data.setdefault("crown", {"list": [], "up_info": {}, "refine_info": {}})
            rinfo = cr.setdefault("refine_info", {})
            ps = str(int(req.get("part", 1)))
            rinfo[ps] = int(rinfo.get(ps, 0)) + 1
            self.save.save()
            replies.append((39000, {"refine_info": {int(k): int(v) for k, v in rinfo.items() if str(k).isdigit()}}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39001:  # CrownResolveReq (crown_id[]) -> 39002
            cids = [int(x) for x in (req.get("crown_id") or [])]
            cr = self.save.data.setdefault("crown", {"list": [], "up_info": {}, "refine_info": {}})
            cr["list"] = [c for c in cr.get("list", []) if int(c.get("crown_id", 0)) not in set(cids)]
            self.save.add_prop(1, 200501, 10000 * len(cids))
            self.save.save()
            replies.append((39002, {"crown_id": cids, "awards": [{"type": 1, "no": 200501, "num": 10000 * len(cids)}]}))
            replies.append((514, self.save.build_all_props_resp()))
        # ==================== CLUSTER 3: BRONZE TREE / CÂY ĐỒNG (17665..17672) ====================
        elif pid == 17665:  # GetBronzeTreeDataReq -> 17666
            replies.append((17666, self.save.build_bronze_tree_resp()))
        elif pid == 17669:  # BronzeTreeUpLvReq (type, up_lv) -> 17670
            btype = int(req.get("type", 1))
            step = max(1, int(req.get("up_lv", 1)))
            bt = self.save.data.setdefault("bronze_tree", {"water_lv": 0, "cut_lv": 0})
            key = "water_lv" if btype in (0, 1) else "cut_lv"
            cur = int(bt.get(key, 0))
            cost_changed = False
            for lv_i in range(cur, cur + step):
                brow = self.cfg.bronze_tree.get(lv_i) or {}
                if self.save.consume_csv_cost(brow.get("consume") or "2:110223:10"):
                    cost_changed = True
            bt[key] = cur + step
            self.save.save()
            replies.append((17670, {"type": btype, "lv": bt[key], "consume_list": []}))
            if cost_changed:
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 17671:  # BronzeTreeHeroDataReq -> 17672
            replies.append((17672, {"hero_data": {}}))
        # ==================== CLUSTER 4: ANTIQUE / CỔ VẬT (37392..37399) ====================
        elif pid == 37392:  # CollectionWearReq (hero_id, index, no) -> 37393
            hid = int(req.get("hero_id", 0))
            idx = int(req.get("index", 1))
            ano = int(req.get("no", 0))
            h = self.save.get_hero(hid)
            rep = 0
            if h and ano > 0:
                coll = {int(k): int(v) for k, v in (h.get("collection") or {}).items()}
                rep = coll.get(idx, 0)
                if rep:
                    self.save.add_prop(54, rep, 1)
                coll[idx] = ano
                self.save.add_prop(54, ano, -1)
                h["collection"] = coll
                self.save.save()
            replies.append((37393, {"hero_id": hid, "index": idx, "no": ano, "replace_no": rep}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 37394:  # CollectionTakeOffReq (hero_id, index) -> 37395
            hid = int(req.get("hero_id", 0))
            idx = int(req.get("index", 1))
            h = self.save.get_hero(hid)
            old_no = 0
            if h:
                coll = {int(k): int(v) for k, v in (h.get("collection") or {}).items()}
                old_no = coll.pop(idx, 0)
                if old_no:
                    self.save.add_prop(54, old_no, 1)
                h["collection"] = coll
                self.save.save()
            replies.append((37395, {"hero_id": hid, "index": idx, "take_off_no": old_no}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 37398:  # CollectionOneKeyTakeOffReq (hero_id) -> 37399
            hid = int(req.get("hero_id", 0))
            h = self.save.get_hero(hid)
            rm_nos = []
            if h:
                coll = h.get("collection") or {}
                rm_nos = [int(v) for v in coll.values() if int(v) > 0]
                for ano in rm_nos:
                    self.save.add_prop(54, ano, 1)
                h["collection"] = {}
                self.save.save()
            replies.append((37399, {"hero_id": hid, "take_off_nos": rm_nos}))
            if h:
                replies.append((277, {"hero_list": [h]}))
                replies.append((514, self.save.build_all_props_resp()))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        # ==================== CLUSTER 5: TIPS ATTACH / WARPATH COMPOSE / JADE INSCRIPTION ====================
        elif pid == 870:  # TipsAttachmentReq (hero_id, master_tips_no, attach_tips_no, take_off_hero_id) -> 871
            hid = int(req.get("hero_id", 0))
            mno = int(req.get("master_tips_no", 0))
            ano = int(req.get("attach_tips_no", 0))
            thid = int(req.get("take_off_hero_id", 0))
            atts = self.save.data.setdefault("tips_attachments", [])
            atts[:] = [a for a in atts if not (int(a.get("hero_id", 0)) == hid and int(a.get("master_tips_no", 0)) == mno)]
            if ano > 0:
                atts.append({"hero_id": hid, "master_tips_no": mno, "attach_tips_no": ano})
            self.save.save()
            replies.append((871, {"hero_id": hid, "master_tips_no": mno, "attach_tips_no": ano, "take_off_hero_id": thid}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 872:  # TipsTaskOffAttachmentReq (hero_id, master_tips_no, attach_tips_no) -> 873
            hid = int(req.get("hero_id", 0))
            mno = int(req.get("master_tips_no", 0))
            ano = int(req.get("attach_tips_no", 0))
            atts = self.save.data.setdefault("tips_attachments", [])
            atts[:] = [a for a in atts if not (int(a.get("hero_id", 0)) == hid and int(a.get("master_tips_no", 0)) == mno)]
            self.save.save()
            replies.append((873, {"hero_id": hid, "master_tips_no": mno, "attach_tips_no": ano}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 29187:  # WarpathComposeReq (target_warpath_no, cost_warpath_id[]) -> 29188
            tno = int(req.get("target_warpath_no", 2010101))
            cids = [int(x) for x in (req.get("cost_warpath_id") or [])]
            self.save.data["warpaths"] = [w for w in self.save.data.get("warpaths", []) if int(w.get("warpath_id", 0)) not in set(cids)]
            wnew = {"warpath_id": self.save.alloc_uid(), "warpath_no": tno, "lv": 1, "main_attr_id": 10001, "main_up_attr_id": [], "vice_attr_id": [10002], "vice_up_attr_id": [], "is_lock": False, "hero_id": 0, "top_lib_id": 0}
            self.save.data.setdefault("warpaths", []).append(wnew)
            self.save.save()
            replies.append((29188, {"warpath_info": wnew, "cost_warpath_id": cids, "strong_items": []}))
        elif pid == 39247:  # JadeSealInscriptionInfoReq -> 39248
            ins = (self.save.data.get("jade_seal") or {}).get("inscriptions", [])
            replies.append((39248, {"inscription_info": ins}))
        elif pid == 39251:  # JadeSealInscriptionInlayReq (page, seat, cost_ids[]) -> 39252
            page = int(req.get("page", 1))
            seat = int(req.get("seat", 1))
            cids = [int(x) for x in (req.get("cost_ids") or [])]
            js = self.save.data.setdefault("jade_seal", {"lv": 0, "wear_list": [], "talent_tree_infos": [], "total_cost_point": 0, "remain_pint": 0})
            ins = js.setdefault("inscriptions", [])
            entry = next((x for x in ins if int(x.get("page", 0)) == page and int(x.get("seat", 0)) == seat), None)
            if entry:
                entry["lv"] = int(entry.get("lv", 0)) + 1
            else:
                entry = {"page": page, "seat": seat, "lv": 1}
                ins.append(entry)
            self.save.save()
            replies.append((39252, {"page": page, "seat": seat, "cost_ids": cids, "lv": entry["lv"], "seal_ribbon_data": []}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif pid == 39255:  # JadeSealInscriptionDownReq (page, seat) -> 39256
            page = int(req.get("page", 1))
            seat = int(req.get("seat", 1))
            js = self.save.data.setdefault("jade_seal", {})
            js["inscriptions"] = [x for x in (js.get("inscriptions") or []) if not (int(x.get("page", 0)) == page and int(x.get("seat", 0)) == seat)]
            self.save.save()
            replies.append((39256, {"page": page, "seat": seat, "lv": 0, "seal_ribbon_data": []}))
            replies.append((5122, self.stats.build_hero_attr_login_resp(self.save.data)))
            replies.append((1559, self.save.build_lineup_resp()))
        elif mname in ("FightTestReq", "FightSimulatorReq"):
            br = self.engine.simulate(self.save.data)
            br.pop("_summary", None)
            resp_name = mname[:-3] + "Resp"
            resp_id = self.schema.msg_name_to_id.get(resp_name, pid + 1)
            replies.append((resp_id, {"resp": br}))
        else:
            if not (handle_pve_arena(self, pid, req, replies) or handle_legion_shop(self, pid, req, replies)):
                # Generic empty Resp fallback so client doesn't hang waiting on unimplemented side modules
                if mname.endswith("Req"):
                    resp_name = mname[:-3] + "Resp"
                    resp_id = self.schema.msg_name_to_id.get(resp_name)
                    if resp_id:
                        replies.append((resp_id, {}))

        out_frames: list[bytes] = []
        if any(rpid == 5122 for rpid, _ in replies):
            self.save.save()
            # Also push 5125 HeroAttributeChangeResp so Chrome H5 animates live CE jumps & floating +CE toast!
            if pid != 5121:
                replies.append((5125, self.stats.build_hero_attr_change_resp(self.save.data, change_type=0)))
        for rpid, rbody in replies:
            encoded = self.schema.encode_packet(rpid, rbody, code=0)
            if rpid != 113:
                self._log_pkt("S->C", rpid, self.schema.msg_id_to_name.get(rpid, str(rpid)), len(encoded))
            out_frames.append(encoded)
        return out_frames


def start_ws_server(router: OfflineGameRouter, host: str = "127.0.0.1", port: int = WS_PORT) -> threading.Thread:
    def handle_client(conn: socket.socket, addr: tuple[str, int]) -> None:
        try:
            req_buf = b""
            while b"\r\n\r\n" not in req_buf:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                req_buf += chunk
            headers = {}
            for line in req_buf.decode("utf-8", errors="replace").splitlines()[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            ws_key = headers.get("sec-websocket-key", "")
            accept = base64.b64encode(hashlib.sha1((ws_key + WS_GUID).encode()).digest()).decode()
            resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            )
            conn.sendall(resp.encode())
            print(f"[WS] Client connected from {addr}")
            while True:
                opcode, payload = ws_recv_frame(conn)
                if opcode == 8:
                    break
                if opcode == 9:
                    ws_send_frame(conn, 10, payload)
                    continue
                if opcode in (1, 2) and payload:
                    for out in router.handle_frame(payload):
                        ws_send_frame(conn, 2, out)
        except Exception as exc:
            print(f"[WS] Closed {addr}: {exc}")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def serve() -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(16)
        print(f"[WS] QYFHL Offline Game Server listening on ws://{host}:{port}")
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    return t


# ========================== WEB GM / EDITOR HTTP SERVER ==========================

def make_http_handler(router: OfflineGameRouter, catalog_cache: dict[str, Any], profile_mode: str = "vn"):
    import csv as _csv
    import gzip as _gzip
    import io as _io
    from config_loader import unpack_pack_config as _unpack_pack

    _item_catalog: list[dict[str, Any]] = []
    try:
        _raw_tbl = _unpack_pack(router.cfg.pack_path) if getattr(router.cfg, "pack_path", None) and router.cfg.pack_path.exists() else {}
        _chunks = _raw_tbl.get("Item_ItemBase")
        if _chunks:
            _txt = b"".join(_gzip.decompress(c) for c in _chunks).decode("utf-8", errors="replace")
            _rows = list(_csv.reader(_io.StringIO(_txt)))
            if len(_rows) > 2:
                _hdr = _rows[0]
                _idx = {k: i for i, k in enumerate(_hdr)}
                for _r in _rows[2:]:
                    if not _r or len(_r) <= _idx.get("id", 0):
                        continue
                    _id_s = _r[_idx["id"]].strip()
                    if not _id_s.isdigit():
                        continue
                    _item_catalog.append({
                        "id": int(_id_s),
                        "name": _r[_idx["name"]].strip() if "name" in _idx and _idx["name"] < len(_r) else _id_s,
                        "type": int(_r[_idx["type"]].strip()) if "type" in _idx and _idx["type"] < len(_r) and _r[_idx["type"]].strip().isdigit() else 2,
                        "type_desc": _r[_idx["type_desc"]].strip() if "type_desc" in _idx and _idx["type_desc"] < len(_r) else "",
                        "quality": int(_r[_idx["quality"]].strip()) if "quality" in _idx and _idx["quality"] < len(_r) and _r[_idx["quality"]].strip().isdigit() else 0,
                    })
    except Exception:
        pass

    class GMHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, obj: Any, status: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            ln = int(self.headers.get("Content-Length", "0") or 0)
            if ln <= 0:
                return {}
            return json.loads(self.rfile.read(ln).decode("utf-8"))

        def do_GET(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            if path in ("/", "/index.html"):
                html_path = BASE_DIR / "gm_ui.html"
                raw = html_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/api/state":
                router.save.reload_if_changed()
                self._send_json({
                    "save": router.save.data,
                    "recent_packets": router.recent_packets[-50:],
                    "ws_port": WS_PORT,
                    "mode": profile_mode,
                })
                return
            if path == "/api/items":
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                q = (qs.get("q", [""])[0] or "").strip().lower()
                tfilter = (qs.get("type", [""])[0] or "").strip()
                limit = max(1, min(200, int((qs.get("limit", ["60"])[0] or "60"))))
                res = _item_catalog
                if tfilter.isdigit():
                    tf = int(tfilter)
                    res = [it for it in res if it["type"] == tf]
                if q:
                    res = [it for it in res if q in str(it["id"]) or q in it["name"].lower() or q in it["type_desc"].lower()]
                self._send_json({"total": len(_item_catalog), "matched": len(res), "items": res[:limit]})
                return
            if path == "/api/catalog":
                self._send_json(catalog_cache)
                return
            self._send_json({"error": "Not found"}, 404)

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            body = self._read_json()
            if path == "/api/hero/add":
                h = router.save.add_hero(
                    int(body["no"]),
                    int(body.get("lv", 450)),
                    int(body.get("god_weapon_lv", -1)),
                    soul_skill_lv=int(body["soul_skill_lv"]) if body.get("soul_skill_lv") is not None else None,
                )
                self._send_json({"ok": True, "hero": h})
                return
            if path == "/api/hero/update":
                h = router.save.upgrade_hero(
                    int(body["id"]),
                    lv=body.get("lv"),
                    no=body.get("no"),
                    god_weapon_lv=body.get("god_weapon_lv"),
                    soul_skill_lv=body.get("soul_skill_lv"),
                )
                self._send_json({"ok": bool(h), "hero": h})
                return
            if path == "/api/hero/delete":
                deleted = router.save.remove_heroes([int(body.get("id", 0))])
                router.save.save()
                self._send_json({"ok": bool(deleted), "deleted": deleted})
                return
            if path == "/api/prop/add":
                items = body.get("items")
                added = []
                if isinstance(items, list):
                    for it in items:
                        pt = int(it.get("type", 2))
                        no = int(it.get("no", 0))
                        num = int(it.get("num", 0))
                        if no > 0 and num != 0:
                            router.save.add_prop(pt, no, num)
                            added.append({"type": pt, "no": no, "num": num})
                else:
                    pt = int(body.get("type", 2))
                    no = int(body.get("no", 0))
                    num = int(body.get("num", 1))
                    if no > 0 and num != 0:
                        router.save.add_prop(pt, no, num)
                        added.append({"type": pt, "no": no, "num": num})
                if added:
                    router.save.save()
                self._send_json({"ok": bool(added), "added": added})
                return
            if path == "/api/state/edit":
                if isinstance(body.get("profile"), dict):
                    prof = router.save.data.setdefault("profile", {})
                    for k in ("nick_name", "lv", "vip_lv"):
                        if k in body["profile"]:
                            prof[k] = str(body["profile"][k]) if k == "nick_name" else int(body["profile"][k])
                if isinstance(body.get("risk"), dict):
                    rk = router.save.data.setdefault("risk", {})
                    for k in ("risk_no", "chapter", "station_boss_no", "fast_fight_count"):
                        if k in body["risk"]:
                            rk[k] = int(body["risk"][k])
                if isinstance(body.get("arena"), dict):
                    ar = router.save.data.setdefault("arena", {})
                    for k in ("self_score", "free_times", "self_rank", "daily_key_amount"):
                        if k in body["arena"]:
                            ar[k] = int(body["arena"][k])
                if isinstance(body.get("world_boss"), dict):
                    wb = router.save.data.setdefault("world_boss", {})
                    for k in ("remain_count", "buy_count", "today_max_hurt"):
                        if k in body["world_boss"]:
                            wb[k] = int(body["world_boss"][k])
                if "instance_free_times" in body:
                    ft = max(0, int(body["instance_free_times"]))
                    by_type = router.save.data.setdefault("instances", {}).setdefault("by_type", {})
                    for v in by_type.values():
                        if isinstance(v, dict):
                            v["free_times"] = ft
                router.save.save()
                self._send_json({"ok": True, "profile": router.save.data.get("profile"), "risk": router.save.data.get("risk"), "arena": router.save.data.get("arena"), "world_boss": router.save.data.get("world_boss")})
                return
            if path == "/api/lineup/save":
                router.save.set_lineup_positions(body.get("positions", {}))
                self._send_json({"ok": True})
                return
            if path == "/api/stratagems/save":
                router.save.set_equipped_stratagems(body.get("equipped", []))
                self._send_json({"ok": True})
                return
            if path == "/api/beasts/save":
                router.save.set_equipped_beasts(body.get("equipped", []))
                self._send_json({"ok": True})
                return
            if path == "/api/battle/simulate":
                br = router.engine.simulate(router.save.data)
                summary = br.pop("_summary", {})
                encoded = router.schema.encode("BattleResultResp", br)
                self._send_json({"ok": True, "summary": summary, "proto_bytes": len(encoded), "battle_result": br})
                return
            if path == "/api/battle/play_in_game":
                try:
                    import sys as _sys
                    _sys.path.insert(0, r"c:\Users\nguyen\Downloads\tool\qyfhl")
                    from core.cdp import SimpleCDP
                    br = router.engine.simulate(router.save.data)
                    summary = br.pop("_summary", {})
                    raw_br = router.schema.encode("BattleResultResp", br)
                    b64_br = base64.b64encode(raw_br).decode("ascii")
                    tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=4).read().decode("utf-8"))
                    target = next((t for t in tabs if "h5-t023.playserver.vn" in t.get("url", "")), None)
                    if not target:
                        self._send_json({"ok": False, "error": "Không tìm thấy tab Chrome H5 (CDP 9222)"}, 400)
                        return
                    launch_js = (
                        "(() => {"
                        "const req = window.__require; const NetMgr = req('NetMgr').NetMgr; const FightMgr = req('FightMgr').FightMgr;"
                        "const fm = FightMgr.GetInstance();"
                        "try { const activeId = fm.getActiveFightId && fm.getActiveFightId(); if (activeId) fm.closeFightByError(activeId); fm.closeFightByError(1); fm.closeFightByError(10001); fm.closeFightByError(10005); fm.closeFightByError(10074); } catch(e) {}"
                        f"const bin = atob({json.dumps(b64_br)}); const arr = new Uint8Array(bin.length);"
                        "for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);"
                        "const inst = NetMgr.GetInstance(); let pb = null;"
                        "const scan = (o, d=0) => { if (!o || d > 4 || typeof o !== 'object' || pb) return; if (typeof o.getMsgBuildByName === 'function') { pb = o; return; } for (const k of Object.keys(o)) { try { scan(o[k], d+1); } catch(e) {} } };"
                        "scan(inst); if (!pb) return { ok: false, error: 'INetProtoBuf not found' };"
                        "const decoded = pb.getMsgBuildByName('BattleResultResp').decode(arr.buffer);"
                        "if (window.__qyfhlCutinGuard) { clearInterval(window.__qyfhlCutinGuard); window.__qyfhlCutinGuard = null; }"
                        "setTimeout(() => fm.initFightData(decoded, null, { name: 'PK Offline Sandbox', videoId: 999999 }), 150);"
                        "return { ok: true, rounds: decoded.round_list ? decoded.round_list.length : 0, type: decoded.type };"
                        "})()"
                    )
                    cdp = SimpleCDP(target["webSocketDebuggerUrl"], timeout=12.0)
                    r = cdp.call("Runtime.evaluate", {"expression": launch_js, "returnByValue": True})
                    cdp.close()
                    self._send_json({"ok": True, "summary": summary, "proto_bytes": len(raw_br), "h5": r.get("result", {}).get("value")})
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 500)
                return
            if path == "/api/battle/speed":
                try:
                    import sys as _sys
                    _sys.path.insert(0, r"c:\Users\nguyen\Downloads\tool\qyfhl")
                    from core.cdp import SimpleCDP
                    spd = float(body.get("speed", 2.0))
                    spd = max(0.5, min(5.0, spd))
                    tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=4).read().decode("utf-8"))
                    target = next((t for t in tabs if "h5-t023.playserver.vn" in t.get("url", "")), None)
                    if not target:
                        self._send_json({"ok": False, "error": "Không tìm thấy tab Chrome H5"}, 400)
                        return
                    cdp = SimpleCDP(target["webSocketDebuggerUrl"], timeout=10.0)
                    r = cdp.call("Runtime.evaluate", {"expression": f"(() => {{ if (window.cc && cc.director) {{ cc.director.getScheduler().setTimeScale({spd}); }} return {{ ok: true, speed: {spd} }}; }})()", "returnByValue": True})
                    cdp.close()
                    self._send_json({"ok": True, "speed": spd, "h5": r.get("result", {}).get("value")})
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 500)
                return
            if path == "/api/buff_chests":
                cnt = router.save.buff_test_chests()
                self._send_json({"ok": True, "added_items": cnt})
                return
            if path == "/api/settings":
                if "free_cost" in body:
                    fc = router.save.set_free_cost(bool(body["free_cost"]))
                    self._send_json({"ok": True, "free_cost": fc})
                    return
                self._send_json({"ok": True, "settings": router.save.data.get("settings", {"free_cost": False})})
                return
            if path == "/api/enemy/preset":
                key = str(body.get("preset", "mirror"))
                if key not in ENEMY_PRESETS:
                    self._send_json({"ok": False, "error": f"Unknown preset {key}", "presets": list(ENEMY_PRESETS.keys())}, 400)
                    return
                import copy as _cp
                router.save.data["enemy_preset"] = _cp.deepcopy(ENEMY_PRESETS[key])
                router.save.save()
                self._send_json({"ok": True, "preset": key, "enemy_preset": router.save.data["enemy_preset"]})
                return
            if path == "/api/reset_clean":
                bpath = router.save.reset_clean_test_save()
                self._send_json({"ok": True, "backup": bpath})
                return
            if path == "/api/sync_h5":
                router.save.reload_if_changed()
                router.save.sanitize_save(router.cfg)
                try:
                    import sys as _sys
                    _sys.path.insert(0, r"c:\Users\nguyen\Downloads\tool\qyfhl")
                    from core.cdp import SimpleCDP
                    tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=4).read().decode("utf-8"))
                    target = next((t for t in tabs if "h5-t023.playserver.vn" in t.get("url", "")), None)
                    if not target:
                        self._send_json({"ok": False, "error": "Không tìm thấy tab Chrome H5 (CDP 9222)"}, 400)
                        return
                    cdp = SimpleCDP(target["webSocketDebuggerUrl"], timeout=12.0)
                    pushed = []
                    role_id = int(router.save.data["profile"]["id"])
                    _rk = router.save.data.get("risk") or {}
                    _risk_pl = {
                        "risk_no": int(_rk.get("risk_no", 500)),
                        "chapter": int(_rk.get("chapter", 50)),
                        "fast_fight_count": int(_rk.get("fast_fight_count", 0)),
                        "online_seconds": 3600,
                        "station_boss_no": int(_rk.get("station_boss_no", 50)),
                    }
                    for pid, pl in [
                        (4098, _risk_pl),
                        (13842, {"building_list": [], "prosperity": 100, "station_role_id": role_id, "task_chapter": 1, "harvest_time": int(time.time()), "worker_ext_cn": 2}),
                        (514, router.save.build_all_props_resp()),
                        (5122, router.stats.build_hero_attr_login_resp(router.save.data)),
                        (258, router.save.build_all_heroes_resp()),
                        (1559, router.save.build_lineup_resp()),
                        (850, router.save.build_tips_info_resp(router.stats)),
                        (39009, router.save.build_stratagem_info_resp()),
                        (12802, router.save.build_beast_info_resp()),
                        (35082, router.save.build_wraiths_list_resp(router.stats)),
                        (10242, router.save.build_rune_info_resp()),
                        (21762, router.save.build_seal_query_resp()),
                        (26884, router.save.build_treasure_info_resp()),
                        (26904, router.save.build_treasure_trammel_resp()),
                        (29200, router.save.build_warpath_query_resp()),
                        (22786, router.save.build_official_resp()),
                        (39170, router.save.build_jade_seal_info_resp()),
                    ]:
                        raw = router.schema.encode_packet(pid, pl, code=0)
                        b64 = base64.b64encode(raw).decode("ascii")
                        cdp.call("Runtime.evaluate", {"expression": f"window.__qyfhlInject && window.__qyfhlInject({json.dumps(b64)})", "returnByValue": True})
                        pushed.append(pid)
                    router.save.save()
                    cdp.close()
                    self._send_json({"ok": True, "pushed": pushed})
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, 500)
                return
            self._send_json({"error": "Unknown endpoint"}, 404)

    return GMHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="QYFHL Local Offline Server + Web GM")
    parser.add_argument("--mode", choices=["vn", "cn"], default="vn", help="Client profile mode: vn (default) or cn")
    args = parser.parse_args()

    print(f"[INIT] Profile mode: {args.mode.upper()}")
    schema, cfg, save = build_profile_components(args.mode)
    print(f"[INIT] Loaded {len(schema.messages)} messages, {len(schema.msg_id_to_name)} MsgIDs")
    cat = cfg.catalog_summary()
    print(f"[INIT] Loaded Pack_Config ({cat['pack']}): {cat['counts']}")
    router = OfflineGameRouter(schema, cfg, save)
    start_ws_server(router, "127.0.0.1", WS_PORT)
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", HTTP_PORT), make_http_handler(router, cat, args.mode))
    print(f"[HTTP] Web GM & PK Sandbox ready at http://127.0.0.1:{HTTP_PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[STOP] Server stopped.")


if __name__ == "__main__":
    main()

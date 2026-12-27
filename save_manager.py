# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/save_manager.py
# Local JSON save engine for QYFHL Offline — manages Profile, Heroes, Stratagems, Beasts, Wraiths/HumanRoyal, Lineups, Gear

from __future__ import annotations

import copy
import json
import pathlib
import time
from typing import Any


DEFAULT_SAVE_PATH = pathlib.Path(__file__).resolve().parent / "save.json"


def make_default_save() -> dict[str, Any]:
    now_sec = int(time.time())
    return {
        "profile": {
            "id": 900000001,
            "user_id": 900000001,
            "nick_name": "KunOffline",
            "sex": 1,
            "lv": 200,
            "exp": 999999999,
            "vip": 18,
            "legion_id": 0,
            "open_days": 365,
            "skin_no": 290001,
            "max_ce": 2400000000,
            "main_server_no": 1,
            "area_code": 1,
            "unlock_six_hero": True,
            "create_role_time": now_sec - 86400 * 30,
            "last_logout_time": now_sec - 60,
        },
        "next_uid": 10000,
        # Starter items/currencies (BaseData: type, no, num)
        "props": [
            {"type": 1, "no": 100001, "num": 999999999},  # KNB / Yuanbao
            {"type": 1, "no": 100002, "num": 999999999},  # Copper / Silver
            {"type": 1, "no": 100003, "num": 999999999},  # Hero EXP
            {"type": 1, "no": 100004, "num": 999999999},  # Advance Stone
            {"type": 1, "no": 100030, "num": 9999999},    # Champ coin
            {"type": 1, "no": 100070, "num": 9999999},    # Peak coin
        ],
        # Core 1: Heroes (modeled after top meta team from real captures, maxed Linh Ky / Soul Skill lv 6)
        "heroes": [
            {"id": 1001, "no": 470119, "lv": 450, "lock": True, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [5001, 5002], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
            {"id": 1002, "no": 460719, "lv": 450, "lock": True, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [5001, 5002], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
            {"id": 1003, "no": 460919, "lv": 450, "lock": True, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [5001, 5002], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
            {"id": 1004, "no": 460519, "lv": 450, "lock": True, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [5001, 5002], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
            {"id": 1005, "no": 460419, "lv": 450, "lock": True, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [5001, 5002], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
            {"id": 1006, "no": 460819, "lv": 450, "lock": True, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [5001, 5002], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
            {"id": 1007, "no": 460319, "lv": 450, "lock": False, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
            {"id": 1008, "no": 460619, "lv": 450, "lock": False, "weapon_list": [210401, 220401, 230401, 240401], "god_weapon_lv": -1, "star_stage": [1, 2, 3, 4], "skin_no": 0, "wraiths_list": [], "soul_skill_lv": 6, "life_star_lvl": 10, "hyperlink_lv": 5},
        ],
        # Core 2: Stratagems (Cẩm nang)
        "stratagems": {
            "lv": 200,
            "grade": 20,
            "wish_id": 700006,
            "equipped": [700006, 702006, 703006, 706006, 713006, 716006, 715006, 712006],
            "owned": [
                {"stratagem_no": 700006, "model_id": 7000, "stage": 5},
                {"stratagem_no": 701006, "model_id": 7010, "stage": 5},
                {"stratagem_no": 702006, "model_id": 7020, "stage": 5},
                {"stratagem_no": 703006, "model_id": 7030, "stage": 5},
                {"stratagem_no": 706006, "model_id": 7060, "stage": 5},
                {"stratagem_no": 712006, "model_id": 7120, "stage": 5},
                {"stratagem_no": 713006, "model_id": 7130, "stage": 5},
                {"stratagem_no": 714006, "model_id": 7140, "stage": 5},
                {"stratagem_no": 715006, "model_id": 7150, "stage": 5},
                {"stratagem_no": 716006, "model_id": 7160, "stage": 5},
            ],
        },
        # Core 3: Beasts (Pet / Thần thú)
        "beasts": {
            "scroll_lv": 200,
            "scroll_grade": 20,
            "equipped": [441005, 440005, 439005, 438005],
            "owned": [
                {"no": 441005, "star": 5, "stage": 10, "resonance_no": 0, "refine_lv": 30},
                {"no": 440005, "star": 5, "stage": 10, "resonance_no": 0, "refine_lv": 30},
                {"no": 439005, "star": 5, "stage": 10, "resonance_no": 0, "refine_lv": 30},
                {"no": 438005, "star": 5, "stage": 10, "resonance_no": 0, "refine_lv": 30},
                {"no": 443005, "star": 5, "stage": 10, "resonance_no": 0, "refine_lv": 30},
            ],
        },
        # Core 4: Wraiths (Yêu linh — real Wraiths_WraithsModel IDs) & HumanRoyal (Nhân Hoàng)
        "wraiths": [
            {"id": 5001, "model_id": 5205000, "level": 200, "star": 15, "awake_level": 5, "equip": [], "hero": [1001, 1002, 1003, 1004, 1005, 1006]},
            {"id": 5002, "model_id": 5206000, "level": 200, "star": 15, "awake_level": 5, "equip": [], "hero": [1001, 1002, 1003, 1004, 1005, 1006]},
            {"id": 5003, "model_id": 5204000, "level": 200, "star": 15, "awake_level": 0, "equip": [], "hero": []},
            {"id": 5004, "model_id": 5203000, "level": 200, "star": 15, "awake_level": 0, "equip": [], "hero": []},
            {"id": 5005, "model_id": 5202000, "level": 200, "star": 15, "awake_level": 0, "equip": [], "hero": []},
            {"id": 5006, "model_id": 5201000, "level": 200, "star": 15, "awake_level": 0, "equip": [], "hero": []},
        ],
        "human_royal": [
            {"model_id": 8201 + i, "human_royal_id": (8201 + i) * 100 + 15, "lv": 15}
            for i in range(10)
        ],
        # Active lineup (type 1 = default PVE/PVP formation: pos 1..9 -> hero uid)
        "lineup": {
            "type": 1,
            "array_id": 1,
            "positions": {
                "1": 1002,
                "3": 1003,
                "4": 1004,
                "5": 1001,
                "6": 1005,
                "8": 1006,
            },
        },
        # Enemy sandbox lineup for offline PK testing
        "enemy_preset": {
            "name": "Shogun (AI)",
            "lv": 200,
            "heroes": [
                {"pos": 2, "no": 460719, "lv": 448},
                {"pos": 4, "no": 470119, "lv": 448},
                {"pos": 5, "no": 460819, "lv": 448},
                {"pos": 6, "no": 460319, "lv": 448},
                {"pos": 7, "no": 460619, "lv": 448},
                {"pos": 9, "no": 460519, "lv": 448},
            ],
            "beasts": [441005, 440005, 439005, 443005],
            "stratagems": [700006, 701006, 703006, 706006, 716006, 712006, 713006, 714006],
        },
    }


class SaveManager:
    def __init__(self, path: pathlib.Path | str = DEFAULT_SAVE_PATH):
        self.path = pathlib.Path(path)
        self.data: dict[str, Any] = {}
        self._mtime: float = 0.0
        self.load()

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            self._mtime = self.path.stat().st_mtime
        else:
            self.data = make_default_save()
            self.save()
        return self.data

    def reload_if_changed(self) -> None:
        if self.path.exists():
            mt = self.path.stat().st_mtime
            if mt > self._mtime:
                self.load()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)
        self._mtime = self.path.stat().st_mtime

    def alloc_uid(self) -> int:
        uid = int(self.data.get("next_uid", 10000)) + 1
        self.data["next_uid"] = uid
        return uid

    def get_hero(self, uid: int) -> dict[str, Any] | None:
        return next((h for h in self.data.get("heroes", []) if int(h["id"]) == int(uid)), None)

    def add_hero(self, hero_no: int, lv: int = 450, god_weapon_lv: int = -1, soul_skill_lv: int | None = None) -> dict[str, Any]:
        is_special = int(hero_no) >= 460000
        h = {
            "id": self.alloc_uid(),
            "no": int(hero_no),
            "lv": int(lv),
            "lock": False,
            "weapon_list": [210401, 220401, 230401, 240401] if lv > 1 else [],
            "god_weapon_lv": int(god_weapon_lv),
            "star_stage": [1, 2, 3, 4] if lv > 1 else [],
            "skin_no": 0,
            "wraiths_list": [5001, 5002] if lv > 1 else [],
            "soul_skill_lv": (0 if is_special else 0) if soul_skill_lv is None else int(soul_skill_lv),
            "life_star_lvl": 0 if lv <= 1 else 10,
            "hyperlink_lv": 0 if lv <= 1 else 5,
        }
        self.data.setdefault("heroes", []).append(h)
        self.save()
        return h

    def upgrade_hero(self, uid: int, lv: int | None = None, no: int | None = None, god_weapon_lv: int | None = None, soul_skill_lv: int | None = None) -> dict[str, Any] | None:
        h = self.get_hero(uid)
        if not h:
            return None
        if lv is not None:
            h["lv"] = max(1, int(lv))
        if no is not None:
            h["no"] = int(no)
        if god_weapon_lv is not None:
            h["god_weapon_lv"] = max(-1, int(god_weapon_lv))
        if soul_skill_lv is not None:
            h["soul_skill_lv"] = max(0, int(soul_skill_lv))
        self.save()
        return h

    def remove_heroes(self, uids: list[int]) -> list[int]:
        rm = {int(u) for u in uids if int(u) > 0}
        if not rm:
            return []
        before = self.data.get("heroes", [])
        kept = [h for h in before if int(h["id"]) not in rm]
        deleted = [int(h["id"]) for h in before if int(h["id"]) in rm]
        if deleted:
            self.data["heroes"] = kept
            # Also remove deleted UIDs from active lineup
            pos = (self.data.get("lineup") or {}).get("positions") or {}
            for k in list(pos.keys()):
                if int(pos[k]) in rm:
                    del pos[k]
            self.save()
        return deleted

    def set_lineup_positions(self, positions: dict[str, int], lineup_type: int = 1, array_id: int | None = None) -> None:
        clean = {str(k): int(v) for k, v in positions.items() if int(v) > 0}
        lu = self.data.setdefault("lineup", {"type": 1, "array_id": 1, "positions": {}})
        lu["type"] = int(lineup_type or 1)
        if array_id is not None and int(array_id) > 0:
            lu["array_id"] = int(array_id)
        lu["positions"] = clean
        # Also store per-type map for multi-lineup support
        by_type = self.data.setdefault("lineups_by_type", {})
        by_type[str(lu["type"])] = {
            "type": lu["type"],
            "array_id": lu.get("array_id", 1),
            "positions": clean,
        }
        self.save()

    def set_equipped_stratagems(self, strat_nos: list[int]) -> None:
        self.data.setdefault("stratagems", {})["equipped"] = [int(x) for x in strat_nos[:8]]
        owned_nos = {int(s["stratagem_no"]) for s in self.data["stratagems"].get("owned", [])}
        for sno in self.data["stratagems"]["equipped"]:
            if sno not in owned_nos:
                self.data["stratagems"].setdefault("owned", []).append({"stratagem_no": sno, "model_id": sno // 100, "stage": 5})
        self.save()

    def set_equipped_beasts(self, beast_nos: list[int]) -> None:
        self.data.setdefault("beasts", {})["equipped"] = [int(x) for x in beast_nos[:4]]
        owned_nos = {int(b["no"]) for b in self.data["beasts"].get("owned", [])}
        for bno in self.data["beasts"]["equipped"]:
            if bno not in owned_nos:
                self.data["beasts"].setdefault("owned", []).append({"no": bno, "star": 5, "stage": 10, "resonance_no": 0, "refine_lv": 30})
        self.save()

    def add_prop(self, ptype: int, no: int, delta: int) -> dict[str, Any]:
        props = self.data.setdefault("props", [])
        for p in props:
            if int(p.get("no", 0)) == int(no) and int(p.get("type", 0)) == int(ptype):
                p["num"] = max(0, int(p.get("num", 0)) + int(delta))
                return p
        item = {"type": int(ptype), "no": int(no), "num": max(0, int(delta))}
        props.append(item)
        return item

    def is_free_cost(self) -> bool:
        return bool((self.data.get("settings") or {}).get("free_cost", False))

    def set_free_cost(self, val: bool) -> bool:
        self.data.setdefault("settings", {})["free_cost"] = bool(val)
        self.save()
        return bool(val)

    def consume_csv_cost(self, cost_str: str | None) -> list[dict[str, Any]]:
        """Deduct 'type:no:count#...' from props when free_cost is False. Returns updated prop items."""
        if self.is_free_cost() or not cost_str or str(cost_str).strip() in ("", "0"):
            return []
        updated: list[dict[str, Any]] = []
        for part in str(cost_str).split("#"):
            seg = part.strip().split(":")
            if len(seg) < 3:
                continue
            try:
                pt, no, cnt = int(seg[0]), int(seg[1]), int(seg[2])
            except ValueError:
                continue
            if cnt <= 0:
                continue
            updated.append(self.add_prop(pt, no, -cnt))
        return updated

    def sanitize_save(self, cfg: Any) -> dict[str, int]:
        """Remove any entries whose IDs do not exist in the active Pack_Config (prevents client null crashes)."""
        removed = {"wraiths": 0, "beasts": 0, "stratagems": 0, "equips": 0}
        changed = False
        self.data.setdefault("settings", {"free_cost": False})

        # 1) Wraiths: model_id must exist in Wraiths_Wraiths / WraithsModel
        valid_wm = getattr(cfg, "valid_wraith_models", set())
        if valid_wm:
            raw_w = self.data.get("wraiths") or []
            clean_w = []
            valid_wids = set()
            for w in raw_w:
                mid = int(w.get("model_id", 0) or 0)
                if mid in valid_wm:
                    clean_w.append(w)
                    valid_wids.add(int(w.get("id", 0)))
                else:
                    removed["wraiths"] += 1
                    changed = True
            if removed["wraiths"]:
                self.data["wraiths"] = clean_w
                for h in self.data.get("heroes", []):
                    wl = [int(x) for x in (h.get("wraiths_list") or []) if int(x) in valid_wids]
                    if wl != (h.get("wraiths_list") or []):
                        h["wraiths_list"] = wl

        # 2) Beasts: no must exist in DivineBeast_DivineBeast
        if getattr(cfg, "beasts", None):
            bs = self.data.get("beasts") or {}
            owned = bs.get("owned") or []
            clean_b = [b for b in owned if int(b.get("no", 0)) in cfg.beasts]
            if len(clean_b) != len(owned):
                removed["beasts"] = len(owned) - len(clean_b)
                bs["owned"] = clean_b
                bs["equipped"] = [int(x) for x in (bs.get("equipped") or []) if int(x) in cfg.beasts]
                changed = True

        # 3) Stratagems: stratagem_no must exist in Stratagem_StratagemDevil
        if getattr(cfg, "stratagems", None):
            st = self.data.get("stratagems") or {}
            owned = st.get("owned") or []
            clean_s = [s for s in owned if int(s.get("stratagem_no", 0)) in cfg.stratagems]
            if len(clean_s) != len(owned):
                removed["stratagems"] = len(owned) - len(clean_s)
                st["owned"] = clean_s
                st["equipped"] = [int(x) for x in (st.get("equipped") or []) if int(x) in cfg.stratagems]
                changed = True

        # 4) Hero weapon_list: equip no must exist in equip_Equip
        if getattr(cfg, "equips", None):
            for h in self.data.get("heroes", []):
                wl = h.get("weapon_list") or []
                clean_wl = [int(x) for x in wl if int(x) in cfg.equips]
                if len(clean_wl) != len(wl):
                    removed["equips"] += len(wl) - len(clean_wl)
                    h["weapon_list"] = clean_wl
                    changed = True

        if changed:
            self.save()
        return removed

    def buff_test_chests(self) -> int:
        pack = [
            # Rương Tướng Thần Ma (type=5 GiftBag)
            (5, 50036, 99),   # Thẻ tự chọn Thần Ma Cao cấp
            (5, 50011, 99),   # Thẻ tự chọn mạnh mẽ Thần Ma
            (5, 50012, 99),   # Thẻ tự chọn võ tướng Thần Ma
            # Rương Tướng Linh / Hồn
            (5, 500092, 99),  # Rương tự chọn Linh Tướng
            (5, 500102, 99),  # Rương chọn Linh Tướng giới hạn
            (5, 500019, 99),  # Tự Chọn Hồn Tướng Đỏ
            # Rương Yêu Linh
            (5, 50735, 99),   # Rương tự chọn Yêu Linh Bất Hủ
            (5, 50761, 99),   # Tự chọn Yêu Linh Bất Hủ I
            (5, 500105, 99),  # Rương Tự Chọn Yêu Linh Bất Hủ
            # Rương Cẩm Nang
            (5, 50710, 99),   # Tự Chọn Cẩm Nang Vô Song
            (5, 50711, 99),   # Tự chọn cẩm nang Vô Song I
            (5, 50709, 99),   # Tự Chọn Cẩm Nang Đỏ
            # Rương Thần Thú (Pet)
            (5, 50201, 99),   # Rương tự chọn thần thú Cao cấp
            (5, 50207, 99),   # Mảnh Thần Thú Cực Phẩm tự chọn
            # Võ Hồn Vạn Năng (type=27 HERO_SOUL — Food tăng sao 5★/6★/9★ cho mọi hệ!)
            (27, 270500, 999),    # Võ Hồn Vạn Năng 5★ (Truyền Thuyết)
            (27, 270504, 999),    # Võ Hồn Thần 5★
            (27, 270505, 999),    # Võ Hồn Ma 5★
            (27, 270600, 999),    # Võ Hồn Vạn Năng 6★ (Sử Thi)
            (27, 270604, 999),    # Võ Hồn Thần 6★
            (27, 270605, 999),    # Võ Hồn Ma 6★
            (27, 270900, 999),    # Võ Hồn Vạn Năng 9★ (Thần Hóa)
            # Nguyên liệu nâng cấp 4-Core (từ CSV cost thật)
            (2, 110002, 999999),  # Đột Phá Đan (Tướng)
            (2, 110096, 999999),  # Đá up Linh Kỹ (Tướng)
            (2, 200401, 999999),  # Kết Tinh Đột Phá
            (2, 200402, 999999),  # Vẫn Thiết Tinh Hoa
            (2, 110030, 999999),  # Thao Lược (Cẩm Nang / Mưu Lược up LV)
            (2, 110032, 999999),  # Kinh Đường Mộc (Cẩm Nang / Mưu Lược up bậc)
            (2, 110022, 999999),  # Thần Hồn Tinh Thạch (Thần Thú up cấp/bậc/tinh luyện)
            (2, 110231, 999999),  # Rượu Hoa Quế (Yêu Linh up cấp)
            (2, 110232, 999999),  # Thiên Niên Ôn Ngọc (Yêu Linh thức tỉnh)
            (2, 200315, 99999),   # Nguyên liệu mở khóa & nâng cấp Thần Binh / Chuyên Vũ
            (5, 42036, 999),      # Rương nguyên liệu tăng sao võ tướng
            # Mảnh Yêu Linh hợp lệ bản VN (Item_WraithsPieces)
            (52, 5201000, 999),   # Mảnh Hoa Linh
            (52, 5205000, 999),   # Mảnh Yêu Linh 5205000
            (52, 5210000, 999),   # Mảnh Yêu Linh 5210000
            # Trang bị chuẩn VN (equip_Equip — Bộ Minh Quang & Chiếu Đảm)
            (8, 19001700, 10),    # Minh Quang Bảo Kiếm (Part 1)
            (8, 19001701, 10),    # Minh Quang Khải Giáp (Part 2)
            (8, 19001702, 10),    # Minh Quang Đâu Khôi (Part 3)
            (8, 19001703, 10),    # Minh Quang Chiến Ngoa (Part 4)
            (8, 19001600, 10),    # Chiếu Đảm Vạn Nhận (Part 1)
            (8, 19001601, 10),    # Chiếu Đảm Kim Khải (Part 2)
            (8, 19001602, 10),    # Chiếu Đảm Chi Quan (Part 3)
            (8, 19001603, 10),    # Chiếu Đảm Chi Ngoa (Part 4)
            # Hổ Phù (TigerPendant) + Bảo Vật (Treasure) + Chiến Pháp (Warpath)
            (2, 110019, 99999),   # Tẩy luyện Hổ Phù
            (2, 110020, 9999),    # Tôi luyện / Hardening Hổ Phù
            (2, 110229, 999),     # Đá khóa thuộc tính / kỹ năng Hổ Phù
            (1, 100029, 999999),  # Kinh nghiệm nâng cấp Bảo Vật
            (10, 500000, 999),    # Mảnh Bảo Vật Trâm Phượng
            (10, 501000, 999),    # Mảnh Bảo Vật Triều Long Châu
            (19, 2000100, 999),   # Mảnh Binh Pháp Xanh Lục
            (19, 2000200, 999),   # Mảnh Binh Pháp Lam
            # Tướng Ấn (TigerPendant_Print — type=32)
            (32, 400001, 20),     # Vật Liên Sơ
            (32, 400002, 20),     # Pháp Liên Sơ
            (32, 400003, 20),     # Cường Công Sơ
            (32, 410001, 20),     # Vật Liên Trung
            (32, 420001, 20),     # Vật Liên Cao
            # Ngọc Tỷ (EmperorSeal) & Thức Tỉnh Tướng (HeroAwakening)
            (1, 110241, 999999),  # Nguyên liệu nâng cấp Ngọc Tỷ
            (2, 110242, 9999),    # Đá đột phá Ngọc Tỷ
            (2, 110033, 99999),   # Đá Thức Tỉnh Tướng
            (2, 110013, 999),     # Đá Reset Thức Tỉnh Tướng
            # Trang Bị Yêu Linh (Wraiths_WraithsEquip — type=53) & Trang Phục Tướng (type=28)
            (53, 5301000, 10),    # Hoa Tai Kim Cương (Yêu Linh)
            (53, 5301001, 10),    # Hoa Tai Hắc Diệu Thạch (Yêu Linh)
            (28, 280003, 5),      # Skin Võ Thánh Cơ Giáp
            (28, 280004, 5),      # Skin Mị Thần Khống Hồn
            # Cây Đồng (BronzeTree), Vương Miện (Crown), Cổ Vật (Antique — type=54)
            (2, 110223, 9999),    # Nước tưới Cây Đồng
            (1, 200501, 999999),  # Nguyên liệu nâng cấp Vương Miện
            (54, 5411001, 5),     # Cổ Vật Thanh Đồng Kiếm
            (54, 5412001, 5),     # Cổ Vật Lục Doanh Thuẫn
            (54, 5413001, 5),     # Cổ Vật Hồng Anh Thương
        ]
        for pt, no, amt in pack:
            self.add_prop(pt, no, amt)
        # Seed 2 starter VN Crowns (Crown_Crown) if empty
        cr = self.data.setdefault("crown", {"list": [], "up_info": {}, "refine_info": {}})
        if not cr.get("list"):
            cr["list"] = [
                {"crown_id": self.alloc_uid(), "crown_no": 610101, "lv": 1, "vice_attr_id": [], "wear": 0},
                {"crown_id": self.alloc_uid(), "crown_no": 610201, "lv": 1, "vice_attr_id": [], "wear": 0},
            ]
        # Seed 2 starter VN Runes (authentic Mã Não Hổ Phù 10005: attrGrp 107:108, skillGrp 3:2) & 2 starter VN Warpaths if empty
        if not self.data.get("runes"):
            self.data["runes"] = [
                {"id": self.alloc_uid(), "no": 10005, "attr_nos": [39, 44], "skill_nos": [51, 26], "status": 0, "recast_attr_nos": [], "recast_skill_nos": [], "lock_attr": [], "lock_skill": []},
                {"id": self.alloc_uid(), "no": 10005, "attr_nos": [41, 45], "skill_nos": [54, 29], "status": 0, "recast_attr_nos": [], "recast_skill_nos": [], "lock_attr": [], "lock_skill": []},
            ]
        if not self.data.get("warpaths"):
            self.data["warpaths"] = [
                {"warpath_id": self.alloc_uid(), "warpath_no": 2010101, "lv": 1, "main_attr_id": 10001, "main_up_attr_id": [], "vice_attr_id": [10002], "vice_up_attr_id": [], "is_lock": False, "hero_id": 0, "top_lib_id": 0},
                {"warpath_id": self.alloc_uid(), "warpath_no": 2010102, "lv": 1, "main_attr_id": 10002, "main_up_attr_id": [], "vice_attr_id": [10001], "vice_up_attr_id": [], "is_lock": False, "hero_id": 0, "top_lib_id": 0},
            ]
        self.save()
        return len(pack)

    def reset_clean_test_save(self) -> str:
        """Backup current save.json and reset to a clean LV1 test account with VIP 18 + full chests + 1 starter each."""
        bdir = self.path.parent / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        bpath = bdir / f"save_backup_{time.strftime('%Y%m%d_%H%M%S')}.json"
        if self.path.exists():
            bpath.write_bytes(self.path.read_bytes())

        now_sec = int(time.time())
        self.data = {
            "profile": {
                "id": 900000001,
                "user_id": 900000001,
                "nick_name": "KunTest",
                "sex": 1,
                "lv": 200,
                "exp": 999999999,
                "vip": 18,
                "legion_id": 0,
                "open_days": 365,
                "skin_no": 290001,
                "max_ce": 100000,
                "main_server_no": 1,
                "area_code": 1,
                "unlock_six_hero": True,
                "create_role_time": now_sec - 86400 * 30,
                "last_logout_time": now_sec - 60,
            },
            "next_uid": 20100,
            "props": [
                {"type": 1, "no": 100001, "num": 999999999},
                {"type": 1, "no": 100002, "num": 999999999},
                {"type": 1, "no": 100003, "num": 999999999},
                {"type": 1, "no": 100004, "num": 999999999},
                {"type": 1, "no": 100030, "num": 9999999},
                {"type": 1, "no": 100070, "num": 9999999},
            ],
            # 100% blank account: 0 pre-made heroes/stratagems/beasts/wraiths — open chests & build from scratch!
            "heroes": [],
            "tips": [],
            "stratagems": {
                "lv": 1,
                "grade": 1,
                "wish_id": 0,
                "equipped": [],
                "owned": [],
            },
            "beasts": {
                "scroll_lv": 1,
                "scroll_grade": 1,
                "equipped": [],
                "owned": [],
            },
            "wraiths": [],
            "human_royal": [],
            "lineup": {
                "type": 1,
                "array_id": 1,
                "positions": {},
            },
            "enemy_preset": make_default_save()["enemy_preset"],
        }
        self.buff_test_chests()
        return str(bpath)

    def build_login_resp(self, func_open_ids: list[int] | None = None) -> dict[str, Any]:
        p = copy.deepcopy(self.data["profile"])
        p["server_time"] = int(time.time())
        # Mark all Newerguide_Newerguide (1..300) & Specialguide completed so tutorial never replays on reload
        done_guides = set(range(1, 305))
        done_guides.update(int(x) for x in (p.get("guide") or []) if str(x).isdigit())
        p["guide"] = sorted(done_guides)
        if not p.get("guide_string"):
            p["guide_string"] = ",".join(str(i) for i in range(1, 30))
        if func_open_ids:
            p["guide_func_open"] = list(func_open_ids)
        return p

    def build_all_heroes_resp(self) -> dict[str, Any]:
        rels = []
        for h in self.data.get("heroes", []):
            shid = int(h.get("soul_hero_id", 0) or 0)
            if shid > 0:
                rels.append({"hero_id": int(h["id"]), "soul_hero_id": shid})
        return {
            "heros": copy.deepcopy(self.data.get("heroes", [])),
            "hero_free_reset_count": 99,
            "hero_bag_num": 500,
            "vip_add_bag_num": 200,
            "relation_list": rels,
        }

    def build_all_props_resp(self) -> dict[str, Any]:
        return {"props": copy.deepcopy(self.data.get("props", []))}

    def build_lineup_info(self, lineup_type: int = 1) -> dict[str, Any]:
        by_type = self.data.get("lineups_by_type") or {}
        lu = by_type.get(str(lineup_type)) or self.data.get("lineup") or {}
        pos_map = lu.get("positions", {})
        # Exact proto field name: LineupData { uint32 lineup_id = 1; uint64 hero_id = 2; }
        lineup_data = [{"lineup_id": int(pos), "hero_id": int(uid)} for pos, uid in pos_map.items() if int(uid) > 0]
        return {
            "type": int(lineup_type),
            "lineup_info": lineup_data,
            "ce": int(self.data["profile"].get("max_ce", 100000)),
            "array_id": int(lu.get("array_id", 1)),
            "beast_list": list(self.data.get("beasts", {}).get("equipped", [])),
            "skin_id": int(self.data["profile"].get("skin_no", 290001)),
            "stratagem_no": list(self.data.get("stratagems", {}).get("equipped", [])),
            "human_royal_no": [int(x["human_royal_id"]) for x in self.data.get("human_royal", [])],
        }

    def build_lineup_resp(self) -> dict[str, Any]:
        by_type = self.data.get("lineups_by_type") or {}
        types = sorted({1} | {int(k) for k in by_type if str(k).isdigit()})
        return {"list": [self.build_lineup_info(t) for t in types]}

    def build_stratagem_info_resp(self) -> dict[str, Any]:
        st = self.data.get("stratagems", {})
        return {
            "stratagem_no": list(st.get("equipped", [])),
            "stratagem_list": copy.deepcopy(st.get("owned", [])),
            "wish_id": int(st.get("wish_id", 700006)),
            "lv": int(st.get("lv", 200)),
            "grade": int(st.get("grade", 20)),
        }

    def build_beast_info_resp(self) -> dict[str, Any]:
        b = self.data.get("beasts", {})
        return {
            "beast_list": copy.deepcopy(b.get("owned", [])),
            "scroll_data": {"lv": int(b.get("scroll_lv", 200)), "grade": int(b.get("scroll_grade", 20))},
            "draw_count": 0,
        }

    def build_human_royal_info_resp(self) -> dict[str, Any]:
        return {
            "list": copy.deepcopy(self.data.get("human_royal", [])),
            "recruit_score": 9999,
        }

    def build_tips_info_resp(self, stats: Any = None) -> dict[str, Any]:
        tips = copy.deepcopy(self.data.get("tips", []))
        total_lv = stats.calc_tips_total_lv(self.data) if stats is not None else len(tips)
        return {
            "tip_list": tips,
            "total_lv": total_lv,
        }

    def build_tips_study_resp(self) -> dict[str, Any]:
        ts = self.data.get("tips_study") or {"level": 0, "growth_rec": {}}
        grec = {int(k): int(v) for k, v in (ts.get("growth_rec") or {}).items() if str(k).isdigit()}
        return {"level": int(ts.get("level", ts.get("stage", 0))), "growth_rec": grec}

    def build_hero_skin_query_resp(self, hero_id: int = 0) -> dict[str, Any]:
        h = self.get_hero(hero_id) if hero_id else None
        return {
            "skin_list": copy.deepcopy(self.data.get("hero_skins", [])),
            "hero_id": int(hero_id),
            "wear_skin_no": int(h.get("skin_no", 0)) if h else 0,
        }

    def build_crown_query_resp(self) -> dict[str, Any]:
        cr = self.data.get("crown") or {"list": [], "up_info": {}, "refine_info": {}}
        cmap = {int(c["crown_id"]): copy.deepcopy(c) for c in cr.get("list", []) if "crown_id" in c}
        uinfo = {int(k): int(v) for k, v in (cr.get("up_info") or {}).items() if str(k).isdigit()}
        rinfo = {int(k): int(v) for k, v in (cr.get("refine_info") or {}).items() if str(k).isdigit()}
        return {"crown_info": cmap, "up_info": uinfo, "refine_info": rinfo}

    def build_bronze_tree_resp(self) -> dict[str, Any]:
        bt = self.data.get("bronze_tree") or {"water_lv": 0, "cut_lv": 0}
        return {
            "water_lv": int(bt.get("water_lv", 0)),
            "cut_lv": int(bt.get("cut_lv", 0)),
            "gain_hero_reward": {},
            "hero_star_reward": {},
        }

    def build_rune_info_resp(self) -> dict[str, Any]:
        return {
            "rune_list": copy.deepcopy(self.data.get("runes", [])),
            "compose_value": int(self.data.get("rune_compose_value", 0)),
        }

    def build_treasure_info_resp(self) -> dict[str, Any]:
        tmap = {int(k): int(v) for k, v in (self.data.get("treasure_trammels") or {}).items() if str(k).isdigit()}
        return {
            "treasure_list": copy.deepcopy(self.data.get("treasures", [])),
            "trammel_map": tmap,
        }

    def build_treasure_trammel_resp(self) -> dict[str, Any]:
        tmap = {int(k): int(v) for k, v in (self.data.get("treasure_trammels") or {}).items() if str(k).isdigit()}
        return {"trammels": tmap}

    def build_seal_query_resp(self) -> dict[str, Any]:
        return {"seal_list": copy.deepcopy(self.data.get("seals", []))}

    def build_official_resp(self) -> dict[str, Any]:
        off = self.data.get("official") or {"id": 1, "received_ids": []}
        return {"id": int(off.get("id", 1)), "received_ids": list(off.get("received_ids", []))}

    def build_jade_seal_info_resp(self) -> dict[str, Any]:
        js = self.data.get("jade_seal") or {"lv": 0, "wear_list": [], "talent_tree_infos": [], "total_cost_point": 0, "remain_pint": 0}
        return {
            "lv": int(js.get("lv", 0)),
            "wear_list": list(js.get("wear_list", [])),
            "talent_tree_infos": list(js.get("talent_tree_infos", [])),
            "total_cost_point": int(js.get("total_cost_point", 0)),
            "remain_pint": int(js.get("remain_pint", 0)),
        }

    def build_hero_book_resp(self, cfg: Any = None) -> dict[str, Any]:
        claimed = set(int(x) for x in (self.data.get("hero_book_claimed") or []))
        by_mid: dict[int, int] = {}
        for h in self.data.get("heroes", []):
            hno = int(h.get("no", 0))
            mid = (hno // 100) * 100
            if cfg and hno in cfg.heroes and str(cfg.heroes[hno].get("model_id", "")).isdigit():
                mid = int(cfg.heroes[hno]["model_id"])
            if mid not in by_mid or hno > by_mid[mid]:
                by_mid[mid] = hno
        blist = [
            {"hero_no": hno, "model_id": mid, "is_get_award": 1 if (mid in claimed or hno in claimed) else 0}
            for mid, hno in sorted(by_mid.items())
        ]
        return {"hero_book_list": blist}

    def build_warpath_query_resp(self) -> dict[str, Any]:
        wmap = {}
        for w in self.data.get("warpaths", []):
            if "warpath_id" in w:
                wmap[int(w["warpath_id"])] = copy.deepcopy(w)
        return {
            "warpath_info": wmap,
            "rollback_remain_cnt": 5,
        }

    def build_wraiths_list_resp(self, stats: Any = None) -> dict[str, Any]:
        items = []
        for w in self.data.get("wraiths", []):
            if "model_id" not in w:
                continue
            att_list = stats.calc_wraith_att_list(w) if stats is not None else [
                {"attr_no": 1, "attr_value": 200.0},
                {"attr_no": 3, "attr_value": 1600.0},
            ]
            items.append({
                "id": int(w["id"]),
                "model_id": int(w["model_id"]),
                "level": int(w.get("level", 1)),
                "star": int(w.get("star", 0)),
                "awake_level": int(w.get("awake_level", 0)),
                "equip": list(w.get("equip", [])),
                "hero": list(w.get("hero", [])),
                "att_list": att_list,
            })
        return {"wraiths_info": items}

    def build_hero_attr_login_resp(self) -> dict[str, Any]:
        attr_list = []
        total_power = 0
        lineup_uids = set(int(u) for u in self.data.get("lineup", {}).get("positions", {}).values())
        for h in self.data.get("heroes", []):
            lv = int(h.get("lv", 450))
            gw = max(0, int(h.get("god_weapon_lv", -1)))
            ss = int(h.get("soul_skill_lv", 6))
            atk = float((245_000 + gw * 1_500 + ss * 8_000) * lv)
            dfn = float((105_000 + gw * 600 + ss * 3_500) * lv)
            hp = float((1_680_000 + gw * 9_000 + ss * 45_000) * lv)
            spd = float(39_000 + lv * 32 + ss * 400)
            power = int(atk * 3.0 + dfn * 20.0 + hp * 0.375 + spd * 50.0)
            if int(h["id"]) in lineup_uids:
                total_power += power
            attr_list.append({
                "id": int(h["id"]),
                "power": power,
                "att_list": [
                    {"attr_no": 1, "attr_value": atk},
                    {"attr_no": 2, "attr_value": dfn},
                    {"attr_no": 3, "attr_value": hp},
                    {"attr_no": 4, "attr_value": spd},
                    {"attr_no": 13, "attr_value": 1000.0},
                    {"attr_no": 14, "attr_value": 500.0},
                    {"attr_no": 15, "attr_value": 3500.0},
                    {"attr_no": 16, "attr_value": 2500.0},
                ],
            })
        if total_power > 0:
            self.data["profile"]["max_ce"] = total_power
        return {
            "attribute_list": attr_list,
            "role_power": total_power if total_power > 0 else int(self.data["profile"].get("max_ce", 2400000000)),
        }

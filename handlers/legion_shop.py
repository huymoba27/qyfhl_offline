# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/handlers/legion_shop.py
# Legion (9217..9274, 16897..16902) and Shop (4353..4373) packet handlers for QYFHL Offline Server

from __future__ import annotations

import csv
import gzip
import io
import random
import time
from typing import Any

from config_loader import unpack_pack_config


_FALLBACK_SKILL_3_1 = "1:100001:10000#1:100017:1000"
_TABLE_CACHE: dict[tuple[int, str], dict[str, Any]] = {}


def _to_int(val: Any, default: int = 0) -> int:
    try:
        s = str(val).strip()
        if not s:
            return default
        return int(s)
    except (TypeError, ValueError):
        return default


def _parse_csv_rows(chunks: list[bytes] | None) -> tuple[list[str], list[list[str]]]:
    if not chunks:
        return [], []
    raw = b"".join(gzip.decompress(c) for c in chunks).decode("utf-8", errors="replace")
    rows = list(csv.reader(io.StringIO(raw)))
    if not rows:
        return [], []
    hdr = rows[0]
    data_rows: list[list[str]] = []
    for idx, r in enumerate(rows[1:], start=1):
        if not r:
            continue
        # Skip type-definition row (row index 1: ['id', 'unknown', 'string', 'number', ...])
        if idx == 1 and len(r) > 0 and r[0].strip().lower() == "id":
            continue
        data_rows.append(r)
    return hdr, data_rows


def _rows_to_dict(hdr: list[str], data_rows: list[list[str]], key_col: str = "id") -> dict[int, dict[str, str]]:
    if not hdr:
        return {}
    try:
        kidx = hdr.index(key_col)
    except ValueError:
        kidx = 0
    out: dict[int, dict[str, str]] = {}
    for r in data_rows:
        if len(r) <= kidx:
            continue
        ks = r[kidx].strip()
        if not ks or not ks.lstrip("-").isdigit():
            continue
        out[int(ks)] = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
    return out


def _get_tables(router: Any) -> dict[str, Any]:
    cfg = router.cfg
    cache_key = (id(cfg), str(getattr(cfg, "pack_path", "")))
    cached = _TABLE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    pack_path = getattr(cfg, "pack_path", None)
    raw_tables = unpack_pack_config(pack_path) if pack_path and pack_path.exists() else {}

    def load_dict(tname: str, key_col: str = "id") -> dict[int, dict[str, str]]:
        hdr, drows = _parse_csv_rows(raw_tables.get(tname))
        return _rows_to_dict(hdr, drows, key_col=key_col)

    legion_level = load_dict("Legion_Level", "level")
    legion_donate = load_dict("Legion_Donate", "id")
    legion_donate_award = load_dict("Legion_Donate_award", "id")
    shop_shop = load_dict("Shop_Shop", "id")
    shop_goods = load_dict("Shop_Goods", "id")

    # Legion_Legion_Skill keyed by (type, level_sum)
    skill_by_type_sum: dict[tuple[int, int], dict[str, str]] = {}
    shdr, sdrows = _parse_csv_rows(raw_tables.get("Legion_Legion_Skill"))
    if shdr:
        for r in sdrows:
            if len(r) < 5:
                continue
            if not (r[1].strip().isdigit() and r[4].strip().isdigit()):
                continue
            row_dict = {shdr[i]: (r[i] if i < len(r) else "") for i in range(len(shdr))}
            skill_by_type_sum[(int(r[1].strip()), int(r[4].strip()))] = row_dict
    if (3, 1) not in skill_by_type_sum:
        skill_by_type_sum[(3, 1)] = {
            "id": "481",
            "type": "3",
            "attr_skill": "1",
            "level": "1",
            "level_sum": "1",
            "consume": _FALLBACK_SKILL_3_1,
            "reset_payback": _FALLBACK_SKILL_3_1,
        }

    # GlobalVariables by key string
    global_vars: dict[str, str] = {}
    ghdr, gdrows = _parse_csv_rows(raw_tables.get("General_GlobalVariables"))
    if ghdr:
        try:
            k_idx = ghdr.index("key")
        except ValueError:
            k_idx = 1
        try:
            p_idx = ghdr.index("param")
        except ValueError:
            p_idx = 2
        for r in gdrows:
            if len(r) > max(k_idx, p_idx):
                k = r[k_idx].strip()
                if k:
                    global_vars[k] = r[p_idx].strip()

    # Shop_Goods indexed by shop_id for fast lookup
    goods_by_shop: dict[int, list[dict[str, str]]] = {}
    for gid in sorted(shop_goods.keys()):
        grow = shop_goods[gid]
        sid = _to_int(grow.get("shop_id"), 0)
        goods_by_shop.setdefault(sid, []).append(grow)

    parsed = {
        "legion_level": legion_level,
        "legion_donate": legion_donate,
        "legion_donate_award": legion_donate_award,
        "legion_skill": skill_by_type_sum,
        "shop_shop": shop_shop,
        "shop_goods": shop_goods,
        "goods_by_shop": goods_by_shop,
        "global_vars": global_vars,
    }
    _TABLE_CACHE[cache_key] = parsed
    return parsed


def _parse_cost_segments(cost_str: str | None, mult: int = 1) -> list[tuple[int, int, int]]:
    if not cost_str or str(cost_str).strip() in ("", "0"):
        return []
    out: list[tuple[int, int, int]] = []
    for part in str(cost_str).split("#"):
        seg = part.strip().split(":")
        if len(seg) < 3:
            continue
        if seg[0].strip().isdigit() and seg[1].strip().isdigit() and seg[2].strip().isdigit():
            pt = int(seg[0].strip())
            no = int(seg[1].strip())
            cnt = int(seg[2].strip()) * max(1, int(mult))
            if cnt > 0:
                out.append((pt, no, cnt))
    return out


def has_csv_cost(save: Any, cost_str: str | None, mult: int = 1) -> bool:
    if save.is_free_cost() or not cost_str or str(cost_str).strip() in ("", "0"):
        return True
    needed: dict[tuple[int, int], int] = {}
    for pt, no, cnt in _parse_cost_segments(cost_str, mult=mult):
        needed[(pt, no)] = needed.get((pt, no), 0) + cnt
    if not needed:
        return True
    props = save.data.get("props", [])
    for (pt, no), req_cnt in needed.items():
        owned = sum(
            int(p.get("num", 0))
            for p in props
            if int(p.get("type", 0)) == pt and int(p.get("no", 0)) == no
        )
        if owned < req_cnt:
            return False
    return True


def _consume_csv_cost_mult(save: Any, cost_str: str | None, mult: int = 1) -> bool:
    if save.is_free_cost() or not cost_str or str(cost_str).strip() in ("", "0"):
        return False
    changed = False
    for pt, no, cnt in _parse_cost_segments(cost_str, mult=mult):
        save.add_prop(pt, no, -cnt)
        changed = True
    return changed


def _grant_csv_items(save: Any, raw_str: str | None, mult: int = 1) -> list[dict[str, Any]]:
    granted: list[dict[str, Any]] = []
    for pt, no, amt in _parse_csv_segments_grant(raw_str, mult=mult):
        save.add_prop(pt, no, amt)
        granted.append({"type": pt, "no": no, "num": amt})
    return granted


def _parse_csv_segments_grant(raw_str: str | None, mult: int = 1) -> list[tuple[int, int, int]]:
    return _parse_cost_segments(raw_str, mult=mult)


# ========================== LEGION HELPERS ==========================

def _ensure_legion_state(router: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    save = router.save
    legions = save.data.setdefault("legions", {})
    if not legions:
        legions["1001"] = {
            "id": 1001,
            "legion_name": "ThienSu",
            "head_image": 20001,
            "flag_image": 30001,
            "lv": 1,
            "exp": 0,
            "notice": "Offline Legion",
            "join_lv": 1,
            "check_type": 0,
            "active_value": 0,
            "prefix": "",
            "prefix_cnt": 0,
            "change_name_num": 0,
            "recruit_time": 0,
            "donate_num": 0,
            "today_donate": 0,
            "today_donate_awards_get": [],
            "members": [
                {
                    "role_id": 10001,
                    "lv": 200,
                    "wear_dress_map": {},
                    "nick_name": "NPC_Leader",
                    "on_line": int(time.time()),
                    "pos": 1,
                    "total_act": 0,
                    "week_act": 0,
                    "sex": 1,
                    "ce": 1000000,
                }
            ],
            "applies": [],
            "logs": [],
        }
    skills = save.data.setdefault(
        "legion_skills",
        {
            "skill_map": {"1": 0, "2": 0, "3": 0, "4": 0},
            "skill_reset_map": {"1": 0, "2": 0, "3": 0, "4": 0},
        },
    )
    skills.setdefault("skill_map", {"1": 0, "2": 0, "3": 0, "4": 0})
    skills.setdefault("skill_reset_map", {"1": 0, "2": 0, "3": 0, "4": 0})
    return legions, skills


def _player_member_record(save: Any, pos: int = 5) -> dict[str, Any]:
    prof = save.data.get("profile") or {}
    return {
        "role_id": int(prof.get("id", 900000001)),
        "lv": int(prof.get("lv", 1)),
        "wear_dress_map": {},
        "nick_name": str(prof.get("nick_name", "KunOffline")),
        "on_line": int(time.time()),
        "pos": int(pos),
        "total_act": 0,
        "week_act": 0,
        "sex": int(prof.get("sex", 1)),
        "ce": int(prof.get("max_ce", 100000)),
    }


def _legion_ce(leg: dict[str, Any]) -> int:
    return sum(int(m.get("ce", 0)) for m in (leg.get("members") or []))


def _legion_base_info(leg: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(leg.get("id", 0)),
        "head_image": int(leg.get("head_image", 20001)),
        "legion_name": str(leg.get("legion_name", "")),
        "lv": int(leg.get("lv", 1)),
        "exp": int(leg.get("exp", 0)),
        "change_name_num": int(leg.get("change_name_num", 0)),
        "recruit_time": int(leg.get("recruit_time", 0)),
        "donate_num": int(leg.get("donate_num", 0)),
        "notice": str(leg.get("notice", "")),
        "join_lv": int(leg.get("join_lv", 1)),
        "check_type": int(leg.get("check_type", 0)),
        "active_value": int(leg.get("active_value", 0)),
        "prefix": str(leg.get("prefix", "")),
        "prefix_cnt": int(leg.get("prefix_cnt", 0)),
        "flag_image": int(leg.get("flag_image", 30001)),
        "ce": _legion_ce(leg),
    }


def _legion_search_info(leg: dict[str, Any]) -> dict[str, Any]:
    return {
        "legion_id": int(leg.get("id", 0)),
        "head_image": int(leg.get("head_image", 20001)),
        "legion_name": str(leg.get("legion_name", "")),
        "lv": int(leg.get("lv", 1)),
        "member_num": len(leg.get("members") or []),
        "check_type": int(leg.get("check_type", 0)),
        "join_lv": int(leg.get("join_lv", 1)),
        "prefix": str(leg.get("prefix", "")),
        "flag_image": int(leg.get("flag_image", 30001)),
        "ce": _legion_ce(leg),
    }


def _active_legion(router: Any, legion_id: int = 0) -> dict[str, Any] | None:
    legions, _ = _ensure_legion_state(router)
    prof = router.save.data.setdefault("profile", {})
    lid = int(legion_id or prof.get("legion_id", 0) or 0)
    if lid <= 0:
        return None
    return legions.get(str(lid))


def _append_legion_log(leg: dict[str, Any], event: int, params: list[str] | None = None) -> None:
    logs = leg.setdefault("logs", [])
    logs.append({
        "event": int(event),
        "time": int(time.time()),
        "params": [str(x) for x in (params or [])],
    })
    if len(logs) > 20:
        del logs[:-20]


def _apply_legion_exp(leg: dict[str, Any], add_exp: int, level_table: dict[int, dict[str, str]]) -> None:
    leg["exp"] = int(leg.get("exp", 0)) + max(0, int(add_exp))
    cur_lv = int(leg.get("lv", 1))
    while True:
        row = level_table.get(cur_lv)
        if not row:
            break
        need = _to_int(row.get("exp"), 0)
        if need <= 0 or leg["exp"] < need or (cur_lv + 1) not in level_table:
            break
        leg["exp"] -= need
        cur_lv += 1
    leg["lv"] = cur_lv


# ========================== SHOP HELPERS ==========================

def _roll_shop_goods(shop_no: int, tables: dict[str, Any]) -> list[dict[str, int]]:
    shop_row = tables["shop_shop"].get(int(shop_no)) or {}
    pool = tables["goods_by_shop"].get(int(shop_no), [])
    if not pool:
        return []
    gg = str(shop_row.get("goods_group") or "0").strip()
    if gg in ("", "0"):
        return [{"good_no": _to_int(r.get("id")), "buy_num": 0} for r in pool if _to_int(r.get("id")) > 0]

    selected: list[dict[str, int]] = []
    used_ids: set[int] = set()
    for part in gg.split("#"):
        seg = part.strip().split(":")
        if len(seg) < 2 or not (seg[0].isdigit() and seg[1].isdigit()):
            continue
        grp_num, count = int(seg[0]), max(0, int(seg[1]))
        if count <= 0:
            continue
        cand = [r for r in pool if _to_int(r.get("group_num"), 0) == grp_num and _to_int(r.get("id")) not in used_ids]
        if not cand:
            cand = [r for r in pool if _to_int(r.get("group_num"), 0) == grp_num]
        if not cand:
            continue
        weights = [max(1, _to_int(r.get("weight"), 1)) for r in cand]
        remaining = list(zip(cand, weights))
        for _ in range(count):
            if not remaining:
                break
            rows_r, ws_r = zip(*remaining)
            picked = random.choices(rows_r, weights=ws_r, k=1)[0]
            gid = _to_int(picked.get("id"))
            selected.append({"good_no": gid, "buy_num": 0})
            used_ids.add(gid)
            if len(remaining) > 1:
                remaining = [(r, w) for r, w in remaining if _to_int(r.get("id")) != gid]
    if not selected:
        selected = [{"good_no": _to_int(r.get("id")), "buy_num": 0} for r in pool if _to_int(r.get("id")) > 0]
    return selected


def _ensure_shop_state(router: Any, shop_no: int, tables: dict[str, Any]) -> dict[str, Any]:
    shops = router.save.data.setdefault("shops", {})
    key = str(int(shop_no))
    st = shops.get(key)
    if st is None:
        now = int(time.time())
        st = {
            "goods": _roll_shop_goods(shop_no, tables),
            "free_refresh_num": 0,
            "free_refresh_time": now,
            "pay_refresh_num": 0,
            "pay_refresh_time": now,
            "auto_buy_list": [],
            "auto_buy": False,
            "records": [],
        }
        shops[key] = st
        router.save.save()
    elif not st.get("goods"):
        st["goods"] = _roll_shop_goods(shop_no, tables)
    return st


# ========================== MAIN DISPATCHER ==========================

def handle_legion_shop(
    router: Any,
    pid: int,
    req: dict[str, Any],
    replies: list[tuple[int, dict[str, Any]]],
) -> bool:
    req = req or {}
    save = router.save
    tables = _get_tables(router)
    gvars = tables["global_vars"]
    now = int(time.time())

    # -------------------- LEGION (9217..9274) --------------------
    if pid == 9217:  # LegionSearchReq -> 9218 LegionSearchResp
        legions, _ = _ensure_legion_state(router)
        content = str(req.get("content") or "").strip().lower()
        res = []
        for leg in legions.values():
            name = str(leg.get("legion_name", "")).lower()
            if not content or content in name:
                res.append(_legion_search_info(leg))
        replies.append((9218, {"search_list": res}))
        return True

    if pid == 9219:  # LegionCreateReq -> 9220 LegionCreateResp
        legions, _ = _ensure_legion_state(router)
        cost_str = gvars.get("create_legion_consume", "1:100002:500")
        if not has_csv_cost(save, cost_str):
            replies.append((9220, {"legion_id": 0, "legion_name": ""}))
            return True
        cost_changed = _consume_csv_cost_mult(save, cost_str)
        lid = save.alloc_uid()
        lname = str(req.get("legion_name") or f"Legion_{lid}").strip() or f"Legion_{lid}"
        leg = {
            "id": lid,
            "legion_name": lname,
            "head_image": int(req.get("head_image", 20001) or 20001),
            "flag_image": int(req.get("flag_image", 30001) or 30001),
            "lv": 1,
            "exp": 0,
            "notice": str(req.get("notice") or ""),
            "join_lv": int(req.get("join_lv", 1) or 1),
            "check_type": int(req.get("check_type", 0) or 0),
            "active_value": 0,
            "prefix": "",
            "prefix_cnt": 0,
            "change_name_num": 0,
            "recruit_time": 0,
            "donate_num": 0,
            "today_donate": 0,
            "today_donate_awards_get": [],
            "members": [_player_member_record(save, pos=1)],
            "applies": [],
            "logs": [],
        }
        _append_legion_log(leg, 1, [str(save.data.get("profile", {}).get("nick_name", "KunOffline"))])
        legions[str(lid)] = leg
        save.data.setdefault("profile", {})["legion_id"] = lid
        save.save()
        replies.append((9220, {"legion_id": lid, "legion_name": lname}))
        if cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid in (9221, 9223):  # LegionJoinReq / LegionQuickJoinReq -> 9222 / 9224
        legions, _ = _ensure_legion_state(router)
        resp_id = 9222 if pid == 9221 else 9224
        target_id = int(req.get("legion_id", 0) or 0)
        leg = legions.get(str(target_id)) if target_id > 0 else next(iter(legions.values()), None)
        if not leg:
            replies.append((resp_id, {"legion_id": 0, "legion_name": ""}))
            return True
        lid = int(leg["id"])
        role_id = int(save.data.get("profile", {}).get("id", 900000001))
        members = leg.setdefault("members", [])
        if not any(int(m.get("role_id", 0)) == role_id for m in members):
            members.append(_player_member_record(save, pos=5))
        save.data.setdefault("profile", {})["legion_id"] = lid
        _append_legion_log(leg, 2, [str(save.data.get("profile", {}).get("nick_name", "KunOffline"))])
        save.save()
        replies.append((resp_id, {"legion_id": lid, "legion_name": str(leg.get("legion_name", ""))}))
        return True

    if pid == 9235:  # LegionInfoQueryReq -> 9236 LegionInfoQueryResp
        leg = _active_legion(router, int(req.get("legion_id", 0) or 0))
        if not leg:
            replies.append((9236, {
                "members": [],
                "today_donate": 0,
                "today_donate_awards_get": [],
                "quit_legion_count": int((save.data.get("profile") or {}).get("quit_legion_count", 0)),
            }))
            return True
        replies.append((9236, {
            "legion_info": _legion_base_info(leg),
            "members": list(leg.get("members") or []),
            "today_donate": int(leg.get("today_donate", 0)),
            "today_donate_awards_get": list(leg.get("today_donate_awards_get") or []),
            "quit_legion_count": int((save.data.get("profile") or {}).get("quit_legion_count", 0)),
        }))
        return True

    if pid == 9237:  # LegionSetReq -> 9238 LegionSetResp
        leg = _active_legion(router)
        if leg:
            if "head_image" in req and int(req["head_image"]) > 0:
                leg["head_image"] = int(req["head_image"])
            if "notice" in req:
                leg["notice"] = str(req["notice"])
            if "join_lv" in req:
                leg["join_lv"] = int(req["join_lv"])
            if "check_type" in req:
                leg["check_type"] = int(req["check_type"])
            if "flag_image" in req and int(req["flag_image"]) > 0:
                leg["flag_image"] = int(req["flag_image"])
            save.save()
            replies.append((9238, {"legion_info": _legion_base_info(leg)}))
        else:
            replies.append((9238, {}))
        return True

    if pid == 9239:  # LegionNameChangeReq -> 9240 LegionNameChangeResp
        leg = _active_legion(router)
        if not leg:
            replies.append((9240, {}))
            return True
        free_num = _to_int(gvars.get("change_name_free_num"), 1)
        cur_num = int(leg.get("change_name_num", 0))
        cost_changed = False
        if cur_num >= free_num:
            cost_str = gvars.get("change_name_consume", "1:100002:500")
            if not has_csv_cost(save, cost_str):
                replies.append((9240, {"legion_info": _legion_base_info(leg)}))
                return True
            cost_changed = _consume_csv_cost_mult(save, cost_str)
        new_name = str(req.get("legion_name") or "").strip()
        if new_name:
            leg["legion_name"] = new_name
            leg["change_name_num"] = cur_num + 1
            save.save()
        replies.append((9240, {"legion_info": _legion_base_info(leg)}))
        if cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 9269:  # LegionSetPrefixReq -> 9270 LegionSetPrefixResp
        leg = _active_legion(router)
        if not leg:
            replies.append((9270, {"legion_id": 0, "prefix": ""}))
            return True
        cost_str = gvars.get("legion_prefixname_pay", "1:100002:500")
        if not has_csv_cost(save, cost_str):
            replies.append((9270, {"legion_id": int(leg["id"]), "prefix": str(leg.get("prefix", ""))}))
            return True
        cost_changed = _consume_csv_cost_mult(save, cost_str)
        prefix = str(req.get("prefix") or "")
        leg["prefix"] = prefix
        leg["prefix_cnt"] = int(leg.get("prefix_cnt", 0)) + 1
        save.save()
        replies.append((9270, {"legion_id": int(leg["id"]), "prefix": prefix}))
        if cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 9241:  # LegionPosSetReq -> 9248 LegionPosSetResp
        leg = _active_legion(router)
        if leg:
            mid = int(req.get("member_id", 0) or 0)
            pos = int(req.get("pos", 5) or 5)
            for m in leg.get("members") or []:
                if int(m.get("role_id", 0)) == mid:
                    m["pos"] = pos
            save.save()
        replies.append((9248, {}))
        return True

    if pid == 9249:  # LegionMemberKickReq -> 9250 LegionMemberKickResp
        leg = _active_legion(router)
        if leg:
            mid = int(req.get("member_id", 0) or 0)
            leg["members"] = [m for m in (leg.get("members") or []) if int(m.get("role_id", 0)) != mid]
            save.save()
        replies.append((9250, {}))
        return True

    if pid == 9251:  # LegionQuitReq -> 9252 LegionQuitResp
        leg = _active_legion(router)
        prof = save.data.setdefault("profile", {})
        role_id = int(prof.get("id", 900000001))
        if leg:
            leg["members"] = [m for m in (leg.get("members") or []) if int(m.get("role_id", 0)) != role_id]
        prof["legion_id"] = 0
        prof["quit_legion_count"] = int(prof.get("quit_legion_count", 0)) + 1
        save.save()
        replies.append((9252, {}))
        return True

    if pid == 9253:  # LegionDisbandReq -> 9254 LegionDisbandResp
        legions, _ = _ensure_legion_state(router)
        prof = save.data.setdefault("profile", {})
        lid = int(prof.get("legion_id", 0) or 0)
        role_id = int(prof.get("id", 900000001))
        leg = legions.get(str(lid))
        if leg:
            is_leader = any(int(m.get("role_id", 0)) == role_id and int(m.get("pos", 5)) == 1 for m in (leg.get("members") or []))
            if is_leader or len(leg.get("members") or []) <= 1:
                del legions[str(lid)]
        prof["legion_id"] = 0
        save.save()
        replies.append((9254, {}))
        return True

    if pid == 9225:  # LegionApplyQueryReq -> 9232 LegionApplyQueryResp
        leg = _active_legion(router)
        replies.append((9232, {"apply_list": list(leg.get("applies") or []) if leg else []}))
        return True

    if pid == 9233:  # LegionApplyConfirmReq -> 9234 LegionApplyConfirmResp
        leg = _active_legion(router)
        aid = int(req.get("id", 0) or 0)
        is_agree = bool(req.get("is_agree", False))
        is_click = bool(req.get("is_click", False))
        del_ids: list[int] = []
        if leg:
            applies = leg.get("applies") or []
            kept = []
            for ap in applies:
                if is_click or int(ap.get("id", 0)) == aid:
                    del_ids.append(int(ap.get("id", 0)))
                    if is_agree:
                        leg.setdefault("members", []).append({
                            "role_id": int(ap.get("role_id", 0)),
                            "lv": int(ap.get("lv", 1)),
                            "wear_dress_map": dict(ap.get("wear_dress_map") or {}),
                            "nick_name": str(ap.get("nick_name", "")),
                            "on_line": int(ap.get("on_line", now)),
                            "pos": 5,
                            "total_act": 0,
                            "week_act": 0,
                            "sex": int(ap.get("sex", 1)),
                            "ce": int(ap.get("ce", 0)),
                        })
                else:
                    kept.append(ap)
            leg["applies"] = kept
            save.save()
        replies.append((9234, {"del_ids": del_ids, "is_agree": is_agree}))
        return True

    if pid == 9257:  # LegionLogQueryReq -> 9264 LegionLogQueryResp
        leg = _active_legion(router)
        replies.append((9264, {"logs": list(leg.get("logs") or []) if leg else []}))
        return True

    if pid == 9255:  # LegionRecruitReq -> 9256 LegionRecruitResp
        leg = _active_legion(router)
        if leg:
            leg["recruit_time"] = now
            save.save()
        replies.append((9256, {}))
        return True

    if pid == 9265:  # LegionDonateReq -> 9266 LegionDonateResp
        leg = _active_legion(router)
        dno = int(req.get("no", 1) or 1)
        butler = int(req.get("butler", 0) or 0)
        drow = tables["legion_donate"].get(dno)
        if not leg or not drow:
            replies.append((9266, {"today_donate": int(leg.get("today_donate", 0)) if leg else 0, "awards": [], "pdd_shop_no": 0, "butler": butler}))
            return True
        expend_str = drow.get("expend")
        if not has_csv_cost(save, expend_str):
            replies.append((9266, {"today_donate": int(leg.get("today_donate", 0)), "awards": [], "pdd_shop_no": 0, "butler": butler}))
            return True
        cost_changed = _consume_csv_cost_mult(save, expend_str)
        awards = _grant_csv_items(save, drow.get("awards"))
        val = _to_int(drow.get("value"), 0)
        leg["today_donate"] = int(leg.get("today_donate", 0)) + val
        leg["donate_num"] = int(leg.get("donate_num", 0)) + 1
        leg["active_value"] = int(leg.get("active_value", 0)) + val
        _apply_legion_exp(leg, val, tables["legion_level"])
        _append_legion_log(leg, 3, [str(save.data.get("profile", {}).get("nick_name", "KunOffline")), str(dno)])
        save.save()
        replies.append((9266, {
            "today_donate": int(leg["today_donate"]),
            "awards": awards,
            "pdd_shop_no": 0,
            "butler": butler,
        }))
        if cost_changed or awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 9267:  # LegionDonateAwardsReq -> 9268 LegionDonateAwardsResp
        leg = _active_legion(router)
        ano = int(req.get("no", 1) or 1)
        if not leg:
            replies.append((9268, {"no": []}))
            return True
        got = [int(x) for x in (leg.get("today_donate_awards_get") or [])]
        arow = tables["legion_donate_award"].get(ano)
        awards: list[dict[str, Any]] = []
        if arow and ano not in got:
            need_val = _to_int(arow.get("value"), 0)
            if int(leg.get("today_donate", 0)) >= need_val:
                got.append(ano)
                leg["today_donate_awards_get"] = got
                awards = _grant_csv_items(save, arow.get("award"))
                save.save()
        replies.append((9268, {"no": got}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 9271:  # LegionSameNameInfoReq -> 9272 LegionSameNameInfoResp
        sn = save.data.setdefault("legion_same_name", {"cnt": 0, "rec": {}})
        rec = {int(k): int(v) for k, v in (sn.get("rec") or {}).items() if str(k).isdigit()}
        replies.append((9272, {"cnt": int(sn.get("cnt", 0)), "rec": rec}))
        return True

    if pid == 9273:  # GetLegionSameNameReq -> 9274 GetLegionSameNameResp
        sn = save.data.setdefault("legion_same_name", {"cnt": 0, "rec": {}})
        idx = int(req.get("idx", 1) or 1)
        rec = sn.setdefault("rec", {})
        rec[str(idx)] = 1
        sn["cnt"] = int(sn.get("cnt", 0)) + 1
        save.save()
        rec_int = {int(k): int(v) for k, v in rec.items() if str(k).isdigit()}
        replies.append((9274, {"idx": idx, "rec": rec_int, "rewards": []}))
        return True

    # -------------------- LEGION SKILLS (16897..16902) --------------------
    if pid == 16901:  # GetLegionSkillDataReq -> 16902 GetLegionSkillDataResp
        _, skills = _ensure_legion_state(router)
        smap = {int(k): int(v) for k, v in (skills.get("skill_map") or {}).items() if str(k).isdigit()}
        rmap = {int(k): int(v) for k, v in (skills.get("skill_reset_map") or {}).items() if str(k).isdigit()}
        replies.append((16902, {"skill_map": smap, "skill_reset_map": rmap}))
        return True

    if pid == 16897:  # LegionSkillUpLvReq -> 16898 LegionSkillUpLvResp
        _, skills = _ensure_legion_state(router)
        tp = int(req.get("type", 1) or 1)
        smap = skills.setdefault("skill_map", {"1": 0, "2": 0, "3": 0, "4": 0})
        cur_lv = int(smap.get(str(tp), 0))
        nxt_lv = min(240, cur_lv + 1)
        if nxt_lv <= cur_lv:
            replies.append((16898, {"lv": cur_lv, "type": tp}))
            return True
        sk_row = tables["legion_skill"].get((tp, nxt_lv))
        consume_str = sk_row.get("consume") if sk_row else (_FALLBACK_SKILL_3_1 if (tp, nxt_lv) == (3, 1) else None)
        if not sk_row and (tp, nxt_lv) != (3, 1):
            replies.append((16898, {"lv": cur_lv, "type": tp}))
            return True
        if not has_csv_cost(save, consume_str):
            replies.append((16898, {"lv": cur_lv, "type": tp}))
            return True
        cost_changed = _consume_csv_cost_mult(save, consume_str)
        smap[str(tp)] = nxt_lv
        save.save()
        replies.append((16898, {"lv": nxt_lv, "type": tp}))
        if cost_changed:
            replies.append((514, save.build_all_props_resp()))
        replies.append((5122, router.stats.build_hero_attr_login_resp(save.data)))
        return True

    if pid == 16899:  # LegionSkillResetReq -> 16900 LegionSkillResetResp
        _, skills = _ensure_legion_state(router)
        tp = int(req.get("type", 1) or 1)
        smap = skills.setdefault("skill_map", {"1": 0, "2": 0, "3": 0, "4": 0})
        rmap = skills.setdefault("skill_reset_map", {"1": 0, "2": 0, "3": 0, "4": 0})
        cur_lv = int(smap.get(str(tp), 0))
        reset_times = int(rmap.get(str(tp), 0))
        free_num = _to_int(gvars.get("legion_skill_free_num"), 1)
        cost_changed = False
        if cur_lv <= 0:
            replies.append((16900, {"type": tp, "pay_back_list": [], "reset_times": reset_times}))
            return True
        if reset_times >= free_num:
            reset_cost = gvars.get("legion_skill_consume", "1:100002:1000")
            if not has_csv_cost(save, reset_cost):
                replies.append((16900, {"type": tp, "pay_back_list": [], "reset_times": reset_times}))
                return True
            cost_changed = _consume_csv_cost_mult(save, reset_cost)

        sk_row = tables["legion_skill"].get((tp, cur_lv))
        payback_str = sk_row.get("reset_payback") if sk_row else (_FALLBACK_SKILL_3_1 if (tp, cur_lv) == (3, 1) else None)
        pay_back_list = _grant_csv_items(save, payback_str)
        smap[str(tp)] = 0
        rmap[str(tp)] = reset_times + 1
        save.save()
        replies.append((16900, {"type": tp, "pay_back_list": pay_back_list, "reset_times": rmap[str(tp)]}))
        if cost_changed or pay_back_list:
            replies.append((514, save.build_all_props_resp()))
        replies.append((5122, router.stats.build_hero_attr_login_resp(save.data)))
        return True

    # -------------------- SHOP (4353..4373) --------------------
    if pid == 4353:  # GetShopInfoReq -> 4354 GetShopInfoResp
        shop_no = int(req.get("shop_no", 10) or 10)
        st = _ensure_shop_state(router, shop_no, tables)
        replies.append((4354, {
            "shop_no": shop_no,
            "goods": list(st.get("goods") or []),
            "next_buy_limit_refresh_time": now + 86400,
            "free_refresh_num": int(st.get("free_refresh_num", 0)),
            "free_refresh_time": int(st.get("free_refresh_time", now)),
            "pay_refresh_num": int(st.get("pay_refresh_num", 0)),
            "pay_refresh_time": int(st.get("pay_refresh_time", now)),
            "auto_buy_list": list(st.get("auto_buy_list") or []),
            "auto_buy": bool(st.get("auto_buy", False)),
        }))
        return True

    if pid == 4355:  # BuyGoodReq -> 4356 BuyGoodResp
        shop_no = int(req.get("shop_no", 10) or 10)
        good_no = int(req.get("good_no", 0) or 0)
        amount = max(1, int(req.get("amount", 1) or 1))
        butler = int(req.get("butler", 0) or 0)
        grow = tables["shop_goods"].get(good_no)
        if not grow:
            replies.append((4356, {"shop_no": shop_no, "good_no": good_no, "amount": amount, "props": [], "butler": butler}))
            return True
        st = _ensure_shop_state(router, shop_no, tables)
        goods_list = st.setdefault("goods", [])
        entry = next((g for g in goods_list if int(g.get("good_no", 0)) == good_no), None)
        cur_buy_num = int(entry.get("buy_num", 0)) if entry else 0

        pl_num = _to_int(grow.get("pl_num"), -1)
        if pl_num >= 0 and cur_buy_num + amount > pl_num:
            replies.append((4356, {"shop_no": shop_no, "good_no": good_no, "amount": amount, "props": [], "butler": butler}))
            return True

        consume_str = grow.get("consume")
        if not has_csv_cost(save, consume_str, mult=amount):
            replies.append((4356, {"shop_no": shop_no, "good_no": good_no, "amount": amount, "props": [], "butler": butler}))
            return True

        cost_changed = _consume_csv_cost_mult(save, consume_str, mult=amount)
        granted = _grant_csv_items(save, grow.get("goods"), mult=amount)
        if entry is None:
            goods_list.append({"good_no": good_no, "buy_num": amount})
        else:
            entry["buy_num"] = cur_buy_num + amount
        if butler:
            recs = st.setdefault("records", [])
            recs.append({"time": now, "good_no": good_no, "amount": amount})
            if len(recs) > 50:
                del recs[:-50]
        save.save()
        replies.append((4356, {
            "shop_no": shop_no,
            "good_no": good_no,
            "amount": amount,
            "props": granted,
            "butler": butler,
        }))
        if cost_changed or granted:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4357:  # ShopFreeRefreshReq -> 4358 ShopFreeRefreshResp
        shop_no = int(req.get("shop_no", 10) or 10)
        st = _ensure_shop_state(router, shop_no, tables)
        st["goods"] = _roll_shop_goods(shop_no, tables)
        st["free_refresh_num"] = int(st.get("free_refresh_num", 0)) + 1
        st["free_refresh_time"] = now
        save.save()
        replies.append((4358, {
            "shop_no": shop_no,
            "goods": list(st["goods"]),
            "free_refresh_num": st["free_refresh_num"],
            "free_refresh_time": st["free_refresh_time"],
        }))
        return True

    if pid == 4359:  # ShopPayRefreshReq -> 4360 ShopPayRefreshResp
        shop_no = int(req.get("shop_no", 10) or 10)
        st = _ensure_shop_state(router, shop_no, tables)
        shop_row = tables["shop_shop"].get(shop_no) or {}
        cost_str = shop_row.get("refresh_consume")
        if not has_csv_cost(save, cost_str):
            replies.append((4360, {
                "shop_no": shop_no,
                "goods": list(st.get("goods") or []),
                "pay_refresh_num": int(st.get("pay_refresh_num", 0)),
                "pay_refresh_time": int(st.get("pay_refresh_time", now)),
            }))
            return True
        cost_changed = _consume_csv_cost_mult(save, cost_str)
        st["goods"] = _roll_shop_goods(shop_no, tables)
        st["pay_refresh_num"] = int(st.get("pay_refresh_num", 0)) + 1
        st["pay_refresh_time"] = now
        save.save()
        replies.append((4360, {
            "shop_no": shop_no,
            "goods": list(st["goods"]),
            "pay_refresh_num": st["pay_refresh_num"],
            "pay_refresh_time": st["pay_refresh_time"],
        }))
        if cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4361:  # ShopSaveAutoBuyListReq -> 4368 ShopSaveAutoBuyListResp
        shop_no = int(req.get("shop_no", 10) or 10)
        st = _ensure_shop_state(router, shop_no, tables)
        goods = [int(x) for x in (req.get("goods") or [])]
        st["auto_buy_list"] = goods
        save.save()
        replies.append((4368, {"shop_no": shop_no, "goods": goods}))
        return True

    if pid == 4369:  # ShopSetAutoBuyReq -> 4370 ShopSetAutoBuyResp
        shop_no = int(req.get("shop_no", 10) or 10)
        auto_buy = bool(req.get("auto_buy", False))
        st = _ensure_shop_state(router, shop_no, tables)
        st["auto_buy"] = auto_buy
        save.save()
        replies.append((4370, {"auto_buy": auto_buy, "shop_no": shop_no}))
        return True

    if pid == 4372:  # AutoBuyRecordReq -> 4373 AutoBuyRecordResp
        shop_no = int(req.get("shop_no", 10) or 10)
        st = _ensure_shop_state(router, shop_no, tables)
        replies.append((4373, {"shop_no": shop_no, "record": list(st.get("records") or [])}))
        return True

    return False

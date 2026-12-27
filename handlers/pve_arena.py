# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/handlers/pve_arena.py
# PvE (Risk), Arena, Instance, and WorldBoss packet handlers for QYFHL Offline Server

from __future__ import annotations

import copy
import csv
import gzip
import io
import random
import time
from collections import defaultdict
from typing import Any

from config_loader import unpack_pack_config


_CSV_CACHE: dict[tuple[int, str], dict[str, Any]] = {}


def _safe_int(val: Any, default: int = 0) -> int:
    if val is None:
        return default
    s = str(val).strip()
    if not s:
        return default
    if s.lstrip("-").isdigit():
        return int(s)
    try:
        return int(float(s))
    except (ValueError, TypeError):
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
        # Row 1 in Pack_Config CSVs is the column type header ('id', 'number', 'string', 'unknown', ...)
        if idx == 1 and r[0].strip().lower() in ("id", "unknown", "number", "string"):
            continue
        data_rows.append(r)
    return hdr, data_rows


def _rows_to_dict(chunks: list[bytes] | None, key_col: str = "id") -> dict[int, dict[str, str]]:
    hdr, data_rows = _parse_csv_rows(chunks)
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


def _rows_to_list(chunks: list[bytes] | None) -> list[dict[str, str]]:
    hdr, data_rows = _parse_csv_rows(chunks)
    if not hdr:
        return []
    out: list[dict[str, str]] = []
    for r in data_rows:
        if not any(cell.strip() for cell in r):
            continue
        out.append({hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))})
    return out


def _get_tables(router: Any) -> dict[str, Any]:
    cfg = router.cfg
    cache_key = (id(cfg), str(getattr(cfg, "pack_path", "")))
    cached = _CSV_CACHE.get(cache_key)
    if cached is not None:
        return cached

    pack_path = getattr(cfg, "pack_path", None)
    raw_tables = unpack_pack_config(pack_path) if pack_path and pack_path.exists() else {}

    gv_rows = _rows_to_list(raw_tables.get("General_GlobalVariables"))
    global_vars: dict[str, str] = {}
    for r in gv_rows:
        k = (r.get("key") or "").strip()
        if k:
            global_vars[k] = (r.get("param") or "").strip()

    arena_rewards_by_group: dict[int, list[dict[str, str]]] = defaultdict(list)
    for r in _rows_to_list(raw_tables.get("Arena_Reward")):
        gid = _safe_int(r.get("group_id"), 0)
        if gid > 0:
            arena_rewards_by_group[gid].append(r)

    instances = _rows_to_dict(raw_tables.get("Instance_Instance"), "id")
    instances_by_type: dict[int, list[int]] = defaultdict(list)
    for iid, row in sorted(instances.items()):
        t = _safe_int(row.get("type"), 0)
        if t > 0:
            instances_by_type[t].append(iid)

    wb_awards = _rows_to_dict(raw_tables.get("WorldBoss_WorldBoss_award"), "id")
    wb_awards_by_boss: dict[int, list[dict[str, str]]] = defaultdict(list)
    for _, row in sorted(wb_awards.items()):
        bid = _safe_int(row.get("bossid"), 0)
        if bid > 0:
            wb_awards_by_boss[bid].append(row)

    tables = {
        "adventure_venture": _rows_to_dict(raw_tables.get("Adventure_venture"), "id"),
        "adventure_reward": _rows_to_dict(raw_tables.get("Adventure_reward"), "id"),
        "arena_participation": _rows_to_list(raw_tables.get("Arena_Participation")),
        "arena_rewards_by_group": dict(arena_rewards_by_group),
        "arena_ranking": _rows_to_list(raw_tables.get("Arena_Ranking")),
        "instances": instances,
        "instances_by_type": dict(instances_by_type),
        "world_boss": _rows_to_dict(raw_tables.get("WorldBoss_WorldBoss"), "id"),
        "wb_awards": wb_awards,
        "wb_awards_by_boss": dict(wb_awards_by_boss),
        "lineup_examples": _rows_to_dict(raw_tables.get("Monster_LineupExamples"), "id"),
        "monster_instances": _rows_to_dict(raw_tables.get("Monster_MonsterInstances"), "id"),
        "role_instances": _rows_to_dict(raw_tables.get("Monster_RoleInstances"), "id"),
        "global_vars": global_vars,
    }
    _CSV_CACHE[cache_key] = tables
    return tables


def _parse_csv_items(raw_str: str | None, mult: int = 1) -> list[tuple[int, int, int]]:
    items: list[tuple[int, int, int]] = []
    if not raw_str or str(raw_str).strip() in ("", "0"):
        return items
    m = max(1, int(mult))
    for part in str(raw_str).split("#"):
        seg = part.strip().split(":")
        if len(seg) < 3:
            continue
        if seg[0].lstrip("-").isdigit() and seg[1].lstrip("-").isdigit() and seg[2].lstrip("-").isdigit():
            pt, no, cnt = int(seg[0]), int(seg[1]), int(seg[2]) * m
            if cnt > 0:
                items.append((pt, no, cnt))
    return items


def has_csv_cost(save: Any, cost_str: str | None, mult: int = 1) -> bool:
    if save.is_free_cost() or not cost_str or str(cost_str).strip() in ("", "0"):
        return True
    required: dict[tuple[int, int], int] = defaultdict(int)
    for pt, no, cnt in _parse_csv_items(cost_str, mult=mult):
        required[(pt, no)] += cnt
    if not required:
        return True
    owned: dict[tuple[int, int], int] = defaultdict(int)
    for p in save.data.get("props", []):
        owned[(int(p.get("type", 0)), int(p.get("no", 0)))] += int(p.get("num", 0))
    return all(owned[k] >= amt for k, amt in required.items())


def _grant_csv_items(save: Any, raw_str: str | None, mult: int = 1) -> list[dict[str, Any]]:
    granted: list[dict[str, Any]] = []
    for pt, no, amt in _parse_csv_items(raw_str, mult=mult):
        save.add_prop(pt, no, amt)
        granted.append({"type": pt, "no": no, "num": amt})
    return granted


def _merge_awards(awards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[int, int], int] = {}
    order: list[tuple[int, int]] = []
    for a in awards:
        key = (int(a.get("type", 0)), int(a.get("no", 0)))
        num = int(a.get("num", 0))
        if num <= 0:
            continue
        if key not in merged:
            merged[key] = 0
            order.append(key)
        merged[key] += num
    return [{"type": pt, "no": no, "num": merged[(pt, no)]} for pt, no in order]


def _build_enemy_preset_from_lineup(
    tbl: dict[str, Any],
    lineup_id: int,
    name: str = "Enemy",
    lv: int = 50,
) -> dict[str, Any]:
    le = tbl["lineup_examples"].get(int(lineup_id)) or {}
    mi_map = tbl["monster_instances"]
    heroes: list[dict[str, Any]] = []
    max_lv = max(1, int(lv))
    for part in str(le.get("lineup") or "").split("#"):
        part = part.strip()
        if ":" not in part:
            continue
        mid_s, pos_s = part.split(":", 1)
        if not mid_s.isdigit() or not pos_s.isdigit():
            continue
        mid = int(mid_s)
        pos = int(pos_s)
        mi = mi_map.get(mid) or {}
        hno = _safe_int(mi.get("hero"), 451405)
        hlv = max(1, _safe_int(mi.get("level"), lv))
        max_lv = max(max_lv, hlv)
        heroes.append({"pos": pos, "no": hno, "lv": hlv})
    if not heroes:
        heroes.append({"pos": 5, "no": 451405, "lv": max_lv})
    return {
        "name": name or str(le.get("explain") or "Enemy"),
        "lv": max_lv,
        "heroes": heroes,
        "beasts": [],
        "stratagems": [],
    }


def _run_battle(
    router: Any,
    enemy_preset: dict[str, Any],
    battle_type: int,
    is_pvp: bool,
    max_rounds: int = 15,
) -> tuple[dict[str, Any], dict[str, Any]]:
    sim_data = copy.copy(router.save.data)
    sim_data["enemy_preset"] = enemy_preset
    br = router.engine.simulate(sim_data, max_rounds=max(1, int(max_rounds or 15)))
    summary = br.pop("_summary", {})
    br["type"] = int(battle_type)
    br["is_pvp"] = bool(is_pvp)
    return br, summary


# ========================== RISK (CHINH CHIEN) ==========================

def _ensure_risk(save: Any) -> dict[str, Any]:
    now_sec = int(time.time())
    r = save.data.setdefault("risk", {})
    r.setdefault("risk_no", 500)
    r.setdefault("chapter", 50)
    r.setdefault("receive_pass_award_nos", [])
    r.setdefault("fast_fight_count", 0)
    r.setdefault("accumulate_begin_time", now_sec)
    r.setdefault("online_awards_no", 0)
    r.setdefault("station_boss_no", 50)
    r.setdefault("guide_pass_nos", [])
    return r


def _build_risk_info_resp(risk: dict[str, Any]) -> dict[str, Any]:
    now_sec = int(time.time())
    begin_t = int(risk.get("accumulate_begin_time") or now_sec)
    return {
        "risk_no": int(risk.get("risk_no", 1)),
        "chapter": int(risk.get("chapter", 1)),
        "receive_pass_award_nos": [int(x) for x in risk.get("receive_pass_award_nos", [])],
        "fast_fight_count": int(risk.get("fast_fight_count", 0)),
        "accumulate_begin_time": begin_t,
        "online_seconds": max(0, now_sec - begin_t),
        "online_awards_no": int(risk.get("online_awards_no", 0)),
        "station_boss_no": int(risk.get("station_boss_no", 0)),
    }


# ========================== ARENA (VO DAI) ==========================

def _ensure_arena(save: Any, tbl: dict[str, Any]) -> dict[str, Any]:
    gv = tbl["global_vars"]
    init_free = _safe_int(gv.get("arena_battle_free"), 3)
    init_score = _safe_int(gv.get("arena_initial_score"), 1000)
    robot_ids = [int(x) for x in str(gv.get("arena_robot_id") or "").split("#") if x.strip().isdigit()]
    if not robot_ids:
        robot_ids = sorted(tbl["role_instances"].keys())[:10] or [10001]
    ar = save.data.setdefault("arena", {})
    ar.setdefault("free_times", init_free)
    ar.setdefault("self_rank", 100)
    ar.setdefault("self_score", init_score)
    ar.setdefault("sub_no", 0)
    ar.setdefault("pre_sub_no", 0)
    ar.setdefault("daily_key_amount", 0)
    ar.setdefault("opened_list", [])
    if "locked_list" not in ar:
        groups = sorted(tbl["arena_rewards_by_group"].keys())
        ar["locked_list"] = [groups[0]] if groups else [1001]
    if not ar.get("opponents"):
        ar["opponents"] = robot_ids[:5]
    ar.setdefault("battle_logs", [])
    ar.setdefault("battle_records", [])
    return ar


def _build_opponent_proto(tbl: dict[str, Any], rid: int, self_score: int) -> dict[str, Any]:
    ri = tbl["role_instances"].get(int(rid)) or {}
    lineup_id = _safe_int(ri.get("lineup"), 110001)
    le = tbl["lineup_examples"].get(lineup_id) or {}
    mi_map = tbl["monster_instances"]
    lineup_info: list[dict[str, int]] = []
    for part in str(le.get("lineup") or "").split("#"):
        if ":" not in part:
            continue
        mid_s, pos_s = part.split(":", 1)
        if not mid_s.isdigit() or not pos_s.isdigit():
            continue
        mi = mi_map.get(int(mid_s)) or {}
        lineup_info.append({
            "pos": int(pos_s),
            "hero_no": _safe_int(mi.get("hero"), 451405),
            "hero_lv": max(1, _safe_int(mi.get("level"), _safe_int(ri.get("lv"), 21))),
        })
    return {
        "role_id": int(rid),
        "wear_dress_map": {},
        "nick_name": str(ri.get("name") or f"ArenaBot#{rid}"),
        "score": max(500, int(self_score) + ((int(rid) % 7) - 3) * 15),
        "ce": max(10000, _safe_int(ri.get("fc"), 65512)),
        "arena_line_up_info": lineup_info,
        "sex": _safe_int(ri.get("gender"), 0),
        "scroll_grade": 1,
        "scroll_lv": 1,
    }


def _pick_arena_participation_reward(tbl: dict[str, Any], won: bool) -> str:
    target_success = "1" if won else "0"
    pool = [r for r in tbl["arena_participation"] if str(r.get("success", "")).strip() == target_success]
    if not pool:
        pool = tbl["arena_participation"]
    if not pool:
        return "1:100001:100000" if won else "1:100001:50000"
    weights = [max(1, _safe_int(r.get("weight"), 1)) for r in pool]
    chosen = random.choices(pool, weights=weights, k=1)[0]
    return str(chosen.get("reward") or "")


def _build_self_role_info(save: Any) -> dict[str, Any]:
    prof = save.data.get("profile", {})
    return {
        "role_id": int(prof.get("id", 900000001)),
        "wear_dress_map": {},
        "nick_name": str(prof.get("nick_name", "KunOffline")),
        "legion_name": "",
        "sex": int(prof.get("sex", 1)),
        "level": int(prof.get("lv", 200)),
        "server_no": int(prof.get("main_server_no", 1)),
        "ce": int(prof.get("max_ce", 100000)),
        "skin_no": int(prof.get("skin_no", 290001)),
        "legion_id": int(prof.get("legion_id", 0)),
        "official_id": 1,
        "scroll_grade": int((save.data.get("beasts") or {}).get("scroll_grade", 1)),
        "scroll_lv": int((save.data.get("beasts") or {}).get("scroll_lv", 1)),
        "area_code": int(prof.get("area_code", 1)),
    }


def _build_enemy_role_info(tbl: dict[str, Any], rid: int) -> dict[str, Any]:
    ri = tbl["role_instances"].get(int(rid)) or {}
    return {
        "role_id": int(rid),
        "wear_dress_map": {},
        "nick_name": str(ri.get("name") or f"ArenaBot#{rid}"),
        "legion_name": "",
        "sex": _safe_int(ri.get("gender"), 0),
        "level": max(1, _safe_int(ri.get("lv"), 21)),
        "server_no": 1,
        "ce": max(10000, _safe_int(ri.get("fc"), 65512)),
        "skin_no": 0,
        "legion_id": 0,
        "official_id": 0,
        "scroll_grade": 1,
        "scroll_lv": 1,
        "area_code": 1,
    }


# ========================== INSTANCE (PHO BAN) ==========================

def _ensure_instances(save: Any, tbl: dict[str, Any]) -> dict[str, Any]:
    free_default = _safe_int(tbl["global_vars"].get("challenge_free_time"), 2)
    inst_state = save.data.setdefault("instances", {})
    by_type = inst_state.setdefault("by_type", {})
    all_types = sorted(tbl["instances_by_type"].keys()) or [1, 2, 3, 4]
    for t in all_types:
        entry = by_type.setdefault(
            str(t),
            {"type": t, "challenged_no": 0, "sweep_times": 0, "free_times": free_default},
        )
        entry.setdefault("type", t)
        entry.setdefault("challenged_no", 0)
        entry.setdefault("sweep_times", 0)
        entry.setdefault("free_times", free_default)
    return by_type


# ========================== WORLD BOSS ==========================

def _ensure_world_boss(save: Any, tbl: dict[str, Any]) -> dict[str, Any]:
    free_default = _safe_int(tbl["global_vars"].get("world_boss_free_num"), 3)
    wb = save.data.setdefault("world_boss", {})
    default_bid = min(tbl["world_boss"].keys()) if tbl["world_boss"] else 1
    wb.setdefault("boss_id", default_bid)
    if int(wb["boss_id"]) not in tbl["world_boss"] and tbl["world_boss"]:
        wb["boss_id"] = default_bid
    wb.setdefault("remain_count", free_default)
    wb.setdefault("buy_count", 0)
    wb.setdefault("today_max_hurt", 0)
    wb.setdefault("total_hurt", 0)
    wb.setdefault("last_hurt", 0)
    wb.setdefault("receive_server_hurt_award_nos", [])
    return wb


# ========================== MAIN HANDLER ==========================

def handle_pve_arena(
    router: Any,
    pid: int,
    req: dict[str, Any],
    replies: list[tuple[int, dict[str, Any]]],
) -> bool:
    save = router.save
    tbl = _get_tables(router)
    gv = tbl["global_vars"]
    now_sec = int(time.time())

    # ---------- A. RISK (CHINH CHIEN) ----------
    if pid == 4097:  # GetRiskInfoReq -> GetRiskInfoResp (4098)
        risk = _ensure_risk(save)
        replies.append((4098, _build_risk_info_resp(risk)))
        return True

    if pid == 4099:  # FastFightReq -> FastFightResp (4100)
        risk = _ensure_risk(save)
        cur_cnt = int(risk.get("fast_fight_count", 0))
        free_num = _safe_int(gv.get("fast_fight_free_num"), 1)
        cost_changed = False
        if cur_cnt >= free_num:
            steps = [s.strip() for s in str(gv.get("fast_fight_need_gold") or "1:100002:50").split("#") if s.strip()]
            paid_idx = min(max(0, cur_cnt - free_num), len(steps) - 1) if steps else 0
            step_cost = steps[paid_idx] if steps else "1:100002:50"
            if not has_csv_cost(save, step_cost):
                replies.append((4100, {"awards": [], "fast_fight_count": cur_cnt}))
                return True
            cost_changed = bool(save.consume_csv_cost(step_cost))

        stage_id = int(risk.get("risk_no", 1))
        stage = tbl["adventure_venture"].get(stage_id) or {}
        # 2-hour fast fight (120 base output ticks)
        awards = _merge_awards(_grant_csv_items(save, stage.get("output_resources"), mult=120))
        risk["fast_fight_count"] = cur_cnt + 1
        save.save()
        replies.append((4100, {"awards": awards, "fast_fight_count": risk["fast_fight_count"]}))
        if awards or cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4101:  # ReceiveOnHoopRewardsReq -> ReceiveOnHoopRewardsResp (4102)
        risk = _ensure_risk(save)
        begin_t = int(risk.get("accumulate_begin_time") or now_sec)
        elapsed = min(43200, max(60, now_sec - begin_t))
        ticks = max(1, elapsed // 60)
        stage = tbl["adventure_venture"].get(int(risk.get("risk_no", 1))) or {}
        awards = _merge_awards(_grant_csv_items(save, stage.get("output_resources"), mult=ticks))
        risk["accumulate_begin_time"] = now_sec
        save.save()
        replies.append((4102, {"awards": awards, "accumulate_begin_time": now_sec}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4119:  # GetOnHoopRewardsReq -> GetOnHoopRewardsResp (4120)
        risk = _ensure_risk(save)
        begin_t = int(risk.get("accumulate_begin_time") or now_sec)
        elapsed = min(43200, max(60, now_sec - begin_t))
        ticks = max(1, elapsed // 60)
        stage = tbl["adventure_venture"].get(int(risk.get("risk_no", 1))) or {}
        preview = [
            {"type": pt, "no": no, "num": amt}
            for pt, no, amt in _parse_csv_items(stage.get("output_resources"), mult=ticks)
        ]
        replies.append((4120, {"awards": _merge_awards(preview), "accumulate_begin_time": begin_t}))
        return True

    if pid == 4103:  # RiskChallengeReq -> RiskChallengeResp (4104)
        risk = _ensure_risk(save)
        req_no = int(req.get("no", 0) or risk.get("risk_no", 1))
        is_hide = bool(req.get("is_hide", False))
        av_map = tbl["adventure_venture"]
        if req_no not in av_map and av_map:
            req_no = min(max(av_map.keys()), max(min(av_map.keys()), req_no))
        stage = av_map.get(req_no) or {}
        lineup_id = _safe_int(stage.get("lineup_id"), 10001)
        need_lv = max(1, _safe_int(stage.get("need_lv"), 1))
        max_rounds = max(1, _safe_int(stage.get("max_round"), 15))
        enemy_preset = _build_enemy_preset_from_lineup(
            tbl, lineup_id, name=f"Stage {stage.get('name', req_no)}", lv=need_lv
        )
        br, _ = _run_battle(router, enemy_preset, battle_type=10001, is_pvp=False, max_rounds=max_rounds)

        awards: list[dict[str, Any]] = []
        if int(br.get("win_side", 0)) == 0:
            cur_no = int(risk.get("risk_no", 1))
            nxt_raw = _safe_int(stage.get("next_id"), req_no)
            if nxt_raw in av_map:
                new_risk_no = max(cur_no, nxt_raw)
            else:
                new_risk_no = max(cur_no, req_no)
            # Clamp within valid Adventure_venture keys when table is loaded
            if av_map and new_risk_no not in av_map:
                new_risk_no = max(av_map.keys())
            risk["risk_no"] = new_risk_no
            nxt_stage = av_map.get(new_risk_no) or stage
            chap = _safe_int(nxt_stage.get("chapter"), int(risk.get("chapter", 1)))
            if chap > 0:
                risk["chapter"] = max(int(risk.get("chapter", 1)), chap)
            awards = _merge_awards(_grant_csv_items(save, stage.get("output_resources"), mult=1))
            save.save()

        replies.append((4104, {
            "no": req_no,
            "battle_result": br,
            "awards": awards,
            "is_hide": is_hide,
        }))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4113:  # RiskReceivePassAwardReq -> RiskReceivePassAwardResp (4114)
        risk = _ensure_risk(save)
        no = int(req.get("no", 0))
        claimed = [int(x) for x in risk.get("receive_pass_award_nos", [])]
        row = tbl["adventure_reward"].get(no)
        awards: list[dict[str, Any]] = []
        if row and no not in claimed:
            pass_req = _safe_int(row.get("pass"), 0)
            if int(risk.get("risk_no", 1)) >= pass_req:
                claimed.append(no)
                risk["receive_pass_award_nos"] = claimed
                awards = _merge_awards(_grant_csv_items(save, row.get("award")))
                save.save()
        replies.append((4114, {"no": no, "awards": awards}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4131:  # RiskOneKeyReceivePassAwardReq -> RiskOneKeyReceivePassAwardResp (4132)
        risk = _ensure_risk(save)
        req_noes = [int(x) for x in (req.get("noes") or []) if int(x) > 0]
        cur_risk = int(risk.get("risk_no", 1))
        claimed = [int(x) for x in risk.get("receive_pass_award_nos", [])]
        claimed_set = set(claimed)
        candidates = req_noes if req_noes else sorted(tbl["adventure_reward"].keys())
        all_awards: list[dict[str, Any]] = []
        for aid in candidates:
            if aid in claimed_set:
                continue
            row = tbl["adventure_reward"].get(aid)
            if not row:
                continue
            if cur_risk >= _safe_int(row.get("pass"), 0):
                claimed.append(aid)
                claimed_set.add(aid)
                all_awards.extend(_grant_csv_items(save, row.get("award")))
        awards = _merge_awards(all_awards)
        risk["receive_pass_award_nos"] = claimed
        if awards:
            save.save()
        replies.append((4132, {"receive_pass_award_nos": claimed, "awards": awards}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4115:  # RiskEnterChapterReq -> RiskEnterChapterResp (4116)
        risk = _ensure_risk(save)
        cur_chap = int(risk.get("chapter", 1))
        stage = tbl["adventure_venture"].get(int(risk.get("risk_no", 1))) or {}
        nxt_chap = _safe_int(stage.get("chapter"), cur_chap)
        risk["chapter"] = max(cur_chap + 1 if nxt_chap <= cur_chap else nxt_chap, 1)
        save.save()
        replies.append((4116, {"chapter": int(risk["chapter"])}))
        return True

    if pid == 4133:  # RiskGuidePassReq -> RiskGuidePassResp (4134)
        risk = _ensure_risk(save)
        no = int(req.get("no", 0) or risk.get("risk_no", 1))
        claimed = [int(x) for x in risk.get("guide_pass_nos", [])]
        awards: list[dict[str, Any]] = []
        if no not in claimed:
            stage = tbl["adventure_venture"].get(no) or {}
            claimed.append(no)
            risk["guide_pass_nos"] = claimed
            awards = _merge_awards(_grant_csv_items(save, stage.get("output_resources")))
            save.save()
        replies.append((4134, {"no": no, "awards": awards}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 4117:  # ReceiveOnlineAwardReq -> ReceiveOnlineAwardResp (4118)
        risk = _ensure_risk(save)
        next_no = int(risk.get("online_awards_no", 0)) + 1
        risk["online_awards_no"] = next_no
        stage = tbl["adventure_venture"].get(int(risk.get("risk_no", 1))) or {}
        awards = _merge_awards(_grant_csv_items(save, stage.get("output_resources") or "1:100001:50000"))
        save.save()
        replies.append((4118, {"online_awards_no": next_no, "awards": awards}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    # ---------- B. ARENA (VO DAI) ----------
    if pid == 8961:  # GetArenaDataReq -> GetArenaDataResp (8962)
        ar = _ensure_arena(save, tbl)
        opp_list = [_build_opponent_proto(tbl, rid, int(ar["self_score"])) for rid in ar.get("opponents", [])[:5]]
        replies.append((8962, {
            "free_times": int(ar.get("free_times", 0)),
            "self_rank": int(ar.get("self_rank", 100)),
            "self_score": int(ar.get("self_score", 1000)),
            "can_skip_battle": 1,
            "opponent_list": opp_list,
            "like_page_already_show": False,
            "sub_no": int(ar.get("sub_no", 0)),
            "pre_sub_no": int(ar.get("pre_sub_no", 0)),
            "daily_key_amount": int(ar.get("daily_key_amount", 0)),
            "end_time": now_sec + 86400,
        }))
        return True

    if pid == 8963:  # RefreshOpponentReq -> RefreshOpponentResp (8964)
        ar = _ensure_arena(save, tbl)
        robot_ids = [int(x) for x in str(gv.get("arena_robot_id") or "").split("#") if x.strip().isdigit()]
        pool = robot_ids or sorted(tbl["role_instances"].keys()) or [10001]
        k = min(len(pool), 4)
        picked = random.sample(pool, k)
        ar["opponents"] = picked
        save.save()
        opp_list = [_build_opponent_proto(tbl, rid, int(ar["self_score"])) for rid in picked]
        replies.append((8964, {"opponent_list": opp_list}))
        return True

    if pid == 8965:  # GetArenaBoxDataReq -> GetArenaBoxDataResp (8966)
        ar = _ensure_arena(save, tbl)
        replies.append((8966, {
            "opened_list": [int(x) for x in ar.get("opened_list", [])],
            "locked_list": [int(x) for x in ar.get("locked_list", [])],
        }))
        return True

    if pid == 8967:  # OpenArenaBoxReq -> OpenArenaBoxResp (8968)
        ar = _ensure_arena(save, tbl)
        locked = [int(x) for x in ar.get("locked_list", [])]
        if not locked:
            replies.append((8968, {"opened_id": 0}))
            return True
        key_need = max(1, _safe_int(gv.get("arena_key_open"), 10))
        key_item = str(gv.get("arena_key") or "2:110018:1").strip()
        parts = key_item.split(":")
        if len(parts) >= 3:
            key_cost = f"{parts[0]}:{parts[1]}:{max(1, _safe_int(parts[2], 1)) * key_need}"
        else:
            key_cost = f"2:110018:{key_need}"
        if not has_csv_cost(save, key_cost):
            replies.append((8968, {"opened_id": 0}))
            return True

        cost_changed = bool(save.consume_csv_cost(key_cost))
        box_group = locked.pop(0)
        opened = [int(x) for x in ar.get("opened_list", [])]
        if box_group not in opened:
            opened.append(box_group)
        ar["opened_list"] = opened

        # Refill next available Arena_Reward group_id if all locked are exhausted
        all_groups = sorted(tbl["arena_rewards_by_group"].keys())
        if not locked and all_groups:
            nxt_idx = (all_groups.index(box_group) + 1) % len(all_groups) if box_group in all_groups else 0
            locked.append(all_groups[nxt_idx])
        ar["locked_list"] = locked

        box_rows = tbl["arena_rewards_by_group"].get(box_group) or []
        awards: list[dict[str, Any]] = []
        if box_rows:
            chosen = random.choice(box_rows)
            awards.extend(_grant_csv_items(save, chosen.get("reward")))
            final_rows = [r for r in box_rows if str(r.get("final_reward", "0")).strip() == "1"]
            if final_rows and chosen not in final_rows:
                awards.extend(_grant_csv_items(save, final_rows[0].get("reward")))
        save.save()
        replies.append((8968, {"opened_id": box_group}))
        if awards or cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 8969:  # ArenaChallengeReq -> ArenaChallengeResp (8976)
        ar = _ensure_arena(save, tbl)
        opp_id = int(req.get("opponent_id", 0) or (ar["opponents"][0] if ar.get("opponents") else 10001))
        if opp_id not in tbl["role_instances"] and tbl["role_instances"]:
            opp_id = sorted(tbl["role_instances"].keys())[0]

        free_times = int(ar.get("free_times", 0))
        cost_changed = False
        if free_times > 0:
            ar["free_times"] = free_times - 1
        else:
            battle_item = str(gv.get("arena_battle_item") or "2:110005:1").strip()
            if not has_csv_cost(save, battle_item):
                replies.append((8976, {}))
                return True
            cost_changed = bool(save.consume_csv_cost(battle_item))

        ri = tbl["role_instances"].get(opp_id) or {}
        lineup_id = _safe_int(ri.get("lineup"), 110001)
        opp_name = str(ri.get("name") or f"ArenaBot#{opp_id}")
        opp_lv = max(1, _safe_int(ri.get("lv"), 21))
        enemy_preset = _build_enemy_preset_from_lineup(tbl, lineup_id, name=opp_name, lv=opp_lv)
        br, _ = _run_battle(router, enemy_preset, battle_type=10005, is_pvp=True, max_rounds=15)

        won = int(br.get("win_side", 0)) == 0
        before_score = int(ar.get("self_score", 1000))
        score_floor = _safe_int(gv.get("arena_score_floor"), 500)
        after_score = (before_score + 20) if won else max(score_floor, before_score - 10)
        target_before = max(score_floor, before_score + ((opp_id % 5) - 2) * 10)
        target_after = max(score_floor, target_before - 10) if won else (target_before + 15)

        ar["self_score"] = after_score
        if won:
            ar["self_rank"] = max(1, int(ar.get("self_rank", 100)) - 1)
            ar["daily_key_amount"] = int(ar.get("daily_key_amount", 0)) + 1

        rewards: list[dict[str, Any]] = []
        part_reward = _pick_arena_participation_reward(tbl, won)
        rewards.extend(_grant_csv_items(save, part_reward))
        if won:
            key_str = str(gv.get("arena_key") or "2:110018:1").strip()
            rewards.extend(_grant_csv_items(save, key_str))
        rewards = _merge_awards(rewards)

        logs = ar.setdefault("battle_logs", [])
        logs.append({
            "role_info": _build_self_role_info(save),
            "enemy_role_info": _build_enemy_role_info(tbl, opp_id),
            "challenge": 1,
            "win": 1 if won else 0,
            "video_id": int(br.get("id", 0)),
            "before_score": before_score,
            "after_score": after_score,
            "time": now_sec,
        })
        if len(logs) > 20:
            del logs[:-20]

        records = ar.setdefault("battle_records", [])
        records.append({
            "battle_record": br,
            "opponent_id": opp_id,
            "opponent_name": opp_name,
            "opponent_dress": {},
            "score_change": abs(after_score - before_score),
            "is_att": True,
        })
        if len(records) > 20:
            del records[:-20]

        save.save()
        replies.append((8976, {
            "resp": br,
            "rewards": rewards,
            "before_score": before_score,
            "after_score": after_score,
            "target_name": opp_name,
            "target_before_score": target_before,
            "target_after_score": target_after,
            "daily_key_amount": int(ar.get("daily_key_amount", 0)),
        }))
        if rewards or cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 8979:  # BuyChallengeItemReq -> BuyChallengeItemResp (8980)
        _ensure_arena(save, tbl)
        num = max(1, int(req.get("num", 1)))
        buy_cost = str(gv.get("arena_buy_item") or "1:100002:20").strip()
        if not has_csv_cost(save, buy_cost, mult=num):
            replies.append((8980, {"num": 0}))
            return True
        cost_changed = False
        if not save.is_free_cost():
            for pt, no, cnt in _parse_csv_items(buy_cost, mult=num):
                save.add_prop(pt, no, -cnt)
                cost_changed = True
        ticket_str = str(gv.get("arena_battle_item") or "2:110005:1").strip()
        granted = _grant_csv_items(save, ticket_str, mult=num)
        save.save()
        replies.append((8980, {"num": num}))
        if granted or cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 8981:  # GetArenaSimpleDataReq -> GetArenaSimpleDataResp (8982)
        ar = _ensure_arena(save, tbl)
        replies.append((8982, {
            "self_rank": int(ar.get("self_rank", 100)),
            "self_score": int(ar.get("self_score", 1000)),
        }))
        return True

    if pid == 8983:  # GetArenaBattleLogReq -> GetArenaBattleLogResp (8984)
        ar = _ensure_arena(save, tbl)
        role_id = int(req.get("role_id", 0) or save.data.get("profile", {}).get("id", 0))
        replies.append((8984, {
            "role_id": role_id,
            "battle_log_info": list(ar.get("battle_logs", [])),
        }))
        return True

    if pid == 8977:  # GetBattleRecordReq -> GetBattleRecordResp (8978)
        ar = _ensure_arena(save, tbl)
        replies.append((8978, {"resp": list(ar.get("battle_records", []))}))
        return True

    if pid == 8986:  # GetArenaChallengeInfoReq -> GetArenaChallengeInfoResp (8987)
        replies.append((8987, {}))
        return True

    # ---------- C. INSTANCE (PHO BAN) ----------
    if pid == 8193:  # InstanceInfoQueryReq -> InstanceInfoQueryResp (8194)
        by_type = _ensure_instances(save, tbl)
        info_list = [
            {
                "type": int(v["type"]),
                "challenged_no": int(v.get("challenged_no", 0)),
                "sweep_times": int(v.get("sweep_times", 0)),
                "free_times": int(v.get("free_times", 0)),
            }
            for _, v in sorted(by_type.items(), key=lambda kv: int(kv[0]))
        ]
        replies.append((8194, {"info_list": info_list}))
        return True

    if pid == 8195:  # InstanceChallengeReq -> InstanceChallengeResp (8196)
        by_type = _ensure_instances(save, tbl)
        no = int(req.get("no", 1))
        inst = tbl["instances"].get(no)
        if not inst and tbl["instances"]:
            no = min(tbl["instances"].keys())
            inst = tbl["instances"][no]
        inst = inst or {}
        itype = max(1, _safe_int(inst.get("type"), 1))
        entry = by_type.setdefault(str(itype), {"type": itype, "challenged_no": 0, "sweep_times": 0, "free_times": 2})

        team_id = _safe_int(inst.get("team_id"), 30001)
        lv_req = max(1, _safe_int(inst.get("lv_required"), 26))
        max_rounds = max(1, _safe_int(inst.get("max_round"), 20))
        enemy_preset = _build_enemy_preset_from_lineup(
            tbl, team_id, name=str(inst.get("name") or f"Instance#{no}"), lv=lv_req
        )
        br, _ = _run_battle(router, enemy_preset, battle_type=10002, is_pvp=False, max_rounds=max_rounds)

        awards: list[dict[str, Any]] = []
        if int(br.get("win_side", 0)) == 0:
            if no > int(entry.get("challenged_no", 0)):
                awards.extend(_grant_csv_items(save, inst.get("first_rewards")))
                entry["challenged_no"] = no
            awards.extend(_grant_csv_items(save, inst.get("rewards")))
            awards = _merge_awards(awards)
            save.save()

        replies.append((8196, {"no": no, "battle_result": br, "awards": awards}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 8197:  # InstanceSweepReq -> InstanceSweepResp (8198)
        by_type = _ensure_instances(save, tbl)
        no = int(req.get("no", 1))
        inst = tbl["instances"].get(no)
        if not inst:
            replies.append((8198, {"no": no, "sweep_times": 0, "awards": [], "free_times": 0}))
            return True
        itype = max(1, _safe_int(inst.get("type"), 1))
        entry = by_type.setdefault(str(itype), {"type": itype, "challenged_no": 0, "sweep_times": 0, "free_times": 2})

        free_t = int(entry.get("free_times", 0))
        cost_changed = False
        if free_t > 0:
            entry["free_times"] = free_t - 1
        else:
            coin_cost = str(inst.get("coin_cost") or "1:100002:50").strip()
            if not has_csv_cost(save, coin_cost):
                replies.append((8198, {
                    "no": no,
                    "sweep_times": int(entry.get("sweep_times", 0)),
                    "awards": [],
                    "free_times": free_t,
                }))
                return True
            cost_changed = bool(save.consume_csv_cost(coin_cost))

        entry["sweep_times"] = int(entry.get("sweep_times", 0)) + 1
        awards = _merge_awards(_grant_csv_items(save, inst.get("rewards")))
        save.save()
        replies.append((8198, {
            "no": no,
            "sweep_times": int(entry["sweep_times"]),
            "awards": awards,
            "free_times": int(entry["free_times"]),
        }))
        if awards or cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 8199:  # InstanceClickSweepReq -> InstanceClickSweepResp (8200)
        by_type = _ensure_instances(save, tbl)
        butler = int(req.get("butler", 0))
        params = req.get("sweep_params") or []
        all_awards: list[dict[str, Any]] = []
        cost_changed = False
        for sp in params:
            itype = int(sp.get("type", 0))
            cnt = max(0, int(sp.get("count", 0)))
            if itype <= 0 or cnt <= 0:
                continue
            entry = by_type.get(str(itype))
            if not entry:
                continue
            type_ids = tbl["instances_by_type"].get(itype) or []
            if not type_ids:
                continue
            target_no = int(entry.get("challenged_no", 0))
            if target_no not in tbl["instances"]:
                target_no = type_ids[0]
            inst = tbl["instances"].get(target_no) or {}
            coin_cost = str(inst.get("coin_cost") or "1:100002:50").strip()
            for _ in range(cnt):
                free_t = int(entry.get("free_times", 0))
                if free_t > 0:
                    entry["free_times"] = free_t - 1
                else:
                    if not has_csv_cost(save, coin_cost):
                        break
                    if save.consume_csv_cost(coin_cost):
                        cost_changed = True
                entry["sweep_times"] = int(entry.get("sweep_times", 0)) + 1
                all_awards.extend(_grant_csv_items(save, inst.get("rewards")))

        awards = _merge_awards(all_awards)
        if awards or cost_changed:
            save.save()
        sweep_map = {int(v["type"]): int(v.get("sweep_times", 0)) for v in by_type.values()}
        free_map = {int(v["type"]): int(v.get("free_times", 0)) for v in by_type.values()}
        replies.append((8200, {
            "sweep_times": sweep_map,
            "awards": awards,
            "free_times": free_map,
            "butler": butler,
        }))
        if awards or cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    # ---------- D. WORLD BOSS ----------
    if pid == 20481:  # WorldBossInfoReq -> WorldBossInfoResp (20482)
        wb = _ensure_world_boss(save, tbl)
        boss_id = int(wb.get("boss_id", 1))
        cond_map = {
            _safe_int(r.get("id"), 0): max(0, _safe_int(r.get("damage"), 0))
            for r in tbl["wb_awards_by_boss"].get(boss_id, [])
            if _safe_int(r.get("id"), 0) > 0
        }
        replies.append((20482, {
            "boss_id": boss_id,
            "begin_time": now_sec - 3600,
            "end_time": now_sec + 82800,
            "remain_count": int(wb.get("remain_count", 0)),
            "buy_count": int(wb.get("buy_count", 0)),
            "today_max_hurt": int(wb.get("today_max_hurt", 0)),
            "receive_server_hurt_award_nos": [int(x) for x in wb.get("receive_server_hurt_award_nos", [])],
            "server_hurt_award_condition": cond_map,
            "last_hurt": int(wb.get("last_hurt", 0)),
        }))
        return True

    if pid == 20483:  # WorldBossChallengeReq -> WorldBossChallengeResp (20484)
        wb = _ensure_world_boss(save, tbl)
        butler = int(req.get("butler", 0))
        boss_id = int(wb.get("boss_id", 1))
        wb_row = tbl["world_boss"].get(boss_id) or {}
        formation_id = _safe_int(wb_row.get("Formation_id"), 71001)
        boss_name = str(wb_row.get("BossName") or f"WorldBoss#{boss_id}")

        remain = int(wb.get("remain_count", 0))
        if remain > 0:
            wb["remain_count"] = remain - 1

        enemy_preset = _build_enemy_preset_from_lineup(tbl, formation_id, name=boss_name, lv=380)
        br, _ = _run_battle(router, enemy_preset, battle_type=10074, is_pvp=False, max_rounds=15)

        dmg = max(0, int((br.get("statistics_proto") or {}).get("challenger_hurt", 0)))
        wb["last_hurt"] = dmg
        wb["today_max_hurt"] = max(int(wb.get("today_max_hurt", 0)), dmg)
        wb["total_hurt"] = int(wb.get("total_hurt", 0)) + dmg

        tier_rows = sorted(
            tbl["wb_awards_by_boss"].get(boss_id, []),
            key=lambda r: _safe_int(r.get("damage"), 0),
        )
        matched = [r for r in tier_rows if dmg >= _safe_int(r.get("damage"), 0)]
        raw_awards: list[dict[str, Any]] = []
        if matched:
            raw_awards.extend(_grant_csv_items(save, matched[-1].get("award")))
        elif tier_rows:
            raw_awards.extend(_grant_csv_items(save, tier_rows[0].get("award")))
        awards = _merge_awards(raw_awards)
        save.save()

        replies.append((20484, {
            "battle_result": br,
            "awards": awards,
            "remain_count": int(wb.get("remain_count", 0)),
            "max_hurt": int(wb.get("today_max_hurt", 0)),
            "total_hurt": int(wb.get("total_hurt", 0)),
            "butler": butler,
        }))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 20485:  # WorldBossReceiveHurtAwardReq -> WorldBossReceiveHurtAwardResp (20486)
        wb = _ensure_world_boss(save, tbl)
        no = int(req.get("no", 0))
        claimed = [int(x) for x in wb.get("receive_server_hurt_award_nos", [])]
        row = tbl["wb_awards"].get(no)
        awards: list[dict[str, Any]] = []
        if row and no not in claimed:
            claimed.append(no)
            wb["receive_server_hurt_award_nos"] = claimed
            awards = _merge_awards(_grant_csv_items(save, row.get("award")))
            save.save()
        replies.append((20486, {"no": [no] if no > 0 else []}))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 20487:  # WorldBossBuyChallengeCountReq -> WorldBossBuyChallengeCountResp (20488)
        wb = _ensure_world_boss(save, tbl)
        cur_buy = int(wb.get("buy_count", 0))
        steps = [s.strip() for s in str(gv.get("world_boss_buy_cost") or "1:100002:200#1:100002:300").split("#") if s.strip()]
        step_cost = steps[min(cur_buy, len(steps) - 1)] if steps else "1:100002:200"
        if not has_csv_cost(save, step_cost):
            replies.append((20488, {
                "remain_count": int(wb.get("remain_count", 0)),
                "buy_count": cur_buy,
            }))
            return True
        cost_changed = bool(save.consume_csv_cost(step_cost))
        wb["buy_count"] = cur_buy + 1
        wb["remain_count"] = int(wb.get("remain_count", 0)) + 1
        save.save()
        replies.append((20488, {
            "remain_count": int(wb["remain_count"]),
            "buy_count": int(wb["buy_count"]),
        }))
        if cost_changed:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 20489:  # WorldBossSweepReq -> WorldBossSweepResp (20496)
        wb = _ensure_world_boss(save, tbl)
        butler = int(req.get("butler", 0))
        boss_id = int(wb.get("boss_id", 1))
        remain = int(wb.get("remain_count", 0))
        if remain > 0:
            wb["remain_count"] = remain - 1
        ref_hurt = max(int(wb.get("last_hurt", 0)), int(wb.get("today_max_hurt", 0)))
        tier_rows = sorted(
            tbl["wb_awards_by_boss"].get(boss_id, []),
            key=lambda r: _safe_int(r.get("damage"), 0),
        )
        matched = [r for r in tier_rows if ref_hurt >= _safe_int(r.get("damage"), 0)]
        raw_awards: list[dict[str, Any]] = []
        if matched:
            raw_awards.extend(_grant_csv_items(save, matched[-1].get("award")))
        elif tier_rows:
            raw_awards.extend(_grant_csv_items(save, tier_rows[0].get("award")))
        awards = _merge_awards(raw_awards)
        wb["total_hurt"] = int(wb.get("total_hurt", 0)) + ref_hurt
        save.save()
        replies.append((20496, {
            "awards": awards,
            "remain_count": int(wb.get("remain_count", 0)),
            "server_hurt": int(wb.get("total_hurt", 0)),
            "butler": butler,
        }))
        if awards:
            replies.append((514, save.build_all_props_resp()))
        return True

    if pid == 20497:  # WorldBossCommitReq -> WorldBossCommitResp (20498)
        wb = _ensure_world_boss(save, tbl)
        butler = int(req.get("butler", 0))
        replies.append((20498, {
            "awards": [],
            "remain_count": int(wb.get("remain_count", 0)),
            "max_hurt": int(wb.get("today_max_hurt", 0)),
            "last_hurt": int(wb.get("last_hurt", 0)),
            "butler": butler,
        }))
        return True

    return False

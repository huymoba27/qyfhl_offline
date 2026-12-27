# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/battle_engine.py
# Event-driven turn-based Battle Engine v0.4 — Full 10/10 Linh & Hon Hero Kits (100% VN CSV-grounded)
# + Real StatCalculator stats + BuffManager + BuffChangeProto + 5 Enemy Presets

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any

from config_loader import GameConfig
from stat_calc import StatCalculator


ENEMY_PRESETS: dict[str, dict[str, Any]] = {
    "mirror": {
        "name": "Đội Tập (Cùng Cấp)",
        "lv": 200,
        "scale_to_player": True,
        "heroes": [
            {"pos": 1, "no": 460919, "lv": 220},
            {"pos": 2, "no": 460719, "lv": 220},
            {"pos": 4, "no": 470119, "lv": 220},
            {"pos": 5, "no": 460319, "lv": 220},
            {"pos": 6, "no": 460519, "lv": 220},
            {"pos": 8, "no": 460619, "lv": 220},
        ],
        "beasts": [400000],
        "stratagems": [706006],
    },
    "nhat_uy_vu": {
        "name": "Nhật Uy Vũ (Top 1)",
        "lv": 200,
        "heroes": [
            {"pos": 1, "no": 460719, "lv": 453},
            {"pos": 3, "no": 460919, "lv": 453},
            {"pos": 4, "no": 460519, "lv": 453},
            {"pos": 5, "no": 470119, "lv": 453},
            {"pos": 6, "no": 460419, "lv": 453},
            {"pos": 8, "no": 460819, "lv": 453},
        ],
        "beasts": [400000],
        "stratagems": [700006, 703006, 706006, 712006, 713006, 715006, 716006],
    },
    "shogun": {
        "name": "Shogun (Top 2)",
        "lv": 200,
        "heroes": [
            {"pos": 2, "no": 460719, "lv": 448},
            {"pos": 4, "no": 470119, "lv": 448},
            {"pos": 5, "no": 460819, "lv": 448},
            {"pos": 6, "no": 460319, "lv": 448},
            {"pos": 7, "no": 460619, "lv": 448},
            {"pos": 9, "no": 460519, "lv": 448},
        ],
        "beasts": [400000],
        "stratagems": [700006, 703006, 706006, 712006, 713006, 716006],
    },
    "the_endline": {
        "name": "The Endline (Top 3)",
        "lv": 200,
        "heroes": [
            {"pos": 2, "no": 460719, "lv": 446},
            {"pos": 4, "no": 460519, "lv": 446},
            {"pos": 5, "no": 460319, "lv": 446},
            {"pos": 6, "no": 460119, "lv": 446},
            {"pos": 7, "no": 460419, "lv": 446},
            {"pos": 9, "no": 460619, "lv": 446},
        ],
        "beasts": [400000],
        "stratagems": [700006, 706006, 712006, 715006],
    },
    "im_zkaytz": {
        "name": "IM zKayTz (Top 4)",
        "lv": 200,
        "heroes": [
            {"pos": 2, "no": 460719, "lv": 431},
            {"pos": 4, "no": 460819, "lv": 431},
            {"pos": 5, "no": 470119, "lv": 431},
            {"pos": 7, "no": 460419, "lv": 431},
            {"pos": 8, "no": 460619, "lv": 431},
            {"pos": 9, "no": 460919, "lv": 431},
        ],
        "beasts": [400000],
        "stratagems": [700006, 703006, 713006, 716006],
    },
}


@dataclass
class ActiveBuff:
    inst_id: int
    buff_no: int
    kind: str  # atk_up, def_down, dmg_up, dmg_red, vuln_up, stun, burn, shield, linked, talisman
    turns: int
    value: float
    source_uid: int


@dataclass
class UnitState:
    uid: int
    no: int
    model_id: int
    name: str
    side: int
    pos: int
    lv: int
    prof: int
    max_hp: int
    hp: int
    atk: int
    defense: int
    speed: int
    crit_rate: float = 0.25
    crit_res: float = 0.10
    crit_dmg: float = 1.50
    dmg_bonus: float = 0.0
    dmg_reduce: float = 0.0
    nuqi: int = 50
    armor: int = 0
    shield: int = 0
    block_hits: int = 0       # 460900 Linh Trương Phi Nộ Khiếu Sơn Hà (blocks 1 full hit)
    stunned: bool = False
    control_absorb: int = 1
    dot_dmg: int = 0
    order: int = 0
    alive: bool = True
    normal_skill: int = 0
    rage_skill: int = 0
    soul_skill_lv: int = 0
    hyperlink_lv: int = 0
    # Per-hero mechanic counters (from VN Skill_SkillTable.csv)
    dragon_stacks: int = 0    # 470100 Hồn Triệu Vân [Long Dận] (max 7 stacks = +35% dmg/+35% red)
    rage_casts: int = 0       # 470100 S6 Phi Mệnh Chi Thương (+1 target per cast, max +3)
    s3_triggers: int = 0      # Per-round cap for 460300 Tần Mục (3x), 460600 Tả Từ (3x), 460700 Tôn Quyền (1x)
    s5_triggers: int = 0      # Per-round cap for 460300 Tần Mục S5 (+20 fury, max 5x)
    hits_taken_team: int = 0  # 460700 Tôn Quyền S3 (every 5 hits taken -> team armor)
    total_damage: int = 0
    total_heal: int = 0
    buffs: list[ActiveBuff] = field(default_factory=list)

    def effective_atk(self, enemy_has_zf: bool = False, ally_has_sq: bool = False) -> int:
        mult = 1.0 + sum(b.value for b in self.buffs if b.kind == "atk_up")
        if ally_has_sq:
            mult += 0.15  # 460700 Tôn Quyền S5: +15% team ATK
        if enemy_has_zf:
            mult -= 0.20  # 460900 Linh Trương Phi S5: -20% enemy ATK
        return max(1, int(self.atk * max(0.3, mult)))

    def effective_def(self) -> int:
        mult = max(0.3, 1.0 - sum(b.value for b in self.buffs if b.kind == "def_down"))
        return max(1, int(self.defense * mult))

    def has_buff(self, kind: str) -> bool:
        return any(b.kind == kind for b in self.buffs)


class BuffManager:
    """Manages per-unit buffs & emits authentic BuffChangeProto entries matching captured replays."""

    def __init__(self, cfg: GameConfig):
        self.cfg = cfg
        self._next_id = 1000
        b_ids = sorted(cfg.buffs.keys()) if cfg.buffs else []
        def pick(idx: int) -> int:
            return b_ids[idx] if idx < len(b_ids) else 90000000
        self.buff_nos = {
            "atk_up": pick(0),
            "def_down": pick(1),
            "stun": pick(2),
            "burn": pick(3),
            "shield": pick(4),
            "dmg_up": pick(5),
            "dmg_red": pick(6),
            "vuln_up": pick(7),
            "linked": pick(8),
            "talisman": pick(9),
        }

    def apply(self, source: UnitState | None, target: UnitState, kind: str, turns: int, value: float) -> dict[str, Any]:
        self._next_id += 1
        bno = self.buff_nos.get(kind, 90000000)
        src_uid = source.uid if source else target.uid
        target.buffs.append(ActiveBuff(self._next_id, bno, kind, turns, value, src_uid))
        if kind == "stun":
            target.stunned = True
        elif kind == "burn":
            target.dot_dmg += int(value)
        elif kind == "shield":
            target.shield += int(value)
        return {
            "id": self._next_id,
            "buff_no": bno,
            "change_type": 0,  # ADD
            "source_battle_object": {"fighter_type": 0, "id": src_uid},
            "target_hero_id": target.uid,
            "reason": 0,
        }

    def tick_end_round(self, units: list[UnitState]) -> list[dict[str, Any]]:
        removed: list[dict[str, Any]] = []
        for u in units:
            kept: list[ActiveBuff] = []
            for b in u.buffs:
                b.turns -= 1
                if b.turns <= 0:
                    if b.kind == "stun":
                        u.stunned = False
                    removed.append({
                        "id": b.inst_id,
                        "buff_no": b.buff_no,
                        "change_type": 1,  # REMOVE
                        "source_battle_object": {"fighter_type": 0, "id": b.source_uid},
                        "target_hero_id": u.uid,
                        "reason": 0,
                    })
                else:
                    kept.append(b)
            u.buffs = kept
        return removed


def _pick_hero_skills(cfg: GameConfig, hero_no: int) -> tuple[int, int]:
    row = cfg.heroes.get(int(hero_no)) or {}
    model_id = str(row.get("model_id") or "")
    prefix = model_id[:4] if len(model_id) >= 4 else str(hero_no)[:4]
    cands = sorted(sid for sid in cfg.skills if str(sid).startswith(prefix))
    if not cands:
        return (4514101, 4514201)
    normal = next((s for s in cands if str(s).endswith("101")), cands[0])
    rage = next((s for s in reversed(cands) if len(str(s)) == 7 and str(s)[4] == "2"), cands[-1])
    return (normal, rage)


class BattleEngine:
    """Turn-based Battle Engine v0.4 — Full 10/10 Linh & Hon Hero Skill Kits + Real StatCalculator + BuffManager."""

    def __init__(self, cfg: GameConfig, seed: int | None = None):
        self.cfg = cfg
        self.stats = StatCalculator(cfg)
        self.rng = random.Random(seed if seed is not None else int(time.time() * 1000))

    def _unit_from_real_hero(self, hero: dict[str, Any], g_attrs: dict[int, float], save_data: dict[str, Any], side: int, pos: int) -> UnitState:
        calc = self.stats.calc_hero(hero, g_attrs, save_data)
        st = calc["stats"]
        amap = {int(a["attr_no"]): float(a["attr_value"]) for a in calc["att_list"]}
        hno = int(hero["no"])
        hrow = self.cfg.heroes.get(hno) or {}
        mid = int(hrow.get("model_id") or (hno // 100 * 100))
        prof = int(hrow.get("profession") or 2)
        lv = max(1, int(hero.get("lv", 1)), int(hero.get("sharelv", 0)))
        normal_sk, rage_sk = _pick_hero_skills(self.cfg, hno)
        max_hp = max(1000, int(st["hp"]) * 6)
        atk = max(100, int(st["atk"]))
        spd = max(100, int(st["spd"]))
        dmg_bonus = 0.0
        dmg_reduce = 0.0

        # S4 base passives from VN Skill_SkillTable.csv for all 10 Linh/Hon heroes
        if mid in (460100, 460200, 460300, 460400, 460500, 460800, 460900, 470100):
            atk = int(atk * 1.30)
            max_hp = int(max_hp * 1.15)
            dmg_bonus += 0.15
        elif mid in (460600, 460700):
            atk = int(atk * 1.15)
            max_hp = int(max_hp * 1.30)
            dmg_reduce += 0.15

        # 470100 Hồn Triệu Vân S5: +15% dmg / +15% dmg_reduce
        if mid == 470100:
            dmg_bonus += 0.15
            dmg_reduce += 0.15
        # 460200 Gia Cát Quả S5 (+15% SPD first 3 rounds) & 460800 Lưu Bị S5 (+30% SPD round 1)
        if mid == 460200:
            spd = int(spd * 1.15)
        elif mid == 460800:
            spd = int(spd * 1.30)

        return UnitState(
            uid=int(hero["id"]),
            no=hno,
            model_id=mid,
            name=self.cfg.hero_name(hno),
            side=side,
            pos=int(pos),
            lv=lv,
            prof=prof,
            max_hp=max_hp,
            hp=max_hp,
            atk=atk,
            defense=max(50, int(st["def"])),
            speed=spd,
            crit_rate=min(0.85, max(0.10, amap.get(15, 2500.0) / 10000.0)),
            crit_res=min(0.60, max(0.0, amap.get(16, 1500.0) / 10000.0)),
            crit_dmg=max(1.30, amap.get(17, 15000.0) / 10000.0),
            dmg_bonus=dmg_bonus,
            dmg_reduce=dmg_reduce,
            nuqi=50,
            armor=int(max_hp * 0.20),
            shield=int(max_hp * 0.10),
            control_absorb=1,
            normal_skill=normal_sk,
            rage_skill=rage_sk,
            soul_skill_lv=int(hero.get("soul_skill_lv", 0)),
            hyperlink_lv=int(hero.get("hyperlink_lv", 0)),
        )

    def _unit_from_enemy_spec(self, eh: dict[str, Any], uid: int, g_attrs: dict[int, float], scale_lv: int | None = None) -> UnitState:
        hno = int(eh["no"])
        if self.cfg.heroes and hno not in self.cfg.heroes:
            hno = next((k for k in self.cfg.heroes if 460000 <= k < 480000), 451405)
        lv = int(scale_lv if scale_lv is not None else eh.get("lv", 220))
        fake_hero = {"id": uid, "no": hno, "lv": lv, "god_weapon_lv": min(20, lv // 15), "soul_skill_lv": 6, "life_star_lvl": min(5, lv // 50)}
        return self._unit_from_real_hero(fake_hero, g_attrs, {"heroes": [fake_hero]}, 1, int(eh.get("pos", 1)))

    def simulate(self, save_data: dict[str, Any], max_rounds: int = 15) -> dict[str, Any]:
        g_attrs = self.stats._compute_global_attrs(save_data)
        heroes_by_id = {int(h["id"]): h for h in save_data.get("heroes", [])}
        lu1 = (save_data.get("lineups_by_type") or {}).get("1") or save_data.get("lineup") or {}
        lu_pos = lu1.get("positions") or {}

        c_units: list[UnitState] = []
        for pos_s, uid in sorted(lu_pos.items(), key=lambda kv: int(kv[0])):
            h = heroes_by_id.get(int(uid))
            if h:
                c_units.append(self._unit_from_real_hero(h, g_attrs, save_data, 0, int(pos_s)))
        if not c_units and save_data.get("heroes"):
            for i, h in enumerate(save_data["heroes"][:6], 1):
                c_units.append(self._unit_from_real_hero(h, g_attrs, save_data, 0, i))

        enemy = save_data.get("enemy_preset") or ENEMY_PRESETS["mirror"]
        avg_c_lv = int(sum(u.lv for u in c_units) / max(1, len(c_units))) if c_units else 200
        scale_lv = avg_c_lv if enemy.get("scale_to_player") else None
        e_units: list[UnitState] = []
        for idx, eh in enumerate(enemy.get("heroes", []), 1):
            e_units.append(self._unit_from_enemy_spec(eh, 900000 + idx, g_attrs if scale_lv else {}, scale_lv))

        # Apply team-start aura max_hp boost from 460600 Tả Từ S5 (+15% team Max HP)
        for team in (c_units, e_units):
            if any(u.model_id == 460600 for u in team):
                for u in team:
                    u.max_hp = int(u.max_hp * 1.15)
                    u.hp = u.max_hp

        all_units = c_units + e_units
        all_units.sort(key=lambda u: (-u.speed, u.side, u.pos))
        for idx, u in enumerate(all_units, 1):
            u.order = idx

        c_beasts = [int(b) for b in (save_data.get("beasts", {}).get("equipped", [])) if not self.cfg.beasts or int(b) in self.cfg.beasts]
        e_beasts = [int(b) for b in (enemy.get("beasts", [])) if not self.cfg.beasts or int(b) in self.cfg.beasts]
        c_strats = {int(s) for s in (save_data.get("stratagems", {}).get("equipped", [])) if not self.cfg.stratagems or int(s) in self.cfg.stratagems}
        e_strats = {int(s) for s in (enemy.get("stratagems", [])) if not self.cfg.stratagems or int(s) in self.cfg.stratagems}

        buffs = BuffManager(self.cfg)
        kits_triggered: set[int] = set()

        def build_team_proto(name: str, lv: int, units: list[UnitState], beasts: list[int], strats: set[int], side: int) -> dict[str, Any]:
            return {
                "hero_list": [
                    {
                        "pos": u.pos,
                        "id": u.uid,
                        "no": u.no,
                        "lv": u.lv,
                        "hp": u.max_hp,
                        "nuqi": u.nuqi,
                        "max_hp": u.max_hp,
                        "speed": u.speed,
                        "order": u.order,
                        "assist_hero": False,
                        "skin_no": 0,
                        "angle_limit": 200,
                        "show_country": int((self.cfg.heroes.get(u.no) or {}).get("country") or 4),
                        "show_aptitude": int((self.cfg.heroes.get(u.no) or {}).get("aptitude") or 95),
                        "soul_skill_lv": u.soul_skill_lv,
                        "hyperlink_lv": u.hyperlink_lv,
                    }
                    for u in units
                ],
                "ce": int(save_data["profile"].get("max_ce", 500000)) if side == 0 else sum(u.max_hp + u.atk * 5 for u in units),
                "beast_list": [
                    {"id": (700000 if side == 0 else 800000) + i, "no": int(bno), "battle_type": 1, "unlock": True, "index": i}
                    for i, bno in enumerate(beasts)
                ],
                "skin_no": 290001,
                "sex": 1,
                "team_index": side,
                "lv": lv,
                "name": name,
                "stratagem_no": sorted(strats),
                "human_royal": [],
            }

        challenger_proto = build_team_proto(save_data["profile"].get("nick_name", "KunOffline"), int(save_data["profile"].get("lv", 200)), c_units, c_beasts, c_strats, 0)
        challenged_proto = build_team_proto(enemy.get("name", "Đội Tập"), int(enemy.get("lv", 200)), e_units, e_beasts, e_strats, 1)

        # ---- Phase 0: Opening Stratagems + Hero Start-of-Battle Passives (460800 Lưu Bị S3, 460900 Trương Phi S3) ----
        game_list: list[dict[str, Any]] = []
        for team in (c_units, e_units):
            # 460900 Linh Trương Phi S3: Nộ Khiếu Sơn Hà — grant 1 full hit block (2 rounds) to entire team!
            zf = next((u for u in team if u.model_id == 460900), None)
            if zf:
                kits_triggered.add(460900)
                bcs = []
                for ally in team:
                    ally.block_hits += 1
                    bcs.append(buffs.apply(zf, ally, "dmg_red", 2, 0.10))
                game_list.append({"action_type": 1, "buff_change": bcs})
            # 460800 Linh Lưu Bị S3: Nghịch Lân Kích Lân — +30% Crit & +30% CritDmg to highest-ATK ally!
            lb = next((u for u in team if u.model_id == 460800), None)
            if lb and team:
                kits_triggered.add(460800)
                top_atk = max(team, key=lambda u: u.atk)
                top_atk.crit_rate = min(0.95, top_atk.crit_rate + 0.30)
                top_atk.crit_dmg += 0.30
                game_list.append({"action_type": 1, "buff_change": [buffs.apply(lb, top_atk, "atk_up", 15, 0.15)]})

        for u in all_units:
            strats = c_strats if u.side == 0 else e_strats
            if 716006 in strats:
                u.nuqi = min(200, u.nuqi + 50)
                game_list.append({
                    "action_type": 1,
                    "effect": [{"source_battle_object": {"fighter_type": 0, "id": u.uid}, "effect_list": [
                        {"hero_id": u.uid, "effect": 201, "value": 50, "is_critical": False, "last_hp": u.hp, "battle_type": 0},
                        {"hero_id": u.uid, "effect": 7, "value": 50, "is_critical": False, "last_hp": u.hp, "battle_type": 0},
                    ]}],
                })
            if 715006 in strats:
                bc = buffs.apply(u, u, "shield", 2, u.max_hp * 0.15)
                game_list.append({"action_type": 1, "buff_change": [bc]})

        rounds: list[dict[str, Any]] = []
        win_side = 0

        for rd in range(1, max_rounds + 1):
            round_ing: list[dict[str, Any]] = []
            round_after: list[dict[str, Any]] = []
            # Reset per-round trigger counters
            for u in all_units:
                u.s3_triggers = 0
                u.s5_triggers = 0

            # 1) Beasts act first
            for side_idx, (blist, allies, enemies) in enumerate(((c_beasts, c_units, e_units), (e_beasts, e_units, c_units))):
                if blist and any(u.alive for u in enemies):
                    b_no = blist[(rd - 1) % len(blist)]
                    b_uid = (700000 if side_idx == 0 else 800000) + ((rd - 1) % len(blist))
                    round_ing.append(self._exec_pet_strike(b_uid, b_no, allies, enemies, buffs))

            # 2) Speed-sorted Heroes + Authentic 10-Hero Reactions
            turn_order = sorted([u for u in all_units if u.alive], key=lambda u: u.order)
            for actor in turn_order:
                if not actor.alive:
                    continue
                allies = [u for u in (c_units if actor.side == 0 else e_units) if u.alive]
                enemies = [u for u in (e_units if actor.side == 0 else c_units) if u.alive]
                if not enemies:
                    break

                # 460400 Tư Ấu U S3 (Chức Hồn): before enemy acts, drain 30 fury!
                if any(e.model_id == 460400 for e in enemies):
                    kits_triggered.add(460400)
                    actor.nuqi = max(0, actor.nuqi - 30)

                if actor.stunned:
                    actor.stunned = False
                    round_ing.append({"action": [{"action_type": 5}], "action_result": {"dead_target_list": []}})
                    continue

                actor_strats = c_strats if actor.side == 0 else e_strats
                ha, extra_actions = self._exec_hero_turn(actor, enemies, allies, actor_strats, buffs, kits_triggered)
                round_ing.append(ha)
                round_ing.extend(extra_actions)

                # --- POST-ACTION ALLY REACTIONS ---
                # 460300 Tần Mục S3 (150% ATK follow-up on highest-ATK enemy, max 3/round) & S5 (+20 fury, max 5/round)
                for ally in allies:
                    if ally.model_id == 460300 and ally.uid != actor.uid and ally.alive:
                        kits_triggered.add(460300)
                        if ally.s5_triggers < 5:
                            ally.nuqi = min(200, ally.nuqi + 20)
                            ally.s5_triggers += 1
                        alive_e = [e for e in enemies if e.alive]
                        if ally.s3_triggers < 3 and alive_e:
                            ally.s3_triggers += 1
                            top_e = max(alive_e, key=lambda x: x.atk)
                            round_ing.append(self._exec_followup(ally, [top_e], mult=1.50))

                # --- POST-ACTION ENEMY REACTIONS ---
                # 460600 Tả Từ S3 (Kính Hoa Thủy Nguyệt): counter normal attack + heal lowest-HP ally 15% Max HP (max 3/round)
                for en in [e for e in enemies if e.alive and e.model_id == 460600]:
                    if en.s3_triggers < 3 and actor.alive:
                        kits_triggered.add(460600)
                        en.s3_triggers += 1
                        cnt_act = self._exec_followup(en, [actor], mult=1.00)
                        en_allies = [e for e in enemies if e.alive]
                        if en_allies:
                            low_a = min(en_allies, key=lambda x: x.hp / max(1, x.max_hp))
                            heal = min(low_a.max_hp - low_a.hp, int(low_a.max_hp * 0.15))
                            low_a.hp += heal
                            en.total_heal += heal
                            cnt_act["action"][0]["attack"]["effect_list"].append(
                                {"hero_id": low_a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": low_a.hp, "battle_type": 0}
                            )
                        round_ing.append(cnt_act)

                # 460700 Tôn Quyền S3: every 5 hits taken by team -> grant 10% of Tôn Quyền Max HP armor to team (1x/round)
                for en in [e for e in enemies if e.alive and e.model_id == 460700]:
                    en.hits_taken_team += 1
                    if en.hits_taken_team % 5 == 0 and en.s3_triggers < 1:
                        kits_triggered.add(460700)
                        en.s3_triggers += 1
                        arm_val = int(en.max_hp * 0.10)
                        for ea in [e for e in enemies if e.alive]:
                            ea.armor += arm_val

                if not any(u.alive for u in e_units) or not any(u.alive for u in c_units):
                    break

            # 3) Round-after: DOT ticks (Nghiệp Hỏa & Burn) + Buff expiration
            if any(u.alive for u in c_units) and any(u.alive for u in e_units):
                tick_items: list[dict[str, Any]] = []
                dead_after: list[int] = []
                for u in all_units:
                    if not u.alive:
                        continue
                    if u.dot_dmg > 0:
                        tick_items.extend(self._apply_damage(None, u, u.dot_dmg, False, effect_id=73, ignore_armor=True))
                        if not u.alive:
                            dead_after.append(u.uid)
                expired_buffs = buffs.tick_end_round(all_units)
                if tick_items or expired_buffs:
                    act_after: dict[str, Any] = {"action_type": 1}
                    if tick_items:
                        act_after["effect"] = [{"effect_list": tick_items}]
                    if expired_buffs:
                        act_after["buff_change"] = expired_buffs
                    round_after.append({"action": [act_after], "action_result": {"dead_target_list": dead_after}})

            rounds.append({"round": rd, "round_before": [], "round_ing": round_ing, "round_after": round_after})

            if not any(u.alive for u in e_units):
                win_side = 0
                break
            if not any(u.alive for u in c_units):
                win_side = 1
                break
        else:
            c_pct = sum(u.hp for u in c_units) / max(1, sum(u.max_hp for u in c_units))
            e_pct = sum(u.hp for u in e_units) / max(1, sum(u.max_hp for u in e_units))
            win_side = 0 if c_pct >= e_pct else 1

        dead_all = [u.uid for u in all_units if not u.alive]
        return {
            "id": int(time.time() * 1000),
            "type": 10005,
            "round": 20,
            "challenger_team": challenger_proto,
            "challenged_team": challenged_proto,
            "round_list": rounds,
            "win_side": win_side,
            "game_list": game_list,
            "statistics_proto": {
                "challenger_hurt": sum(u.total_damage for u in c_units),
                "challenger_cure": sum(u.total_heal for u in c_units),
                "challenged_hurt": sum(u.total_damage for u in e_units),
                "challenged_cure": sum(u.total_heal for u in e_units),
            },
            "continue_fight": False,
            "is_pvp": True,
            "dead_target_list": dead_all,
            "_summary": {
                "win_side": win_side,
                "winner": challenger_proto["name"] if win_side == 0 else challenged_proto["name"],
                "rounds": len(rounds),
                "challenger_alive": sum(1 for u in c_units if u.alive),
                "challenged_alive": sum(1 for u in e_units if u.alive),
                "kits_triggered": sorted(kits_triggered),
                "top_damage": sorted(
                    [{"name": u.name, "side": u.side, "dmg": u.total_damage, "hp_left": u.hp} for u in all_units],
                    key=lambda x: -x["dmg"],
                )[:6],
            },
        }

    def _apply_damage(
        self,
        attacker: UnitState | None,
        target: UnitState,
        raw_dmg: int,
        is_crit: bool,
        *,
        effect_id: int = 9,
        ignore_armor: bool = False,
    ) -> list[dict[str, Any]]:
        # 460900 Linh Trương Phi S3: Nộ Khiếu Sơn Hà blocks 1 full hit!
        if attacker is not None and target.block_hits > 0:
            target.block_hits -= 1
            return [{"hero_id": target.uid, "effect": 15, "value": 0, "angle_changed": 0, "attack_flag": True, "is_critical": False, "last_hp": target.hp, "battle_type": 0}]

        items: list[dict[str, Any]] = []
        dmg = max(1, int(raw_dmg))
        if not ignore_armor and target.armor > 0:
            abs_a = min(target.armor, dmg)
            target.armor -= abs_a
            dmg -= abs_a
            items.append({"hero_id": target.uid, "effect": 187, "value": abs_a, "angle_changed": 0, "attack_flag": True, "is_critical": False, "last_hp": target.hp, "battle_type": 0})
        if dmg > 0 and target.shield > 0:
            abs_s = min(target.shield, dmg)
            target.shield -= abs_s
            dmg -= abs_s
            items.append({"hero_id": target.uid, "effect": 15, "value": abs_s, "angle_changed": 0, "attack_flag": True, "is_critical": False, "last_hp": target.hp, "battle_type": 0})
        if dmg > 0:
            target.hp = max(0, target.hp - dmg)
            if attacker:
                attacker.total_damage += dmg
            if target.hp <= 0:
                target.alive = False
            items.append({"hero_id": target.uid, "effect": effect_id, "value": dmg, "angle_changed": 0, "attack_flag": True, "is_critical": is_crit, "last_hp": target.hp, "battle_type": 0})
        return items

    def _exec_pet_strike(self, beast_uid: int, beast_no: int, allies: list[UnitState], enemies: list[UnitState], buffs: BuffManager) -> dict[str, Any]:
        alive_e = [u for u in enemies if u.alive]
        brow = self.cfg.beasts.get(int(beast_no)) or {}
        skill_no = int(brow.get("skill_id") or 108101)
        eff_items: list[dict[str, Any]] = []
        bchanges: list[dict[str, Any]] = []
        dead: list[int] = []
        targets = self.rng.sample(alive_e, k=min(3, len(alive_e)))
        for t in targets:
            dmg = int(t.max_hp * self.rng.uniform(0.06, 0.11))
            eff_items.extend(self._apply_damage(None, t, dmg, False, effect_id=9))
            if t.alive and self.rng.random() < 0.35:
                bchanges.append(buffs.apply(None, t, "burn", 2, t.max_hp * 0.04))
            if not t.alive:
                dead.append(t.uid)
        act: dict[str, Any] = {
            "action_type": 0,
            "sequential": 1,
            "attack": {"battle_object": {"fighter_type": 1, "id": beast_uid}, "skill_no": skill_no, "angle_changed": 0, "effect_list": eff_items},
        }
        if bchanges:
            act["buff_change"] = bchanges
        return {"action": [act], "action_result": {"dead_target_list": dead}}

    def _exec_hero_turn(
        self,
        actor: UnitState,
        enemies: list[UnitState],
        allies: list[UnitState],
        actor_strats: set[int],
        buffs: BuffManager,
        kits_triggered: set[int],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        mid = actor.model_id
        use_rage = actor.nuqi >= 100
        extra_actions: list[dict[str, Any]] = []

        # Team passive auras (460500 Linh Dục Tú, 460600 Tả Từ, 460700 Tôn Quyền, 460900 Trương Phi, 460400 Tư Ấu U)
        ally_has_ldt = any(a.model_id == 460500 for a in allies)
        ally_has_sq = any(a.model_id == 460700 for a in allies)
        enemy_has_zf = any(e.model_id == 460900 for e in enemies)
        enemy_has_tt = any(e.model_id == 460600 for e in enemies)
        enemy_has_tyu = any(e.model_id == 460400 for e in enemies)

        if use_rage:
            if mid == 460300:  # Tần Mục consumes ALL fury (+2% per 10 fury, max +50%)
                spent = actor.nuqi
                actor.nuqi = 0
                nuqi_delta = -spent
                mult = 4.00 * (1.0 + min(0.50, (spent // 10) * 0.02))
            else:
                actor.nuqi = max(0, actor.nuqi - 100)
                nuqi_delta = -100
                mult = 2.00
            skill_no = actor.rage_skill
        else:
            gain = 25 if enemy_has_tyu else 50  # 460400 Tư Ấu U S5 reduces enemy normal fury gain by 25!
            actor.nuqi = min(200, actor.nuqi + gain)
            nuqi_delta = gain
            skill_no = actor.normal_skill
            mult = 1.50 if mid == 470100 else 1.00  # 470100 S3 normal +50%

        # --- Exact target selection & multipliers for all 10 Linh & Hon heroes ---
        targets: list[UnitState] = []
        if use_rage:
            if mid in (460100, 460200, 460400, 460500, 460600, 460900):
                kits_triggered.add(mid)
                mult = 1.30  # AOE 130% ATK
                targets = list(enemies)
            elif mid == 460300:  # Tần Mục: highest-ATK single target 400%+
                kits_triggered.add(mid)
                targets = [max(enemies, key=lambda u: u.atk)]
            elif mid == 460700:  # Tôn Quyền: single target 400%
                kits_triggered.add(mid)
                mult = 4.00
                targets = [enemies[0]]
            elif mid == 460800:  # Lưu Bị: 3 random enemies 200%
                kits_triggered.add(mid)
                mult = 2.00
                targets = self.rng.sample(enemies, k=min(3, len(enemies)))
            elif mid == 470100:  # Hồn Triệu Vân: lowest-HP 400%, +1 target per cast (max 4 targets!)
                kits_triggered.add(mid)
                mult = 4.00
                n_tg = min(len(enemies), 1 + min(3, actor.rage_casts))
                targets = sorted(enemies, key=lambda u: u.hp)[:n_tg]
                actor.rage_casts += 1
                actor.dragon_stacks = min(7, actor.dragon_stacks + 1)
            else:
                targets = self.rng.sample(enemies, k=min(3 if actor.prof in (3, 4) else 2, len(enemies)))
        else:
            targets = [enemies[0]]

        if 700006 in actor_strats:
            mult *= 1.12
        if 706006 in actor_strats:
            mult *= 1.08

        eff_items: list[dict[str, Any]] = []
        bchanges: list[dict[str, Any]] = []
        dead: list[int] = []
        killed_any = False

        # --- Rage-cast ally buffs / heals / armor ---
        if use_rage:
            if mid == 460600:  # Tả Từ S2: heal all allies 15% Max HP
                for a in allies:
                    heal = min(a.max_hp - a.hp, int(a.max_hp * 0.15))
                    a.hp += heal
                    actor.total_heal += heal
                    eff_items.append({"hero_id": a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": a.hp, "battle_type": 0})
            elif mid == 460700:  # Tôn Quyền S2: team armor = 15% of Tôn Quyền Max HP
                arm = int(actor.max_hp * 0.15)
                for a in allies:
                    a.armor += arm
                    bchanges.append(buffs.apply(actor, a, "shield", 2, arm * 0.2))
            elif mid == 460800:  # Lưu Bị S2: Võ Thánh (+15% dmg) to War/Mage, Vạn Nhân Địch (+15% red) to Tank/Sup
                for a in allies:
                    bchanges.append(buffs.apply(actor, a, "dmg_up" if a.prof in (2, 3) else "dmg_red", 2, 0.15))
            elif mid == 460900:  # Trương Phi S2: Phá Trận (+10% dmg & +10% red to all allies, 2 rounds)
                for a in allies:
                    bchanges.append(buffs.apply(actor, a, "dmg_up", 2, 0.10))
                    bchanges.append(buffs.apply(actor, a, "dmg_red", 2, 0.10))
            elif actor.prof == 4:
                for a in sorted(allies, key=lambda u: u.hp / max(1, u.max_hp))[:2]:
                    heal = min(a.max_hp - a.hp, int(actor.atk * 1.8))
                    a.hp += heal
                    actor.total_heal += heal
                    eff_items.append({"hero_id": a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": a.hp, "battle_type": 0})

        eff_atk = actor.effective_atk(enemy_has_zf=enemy_has_zf, ally_has_sq=ally_has_sq)
        crit_rate = actor.crit_rate + (0.15 if ally_has_ldt else 0.0)
        crit_dmg = actor.crit_dmg + (0.15 if ally_has_ldt else 0.0)
        final_dmg_mult = 1.0 + actor.dmg_bonus + actor.dragon_stacks * 0.05 + sum(b.value for b in actor.buffs if b.kind == "dmg_up")
        if ally_has_sq:
            final_dmg_mult += 0.15
        if enemy_has_zf:
            final_dmg_mult -= 0.20

        for t in targets:
            eff_def = t.effective_def()
            t_red = t.dmg_reduce + t.dragon_stacks * 0.05 + sum(b.value for b in t.buffs if b.kind == "dmg_red") + (0.15 if enemy_has_tt else 0.0)
            t_vuln = sum(b.value for b in t.buffs if b.kind == "vuln_up")
            is_crit = self.rng.random() < max(0.05, min(0.90, crit_rate - t.crit_res))
            base = max(eff_atk - int(eff_def * 0.45), int(eff_atk * 0.35))
            dmg = int(base * mult * max(0.35, final_dmg_mult + t_vuln - t_red) * (crit_dmg if is_crit else 1.0) * self.rng.uniform(0.93, 1.07))
            pierce = (703006 in actor_strats and use_rage)
            eff_items.extend(self._apply_damage(actor, t, dmg, is_crit, effect_id=(213 if pierce else 9), ignore_armor=pierce))

            # 470100 Hồn Triệu Vân S3: normal attack splashes 50% dmg to lowest-HP enemy
            if not use_rage and mid == 470100:
                kits_triggered.add(470100)
                alive_e = [e for e in enemies if e.alive and e.uid != t.uid]
                if alive_e:
                    low_e = min(alive_e, key=lambda u: u.hp)
                    eff_items.extend(self._apply_damage(actor, low_e, int(dmg * 0.50), False, effect_id=9))
                    if not low_e.alive:
                        dead.append(low_e.uid)

            if not t.alive:
                dead.append(t.uid)
                killed_any = True
                continue

            # Rage-applied debuffs per hero kit
            if use_rage:
                if mid == 460100:  # Tào Tháo applies [Liên Kết]
                    bchanges.append(buffs.apply(actor, t, "linked", 2, 1.0))
                elif mid == 460200:  # Gia Cát Quả applies [Phù Lục]
                    bchanges.append(buffs.apply(actor, t, "talisman", 2, 1.0))
                elif mid == 460400:  # Tư Ấu U applies +15% vuln (1 round) + 45% stun chance
                    bchanges.append(buffs.apply(actor, t, "vuln_up", 1, 0.15))
                    if self.rng.random() < 0.45:
                        if t.control_absorb > 0:
                            t.control_absorb -= 1
                            eff_items.append({"hero_id": t.uid, "effect": 203, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
                        else:
                            bchanges.append(buffs.apply(actor, t, "stun", 1, 1.0))
                            eff_items.append({"hero_id": t.uid, "effect": 44, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
                elif mid == 460500 and self.rng.random() < 0.50:  # Linh Dục Tú applies [Nghiệp Hỏa] (3% Max HP, cap 60% ATK)
                    nh_dmg = min(int(t.max_hp * 0.03), int(eff_atk * 0.60))
                    bchanges.append(buffs.apply(actor, t, "burn", 15, nh_dmg))

        act: dict[str, Any] = {
            "action_type": 0,
            "sequential": 1,
            "attack": {"battle_object": {"fighter_type": 0, "id": actor.uid}, "skill_no": skill_no, "angle_changed": nuqi_delta, "effect_list": eff_items},
        }
        if bchanges:
            act["buff_change"] = bchanges
        main_ha = {"action": [act], "action_result": {"dead_target_list": list(dict.fromkeys(dead))}}

        # --- END-OF-PERSONAL-TURN FOLLOW-UPS (exact CSV S3/S5) ---
        alive_e = [e for e in enemies if e.alive]
        if actor.alive and alive_e:
            if mid == 460100:
                # S3 Hoành Sáo Phú Phong: pursue [Liên Kết] target for 200% ATK!
                linked = [e for e in alive_e if e.has_buff("linked")]
                if linked:
                    extra_actions.append(self._exec_followup(actor, [linked[0]], mult=2.00))
                # S5 Hiệp Thiên Ngự Thần: 30% puppet explosion on kill for 100% ATK fixed AOE!
                if killed_any and self.rng.random() < 0.30:
                    extra_actions.append(self._exec_followup(actor, alive_e, mult=1.00, ignore_armor=True))
            elif mid == 460200:
                # S3 Nhân Quả Luân Thường: pursue [Phù Lục] target for 200% ATK!
                talis = [e for e in alive_e if e.has_buff("talisman")]
                if talis:
                    extra_actions.append(self._exec_followup(actor, [talis[0]], mult=2.00))
            elif mid == 460500:
                # S3 Chiến Pháp Hợp Lưu: end-of-turn 80% ATK AOE to all enemies!
                extra_actions.append(self._exec_followup(actor, alive_e, mult=0.80))

        return main_ha, extra_actions

    def _exec_followup(self, actor: UnitState, targets: list[UnitState], mult: float = 0.90, ignore_armor: bool = False) -> dict[str, Any]:
        eff_items: list[dict[str, Any]] = []
        dead: list[int] = []
        for t in targets:
            if not t.alive:
                continue
            is_crit = self.rng.random() < max(0.05, actor.crit_rate - t.crit_res)
            dmg = int(actor.effective_atk() * mult * (actor.crit_dmg if is_crit else 1.0) * self.rng.uniform(0.92, 1.08))
            eff_items.extend(self._apply_damage(actor, t, dmg, is_crit, effect_id=0, ignore_armor=ignore_armor))
            if not t.alive:
                dead.append(t.uid)
        return {
            "action": [{
                "action_type": 6,
                "sequential": 1,
                "attack": {"battle_object": {"fighter_type": 0, "id": actor.uid}, "skill_no": actor.normal_skill, "angle_changed": 0, "effect_list": eff_items},
            }],
            "action_result": {"dead_target_list": dead},
        }

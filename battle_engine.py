# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/battle_engine.py
# Event-driven turn-based Battle Engine v0.5 — 100% VN CSV-grounded
# Full 10/10 Linh & Hon Hero Kits (Skill_SkillTable S1-S6)
# + Linh Ky / Hon Ky (Hero_LingSkill.csv lv1..lv10)
# + Than Binh (equip_Weapon.csv EffectLevel 4_7)
# + Bo Tang Pham / Co Vat (Antique_Suit.csv suit_skill=1 d0/d1)

from __future__ import annotations

import random
import time
from collections import defaultdict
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
            {"pos": 1, "no": 460719, "lv": 453, "soul_skill_lv": 10, "god_weapon_lv": 10, "antique_tier": 2},
            {"pos": 3, "no": 460919, "lv": 453, "soul_skill_lv": 10, "god_weapon_lv": 10, "antique_tier": 2},
            {"pos": 4, "no": 460519, "lv": 453, "soul_skill_lv": 10, "god_weapon_lv": 10, "antique_tier": 2},
            {"pos": 5, "no": 470119, "lv": 453, "soul_skill_lv": 10, "god_weapon_lv": 10, "antique_tier": 2},
            {"pos": 6, "no": 460419, "lv": 453, "soul_skill_lv": 10, "god_weapon_lv": 10, "antique_tier": 2},
            {"pos": 8, "no": 460819, "lv": 453, "soul_skill_lv": 10, "god_weapon_lv": 10, "antique_tier": 2},
        ],
        "beasts": [400000],
        "stratagems": [700006, 703006, 706006, 712006, 713006, 715006, 716006],
    },
    "shogun": {
        "name": "Shogun (Top 2)",
        "lv": 200,
        "heroes": [
            {"pos": 2, "no": 460719, "lv": 448, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 2},
            {"pos": 4, "no": 470119, "lv": 448, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 2},
            {"pos": 5, "no": 460819, "lv": 448, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 2},
            {"pos": 6, "no": 460319, "lv": 448, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 2},
            {"pos": 7, "no": 460619, "lv": 448, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 2},
            {"pos": 9, "no": 460519, "lv": 448, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 2},
        ],
        "beasts": [400000],
        "stratagems": [700006, 703006, 706006, 712006, 713006, 716006],
    },
    "the_endline": {
        "name": "The Endline (Top 3)",
        "lv": 200,
        "heroes": [
            {"pos": 2, "no": 460719, "lv": 446, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 4, "no": 460519, "lv": 446, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 5, "no": 460319, "lv": 446, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 6, "no": 460119, "lv": 446, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 7, "no": 460419, "lv": 446, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 9, "no": 460619, "lv": 446, "soul_skill_lv": 8, "god_weapon_lv": 7, "antique_tier": 1},
        ],
        "beasts": [400000],
        "stratagems": [700006, 706006, 712006, 715006],
    },
    "im_zkaytz": {
        "name": "IM zKayTz (Top 4)",
        "lv": 200,
        "heroes": [
            {"pos": 2, "no": 460719, "lv": 431, "soul_skill_lv": 6, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 4, "no": 460819, "lv": 431, "soul_skill_lv": 6, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 5, "no": 470119, "lv": 431, "soul_skill_lv": 6, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 7, "no": 460419, "lv": 431, "soul_skill_lv": 6, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 8, "no": 460619, "lv": 431, "soul_skill_lv": 6, "god_weapon_lv": 7, "antique_tier": 1},
            {"pos": 9, "no": 460919, "lv": 431, "soul_skill_lv": 6, "god_weapon_lv": 7, "antique_tier": 1},
        ],
        "beasts": [400000],
        "stratagems": [700006, 703006, 713006, 716006],
    },
}


@dataclass
class ActiveBuff:
    inst_id: int
    buff_no: int
    kind: str  # atk_up, def_down, dmg_up, dmg_red, vuln_up, stun, burn, shield, linked, talisman, hoang_quyen, de_uy, hoang_tru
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
    block_hits: int = 0       # 460900 S3 / 460400 Antique d1 / 460700 Antique d1
    stunned: bool = False
    control_absorb: int = 1
    dot_dmg: int = 0
    order: int = 0
    alive: bool = True
    normal_skill: int = 0
    rage_skill: int = 0
    soul_skill_lv: int = 0    # Hero_LingSkill.csv lv 0..10
    god_weapon_lv: int = 0    # equip_Weapon.csv EffectLevel 4_7
    antique_tier: int = 0     # Antique_Suit.csv suit_skill=1 (0=none, 1=2pc d0, 2=4pc d0+d1)
    hyperlink_lv: int = 0
    # --- Per-hero & 3-layer mechanic counters ---
    dragon_stacks: int = 0    # 470100 [Long Dận] (max 7)
    rage_casts: int = 0       # 470100 S6 / 460100 Ling lv10
    s3_triggers: int = 0      # Per-round cap for base S3
    s5_triggers: int = 0      # Per-round cap for base S5
    hits_taken_team: int = 0  # 460700 S3
    u_do_stacks: int = 0      # 460300 Ling lv1/3/4 [U Đô Huyết Mạch] (max 6)
    muc_than_stacks: int = 0  # Target debuff from 460300 Ling lv2..9 (max 10)
    phuluc_stacks: int = 0    # Target debuff from 460200 Ling/GW/Antique
    phuluc_bonus: float = 0.0 # 460200 Ling lv7/9 scaling (max 1.0)
    lietsach_stacks: int = 0  # Target debuff from 460900 Ling lv2..8 (max 5)
    action_count: int = 0     # 460300 Ling lv8 (every 3), 470100 Antique d1 (every 7)
    normal_count: int = 0     # 470100 Ling lv8 (every 7 normals -> free rage)
    gw_stacks: int = 0        # 470100 GW E1/E2 (+3% crit/+3% crit_dmg, max 10)
    rage_dmg_stacks: int = 0  # 470100 Ling lv9 (+10% rage dmg, max 5)
    no_kill_stacks: int = 0   # 460300 Antique d0/d1
    ling_proc_round: int = 0  # Per-round cap for LingSkill triggers
    gw_proc_round: int = 0    # Per-round cap for GodWeapon triggers
    ant_proc_round: int = 0   # Per-round cap for Antique triggers
    clone_hp: int = 0         # 460600 Ling lv2..10 [Thân Ngoại Hóa Thân]
    clone_max_hp: int = 0
    clone_debuff_stacks: int = 0
    round_start_hp: int = 0   # 460700 Ling lv10
    dmg_taken_round: int = 0
    direct_dmg_taken_round: int = 0  # 460600 Antique d1
    immune_round: bool = False
    fatal_saves_left: int = 0 # 460800 Ling lv10 (max 3/battle)
    stolen_hp_pool: int = 0   # 460700 Ling lv9
    lb_rage_bonus: float = 0.0  # 460800 Antique d0 (max 0.30)
    ao_giac_turns: int = 0    # 460400 Ling lv1/2/5 [Ảo Giác]
    hoang_tru_turns: int = 0  # 460800 Ling lv5/7/9 [Hoàng Trụ]
    pha_dam_turns: int = 0    # 460900 Ling lv9 [Phá Đảm]
    lock_soul_uid: int = 0    # 460400 Ling lv4/9 [Tỏa Hồn Định Thân]
    locked_turns: int = 0
    total_damage: int = 0
    total_heal: int = 0
    buffs: list[ActiveBuff] = field(default_factory=list)

    def effective_atk(self, enemy_has_zf: bool = False, ally_has_sq: bool = False) -> int:
        mult = 1.0 + sum(b.value for b in self.buffs if b.kind == "atk_up")
        if ally_has_sq:
            mult += 0.15  # 460700 Tôn Quyền S5
        if enemy_has_zf:
            mult -= 0.20  # 460900 Linh Trương Phi S5
        return max(1, int(self.atk * max(0.3, mult)))

    def effective_def(self) -> int:
        mult = max(0.3, 1.0 - sum(b.value for b in self.buffs if b.kind == "def_down"))
        return max(1, int(self.defense * mult))

    def has_buff(self, kind: str) -> bool:
        return any(b.kind == kind for b in self.buffs)

    def is_control_immune(self) -> bool:
        if self.hoang_tru_turns > 0:
            return True
        if self.model_id == 460300 and self.soul_skill_lv >= 4 and self.u_do_stacks >= 6:
            return True  # [Diên Khang Bá Thể]
        if self.model_id == 470100 and self.soul_skill_lv >= 6 and self.dragon_stacks >= 7:
            return True  # [Thường Thắng]
        return False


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
            "hoang_quyen": pick(10),
            "de_uy": pick(11),
            "hoang_tru": pick(12),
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
            if u.ao_giac_turns > 0:
                u.ao_giac_turns -= 1
            if u.hoang_tru_turns > 0:
                u.hoang_tru_turns -= 1
            if u.pha_dam_turns > 0:
                u.pha_dam_turns -= 1
            if u.locked_turns > 0:
                u.locked_turns -= 1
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
    """Turn-based Battle Engine v0.5 — Full 10/10 Linh/Hon Kits + LinhSkill + GodWeapon + AntiqueSuit."""

    def __init__(self, cfg: GameConfig, seed: int | None = None):
        self.cfg = cfg
        self.stats = StatCalculator(cfg)
        self.rng = random.Random(seed if seed is not None else int(time.time() * 1000))

    def _resolve_antique_tier(self, hero: dict[str, Any], mid: int) -> int:
        """Return 2 if hero wears >=4 pieces of their red Antique_Suit (suit_skill=1), 1 if >=2, else 0."""
        explicit = hero.get("antique_tier")
        if explicit is not None:
            return max(0, min(2, int(explicit)))
        coll = hero.get("collection") or {}
        if not coll:
            return 0
        suit_cnt: dict[int, int] = defaultdict(int)
        for ano in coll.values():
            arow = getattr(self.cfg, "antiques", {}).get(int(ano))
            if arow:
                sid = int(arow.get("suit_id") or 0)
                if sid > 0:
                    suit_cnt[sid] += 1
        best = 0
        for sid, cnt in suit_cnt.items():
            srow = getattr(self.cfg, "antique_suits", {}).get(sid)
            if not srow:
                continue
            if str(srow.get("suit_skill")) == "1" and int(srow.get("hero_id") or 0) == mid:
                if cnt >= 4:
                    best = max(best, 2)
                elif cnt >= 2:
                    best = max(best, 1)
        return best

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
        soul_lv = int(hero.get("soul_skill_lv", 0))
        gw_lv = int(hero.get("god_weapon_lv", 0))
        ant_tier = self._resolve_antique_tier(hero, mid)

        # S4 base passives from VN Skill_SkillTable.csv for all 10 Linh/Hon heroes
        if mid in (460100, 460200, 460300, 460400, 460500, 460800, 460900, 470100):
            atk = int(atk * 1.30)
            max_hp = int(max_hp * 1.15)
            dmg_bonus += 0.15
        elif mid in (460600, 460700):
            atk = int(atk * 1.15)
            max_hp = int(max_hp * 1.30)
            dmg_reduce += 0.15

        # S5 base stat passives
        if mid == 470100:
            dmg_bonus += 0.15
            dmg_reduce += 0.15
        if mid == 460200:
            spd = int(spd * 1.15)
        elif mid == 460800:
            spd = int(spd * 1.30)

        # God Weapon (equip_Weapon.csv EffectLevel=4_7) start-of-battle self stat bonuses
        if gw_lv >= 4:
            if mid == 460600:    # Sơn Hà Phất Trần E1: +15% self Max HP
                max_hp = int(max_hp * 1.15)
            elif mid == 460700:  # Ngô Đế Kiếm E1: +20% self Max HP
                max_hp = int(max_hp * 1.20)
            elif mid == 460800:  # Thư Hùng Kiếm E1: +25% self ATK
                atk = int(atk * 1.25)
            elif mid == 460900:  # Hám Nhạc Xà Mâu E1: +15% self Max HP
                max_hp = int(max_hp * 1.15)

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
            armor=0,
            shield=0,
            control_absorb=1,
            normal_skill=normal_sk,
            rage_skill=rage_sk,
            soul_skill_lv=soul_lv,
            god_weapon_lv=gw_lv,
            antique_tier=ant_tier,
            hyperlink_lv=int(hero.get("hyperlink_lv", 0)),
            fatal_saves_left=(3 if (mid == 460800 and soul_lv >= 10) else 0),
        )

    def _unit_from_enemy_spec(self, eh: dict[str, Any], uid: int, g_attrs: dict[int, float], scale_lv: int | None = None) -> UnitState:
        hno = int(eh["no"])
        if self.cfg.heroes and hno not in self.cfg.heroes:
            hno = next((k for k in self.cfg.heroes if 460000 <= k < 480000), 451405)
        lv = int(scale_lv if scale_lv is not None else eh.get("lv", 220))
        is_mirror = scale_lv is not None
        fake_hero: dict[str, Any] = {
            "id": uid,
            "no": hno,
            "lv": lv,
            "god_weapon_lv": int(eh.get("god_weapon_lv", 0 if is_mirror else min(20, lv // 15))),
            "soul_skill_lv": int(eh.get("soul_skill_lv", 0 if is_mirror else 6)),
            "life_star_lvl": min(5, lv // 50),
        }
        if "antique_tier" in eh:
            fake_hero["antique_tier"] = int(eh["antique_tier"])
        return self._unit_from_real_hero(fake_hero, g_attrs, {"heroes": [fake_hero]}, 1, int(eh.get("pos", 1)))

    def _grant_armor(self, target: UnitState, amount: int, enemies: list[UnitState], ant_trig: set[int]) -> int:
        if amount <= 0 or target.pha_dam_turns > 0:
            return 0  # 460900 Ling lv9 [Phá Đảm] blocks armor gain
        val = int(amount)
        # 460900 Antique d0: enemy shield/armor gain reduced by 30%
        if any(e.alive and e.model_id == 460900 and e.antique_tier >= 1 for e in enemies):
            ant_trig.add(460900)
            val = int(val * 0.70)
        # 460100 Antique d0: Tào Tháo steals 25% of shield/armor gained by [Liên Kết] enemy (cap 10% TT HP, max 3/round)
        if target.has_buff("linked"):
            for e in enemies:
                if e.alive and e.model_id == 460100 and e.antique_tier >= 1 and e.ant_proc_round < 3:
                    ant_trig.add(460100)
                    e.ant_proc_round += 1
                    steal = min(int(val * 0.25), int(e.max_hp * 0.10))
                    val = max(0, val - steal)
                    e.armor += steal
        target.armor += val
        return val

    def _heal_unit(self, healer: UnitState | None, target: UnitState, raw_heal: int, enemies: list[UnitState], ling_trig: set[int], gw_trig: set[int]) -> int:
        if raw_heal <= 0 or not target.alive:
            return 0
        amt = int(raw_heal)
        # 460100 Ling lv2: [Liên Kết] target receives -30% healing
        if target.has_buff("linked") and any(e.alive and e.model_id == 460100 and e.soul_skill_lv >= 2 for e in enemies):
            ling_trig.add(460100)
            amt = int(amt * 0.70)
        missing = max(0, target.max_hp - target.hp)
        actual = min(missing, amt)
        overheal = max(0, amt - actual)
        target.hp += actual
        if healer:
            healer.total_heal += actual
            # 460600 Tả Từ GW E2 (lv >= 7): 100% overheal converts to Shield
            if overheal > 0 and healer.model_id == 460600 and healer.god_weapon_lv >= 7:
                gw_trig.add(460600)
                target.shield += overheal
        return actual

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

        kits_triggered: set[int] = set()
        ling_triggered: set[int] = set()
        gw_triggered: set[int] = set()
        ant_triggered: set[int] = set()
        than_khi_on_side: dict[int, int] = {0: 0, 1: 0}  # turns remaining of [Thần Khí Chi Địa] on side 0/1

        # --- Team-start Aura Stat Boosts (Base S5 + GodWeapon E1/E2 + Antique d1) ---
        for team in (c_units, e_units):
            # 460600 S5: +15% team Max HP
            if any(u.model_id == 460600 for u in team):
                for u in team:
                    u.max_hp = int(u.max_hp * 1.15)
                    u.hp = u.max_hp
            for u in team:
                # Track start-of-battle GW E1 triggers
                if u.god_weapon_lv >= 4 and u.model_id in (460600, 460700, 460800, 460900):
                    gw_triggered.add(u.model_id)
                # 460700 GW E2 (lv >= 7): +10% Max HP to other allies
                if u.model_id == 460700 and u.god_weapon_lv >= 7:
                    gw_triggered.add(460700)
                    for a in team:
                        if a.uid != u.uid:
                            a.max_hp = int(a.max_hp * 1.10)
                            a.hp = a.max_hp
                # 460800 GW E2 (lv >= 7): +15% of Lưu Bị ATK to other allies
                if u.model_id == 460800 and u.god_weapon_lv >= 7:
                    gw_triggered.add(460800)
                    bonus_atk = int(u.atk * 0.15)
                    for a in team:
                        if a.uid != u.uid:
                            a.atk += bonus_atk
                # 460800 Antique d1 (4pc): share 20% of Lưu Bị SPD to other allies
                if u.model_id == 460800 and u.antique_tier >= 2:
                    ant_triggered.add(460800)
                    bonus_spd = int(u.speed * 0.20)
                    for a in team:
                        if a.uid != u.uid:
                            a.speed += bonus_spd

        all_units = c_units + e_units
        all_units.sort(key=lambda u: (-u.speed, u.side, u.pos))
        for idx, u in enumerate(all_units, 1):
            u.order = idx

        c_beasts = [int(b) for b in (save_data.get("beasts", {}).get("equipped", [])) if not self.cfg.beasts or int(b) in self.cfg.beasts]
        e_beasts = [int(b) for b in (enemy.get("beasts", [])) if not self.cfg.beasts or int(b) in self.cfg.beasts]
        c_strats = {int(s) for s in (save_data.get("stratagems", {}).get("equipped", [])) if not self.cfg.stratagems or int(s) in self.cfg.stratagems}
        e_strats = {int(s) for s in (enemy.get("stratagems", [])) if not self.cfg.stratagems or int(s) in self.cfg.stratagems}

        buffs = BuffManager(self.cfg)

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

        # ---- Phase 0: Start-of-Battle Passives (Base S3 + LingSkill + GodWeapon + AntiqueSuit) ----
        game_list: list[dict[str, Any]] = []
        for side_idx, (team, opp) in enumerate(((c_units, e_units), (e_units, c_units))):
            opp_side = 1 - side_idx
            for u in team:
                bcs: list[dict[str, Any]] = []
                # 460900 Trương Phi S3 + Ling lv3
                if u.model_id == 460900:
                    kits_triggered.add(460900)
                    for ally in team:
                        ally.block_hits += 1
                        bcs.append(buffs.apply(u, ally, "dmg_red", 2, 0.10))
                    if u.soul_skill_lv >= 3:
                        ling_triggered.add(460900)
                        for en in opp:
                            en.lietsach_stacks = min(5, en.lietsach_stacks + 2)
                # 460800 Lưu Bị S3 + Ling lv7
                elif u.model_id == 460800 and team:
                    kits_triggered.add(460800)
                    top_atk = max(team, key=lambda x: x.atk)
                    top_atk.crit_rate = min(0.95, top_atk.crit_rate + 0.30)
                    top_atk.crit_dmg += 0.30
                    bcs.append(buffs.apply(u, top_atk, "atk_up", 15, 0.15))
                    if u.soul_skill_lv >= 7:
                        ling_triggered.add(460800)
                        top_atk.hoang_tru_turns = max(top_atk.hoang_tru_turns, 1)
                        bcs.append(buffs.apply(u, top_atk, "hoang_tru", 1, 1.0))
                # 460100 Tào Tháo Ling lv4: start-of-battle [Liên Kết] on top-3 ATK enemies
                elif u.model_id == 460100 and u.soul_skill_lv >= 4 and opp:
                    ling_triggered.add(460100)
                    for en in sorted(opp, key=lambda x: -x.atk)[:3]:
                        bcs.append(buffs.apply(u, en, "linked", 2, 1.0))
                # 460200 Gia Cát Quả Ling lv2: start-of-battle 1 [Phù Lục] on all enemies
                elif u.model_id == 460200 and u.soul_skill_lv >= 2 and opp:
                    ling_triggered.add(460200)
                    for en in opp:
                        en.phuluc_stacks += 1
                        bcs.append(buffs.apply(u, en, "talisman", 2, 1.0))
                # 460300 Tần Mục Ling lv3: 1 [Mục Thần] on all enemies + self +3 [U Đô Huyết Mạch]
                elif u.model_id == 460300 and u.soul_skill_lv >= 3:
                    ling_triggered.add(460300)
                    u.u_do_stacks = min(6, u.u_do_stacks + 3)
                    for en in opp:
                        en.muc_than_stacks = min(10, en.muc_than_stacks + 1)
                # 460400 Tư Ấu U Antique d1: [Thiên Ma Hộ Thể] (5 hit blocks) to 1 ally in front
                elif u.model_id == 460400 and u.antique_tier >= 2 and team:
                    ant_triggered.add(460400)
                    front_ally = min(team, key=lambda x: x.pos)
                    front_ally.block_hits += 5
                    bcs.append(buffs.apply(u, front_ally, "shield", 15, 0.0))
                # 460500 Linh Dục Tú GW E1 + Ling lv9
                elif u.model_id == 460500:
                    if u.god_weapon_lv >= 4 and opp:
                        gw_triggered.add(460500)
                        for en in opp:
                            nh_dmg = min(int(en.max_hp * 0.03), int(u.atk * 0.60))
                            bcs.append(buffs.apply(u, en, "burn", 15, nh_dmg))
                    if u.soul_skill_lv >= 9:
                        ling_triggered.add(460500)
                        than_khi_on_side[opp_side] = max(than_khi_on_side[opp_side], 2)
                # 460600 Tả Từ Ling lv7: spawn [Thân Ngoại Hóa Thân] at battle start
                elif u.model_id == 460600 and u.soul_skill_lv >= 7:
                    ling_triggered.add(460600)
                    u.clone_max_hp = int(u.max_hp * (1.0 if u.soul_skill_lv >= 3 else 0.5))
                    u.clone_hp = u.clone_max_hp
                # 460700 Tôn Quyền Ling lv4/lv6/lv9
                elif u.model_id == 460700:
                    if u.soul_skill_lv >= 4:
                        ling_triggered.add(460700)
                        for ally in team:
                            bcs.append(buffs.apply(u, ally, "de_uy", 2, 1.0))
                    if u.soul_skill_lv >= 6:
                        ling_triggered.add(460700)
                        for ally in team:
                            bcs.append(buffs.apply(u, ally, "hoang_quyen", 2, 1.0))
                    if u.soul_skill_lv >= 9 and opp:
                        ling_triggered.add(460700)
                        stolen = 0
                        cap = int(u.max_hp * 0.10)
                        for en in opp:
                            take = min(int(en.max_hp * 0.05), max(0, cap - stolen))
                            if take > 0:
                                en.max_hp = max(100, en.max_hp - take)
                                en.hp = min(en.hp, en.max_hp)
                                stolen += take
                        u.stolen_hp_pool = stolen
                # 470100 Hồn Triệu Vân Ling lv5: start with 2 [Long Dận]
                elif u.model_id == 470100 and u.soul_skill_lv >= 5:
                    ling_triggered.add(470100)
                    u.dragon_stacks = min(7, u.dragon_stacks + 2)
                if bcs:
                    game_list.append({"action_type": 1, "buff_change": bcs})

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
            # Reset per-round counters & apply start-of-round effects
            for u in all_units:
                u.s3_triggers = 0
                u.s5_triggers = 0
                u.ling_proc_round = 0
                u.gw_proc_round = 0
                u.ant_proc_round = 0
                u.round_start_hp = u.hp
                u.dmg_taken_round = 0
                u.direct_dmg_taken_round = 0
                u.immune_round = False
                # 460200 Ling lv7: +10% [Phù Lục] dmg bonus per round (max +100%)
                if u.alive and u.model_id == 460200 and u.soul_skill_lv >= 7:
                    ling_triggered.add(460200)
                    u.phuluc_bonus = min(1.0, u.phuluc_bonus + 0.10)

            # 460700 Antique d1: start of each round, grant [Đỡ Công] (2 hit blocks) to 1 backline ally
            for team in (c_units, e_units):
                tq = next((u for u in team if u.alive and u.model_id == 460700 and u.antique_tier >= 2), None)
                if tq:
                    ant_triggered.add(460700)
                    alive_t = [a for a in team if a.alive]
                    if alive_t:
                        back_ally = max(alive_t, key=lambda x: x.pos)
                        back_ally.block_hits += 2

            # 1) Beasts act first
            for side_idx, (blist, allies, enemies) in enumerate(((c_beasts, c_units, e_units), (e_beasts, e_units, c_units))):
                if blist and any(u.alive for u in enemies):
                    b_no = blist[(rd - 1) % len(blist)]
                    b_uid = (700000 if side_idx == 0 else 800000) + ((rd - 1) % len(blist))
                    round_ing.append(self._exec_pet_strike(b_uid, b_no, allies, enemies, buffs))

            # 2) Speed-sorted Heroes + Authentic Reactions (Base + Ling + GW + Antique)
            turn_order = sorted([u for u in all_units if u.alive], key=lambda u: u.order)
            for actor in turn_order:
                if not actor.alive:
                    continue
                allies = [u for u in (c_units if actor.side == 0 else e_units) if u.alive]
                enemies = [u for u in (e_units if actor.side == 0 else c_units) if u.alive]
                if not enemies:
                    break

                # 460400 Tư Ấu U S3: before enemy acts, drain 30 fury
                if any(e.model_id == 460400 for e in enemies):
                    kits_triggered.add(460400)
                    actor.nuqi = max(0, actor.nuqi - 30)

                # Skip turn if Stunned or [Tỏa Hồn Định Thân] locked
                if actor.stunned or actor.locked_turns > 0:
                    if actor.locked_turns > 0:
                        actor.locked_turns -= 1
                        # 460400 Ling lv6/lv8: when lock ends, wipe fury & transfer to lowest-fury ally of Tư Ấu U
                        tyu = next((e for e in enemies if e.model_id == 460400 and e.soul_skill_lv >= 6), None)
                        if tyu and actor.nuqi > 0:
                            ling_triggered.add(460400)
                            wiped = actor.nuqi
                            actor.nuqi = 0
                            if tyu.soul_skill_lv >= 8:
                                tyu_allies = [e for e in enemies if e.alive and e.uid != tyu.uid]
                                if tyu_allies:
                                    low_f = min(tyu_allies, key=lambda x: x.nuqi)
                                    low_f.nuqi = min(200, low_f.nuqi + wiped)
                    actor.stunned = False
                    round_ing.append({"action": [{"action_type": 5}], "action_result": {"dead_target_list": []}})
                    continue

                actor_strats = c_strats if actor.side == 0 else e_strats
                ha, extra_actions = self._exec_hero_turn(
                    actor, enemies, allies, actor_strats, buffs,
                    kits_triggered, ling_triggered, gw_triggered, ant_triggered, than_khi_on_side,
                )
                round_ing.append(ha)
                round_ing.extend(extra_actions)

                # --- POST-ACTION ALLY REACTIONS ---
                # 460300 Tần Mục S3/S5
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
                            round_ing.append(self._exec_followup(ally, [top_e], mult=1.50, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))

                # --- POST-ACTION ENEMY REACTIONS ---
                # 460500 Ling lv2/4/7/10: [Thần Khí Chi Địa] procs when enemy acts!
                if than_khi_on_side.get(actor.side, 0) > 0:
                    ldt = next((e for e in enemies if e.alive and e.model_id == 460500 and e.soul_skill_lv >= 2), None)
                    if ldt and ldt.ling_proc_round < 6:
                        prob = 1.0 if ldt.soul_skill_lv >= 7 else 0.50
                        if self.rng.random() < prob:
                            ling_triggered.add(460500)
                            ldt.ling_proc_round += 1
                            tk_mult = 1.50 if ldt.soul_skill_lv >= 4 else 1.00
                            alive_a = [a for a in allies if a.alive]
                            if alive_a:
                                round_ing.append(self._exec_followup(ldt, alive_a, mult=tk_mult, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                                if ldt.soul_skill_lv >= 4 and (ldt.soul_skill_lv >= 7 or self.rng.random() < 0.50):
                                    for aa in alive_a:
                                        if aa.alive:
                                            buffs.apply(ldt, aa, "burn", 15, min(int(aa.max_hp * 0.03), int(ldt.atk * 0.60)))

                # 460300 Ling lv10: after any enemy acts, 60% free Rage on lowest-HP enemy (max 2/round)
                for en in [e for e in enemies if e.alive and e.model_id == 460300 and e.soul_skill_lv >= 10]:
                    if en.ling_proc_round < 2 and self.rng.random() < 0.60:
                        alive_a = [a for a in allies if a.alive]
                        if alive_a:
                            ling_triggered.add(460300)
                            en.ling_proc_round += 1
                            low_a = min(alive_a, key=lambda x: x.hp)
                            round_ing.append(self._exec_followup(en, [low_a], mult=3.00, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))

                # 460600 Tả Từ S3: counter normal + heal lowest-HP ally 15% Max HP (max 3/round)
                for en in [e for e in enemies if e.alive and e.model_id == 460600]:
                    if en.s3_triggers < 3 and actor.alive:
                        kits_triggered.add(460600)
                        en.s3_triggers += 1
                        cnt_act = self._exec_followup(en, [actor], mult=1.00, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered)
                        en_allies = [e for e in enemies if e.alive]
                        if en_allies:
                            low_a = min(en_allies, key=lambda x: x.hp / max(1, x.max_hp))
                            heal = self._heal_unit(en, low_a, int(low_a.max_hp * 0.15), allies, ling_triggered, gw_triggered)
                            cnt_act["action"][0]["attack"]["effect_list"].append(
                                {"hero_id": low_a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": low_a.hp, "battle_type": 0}
                            )
                        round_ing.append(cnt_act)

                # 460700 Tôn Quyền S3: every 5 hits taken -> team armor
                for en in [e for e in enemies if e.alive and e.model_id == 460700]:
                    en.hits_taken_team += 1
                    if en.hits_taken_team % 5 == 0 and en.s3_triggers < 1:
                        kits_triggered.add(460700)
                        en.s3_triggers += 1
                        arm_val = int(en.max_hp * 0.10)
                        for ea in [e for e in enemies if e.alive]:
                            self._grant_armor(ea, arm_val, allies, ant_triggered)

                # 470100 Hồn Triệu Vân Ling lv1: at end of ANY hero's turn, 50% chance for 1 free normal (no fury)
                for zv in [u for u in all_units if u.alive and u.model_id == 470100 and u.soul_skill_lv >= 1 and u.uid != actor.uid]:
                    zv_opp = [u for u in (e_units if zv.side == 0 else c_units) if u.alive]
                    if zv_opp and self.rng.random() < 0.50:
                        ling_triggered.add(470100)
                        zv.normal_count += 1
                        if zv.soul_skill_lv >= 2:
                            zv.dragon_stacks = min(7, zv.dragon_stacks + 1)
                        round_ing.append(self._exec_followup(zv, [zv_opp[0]], mult=1.50, allies=(c_units if zv.side == 0 else e_units), enemies=zv_opp, ling_trig=ling_triggered, ant_trig=ant_triggered))
                        if zv.soul_skill_lv >= 8 and zv.normal_count % 7 == 0 and any(x.alive for x in zv_opp):
                            round_ing.append(self._exec_followup(zv, [min([x for x in zv_opp if x.alive], key=lambda x: x.hp)], mult=4.00, allies=(c_units if zv.side == 0 else e_units), enemies=zv_opp, ling_trig=ling_triggered, ant_trig=ant_triggered))

                if not any(u.alive for u in e_units) or not any(u.alive for u in c_units):
                    break

            # 3) Round-after: DOT ticks (Nghiệp Hỏa + Burn) + Tả Từ Antique d1 + Buff expiration
            if any(u.alive for u in c_units) and any(u.alive for u in e_units):
                tick_items: list[dict[str, Any]] = []
                dead_after: list[int] = []
                for side_k in (0, 1):
                    if than_khi_on_side[side_k] > 0:
                        than_khi_on_side[side_k] -= 1
                for u in all_units:
                    if not u.alive:
                        continue
                    # 460600 Antique d1: end of round, convert 50% direct_dmg_taken to team armor
                    if u.model_id == 460600 and u.antique_tier >= 2 and u.direct_dmg_taken_round > 0:
                        ant_triggered.add(460600)
                        t_allies = [a for a in (c_units if u.side == 0 else e_units) if a.alive]
                        t_opp = [e for e in (e_units if u.side == 0 else c_units) if e.alive]
                        share = int((u.direct_dmg_taken_round * 0.50) / max(1, len(t_allies)))
                        for a in t_allies:
                            self._grant_armor(a, share, t_opp, ant_triggered)
                    if u.dot_dmg > 0:
                        dot_mult = 1.30 if (than_khi_on_side.get(u.side, 0) > 0) else 1.0  # 460500 Ling lv3
                        tick_items.extend(self._apply_damage(None, u, int(u.dot_dmg * dot_mult), False, effect_id=73, ignore_armor=True, allies=(c_units if u.side == 0 else e_units), enemies=(e_units if u.side == 0 else c_units), ling_trig=ling_triggered, ant_trig=ant_triggered))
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
                "ling_skills_triggered": sorted(ling_triggered),
                "god_weapons_triggered": sorted(gw_triggered),
                "antique_suits_triggered": sorted(ant_triggered),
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
        allies: list[UnitState] | None = None,
        enemies: list[UnitState] | None = None,
        ling_trig: set[int] | None = None,
        ant_trig: set[int] | None = None,
    ) -> list[dict[str, Any]]:
        t_allies = allies if allies is not None else []
        t_enemies = enemies if enemies is not None else []
        # 460700 Ling lv10 / 460800 Ling lv10 round immunity
        if target.immune_round:
            return [{"hero_id": target.uid, "effect": 15, "value": 0, "angle_changed": 0, "attack_flag": True, "is_critical": False, "last_hp": target.hp, "battle_type": 0}]
        # 460900 S3 / 460400 Antique d1 / 460700 Antique d1 full hit block
        if attacker is not None and target.block_hits > 0:
            target.block_hits -= 1
            return [{"hero_id": target.uid, "effect": 15, "value": 0, "angle_changed": 0, "attack_flag": True, "is_critical": False, "last_hp": target.hp, "battle_type": 0}]

        items: list[dict[str, Any]] = []
        dmg = max(1, int(raw_dmg))

        # 460600 Tả Từ Ling lv2..9: [Thân Ngoại Hóa Thân] absorbs damage for top-ATK ally (and Tả Từ at lv5)
        tt = next((a for a in t_allies if a.alive and a.model_id == 460600 and a.clone_hp > 0), None)
        if tt and attacker is not None:
            top_a = max([a for a in t_allies if a.alive], key=lambda x: x.atk)
            if target.uid == top_a.uid or (tt.soul_skill_lv >= 5 and target.uid == tt.uid):
                if ling_trig is not None:
                    ling_trig.add(460600)
                share_ratio = 0.50 if tt.soul_skill_lv >= 9 else 1.0
                abs_c = min(tt.clone_hp, int(dmg * share_ratio))
                tt.clone_hp -= abs_c
                dmg = max(0, dmg - abs_c)
                if tt.clone_hp <= 0 and tt.soul_skill_lv >= 6:
                    tt.clone_debuff_stacks = min(3, tt.clone_debuff_stacks + 1)

        if not ignore_armor and target.armor > 0 and dmg > 0:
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
            # 460800 Lưu Bị Ling lv10: fatal damage immunity for other allies (max 3/battle)
            if target.hp - dmg <= 0:
                lb = next((a for a in t_allies if a.alive and a.model_id == 460800 and a.uid != target.uid and a.fatal_saves_left > 0), None)
                if lb:
                    if ling_trig is not None:
                        ling_trig.add(460800)
                    lb.fatal_saves_left -= 1
                    target.immune_round = True
                    dmg = max(0, target.hp - 1)
            target.hp = max(0, target.hp - dmg)
            target.dmg_taken_round += dmg
            if attacker is not None:
                target.direct_dmg_taken_round += dmg
                attacker.total_damage += dmg
            # 460700 Tôn Quyền Ling lv10: protect ally when damage taken reaches 50% of round_start_hp (1x/round)
            if target.alive and target.round_start_hp > 0 and target.dmg_taken_round >= int(target.round_start_hp * 0.50):
                tq = next((a for a in t_allies if a.alive and a.model_id == 460700 and a.soul_skill_lv >= 10 and a.ling_proc_round < 1), None)
                if tq:
                    if ling_trig is not None:
                        ling_trig.add(460700)
                    tq.ling_proc_round += 1
                    target.immune_round = True
            # 460600 Antique d1: 25% of direct dmg taken heals lowest-HP ally
            if attacker is not None and target.model_id == 460600 and target.antique_tier >= 2 and t_allies:
                if ant_trig is not None:
                    ant_trig.add(460600)
                low_a = min([a for a in t_allies if a.alive], key=lambda x: x.hp / max(1, x.max_hp))
                h_amt = min(low_a.max_hp - low_a.hp, int(dmg * 0.25))
                low_a.hp += h_amt
                target.total_heal += h_amt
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
            eff_items.extend(self._apply_damage(None, t, dmg, False, effect_id=9, allies=enemies, enemies=allies))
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
        ling_triggered: set[int],
        gw_triggered: set[int],
        ant_triggered: set[int],
        than_khi_on_side: dict[int, int],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        mid = actor.model_id
        rage_cost = 150 if actor.ao_giac_turns > 0 else 100  # 460400 Ling lv1 [Ảo Giác]
        use_rage = actor.nuqi >= rage_cost
        extra_actions: list[dict[str, Any]] = []
        actor.action_count += 1

        # Team passive auras
        ally_has_ldt = any(a.model_id == 460500 for a in allies)
        ally_has_sq = any(a.model_id == 460700 for a in allies)
        ally_lb = next((a for a in allies if a.model_id == 460800), None)
        ally_sq_ant = any(a.model_id == 460700 and a.antique_tier >= 1 for a in allies)
        enemy_has_zf = any(e.model_id == 460900 for e in enemies)
        enemy_zf_gw = any(e.model_id == 460900 and e.god_weapon_lv >= 7 for e in enemies)
        enemy_has_tt = any(e.model_id == 460600 for e in enemies)
        enemy_tt = next((e for e in enemies if e.model_id == 460600), None)
        enemy_has_tyu = any(e.model_id == 460400 for e in enemies)
        enemy_sq_ant = any(e.model_id == 460700 and e.antique_tier >= 1 for e in enemies)
        enemy_lb = next((e for e in enemies if e.model_id == 460800), None)

        if enemy_zf_gw:
            gw_triggered.add(460900)
        if enemy_sq_ant:
            ant_triggered.add(460700)

        # Pre-Rage triggers
        if use_rage:
            # 460400 Ling lv4: before Rage, apply [Tỏa Hồn Định Thân] if >3 alive enemies
            if mid == 460400 and actor.soul_skill_lv >= 4 and len(enemies) > 3 and actor.ling_proc_round < 1:
                ling_triggered.add(460400)
                actor.ling_proc_round += 1
                top_e = max(enemies, key=lambda x: x.atk)
                top_e.locked_turns = 1
                actor.lock_soul_uid = top_e.uid
            # 460600 Ling lv4: before Rage, sacrifice clone -> 50% Max HP to team armor
            elif mid == 460600 and actor.soul_skill_lv >= 4 and actor.clone_hp > 0:
                ling_triggered.add(460600)
                arm_share = int((actor.clone_max_hp * 0.50) / max(1, len(allies)))
                actor.clone_hp = 0
                for a in allies:
                    self._grant_armor(a, arm_share, enemies, ant_triggered)
                if actor.soul_skill_lv >= 6:
                    actor.clone_debuff_stacks = min(3, actor.clone_debuff_stacks + 1)
            # 460900 Ling lv10: before Rage, strip enemy armor
            elif mid == 460900 and actor.soul_skill_lv >= 10:
                ling_triggered.add(460900)
                for en in enemies:
                    en.armor = 0
            # 470100 Ling lv6: before first Rage, +3 [Long Dận]
            elif mid == 470100 and actor.soul_skill_lv >= 6 and actor.rage_casts == 0:
                ling_triggered.add(470100)
                actor.dragon_stacks = min(7, actor.dragon_stacks + 3)

        if use_rage:
            if mid == 460300:
                spent = actor.nuqi
                actor.nuqi = 0
                nuqi_delta = -spent
                mult = 4.00 * (1.0 + min(0.50, (spent // 10) * 0.02))
            else:
                actor.nuqi = max(0, actor.nuqi - rage_cost)
                nuqi_delta = -rage_cost
                mult = 2.00
            skill_no = actor.rage_skill
        else:
            gain = 25 if enemy_has_tyu else 50
            if actor.ao_giac_turns > 0:
                gain = gain // 2  # 460400 Ling lv5
            actor.nuqi = min(200, actor.nuqi + gain)
            nuqi_delta = gain
            skill_no = actor.normal_skill
            mult = 1.50 if mid == 470100 else 1.00
            if mid == 470100:
                actor.normal_count += 1
                if actor.soul_skill_lv >= 2:
                    ling_triggered.add(470100)
                    actor.dragon_stacks = min(7, actor.dragon_stacks + 1)

        # Target selection & multipliers
        targets: list[UnitState] = []
        if use_rage:
            if mid in (460100, 460200, 460400, 460500, 460600, 460900):
                kits_triggered.add(mid)
                mult = 1.30
                targets = list(enemies)
                if mid == 460100:
                    actor.rage_casts += 1
            elif mid == 460300:
                kits_triggered.add(mid)
                targets = [max(enemies, key=lambda u: u.atk)]
                # 460300 GW E1 (lv >= 4): if target fury < self fury -> +30% dmg
                if actor.god_weapon_lv >= 4 and targets[0].nuqi < 100:
                    gw_triggered.add(460300)
                    mult *= 1.30
            elif mid == 460700:
                kits_triggered.add(mid)
                mult = 4.00
                targets = [enemies[0]]
            elif mid == 460800:
                kits_triggered.add(mid)
                mult = 2.00
                targets = self.rng.sample(enemies, k=min(3, len(enemies)))
            elif mid == 470100:
                kits_triggered.add(mid)
                mult = 4.00 * (1.0 + actor.rage_dmg_stacks * 0.10)  # Ling lv9
                n_tg = min(len(enemies), 1 + min(3, actor.rage_casts))
                targets = sorted(enemies, key=lambda u: u.hp)[:n_tg]
                actor.rage_casts += 1
                actor.dragon_stacks = min(7, actor.dragon_stacks + 1)
                if actor.soul_skill_lv >= 9:
                    ling_triggered.add(470100)
                    actor.rage_dmg_stacks = min(5, actor.rage_dmg_stacks + 1)
            else:
                targets = self.rng.sample(enemies, k=min(3 if actor.prof in (3, 4) else 2, len(enemies)))
            # 460800 Antique d0: +10% rage mult for other allies per Lưu Bị action (max 30%)
            if ally_lb and ally_lb.uid != actor.uid and ally_lb.lb_rage_bonus > 0:
                ant_triggered.add(460800)
                mult *= (1.0 + ally_lb.lb_rage_bonus)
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
        crit_any = False

        # --- Rage-cast ally buffs / heals / armor ---
        if use_rage:
            if mid == 460600:
                heal_pct = 0.225 if actor.antique_tier >= 1 else 0.15  # Antique d0: +50% rage heal
                if actor.antique_tier >= 1:
                    ant_triggered.add(460600)
                for a in allies:
                    heal = self._heal_unit(actor, a, int(a.max_hp * heal_pct), enemies, ling_triggered, gw_triggered)
                    eff_items.append({"hero_id": a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": a.hp, "battle_type": 0})
                    if actor.antique_tier >= 1 and a.nuqi <= 50:
                        a.nuqi = min(200, a.nuqi + 50)
                # Ling lv2/3: spawn [Thân Ngoại Hóa Thân]
                if actor.soul_skill_lv >= 2:
                    ling_triggered.add(460600)
                    actor.clone_max_hp = int(actor.max_hp * (1.0 if actor.soul_skill_lv >= 3 else 0.5))
                    actor.clone_hp = actor.clone_max_hp
            elif mid == 460700:
                arm = int(actor.max_hp * 0.15)
                for a in allies:
                    self._grant_armor(a, arm, enemies, ant_triggered)
                    bchanges.append(buffs.apply(actor, a, "shield", 2, arm * 0.2))
                # Ling lv1/8: [Hoàng Quyền]; Ling lv3: [Đế Uy]
                if actor.soul_skill_lv >= 1:
                    ling_triggered.add(460700)
                    hq_targets = allies if actor.soul_skill_lv >= 8 else allies[:3]
                    for a in hq_targets:
                        bchanges.append(buffs.apply(actor, a, "hoang_quyen", 2, 1.0))
                if actor.soul_skill_lv >= 3:
                    ling_triggered.add(460700)
                    for a in sorted(allies, key=lambda x: -x.atk)[:2]:
                        bchanges.append(buffs.apply(actor, a, "de_uy", 2, 1.0))
            elif mid == 460800:
                v_val = 0.30 if actor.soul_skill_lv >= 6 else 0.15
                if actor.soul_skill_lv >= 2:
                    ling_triggered.add(460800)
                    for a in allies:
                        bchanges.append(buffs.apply(actor, a, "dmg_up", 2, v_val))
                        bchanges.append(buffs.apply(actor, a, "dmg_red", 2, v_val))
                else:
                    for a in allies:
                        bchanges.append(buffs.apply(actor, a, "dmg_up" if a.prof in (2, 3) else "dmg_red", 2, v_val))
                if actor.soul_skill_lv >= 5:
                    ling_triggered.add(460800)
                    n_ht = 2 if actor.soul_skill_lv >= 9 else 1
                    for a in sorted(allies, key=lambda x: -x.atk)[:n_ht]:
                        a.hoang_tru_turns = max(a.hoang_tru_turns, 1)
                        bchanges.append(buffs.apply(actor, a, "hoang_tru", 1, 1.0))
            elif mid == 460900:
                pz_val = 0.20 if actor.soul_skill_lv >= 1 else 0.10
                if actor.soul_skill_lv >= 1:
                    ling_triggered.add(460900)
                for a in allies:
                    bchanges.append(buffs.apply(actor, a, "dmg_up", 2, pz_val))
                    bchanges.append(buffs.apply(actor, a, "dmg_red", 2, pz_val))
            elif actor.prof == 4:
                for a in sorted(allies, key=lambda u: u.hp / max(1, u.max_hp))[:2]:
                    heal = self._heal_unit(actor, a, int(actor.atk * 1.8), enemies, ling_triggered, gw_triggered)
                    eff_items.append({"hero_id": a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": a.hp, "battle_type": 0})

        eff_atk = actor.effective_atk(enemy_has_zf=enemy_has_zf, ally_has_sq=ally_has_sq)
        crit_rate = actor.crit_rate + (0.15 if ally_has_ldt else 0.0) + actor.u_do_stacks * 0.05 + actor.gw_stacks * 0.03
        crit_dmg = actor.crit_dmg + (0.15 if ally_has_ldt else 0.0) + actor.u_do_stacks * 0.05 + actor.gw_stacks * 0.03
        final_dmg_mult = 1.0 + actor.dmg_bonus + actor.dragon_stacks * 0.05 + sum(b.value for b in actor.buffs if b.kind == "dmg_up")
        if ally_has_sq:
            final_dmg_mult += 0.15
        if ally_lb and ally_lb.soul_skill_lv >= 3:
            ling_triggered.add(460800)
            final_dmg_mult += 0.15  # 460800 Ling lv3
        if actor.model_id == 460300 and actor.soul_skill_lv >= 4 and actor.u_do_stacks >= 6:
            ling_triggered.add(460300)
            final_dmg_mult += 0.25  # [Diên Khang Bá Thể]
        if actor.model_id == 470100 and actor.soul_skill_lv >= 6 and actor.dragon_stacks >= 7:
            ling_triggered.add(470100)
            final_dmg_mult += 0.25  # [Thường Thắng]
        if actor.model_id == 460300 and actor.no_kill_stacks > 0:
            ant_triggered.add(460300)
            final_dmg_mult += actor.no_kill_stacks * (0.15 if actor.antique_tier >= 2 else 0.10)
        if enemy_has_zf:
            final_dmg_mult -= 0.20
            if actor.lietsach_stacks > 0 and any(e.model_id == 460900 and e.soul_skill_lv >= 5 for e in enemies):
                ling_triggered.add(460900)
                final_dmg_mult -= 0.20  # 460900 Ling lv5
        if actor.ao_giac_turns > 0 and any(e.model_id == 460400 and e.soul_skill_lv >= 2 for e in enemies):
            ling_triggered.add(460400)
            final_dmg_mult -= 0.25  # 460400 Ling lv2
        if enemy_tt and enemy_tt.clone_debuff_stacks > 0:
            final_dmg_mult -= enemy_tt.clone_debuff_stacks * 0.15
        if actor.has_buff("linked") and any(e.model_id == 460100 and e.god_weapon_lv >= 4 for e in enemies):
            gw_triggered.add(460100)
            final_dmg_mult -= 0.25  # 460100 GW E1

        for t in targets:
            eff_def = t.effective_def()
            t_red = t.dmg_reduce + t.dragon_stacks * 0.05 + sum(b.value for b in t.buffs if b.kind == "dmg_red") + (0.15 if enemy_has_tt else 0.0)
            if enemy_sq_ant:
                t_red += 0.25  # 460700 Antique d0
            if enemy_lb and enemy_lb.soul_skill_lv >= 3:
                t_red += 0.15  # 460800 Ling lv3
            if t.model_id == 460200 and t.god_weapon_lv >= 4 and actor.phuluc_stacks > 0:
                gw_triggered.add(460200)
                t_red += 0.30  # 460200 GW E1
            if enemy_tt and enemy_tt.clone_hp > 0 and enemy_tt.soul_skill_lv >= 8:
                t_red += 0.30  # 460600 Ling lv8

            t_vuln = sum(b.value for b in t.buffs if b.kind == "vuln_up")
            if mid == 460100 and actor.soul_skill_lv >= 8 and t.has_buff("linked"):
                ling_triggered.add(460100)
                t_vuln += 0.25  # 460100 Ling lv8
            if mid == 460200 and actor.god_weapon_lv >= 7 and t.phuluc_stacks > 0:
                gw_triggered.add(460200)
                t_vuln += t.phuluc_stacks * 0.06  # 460200 GW E2
            if t.phuluc_stacks > 0 and any(a.model_id == 460200 and a.soul_skill_lv >= 6 for a in allies):
                t_vuln += t.phuluc_stacks * 0.03  # 460200 Ling lv6 [Phù Ấn]

            t_crit_res = t.crit_res
            if t.has_buff("linked") and any(a.model_id == 460100 and a.god_weapon_lv >= 7 for a in allies):
                gw_triggered.add(460100)
                t_crit_res = max(0.0, t_crit_res - 0.15)  # 460100 GW E2

            is_crit = self.rng.random() < max(0.05, min(0.95, crit_rate - t_crit_res))
            if is_crit:
                crit_any = True
            base = max(eff_atk - int(eff_def * 0.45), int(eff_atk * 0.35))
            dmg = int(base * mult * max(0.35, final_dmg_mult + t_vuln - t_red) * (crit_dmg if is_crit else 1.0) * self.rng.uniform(0.93, 1.07))
            if enemy_zf_gw:
                dmg = int(dmg * 0.85)  # 460900 GW E2 -15% accuracy
            pierce = (703006 in actor_strats and use_rage)
            eff_items.extend(self._apply_damage(actor, t, dmg, is_crit, effect_id=(213 if pierce else 9), ignore_armor=pierce, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))

            # 460100 Ling lv9: splash 30% dmg to other [Liên Kết] enemies (cap 200% ATK)
            if mid == 460100 and actor.soul_skill_lv >= 9 and t.has_buff("linked"):
                ling_triggered.add(460100)
                sp = min(int(dmg * 0.30), int(eff_atk * 2.00))
                for oe in enemies:
                    if oe.alive and oe.uid != t.uid and oe.has_buff("linked"):
                        eff_items.extend(self._apply_damage(actor, oe, sp, False, effect_id=9, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                        if not oe.alive:
                            dead.append(oe.uid)
                            killed_any = True

            # 460100 Antique d1: attacking [Liên Kết] target steals 50 fury & splits among alive allies
            if mid == 460100 and actor.antique_tier >= 2 and t.has_buff("linked") and t.alive:
                ant_triggered.add(460100)
                stole = min(50, t.nuqi)
                t.nuqi -= stole
                if stole > 0 and allies:
                    per_a = max(1, stole // len(allies))
                    for a in allies:
                        a.nuqi = min(200, a.nuqi + per_a)

            # 460200 Antique d1: attacking immediately detonates 1 [Phù Lục]
            if mid == 460200 and actor.antique_tier >= 2 and t.alive and t.phuluc_stacks > 0:
                ant_triggered.add(460200)
                pl_dmg = int(eff_atk * 1.20 * (1.0 + actor.phuluc_bonus))
                eff_items.extend(self._apply_damage(actor, t, pl_dmg, False, effect_id=9, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))

            # 460300 Ling lv2/7/9: Rage fixed Max HP dmg + [Mục Thần]
            if mid == 460300 and use_rage and actor.soul_skill_lv >= 2 and t.alive:
                ling_triggered.add(460300)
                pct = 0.15 + t.muc_than_stacks * 0.015
                fdmg = min(int(t.max_hp * pct), int(eff_atk * 3.00))
                eff_items.extend(self._apply_damage(actor, t, fdmg, False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                t.muc_than_stacks = min(10, t.muc_than_stacks + 1)
                if actor.soul_skill_lv >= 9 and t.muc_than_stacks >= 10 and t.alive:
                    burst = min(int(t.max_hp * 0.25), int(eff_atk * 2.50))
                    eff_items.extend(self._apply_damage(actor, t, burst, False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                    t.muc_than_stacks = 0

            # 460700 Ling lv3/7 [Đế Uy]: ally deals extra 10% (20% at lv7) of TQ Max HP fixed dmg
            if actor.has_buff("de_uy") and t.alive:
                tq_a = next((a for a in allies if a.alive and a.model_id == 460700 and a.soul_skill_lv >= 3), None)
                if tq_a:
                    ling_triggered.add(460700)
                    du_pct = 0.20 if tq_a.soul_skill_lv >= 7 else 0.10
                    eff_items.extend(self._apply_damage(actor, t, int(tq_a.max_hp * du_pct), False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))

            # 470100 Ling lv5: post-Rage fixed dmg = 50% ATK * dragon_stacks; lv10 normal strips shield/block_hits
            if mid == 470100 and t.alive:
                if use_rage and actor.soul_skill_lv >= 5 and actor.dragon_stacks > 0:
                    ling_triggered.add(470100)
                    eff_items.extend(self._apply_damage(actor, t, int(eff_atk * 0.50 * actor.dragon_stacks), False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                if not use_rage and actor.soul_skill_lv >= 10:
                    ling_triggered.add(470100)
                    t.shield = 0
                    t.block_hits = 0

            # 470100 S3: normal splashes 50% dmg to lowest-HP enemy
            if not use_rage and mid == 470100:
                kits_triggered.add(470100)
                alive_e = [e for e in enemies if e.alive and e.uid != t.uid]
                if alive_e:
                    low_e = min(alive_e, key=lambda u: u.hp)
                    eff_items.extend(self._apply_damage(actor, low_e, int(dmg * 0.50), False, effect_id=9, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                    if not low_e.alive:
                        dead.append(low_e.uid)
                        killed_any = True

            # 460200 Antique d0: when Gia Cát Quả is hit, 50% apply [Phù Lục] to attacker
            if t.model_id == 460200 and t.antique_tier >= 1 and self.rng.random() < 0.50:
                ant_triggered.add(460200)
                actor.phuluc_stacks += 1
                bchanges.append(buffs.apply(t, actor, "talisman", 2, 1.0))

            # Target reactive procs on being hit (Hoàng Quyền, Liệt Thạch, Tôn Quyền lv5, Trương Phi Antique d1, Triệu Vân lv3/7)
            if t.alive:
                # 460700 Ling lv1/7 [Hoàng Quyền] reflect
                if t.has_buff("hoang_quyen"):
                    tq_e = next((e for e in enemies if e.alive and e.model_id == 460700 and e.soul_skill_lv >= 1 and e.ling_proc_round < 3), None)
                    if tq_e and actor.alive:
                        ling_triggered.add(460700)
                        tq_e.ling_proc_round += 1
                        hq_pct = 0.20 if tq_e.soul_skill_lv >= 7 else 0.10
                        eff_items.extend(self._apply_damage(tq_e, actor, int(tq_e.max_hp * hq_pct), False, effect_id=9, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # 460700 Ling lv5: TQ gains 10% Max HP armor when hit (max 5/round)
                if t.model_id == 460700 and t.soul_skill_lv >= 5 and t.ling_proc_round < 5:
                    ling_triggered.add(460700)
                    t.ling_proc_round += 1
                    self._grant_armor(t, int(t.max_hp * 0.10), allies, ant_triggered)
                # 460900 Ling lv4: when Trương Phi is hit, +1 [Liệt Thạch Kinh Sa] on attacker
                if t.model_id == 460900 and t.soul_skill_lv >= 4:
                    ling_triggered.add(460900)
                    actor.lietsach_stacks = min(5, actor.lietsach_stacks + 1)
                # 460900 Antique d1: when Trương Phi is hit, counter 15% ZP Max HP (max 5/round)
                if t.model_id == 460900 and t.antique_tier >= 2 and t.ant_proc_round < 5 and actor.alive:
                    ant_triggered.add(460900)
                    t.ant_proc_round += 1
                    eff_items.extend(self._apply_damage(t, actor, int(t.max_hp * 0.15), False, effect_id=9, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # 460900 Ling lv2/7/8: [Liệt Thạch Kinh Sa] procs when marked target is hit
                if t.lietsach_stacks > 0:
                    zf_a = next((a for a in allies if a.alive and a.model_id == 460900 and a.soul_skill_lv >= 2), None)
                    if zf_a:
                        ling_triggered.add(460900)
                        hits_ls = 2 if (zf_a.soul_skill_lv >= 7 and t.hp >= t.max_hp * 0.50) else 1
                        ls_dmg = int(zf_a.max_hp * 0.03 * t.lietsach_stacks * hits_ls)
                        eff_items.extend(self._apply_damage(zf_a, t, ls_dmg, False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                        if zf_a.soul_skill_lv >= 8 and t.lietsach_stacks >= 5 and zf_a.ling_proc_round < 1 and t.alive:
                            zf_a.ling_proc_round += 1
                            eff_items.extend(self._apply_damage(zf_a, t, int(zf_a.max_hp * 0.25), False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # 470100 Ling lv3/7: Triệu Vân counter-attack when hit
                if t.model_id == 470100 and t.soul_skill_lv >= 3 and actor.alive:
                    cap_c = 2 if t.soul_skill_lv >= 7 else 1
                    prob_c = 0.60 if t.soul_skill_lv >= 7 else 0.40
                    if t.ling_proc_round < cap_c and self.rng.random() < prob_c:
                        ling_triggered.add(470100)
                        t.ling_proc_round += 1
                        extra_actions.append(self._exec_followup(t, [actor], mult=1.50, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))

            if not t.alive:
                dead.append(t.uid)
                killed_any = True
                # 460400 GW E1 (lv >= 4): on death by enemy skill, deal 25% of Tư Ấu U Max HP pierce dmg to killer
                if t.model_id == 460400 and t.god_weapon_lv >= 4 and actor.alive:
                    gw_triggered.add(460400)
                    eff_items.extend(self._apply_damage(t, actor, int(t.max_hp * 0.25), False, effect_id=9, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # 460500 Antique d0: when any unit dies, apply 1 [Nghiệp Hỏa] to all enemies of Dục Tú
                for ldt_u in [u for u in allies + enemies if u.alive and u.model_id == 460500 and u.antique_tier >= 1]:
                    ant_triggered.add(460500)
                    opp_list = enemies if ldt_u.side == actor.side else allies
                    for oe in opp_list:
                        if oe.alive:
                            bchanges.append(buffs.apply(ldt_u, oe, "burn", 15, min(int(oe.max_hp * 0.03), int(ldt_u.atk * 0.60))))
                # 460300 Ling lv6: when [Mục Thần] enemy dies, spread 1 stack to remaining enemies
                if t.muc_than_stacks > 0 and any(a.model_id == 460300 and a.soul_skill_lv >= 6 for a in allies):
                    ling_triggered.add(460300)
                    for oe in enemies:
                        if oe.alive:
                            oe.muc_than_stacks = min(10, oe.muc_than_stacks + 1)
                # 460200 Ling lv10: when [Phù Lục] enemy dies, detonate [Phù Lục] on other marked enemies
                if t.phuluc_stacks > 0:
                    gcq = next((a for a in allies if a.alive and a.model_id == 460200 and a.soul_skill_lv >= 10), None)
                    if gcq:
                        ling_triggered.add(460200)
                        for oe in enemies:
                            if oe.alive and oe.phuluc_stacks > 0:
                                eff_items.extend(self._apply_damage(gcq, oe, int(gcq.atk * 1.20 * (1.0 + gcq.phuluc_bonus)), False, effect_id=9, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                continue

            # --- Debuffs applied on hit ---
            if not use_rage and mid == 460200 and actor.soul_skill_lv >= 3:
                ling_triggered.add(460200)
                t.phuluc_stacks += 1
                bchanges.append(buffs.apply(actor, t, "talisman", 2, 1.0))

            if use_rage:
                if mid == 460100:
                    bchanges.append(buffs.apply(actor, t, "linked", 2, 1.0))
                elif mid == 460200:
                    t.phuluc_stacks += 1
                    if actor.soul_skill_lv >= 9:
                        actor.phuluc_bonus = min(1.0, actor.phuluc_bonus + 0.01)
                    bchanges.append(buffs.apply(actor, t, "talisman", 2, 1.0))
                elif mid == 460400:
                    bchanges.append(buffs.apply(actor, t, "vuln_up", 1, 0.15))
                    if actor.god_weapon_lv >= 7:
                        gw_triggered.add(460400)
                        t.nuqi = max(0, t.nuqi - 25)  # GW E2
                    if actor.antique_tier >= 1:
                        ant_triggered.add(460400)
                        t.speed = max(50, int(t.speed * 0.85))  # Antique d0
                    if not t.is_control_immune() and self.rng.random() < 0.45:
                        if t.control_absorb > 0:
                            t.control_absorb -= 1
                            eff_items.append({"hero_id": t.uid, "effect": 203, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
                        else:
                            bchanges.append(buffs.apply(actor, t, "stun", 1, 1.0))
                            eff_items.append({"hero_id": t.uid, "effect": 44, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
                elif mid == 460500:
                    nh_prob = 1.0 if actor.soul_skill_lv >= 5 else 0.50
                    if self.rng.random() < nh_prob:
                        if actor.soul_skill_lv >= 5:
                            ling_triggered.add(460500)
                        nh_dmg = min(int(t.max_hp * 0.03), int(eff_atk * 0.60))
                        bchanges.append(buffs.apply(actor, t, "burn", 15, nh_dmg))
                    # Ling lv6: if [Thần Khí Chi Địa] already active, deal 15% Max HP fixed dmg (cap 150% ATK)
                    if actor.soul_skill_lv >= 6 and than_khi_on_side.get(t.side, 0) > 0:
                        ling_triggered.add(460500)
                        eff_items.extend(self._apply_damage(actor, t, min(int(t.max_hp * 0.15), int(eff_atk * 1.50)), False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                elif mid == 460600 and actor.soul_skill_lv >= 1:
                    ling_triggered.add(460600)
                    bchanges.append(buffs.apply(actor, t, "def_down", 2, 0.15))
                elif mid == 460900 and actor.soul_skill_lv >= 2:
                    ling_triggered.add(460900)
                    t.lietsach_stacks = min(5, t.lietsach_stacks + 1)

        # Post-Rage target-wide effects
        if use_rage:
            if mid == 460400 and actor.soul_skill_lv >= 1:
                ling_triggered.add(460400)
                n_ag = 2 if actor.soul_skill_lv >= 3 else 1
                for en in sorted([e for e in enemies if e.alive], key=lambda x: -x.atk)[:n_ag]:
                    en.ao_giac_turns = max(en.ao_giac_turns, 1)
            elif mid == 460500 and actor.soul_skill_lv >= 2:
                ling_triggered.add(460500)
                than_khi_on_side[1 - actor.side] = 2
            elif mid == 460900 and actor.soul_skill_lv >= 9:
                ling_triggered.add(460900)
                for en in sorted([e for e in enemies if e.alive], key=lambda x: -x.atk)[:2]:
                    en.pha_dam_turns = max(en.pha_dam_turns, 1)

        act: dict[str, Any] = {
            "action_type": 0,
            "sequential": 1,
            "attack": {"battle_object": {"fighter_type": 0, "id": actor.uid}, "skill_no": skill_no, "angle_changed": nuqi_delta, "effect_list": eff_items},
        }
        if bchanges:
            act["buff_change"] = bchanges
        main_ha = {"action": [act], "action_result": {"dead_target_list": list(dict.fromkeys(dead))}}

        # --- END-OF-PERSONAL-TURN FOLLOW-UPS & PROCS (Base + Ling + GW + Antique) ---
        alive_e = [e for e in enemies if e.alive]
        if actor.alive:
            # 460800 Antique d0: +10% rage mult for allies per Lưu Bị action (max 30%)
            if mid == 460800 and actor.antique_tier >= 1:
                ant_triggered.add(460800)
                actor.lb_rage_bonus = min(0.30, actor.lb_rage_bonus + 0.10)
            # 470100 GW E1/E2: +3% crit / +3% crit_dmg per action (max 10)
            if mid == 470100 and actor.god_weapon_lv >= 4:
                gw_triggered.add(470100)
                actor.gw_stacks = min(10, actor.gw_stacks + 1)
            # 460300 Ling lv1: +1 [U Đô Huyết Mạch] per action (max 6)
            if mid == 460300 and actor.soul_skill_lv >= 1:
                ling_triggered.add(460300)
                actor.u_do_stacks = min(6, actor.u_do_stacks + 1)

        if actor.alive and alive_e:
            if mid == 460100:
                linked = [e for e in alive_e if e.has_buff("linked")]
                if linked:
                    kits_triggered.add(460100)
                    extra_actions.append(self._exec_followup(actor, [linked[0]], mult=2.00, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                if killed_any and (actor.soul_skill_lv >= 6 or self.rng.random() < 0.30):
                    if actor.soul_skill_lv >= 6:
                        ling_triggered.add(460100)
                    extra_actions.append(self._exec_followup(actor, alive_e, mult=1.00, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
            elif mid == 460200:
                if actor.soul_skill_lv >= 4:
                    ling_triggered.add(460200)
                    self.rng.choice(alive_e).phuluc_stacks += 1
                talis = [e for e in alive_e if e.has_buff("talisman") or e.phuluc_stacks > 0]
                if talis:
                    kits_triggered.add(460200)
                    extra_actions.append(self._exec_followup(actor, [talis[0]], mult=2.00 * (1.0 + actor.phuluc_bonus), allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # Ling lv8: 50% recast Rage at 40% dmg
                if use_rage and actor.soul_skill_lv >= 8 and self.rng.random() < 0.50:
                    ling_triggered.add(460200)
                    extra_actions.append(self._exec_followup(actor, alive_e, mult=0.52, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
            elif mid == 460300:
                # GW E2 (lv >= 7): drain 25 fury from target (max 3/round)
                if actor.god_weapon_lv >= 7 and actor.gw_proc_round < 3 and targets:
                    gw_triggered.add(460300)
                    actor.gw_proc_round += 1
                    stole = min(25, targets[0].nuqi)
                    targets[0].nuqi -= stole
                    actor.nuqi = min(200, actor.nuqi + stole)
                # Ling lv5: +1 [Mục Thần] on highest-ATK enemy
                if actor.soul_skill_lv >= 5:
                    ling_triggered.add(460300)
                    max(alive_e, key=lambda x: x.atk).muc_than_stacks = min(10, max(alive_e, key=lambda x: x.atk).muc_than_stacks + 1)
                # Ling lv8: every 3 actions -> 100% ATK fixed AOE
                if actor.soul_skill_lv >= 8 and actor.action_count % 3 == 0:
                    ling_triggered.add(460300)
                    extra_actions.append(self._exec_followup(actor, alive_e, mult=1.00, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # Antique d0/d1: no-kill stacking + pierce AOE
                if actor.antique_tier >= 1:
                    ant_triggered.add(460300)
                    max_st = 4 if actor.antique_tier >= 2 else 3
                    if killed_any:
                        actor.no_kill_stacks = 0
                        if actor.ant_proc_round < 2:
                            actor.ant_proc_round += 1
                            extra_actions.append(self._exec_followup(actor, alive_e, mult=1.00, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                    else:
                        actor.no_kill_stacks = min(max_st, actor.no_kill_stacks + 1)
                        if actor.antique_tier >= 2 and actor.ant_proc_round < 2:
                            actor.ant_proc_round += 1
                            extra_actions.append(self._exec_followup(actor, alive_e, mult=1.00, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
            elif mid == 460500:
                # S3: 80% ATK AOE
                extra_actions.append(self._exec_followup(actor, alive_e, mult=0.80, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # GW E2 (lv >= 7): after Rage, 30% + 5%*burning chance extra follow-up (max 2/round)
                if use_rage and actor.god_weapon_lv >= 7 and actor.gw_proc_round < 2:
                    burn_cnt = sum(1 for e in alive_e if e.dot_dmg > 0)
                    if self.rng.random() < (0.30 + 0.05 * burn_cnt):
                        gw_triggered.add(460500)
                        actor.gw_proc_round += 1
                        extra_actions.append(self._exec_followup(actor, alive_e, mult=0.80, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # Antique d1: post-action detonate all [Nghiệp Hỏa] on enemies (max 3/round)
                if actor.antique_tier >= 2 and actor.ant_proc_round < 3:
                    burning = [e for e in alive_e if e.dot_dmg > 0]
                    if burning:
                        ant_triggered.add(460500)
                        actor.ant_proc_round += 1
                        det_items: list[dict[str, Any]] = []
                        det_dead: list[int] = []
                        for be in burning:
                            det_items.extend(self._apply_damage(actor, be, be.dot_dmg, False, effect_id=73, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                            if not be.alive:
                                det_dead.append(be.uid)
                        extra_actions.append({"action": [{"action_type": 1, "effect": [{"effect_list": det_items}]}], "action_result": {"dead_target_list": det_dead}})
            elif mid == 460700:
                # Ling lv2: end of TQ turn -> split current armor as fixed dmg across all enemies (cap 100% TQ Max HP)
                if actor.soul_skill_lv >= 2 and actor.armor > 0:
                    ling_triggered.add(460700)
                    total_d = min(actor.armor, actor.max_hp)
                    per_e = max(1, total_d // len(alive_e))
                    det_items = []
                    det_dead = []
                    for oe in alive_e:
                        det_items.extend(self._apply_damage(actor, oe, per_e, False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                        if not oe.alive:
                            det_dead.append(oe.uid)
                    extra_actions.append({"action": [{"action_type": 1, "effect": [{"effect_list": det_items}]}], "action_result": {"dead_target_list": det_dead}})
                # Ling lv9: end of TQ turn -> gain armor = stolen_hp_pool
                if actor.soul_skill_lv >= 9 and actor.stolen_hp_pool > 0:
                    ling_triggered.add(460700)
                    self._grant_armor(actor, actor.stolen_hp_pool, enemies, ant_triggered)
            elif mid == 460800 and use_rage and actor.soul_skill_lv >= 4:
                # Ling lv4: post-Rage, highest-ATK other ally casts free Rage!
                other_a = [a for a in allies if a.alive and a.uid != actor.uid]
                if other_a:
                    ling_triggered.add(460800)
                    top_a = max(other_a, key=lambda x: x.atk)
                    extra_actions.append(self._exec_followup(top_a, alive_e[:2], mult=2.00, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
            elif mid == 470100:
                # Ling lv4: post-Rage, 50% + 10%*dragon_stacks chance for free extra Rage
                if use_rage and actor.soul_skill_lv >= 4 and self.rng.random() < (0.50 + 0.10 * actor.dragon_stacks):
                    ling_triggered.add(470100)
                    low_e = min(alive_e, key=lambda u: u.hp)
                    extra_actions.append(self._exec_followup(actor, [low_e], mult=4.00, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # Antique d0: on Crit, 200% ATK fixed AOE (max 3/round)
                if crit_any and actor.antique_tier >= 1 and actor.ant_proc_round < 3:
                    ant_triggered.add(470100)
                    actor.ant_proc_round += 1
                    extra_actions.append(self._exec_followup(actor, alive_e, mult=2.00, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))
                # Antique d1: every 7 actions -> 300% ATK pierce AOE
                if actor.antique_tier >= 2 and actor.action_count % 7 == 0:
                    ant_triggered.add(470100)
                    extra_actions.append(self._exec_followup(actor, alive_e, mult=3.00, ignore_armor=True, allies=allies, enemies=enemies, ling_trig=ling_triggered, ant_trig=ant_triggered))

        return main_ha, extra_actions

    def _exec_followup(
        self,
        actor: UnitState,
        targets: list[UnitState],
        mult: float = 0.90,
        ignore_armor: bool = False,
        allies: list[UnitState] | None = None,
        enemies: list[UnitState] | None = None,
        ling_trig: set[int] | None = None,
        ant_trig: set[int] | None = None,
        is_antique_proc: bool = False,
    ) -> dict[str, Any]:
        eff_items: list[dict[str, Any]] = []
        dead: list[int] = []
        crit_hit = False
        if not is_antique_proc:
            actor.action_count += 1
        for t in targets:
            if not t.alive:
                continue
            is_crit = self.rng.random() < max(0.05, actor.crit_rate - t.crit_res)
            if is_crit:
                crit_hit = True
            dmg = int(actor.effective_atk() * mult * (actor.crit_dmg if is_crit else 1.0) * self.rng.uniform(0.92, 1.08))
            eff_items.extend(self._apply_damage(actor, t, dmg, is_crit, effect_id=0, ignore_armor=ignore_armor, allies=enemies, enemies=allies, ling_trig=ling_trig, ant_trig=ant_trig))
            if not t.alive:
                dead.append(t.uid)
        # 470100 Antique d0/d1 also proc on follow-up attacks/counters (CSV: "Khi tấn công gây Bạo Kích" / "Mỗi khi hành động 7 lần")
        if not is_antique_proc and actor.alive and actor.model_id == 470100 and enemies:
            alive_e = [e for e in enemies if e.alive]
            if alive_e and crit_hit and actor.antique_tier >= 1 and actor.ant_proc_round < 3:
                if ant_trig is not None:
                    ant_trig.add(470100)
                actor.ant_proc_round += 1
                for oe in alive_e:
                    eff_items.extend(self._apply_damage(actor, oe, int(actor.effective_atk() * 2.00), False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_trig, ant_trig=ant_trig))
                    if not oe.alive and oe.uid not in dead:
                        dead.append(oe.uid)
            elif alive_e and actor.antique_tier >= 2 and actor.action_count % 7 == 0:
                if ant_trig is not None:
                    ant_trig.add(470100)
                for oe in alive_e:
                    eff_items.extend(self._apply_damage(actor, oe, int(actor.effective_atk() * 3.00), False, effect_id=9, ignore_armor=True, allies=enemies, enemies=allies, ling_trig=ling_trig, ant_trig=ant_trig))
                    if not oe.alive and oe.uid not in dead:
                        dead.append(oe.uid)
        return {
            "action": [{
                "action_type": 6,
                "sequential": 1,
                "attack": {"battle_object": {"fighter_type": 0, "id": actor.uid}, "skill_no": actor.normal_skill, "angle_changed": 0, "effect_list": eff_items},
            }],
            "action_result": {"dead_target_list": dead},
        }

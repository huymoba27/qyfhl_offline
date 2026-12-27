# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/battle_engine.py
# Event-driven turn-based Battle Engine v0.3 — Real StatCalculator stats + BuffManager + BuffChangeProto
# + 4 Captured Top-Server Enemy Presets + Balanced Mirror Preset + VN-safe Beasts & Stratagems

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
            {"pos": 1, "no": 451411, "lv": 220},
            {"pos": 2, "no": 440611, "lv": 220},
            {"pos": 4, "no": 470105, "lv": 220},
            {"pos": 5, "no": 410305, "lv": 220},
            {"pos": 6, "no": 420305, "lv": 220},
            {"pos": 8, "no": 430305, "lv": 220},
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
            {"pos": 6, "no": 440916, "lv": 446},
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
    kind: str  # "atk_up" | "def_down" | "stun" | "burn" | "shield"
    turns: int
    value: float
    source_uid: int


@dataclass
class UnitState:
    uid: int
    no: int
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
    nuqi: int = 50
    armor: int = 0
    shield: int = 0
    stunned: bool = False
    control_absorb: int = 1
    dot_dmg: int = 0
    order: int = 0
    alive: bool = True
    normal_skill: int = 0
    rage_skill: int = 0
    soul_skill_lv: int = 0
    hyperlink_lv: int = 0
    total_damage: int = 0
    total_heal: int = 0
    buffs: list[ActiveBuff] = field(default_factory=list)

    def effective_atk(self) -> int:
        mult = 1.0 + sum(b.value for b in self.buffs if b.kind == "atk_up")
        return max(1, int(self.atk * mult))

    def effective_def(self) -> int:
        mult = max(0.3, 1.0 - sum(b.value for b in self.buffs if b.kind == "def_down"))
        return max(1, int(self.defense * mult))


class BuffManager:
    """Manages per-unit buffs & emits authentic BuffChangeProto entries matching captured replays."""

    def __init__(self, cfg: GameConfig):
        self.cfg = cfg
        self._next_id = 1000
        # Pick valid buff_no IDs from Skill_SkillBuf.csv (fallback to observed 90000000)
        b_ids = sorted(cfg.buffs.keys()) if cfg.buffs else []
        self.buff_nos = {
            "atk_up": b_ids[0] if len(b_ids) > 0 else 90000000,
            "def_down": b_ids[1] if len(b_ids) > 1 else 90000000,
            "stun": b_ids[2] if len(b_ids) > 2 else 90000000,
            "burn": b_ids[3] if len(b_ids) > 3 else 90000000,
            "shield": b_ids[4] if len(b_ids) > 4 else 90000000,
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
    rage = next((s for s in reversed(cands) if "20" in str(s)[-3:]), cands[-1])
    return (normal, rage)


class BattleEngine:
    """Turn-based Battle Engine v0.3 using real StatCalculator stats + BuffManager + CSV skills."""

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
        prof = int(hrow.get("profession") or 2)
        lv = max(1, int(hero.get("lv", 1)), int(hero.get("sharelv", 0)))
        normal_sk, rage_sk = _pick_hero_skills(self.cfg, hno)
        max_hp = max(1000, int(st["hp"]) * 6)  # Arena HP scale so fights last 5-12 rounds
        return UnitState(
            uid=int(hero["id"]),
            no=hno,
            name=self.cfg.hero_name(hno),
            side=side,
            pos=int(pos),
            lv=lv,
            prof=prof,
            max_hp=max_hp,
            hp=max_hp,
            atk=max(100, int(st["atk"])),
            defense=max(50, int(st["def"])),
            speed=max(100, int(st["spd"])),
            crit_rate=min(0.85, max(0.10, amap.get(15, 2500.0) / 10000.0)),
            crit_res=min(0.60, max(0.0, amap.get(16, 1500.0) / 10000.0)),
            crit_dmg=max(1.30, amap.get(17, 15000.0) / 10000.0),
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
            # Fallback to nearest valid VN hero
            hno = next((k for k in self.cfg.heroes if 410000 <= k < 480000), 451405)
        lv = int(scale_lv if scale_lv is not None else eh.get("lv", 220))
        fake_hero = {"id": uid, "no": hno, "lv": lv, "god_weapon_lv": min(20, lv // 15), "soul_skill_lv": 3, "life_star_lvl": min(5, lv // 50)}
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
            # Fallback to top 6 heroes if lineup is empty
            for i, h in enumerate(save_data["heroes"][:6], 1):
                c_units.append(self._unit_from_real_hero(h, g_attrs, save_data, 0, i))

        enemy = save_data.get("enemy_preset") or ENEMY_PRESETS["mirror"]
        avg_c_lv = int(sum(u.lv for u in c_units) / max(1, len(c_units))) if c_units else 200
        scale_lv = avg_c_lv if enemy.get("scale_to_player") else None
        e_units: list[UnitState] = []
        for idx, eh in enumerate(enemy.get("heroes", []), 1):
            e_units.append(self._unit_from_enemy_spec(eh, 900000 + idx, g_attrs if scale_lv else {}, scale_lv))

        all_units = c_units + e_units
        all_units.sort(key=lambda u: (-u.speed, u.side, u.pos))
        for idx, u in enumerate(all_units, 1):
            u.order = idx

        # Filter beasts to valid VN Pack_Config entries to prevent client null-asset freeze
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

        challenger_proto = build_team_proto(
            save_data["profile"].get("nick_name", "KunOffline"),
            int(save_data["profile"].get("lv", 200)),
            c_units, c_beasts, c_strats, 0,
        )
        challenged_proto = build_team_proto(
            enemy.get("name", "Đội Tập"),
            int(enemy.get("lv", 200)),
            e_units, e_beasts, e_strats, 1,
        )

        # ---- Phase 0: Opening Stratagems + BuffChangeProto ----
        game_list: list[dict[str, Any]] = []
        for u in all_units:
            strats = c_strats if u.side == 0 else e_strats
            if 716006 in strats:
                u.nuqi = min(200, u.nuqi + 50)
                game_list.append({
                    "action_type": 1,
                    "effect": [{
                        "source_battle_object": {"fighter_type": 0, "id": u.uid},
                        "effect_list": [
                            {"hero_id": u.uid, "effect": 201, "value": 50, "is_critical": False, "last_hp": u.hp, "battle_type": 0},
                            {"hero_id": u.uid, "effect": 7, "value": 50, "is_critical": False, "last_hp": u.hp, "battle_type": 0},
                        ],
                    }],
                })
            if 715006 in strats:
                bc = buffs.apply(u, u, "shield", 2, u.max_hp * 0.15)
                game_list.append({
                    "action_type": 1,
                    "buff_change": [bc],
                    "effect": [{
                        "source_battle_object": {"fighter_type": 0, "id": u.uid},
                        "effect_list": [{"hero_id": u.uid, "effect": 165, "value": 30, "is_critical": False, "last_hp": u.hp, "battle_type": 0}],
                    }],
                })

        rounds: list[dict[str, Any]] = []
        win_side = 0

        for rd in range(1, max_rounds + 1):
            round_ing: list[dict[str, Any]] = []
            round_after: list[dict[str, Any]] = []

            # 1) Beasts act first (BattleType = 1) using real VN skill_id from DivineBeast_DivineBeast
            for side_idx, (blist, allies, enemies) in enumerate(((c_beasts, c_units, e_units), (e_beasts, e_units, c_units))):
                if blist and any(u.alive for u in enemies):
                    b_no = blist[(rd - 1) % len(blist)]
                    b_uid = (700000 if side_idx == 0 else 800000) + ((rd - 1) % len(blist))
                    round_ing.append(self._exec_pet_strike(b_uid, b_no, allies, enemies, buffs))

            # 2) Speed-sorted Heroes + Buffs + Followups
            turn_order = sorted([u for u in all_units if u.alive], key=lambda u: u.order)
            for actor in turn_order:
                if not actor.alive:
                    continue
                enemies = [u for u in (e_units if actor.side == 0 else c_units) if u.alive]
                allies = [u for u in (c_units if actor.side == 0 else e_units) if u.alive]
                if not enemies:
                    break

                if actor.stunned:
                    actor.stunned = False
                    round_ing.append({"action": [{"action_type": 5}], "action_result": {"dead_target_list": []}})
                    continue

                actor_strats = c_strats if actor.side == 0 else e_strats
                ha, hit_targets = self._exec_hero_turn(actor, enemies, allies, actor_strats, buffs)
                round_ing.append(ha)

                # Follow-up EXTRACT_ATTACK (ActionType = 6)
                alive_enemies = [u for u in enemies if u.alive]
                if actor.alive and alive_enemies and self.rng.random() < (0.35 if actor.prof in (2, 3) else 0.15):
                    round_ing.append(self._exec_followup(actor, alive_enemies))

                if not any(u.alive for u in e_units) or not any(u.alive for u in c_units):
                    break

            # 3) Round-after: DOT ticks + Support regen + Buff expiration (BuffChangeProto REMOVE)
            if any(u.alive for u in c_units) and any(u.alive for u in e_units):
                tick_items: list[dict[str, Any]] = []
                dead_after: list[int] = []
                for u in all_units:
                    if not u.alive:
                        continue
                    if u.dot_dmg > 0:
                        tick_items.extend(self._apply_damage(None, u, u.dot_dmg, False, effect_id=73, ignore_armor=True))
                        u.dot_dmg = int(u.dot_dmg * 0.5)
                        if not u.alive:
                            dead_after.append(u.uid)
                            continue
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
            "attack": {
                "battle_object": {"fighter_type": 1, "id": beast_uid},
                "skill_no": skill_no,
                "angle_changed": 0,
                "effect_list": eff_items,
            },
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
    ) -> tuple[dict[str, Any], list[UnitState]]:
        use_rage = actor.nuqi >= 100
        if use_rage:
            actor.nuqi = max(0, actor.nuqi - 100)
            nuqi_delta = -100
            skill_no = actor.rage_skill
            mult = 2.15
            max_targets = 3 if actor.prof in (3, 4) else 2
        else:
            actor.nuqi = min(200, actor.nuqi + 50)
            nuqi_delta = 50
            skill_no = actor.normal_skill
            mult = 1.15
            max_targets = 1

        if 700006 in actor_strats:
            mult *= 1.12
        if 706006 in actor_strats:
            mult *= 1.08

        eff_items: list[dict[str, Any]] = []
        bchanges: list[dict[str, Any]] = []
        dead: list[int] = []

        # Support rage heals + grants ATK_UP buff
        if use_rage and actor.prof == 4 and allies:
            for a in sorted(allies, key=lambda u: u.hp / max(1, u.max_hp))[:2]:
                heal = min(a.max_hp - a.hp, int(actor.effective_atk() * 2.2))
                a.hp += heal
                actor.total_heal += heal
                eff_items.append({"hero_id": a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": a.hp, "battle_type": 0})
                bchanges.append(buffs.apply(actor, a, "atk_up", 2, 0.20))

        targets = sorted(enemies, key=lambda u: -u.atk)[:max_targets] if actor.prof == 2 else self.rng.sample(enemies, k=min(max_targets, len(enemies)))
        eff_atk = actor.effective_atk()

        for t in targets:
            eff_def = t.effective_def()
            real_crit_p = max(0.05, min(0.80, actor.crit_rate - t.crit_res))
            is_crit = self.rng.random() < real_crit_p
            base = max(eff_atk - int(eff_def * 0.45), int(eff_atk * 0.35))
            dmg = int(base * mult * (actor.crit_dmg if is_crit else 1.0) * self.rng.uniform(0.92, 1.08))
            pierce = (703006 in actor_strats and use_rage)
            eff_items.extend(self._apply_damage(actor, t, dmg, is_crit, effect_id=(213 if pierce else 9), ignore_armor=pierce))

            if use_rage and t.alive:
                if self.rng.random() < 0.25:
                    bchanges.append(buffs.apply(actor, t, "def_down", 2, 0.25))
                if self.rng.random() < 0.18:
                    if t.control_absorb > 0:
                        t.control_absorb -= 1
                        eff_items.append({"hero_id": t.uid, "effect": 203, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
                    else:
                        bchanges.append(buffs.apply(actor, t, "stun", 1, 1.0))
                        eff_items.append({"hero_id": t.uid, "effect": 44, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
            if not t.alive:
                dead.append(t.uid)

        act: dict[str, Any] = {
            "action_type": 0,
            "sequential": 1,
            "attack": {
                "battle_object": {"fighter_type": 0, "id": actor.uid},
                "skill_no": skill_no,
                "angle_changed": nuqi_delta,
                "effect_list": eff_items,
            },
        }
        if bchanges:
            act["buff_change"] = bchanges
        return {"action": [act], "action_result": {"dead_target_list": dead}}, targets

    def _exec_followup(self, actor: UnitState, enemies: list[UnitState]) -> dict[str, Any]:
        t = self.rng.choice(enemies)
        is_crit = self.rng.random() < max(0.05, actor.crit_rate - t.crit_res)
        dmg = int(actor.effective_atk() * 0.90 * (actor.crit_dmg if is_crit else 1.0) * self.rng.uniform(0.9, 1.1))
        eff_items = self._apply_damage(actor, t, dmg, is_crit, effect_id=0)
        return {
            "action": [{
                "action_type": 6,
                "sequential": 1,
                "attack": {
                    "battle_object": {"fighter_type": 0, "id": actor.uid},
                    "skill_no": actor.normal_skill,
                    "angle_changed": 0,
                    "effect_list": eff_items,
                },
            }],
            "action_result": {"dead_target_list": [t.uid] if not t.alive else []},
        }

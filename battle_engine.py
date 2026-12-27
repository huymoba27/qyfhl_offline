# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/battle_engine.py
# Event-driven turn-based Battle Engine v0.2 — Heroes + 8 Stratagems + 4 Pets + Wraiths + HumanRoyal
# Calibrated against 12 captured top-tier PK replays (BattleResultResp protobuf).

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any

from config_loader import GameConfig


@dataclass
class UnitState:
    uid: int
    no: int
    name: str
    side: int  # 0 = challenger, 1 = challenged
    pos: int
    lv: int
    prof: int  # 1=Tank, 2=Warrior, 3=Mage, 4=Support
    max_hp: int
    hp: int
    atk: int
    defense: int
    speed: int
    nuqi: int = 50
    armor: int = 0       # 御甲 (Effect 187)
    shield: int = 0      # 免疫 khiên (Effect 15)
    stunned: bool = False
    control_absorb: int = 0  # 控制吸收 (Effect 203)
    dot_dmg: int = 0         # DOT sát thương gián tiếp cuối hiệp (Effect 73)
    order: int = 0
    alive: bool = True
    normal_skill: int = 0
    rage_skill: int = 0
    total_damage: int = 0
    total_heal: int = 0


def _pick_hero_skills(cfg: GameConfig, hero_no: int) -> tuple[int, int]:
    row = cfg.heroes.get(int(hero_no)) or {}
    model_id = str(row.get("model_id") or "")
    prefix = model_id[:4] if len(model_id) >= 4 else str(hero_no)[:4]
    cands = sorted(sid for sid in cfg.skills if str(sid).startswith(prefix))
    if not cands:
        return (4701101, 4701204)
    normal = next((s for s in cands if str(s).endswith("101")), cands[0])
    rage = next((s for s in reversed(cands) if "20" in str(s)[-3:]), cands[-1])
    return (normal, rage)


def _calc_unit_stats(cfg: GameConfig, hero_no: int, lv: int, uid: int, side: int, pos: int, wraith_bonus: float = 1.0) -> UnitState:
    row = cfg.heroes.get(int(hero_no)) or {}
    quality = int(row.get("quality") or 6)
    prof = int(row.get("profession") or 2)
    base_hp = int((1_550_000 + quality * 45_000 + (120_000 if prof == 1 else 0)) * max(1, lv) * wraith_bonus)
    base_atk = int((215_000 + quality * 9_000 + (28_000 if prof in (2, 3) else 0)) * max(1, lv) * wraith_bonus)
    base_def = int((100_000 + quality * 3_500 + (25_000 if prof == 1 else 0)) * max(1, lv) * wraith_bonus)
    base_spd = int(38_500 + lv * 30 + quality * 350 + (1_400 if prof == 2 else 0))
    normal_sk, rage_sk = _pick_hero_skills(cfg, hero_no)
    return UnitState(
        uid=uid,
        no=int(hero_no),
        name=cfg.hero_name(hero_no),
        side=side,
        pos=int(pos),
        lv=int(lv),
        prof=prof,
        max_hp=base_hp,
        hp=base_hp,
        atk=base_atk,
        defense=base_def,
        speed=base_spd,
        nuqi=50,
        armor=int(base_hp * 0.25),
        shield=int(base_hp * 0.12),
        control_absorb=1,
        normal_skill=normal_sk,
        rage_skill=rage_sk,
    )


class BattleEngine:
    """Turn-based Battle Engine v0.2 matching observed QYFHL top-PK flow:
    game_list (Stratagems + Wraiths aura) -> round_ing (Pets -> Speed Heroes + Followups + Stratagem counters + HumanRoyal) -> round_after (DOT/Heal)
    """

    def __init__(self, cfg: GameConfig, seed: int | None = None):
        self.cfg = cfg
        self.rng = random.Random(seed if seed is not None else int(time.time() * 1000))

    def simulate(self, save_data: dict[str, Any], max_rounds: int = 15) -> dict[str, Any]:
        heroes_by_id = {int(h["id"]): h for h in save_data.get("heroes", [])}
        lu_pos = save_data.get("lineup", {}).get("positions", {})
        wraith_count = len(save_data.get("wraiths", []))
        c_wraith_mult = 1.0 + min(0.24, wraith_count * 0.04)

        c_units: list[UnitState] = []
        for pos_s, uid in sorted(lu_pos.items(), key=lambda kv: int(kv[0])):
            h = heroes_by_id.get(int(uid))
            if not h:
                continue
            c_units.append(_calc_unit_stats(self.cfg, int(h["no"]), int(h.get("lv", 450)), int(h["id"]), 0, int(pos_s), c_wraith_mult))

        enemy = save_data.get("enemy_preset", {})
        e_units: list[UnitState] = []
        for idx, eh in enumerate(enemy.get("heroes", []), 1):
            e_units.append(_calc_unit_stats(self.cfg, int(eh["no"]), int(eh.get("lv", 448)), 900000 + idx, 1, int(eh.get("pos", idx)), 1.18))

        all_units = c_units + e_units
        all_units.sort(key=lambda u: (-u.speed, u.side, u.pos))
        for idx, u in enumerate(all_units, 1):
            u.order = idx

        c_beasts = list(save_data.get("beasts", {}).get("equipped", []))
        e_beasts = list(enemy.get("beasts", []))
        c_strats = set(int(s) for s in save_data.get("stratagems", {}).get("equipped", []))
        e_strats = set(int(s) for s in enemy.get("stratagems", []))
        c_hr = list(save_data.get("human_royal", []))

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
                        "soul_skill_lv": 6,
                        "hyperlink_lv": 5,
                    }
                    for u in units
                ],
                "ce": sum(u.max_hp + u.atk * 5 for u in units),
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
                "human_royal": [
                    {"id": (600000 if side == 0 else 650000) + i, "no": int(x.get("human_royal_id", 820915)), "battle_type": 5, "unlock": True, "index": i}
                    for i, x in enumerate(c_hr[:4])
                ],
            }

        challenger_proto = build_team_proto(
            save_data["profile"].get("nick_name", "KunOffline"),
            int(save_data["profile"].get("lv", 200)),
            c_units, c_beasts, c_strats, 0,
        )
        challenged_proto = build_team_proto(
            enemy.get("name", "Shogun (AI)"),
            int(enemy.get("lv", 200)),
            e_units, e_beasts, e_strats, 1,
        )

        # ---- Phase 0: game_list (Stratagems opening triggers: 716006 先声夺人, 715006 故布疑阵) ----
        game_list: list[dict[str, Any]] = []
        for u in all_units:
            strats = c_strats if u.side == 0 else e_strats
            if 716006 in strats:  # 先声夺人: +50 opening fury (Effect 201 + Effect 7)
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
            if 715006 in strats:  # 故布疑阵: +20% armor (Effect 165)
                u.armor += int(u.max_hp * 0.20)
                game_list.append({
                    "action_type": 1,
                    "effect": [{
                        "source_battle_object": {"fighter_type": 0, "id": u.uid},
                        "effect_list": [{"hero_id": u.uid, "effect": 165, "value": 30, "is_critical": False, "last_hp": u.hp, "battle_type": 0}],
                    }],
                })

        rounds: list[dict[str, Any]] = []
        win_side = 0
        hr_counter = 0

        for rd in range(1, max_rounds + 1):
            round_ing: list[dict[str, Any]] = []
            round_after: list[dict[str, Any]] = []

            # 1) Pets act first (BattleType = 1)
            for side_idx, (blist, allies, enemies) in enumerate(((c_beasts, c_units, e_units), (e_beasts, e_units, c_units))):
                if blist and any(u.alive for u in enemies):
                    b_no = blist[(rd - 1) % len(blist)]
                    b_uid = (700000 if side_idx == 0 else 800000) + ((rd - 1) % len(blist))
                    round_ing.append(self._exec_pet_strike(b_uid, b_no, allies, enemies))

            # 2) Speed-sorted Heroes + Stratagem reactions + HumanRoyal (BattleType = 5)
            turn_order = sorted([u for u in all_units if u.alive], key=lambda u: u.order)
            for actor in turn_order:
                if not actor.alive:
                    continue
                enemies = [u for u in (e_units if actor.side == 0 else c_units) if u.alive]
                allies = [u for u in (c_units if actor.side == 0 else e_units) if u.alive]
                if not enemies:
                    break

                # Stunned -> ActionType=5 SKIP
                if actor.stunned:
                    actor.stunned = False
                    round_ing.append({
                        "action": [{"action_type": 5}],
                        "action_result": {"dead_target_list": []},
                    })
                    continue

                actor_strats = c_strats if actor.side == 0 else e_strats
                enemy_strats = e_strats if actor.side == 0 else c_strats

                ha, hit_targets = self._exec_hero_turn(actor, enemies, allies, actor_strats, enemy_strats)
                round_ing.append(ha)

                # Stratagem 712006 (请君入瓮) counter-damage on attacker
                if 712006 in enemy_strats and actor.alive and hit_targets:
                    ref_dmg = int(actor.max_hp * 0.04)
                    ref_items = [{"hero_id": actor.uid, "effect": 167, "value": 0, "is_critical": False, "last_hp": actor.hp, "battle_type": 0}]
                    ref_items.extend(self._apply_damage(None, actor, ref_dmg, False, ignore_armor=True))
                    round_ing.append({
                        "action": [{"action_type": 1, "effect": [{"effect_list": ref_items}]}],
                        "action_result": {"dead_target_list": [actor.uid] if not actor.alive else []},
                    })

                # Follow-up EXTRACT_ATTACK (ActionType = 6) — 40% chance for Warrior/Mage
                alive_enemies = [u for u in enemies if u.alive]
                if actor.alive and alive_enemies and self.rng.random() < (0.45 if actor.prof in (2, 3) else 0.25):
                    round_ing.append(self._exec_followup(actor, alive_enemies))

                # HumanRoyal (BattleType = 5) fires every 3 hero turns (observed in Match #01 round_ing#10)
                hr_counter += 1
                if hr_counter % 3 == 0 and any(u.alive for u in enemies):
                    hr_uid = (600000 if actor.side == 0 else 650000) + ((hr_counter // 3) % 4)
                    round_ing.append(self._exec_human_royal(hr_uid, [u for u in enemies if u.alive]))

                if not any(u.alive for u in e_units) or not any(u.alive for u in c_units):
                    break

            # 3) Round-after: DOT (Effect 73) + Support regeneration (Effect 5)
            if any(u.alive for u in c_units) and any(u.alive for u in e_units):
                tick_items: list[dict[str, Any]] = []
                dead_after: list[int] = []
                for u in all_units:
                    if not u.alive:
                        continue
                    if u.dot_dmg > 0:
                        tick_items.extend(self._apply_damage(None, u, u.dot_dmg, False, effect_id=73, ignore_armor=True))
                        u.dot_dmg = int(u.dot_dmg * 0.6)
                        if not u.alive:
                            dead_after.append(u.uid)
                            continue
                    if u.hp < u.max_hp:
                        heal = min(u.max_hp - u.hp, int(u.max_hp * 0.05))
                        u.hp += heal
                        u.total_heal += heal
                        tick_items.append({"hero_id": u.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": u.hp, "battle_type": 0})
                if tick_items:
                    round_after.append({
                        "action": [{"action_type": 1, "effect": [{"effect_list": tick_items}]}],
                        "action_result": {"dead_target_list": dead_after},
                    })

            rounds.append({
                "round": rd,
                "round_before": [],
                "round_ing": round_ing,
                "round_after": round_after,
            })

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
        c_hurt = sum(u.total_damage for u in c_units)
        c_cure = sum(u.total_heal for u in c_units)
        e_hurt = sum(u.total_damage for u in e_units)
        e_cure = sum(u.total_heal for u in e_units)
        return {
            "id": int(time.time() * 1000),
            "type": 10005,  # CombatData_data id=10005 (Arena PVP: background=0 bright arena, canSpeed=2, max_round=20)
            "round": 20,
            "challenger_team": challenger_proto,
            "challenged_team": challenged_proto,
            "round_list": rounds,
            "win_side": win_side,
            "game_list": game_list,
            "statistics_proto": {
                "challenger_hurt": c_hurt,
                "challenger_cure": c_cure,
                "challenged_hurt": e_hurt,
                "challenged_cure": e_cure,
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

        # 1) 御甲 (Armor, Effect 187) absorbs first unless ignore_armor
        if not ignore_armor and target.armor > 0:
            abs_a = min(target.armor, dmg)
            target.armor -= abs_a
            dmg -= abs_a
            items.append({"hero_id": target.uid, "effect": 187, "value": abs_a, "angle_changed": 0, "attack_flag": True, "is_critical": False, "last_hp": target.hp, "battle_type": 0})

        # 2) 免疫 (Shield, Effect 15) absorbs next
        if dmg > 0 and target.shield > 0:
            abs_s = min(target.shield, dmg)
            target.shield -= abs_s
            dmg -= abs_s
            items.append({"hero_id": target.uid, "effect": 15, "value": abs_s, "angle_changed": 0, "attack_flag": True, "is_critical": False, "last_hp": target.hp, "battle_type": 0})

        # 3) Remaining HP damage (Match #01 uses positive value with attack_flag=True for AttackEffectItemDetail)
        if dmg > 0:
            target.hp = max(0, target.hp - dmg)
            if attacker:
                attacker.total_damage += dmg
            if target.hp <= 0:
                target.alive = False
            items.append({"hero_id": target.uid, "effect": effect_id, "value": dmg, "angle_changed": 0, "attack_flag": True, "is_critical": is_crit, "last_hp": target.hp, "battle_type": 0})
        return items

    def _exec_pet_strike(self, beast_uid: int, beast_no: int, allies: list[UnitState], enemies: list[UnitState]) -> dict[str, Any]:
        alive_e = [u for u in enemies if u.alive]
        alive_a = [u for u in allies if u.alive]
        eff_items: list[dict[str, Any]] = []
        dead: list[int] = []

        if beast_no == 439005 and alive_a:  # 陆吾 (Lu Wu): team heal + armor
            for a in alive_a:
                heal = min(a.max_hp - a.hp, int(a.max_hp * 0.12))
                a.hp += heal
                a.armor += int(a.max_hp * 0.10)
                eff_items.append({"hero_id": a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": a.hp, "battle_type": 0})
        else:
            targets = self.rng.sample(alive_e, k=min(3, len(alive_e)))
            for t in targets:
                dmg = int(t.max_hp * self.rng.uniform(0.07, 0.12))
                eid = 213 if beast_no == 440005 else 9  # 魔猿 pierces
                eff_items.extend(self._apply_damage(None, t, dmg, False, effect_id=eid, ignore_armor=(beast_no == 440005)))
                if beast_no == 441005 and t.alive:  # 饕餮 drains fury
                    t.nuqi = max(0, t.nuqi - 50)
                    eff_items.append({"hero_id": t.uid, "effect": 134, "value": -50, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
                elif beast_no in (438005, 443005) and t.alive:  # 舍舍迦 / 太初双灵 applies DOT
                    t.dot_dmg += int(t.max_hp * 0.05)
                if not t.alive:
                    dead.append(t.uid)

        return {
            "action": [{
                "action_type": 0,
                "sequential": 1,
                "attack": {
                    "battle_object": {"fighter_type": 1, "id": beast_uid},
                    "skill_no": 124106,
                    "angle_changed": 0,
                    "effect_list": eff_items,
                },
            }],
            "action_result": {"dead_target_list": dead},
        }

    def _exec_human_royal(self, hr_uid: int, enemies: list[UnitState]) -> dict[str, Any]:
        targets = self.rng.sample(enemies, k=min(2, len(enemies)))
        eff_items: list[dict[str, Any]] = []
        dead: list[int] = []
        for t in targets:
            dmg = int(t.max_hp * self.rng.uniform(0.08, 0.13))
            eff_items.extend(self._apply_damage(None, t, dmg, False, effect_id=213, ignore_armor=True))
            if not t.alive:
                dead.append(t.uid)
        return {
            "action": [{
                "action_type": 0,
                "sequential": 1,
                "attack": {
                    "battle_object": {"fighter_type": 5, "id": hr_uid},
                    "skill_no": 120090006,
                    "angle_changed": 0,
                    "effect_list": eff_items,
                },
            }],
            "action_result": {"dead_target_list": dead},
        }

    def _exec_hero_turn(
        self,
        actor: UnitState,
        enemies: list[UnitState],
        allies: list[UnitState],
        actor_strats: set[int],
        enemy_strats: set[int],
    ) -> tuple[dict[str, Any], list[UnitState]]:
        use_rage = actor.nuqi >= 100
        if use_rage:
            actor.nuqi = max(0, actor.nuqi - 100)
            nuqi_delta = -100
            skill_no = actor.rage_skill
            mult = 2.05
            max_targets = 3 if actor.prof in (3, 4) else 2
        else:
            actor.nuqi = min(200, actor.nuqi + 50)
            nuqi_delta = 50
            skill_no = actor.normal_skill
            mult = 1.10
            max_targets = 1

        # Stratagem bonus damage (700006/703006/706006)
        if 700006 in actor_strats:
            mult *= 1.12
        if 706006 in actor_strats:
            mult *= 1.08

        eff_items: list[dict[str, Any]] = []
        dead: list[int] = []

        # Support / Healer rage heals lowest-HP allies too
        if use_rage and actor.prof == 4 and allies:
            low_allies = sorted(allies, key=lambda u: u.hp / max(1, u.max_hp))[:2]
            for a in low_allies:
                heal = min(a.max_hp - a.hp, int(actor.atk * 1.4))
                a.hp += heal
                actor.total_heal += heal
                eff_items.append({"hero_id": a.uid, "effect": 5, "value": heal, "is_critical": False, "last_hp": a.hp, "battle_type": 0})

        # Pick targets: Warriors prefer highest ATK; Tanks prefer front; others random
        if actor.prof == 2:
            targets = sorted(enemies, key=lambda u: -u.atk)[:max_targets]
        else:
            targets = self.rng.sample(enemies, k=min(max_targets, len(enemies)))

        for t in targets:
            is_crit = self.rng.random() < 0.32
            base = max(actor.atk - int(t.defense * 0.42), int(actor.atk * 0.38))
            dmg = int(base * mult * (1.55 if is_crit else 1.0) * self.rng.uniform(0.92, 1.08))
            pierce = (703006 in actor_strats and use_rage)
            eff_items.extend(self._apply_damage(actor, t, dmg, is_crit, effect_id=(213 if pierce else 9), ignore_armor=pierce))

            # Stratagem 713006 (敲山震虎) drains target fury on rage skill
            if use_rage and 713006 in actor_strats and t.alive:
                t.nuqi = max(0, t.nuqi - 25)
                eff_items.append({"hero_id": t.uid, "effect": 164, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})

            # 18% chance to attempt Stun on rage skill (blocked by control_absorb Effect 203)
            if use_rage and t.alive and self.rng.random() < 0.18:
                if t.control_absorb > 0:
                    t.control_absorb -= 1
                    eff_items.append({"hero_id": t.uid, "effect": 203, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})
                else:
                    t.stunned = True
                    eff_items.append({"hero_id": t.uid, "effect": 44, "value": 0, "is_critical": False, "last_hp": t.hp, "battle_type": 0})

            if not t.alive:
                dead.append(t.uid)

        ha = {
            "action": [{
                "action_type": 0,
                "sequential": 1,
                "attack": {
                    "battle_object": {"fighter_type": 0, "id": actor.uid},
                    "skill_no": skill_no,
                    "angle_changed": nuqi_delta,
                    "effect_list": eff_items,
                },
            }],
            "action_result": {"dead_target_list": dead},
        }
        return ha, targets

    def _exec_followup(self, actor: UnitState, enemies: list[UnitState]) -> dict[str, Any]:
        t = self.rng.choice(enemies)
        is_crit = self.rng.random() < 0.25
        dmg = int(actor.atk * 0.90 * (1.5 if is_crit else 1.0) * self.rng.uniform(0.9, 1.1))
        eff_items = self._apply_damage(actor, t, dmg, is_crit, effect_id=0)
        dead = [t.uid] if not t.alive else []
        return {
            "action": [{
                "action_type": 6,  # EXTRACT_ATTACK
                "sequential": 1,
                "attack": {
                    "battle_object": {"fighter_type": 0, "id": actor.uid},
                    "skill_no": actor.normal_skill,
                    "angle_changed": 0,
                    "effect_list": eff_items,
                },
            }],
            "action_result": {"dead_target_list": dead},
        }

# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/stat_calc.py
# Full CSV-driven Stat & Combat Power (CE) Calculator from VN/CN Pack_Config
# Covers: Hero Base + Growth + Star + Progression + Stage + Awakening + LingSkill + SoulLink
#         + Tips (Mountings) + Stratagems + Beasts + Wraiths (Star/Lv/Wake) + Equip + EquipSet + GodWeapon

from __future__ import annotations

from collections import defaultdict
from typing import Any

from config_loader import GameConfig


def parse_attr_str(raw: str | None, mult: float = 1.0) -> dict[int, float]:
    """Parse 'scope:attr_id:val#scope:attr_id:val' strings from Pack_Config CSVs."""
    out: dict[int, float] = {}
    if not raw or raw in ("0", ""):
        return out
    for part in str(raw).split("#"):
        part = part.strip()
        if not part:
            continue
        seg = part.split(":")
        try:
            if len(seg) >= 3:
                aid = int(seg[1])
                val = float(seg[2]) * mult
            elif len(seg) == 2:
                aid = int(seg[0])
                val = float(seg[1]) * mult
            else:
                continue
            out[aid] = out.get(aid, 0.0) + val
        except ValueError:
            continue
    return out


def merge_attrs(dst: dict[int, float], src: dict[int, float]) -> None:
    for k, v in src.items():
        dst[k] = dst.get(k, 0.0) + v


class StatCalculator:
    """Computes authentic hero attributes & combat power (CE) from Pack_Config CSVs."""

    def __init__(self, cfg: GameConfig):
        self.cfg = cfg

        # Fight power weights from Attribute_Attribute.csv
        self.fight_weights: dict[int, float] = {}
        for aid, row in cfg.attributes.items():
            try:
                w = float(row.get("fight") or 0.0)
                if w > 0:
                    self.fight_weights[aid] = w
            except ValueError:
                pass
        if not self.fight_weights:
            self.fight_weights = {1: 3.0, 2: 20.0, 3: 0.375, 4: 50.0, 13: 10.0, 14: 10.0, 15: 10.0, 16: 10.0}

        # HeroProgression by model_id -> sorted list of (grade, row)
        self.prog_by_model: dict[str, list[tuple[int, dict[str, str]]]] = defaultdict(list)
        for row in cfg.hero_progression.values():
            mid = row.get("model_id", "")
            g = int(row.get("grade") or 0)
            self.prog_by_model[mid].append((g, row))
        for mid in self.prog_by_model:
            self.prog_by_model[mid].sort(key=lambda x: x[0])

        # HeroStage by (hero_id, stage)
        self.stage_by_hero: dict[tuple[int, int], dict[str, str]] = {}
        for row in cfg.hero_stages.values():
            try:
                self.stage_by_hero[(int(row.get("hero_id") or 0), int(row.get("stage") or 0))] = row
            except ValueError:
                pass

        # StratagemGrade by model_id
        self.strat_grade_by_model: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in cfg.stratagem_grades.values():
            self.strat_grade_by_model[row.get("model_id", "")].append(row)
        for mid in self.strat_grade_by_model:
            self.strat_grade_by_model[mid].sort(key=lambda r: int(r.get("star_rating") or 0))

        # BeastGrade by model_id
        self.beast_grade_by_model: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in cfg.beast_grades.values():
            self.beast_grade_by_model[row.get("model_id", "")].append(row)
        for mid in self.beast_grade_by_model:
            self.beast_grade_by_model[mid].sort(key=lambda r: int(r.get("star_rating") or 0))

        # Wraiths by (model_id, star) and quality by model_id
        self.wraith_by_model_star: dict[tuple[str, int], dict[str, str]] = {}
        self.wraith_quality_by_model: dict[str, int] = {}
        for row in cfg.wraiths.values():
            mid = str(row.get("model_id", ""))
            st = int(row.get("star") or 0)
            self.wraith_by_model_star[(mid, st)] = row
            if mid and mid not in self.wraith_quality_by_model:
                p_row = cfg.wraith_pieces.get(int(mid)) if mid.isdigit() else None
                self.wraith_quality_by_model[mid] = int((p_row or {}).get("quality") or row.get("quality") or 3)

        # WraithsUpgrade by (quality, level) & fallback by level
        self.wraith_upg_by_qlv: dict[tuple[int, int], dict[str, str]] = {}
        self.wraith_upg_by_lv: dict[int, dict[str, str]] = {}
        for row in cfg.wraith_upgrades.values():
            lv = int(row.get("level") or 0)
            q = int(row.get("quality") or 3)
            if lv > 0:
                self.wraith_upg_by_qlv[(q, lv)] = row
                self.wraith_upg_by_lv[lv] = row

        # WraithsWake by (model_id, level)
        self.wraith_wake_by_mlv: dict[tuple[str, int], dict[str, str]] = {}
        for row in cfg.wraith_wakes.values():
            mid = str(row.get("model_id", ""))
            lv = int(row.get("level") or 0)
            if mid and lv > 0:
                self.wraith_wake_by_mlv[(mid, lv)] = row

        # Equip set bonuses by (suit_type, num)
        self.equip_set_by_suit: dict[int, list[tuple[int, dict[str, str]]]] = defaultdict(list)
        for row in cfg.equip_sets.values():
            try:
                st = int(row.get("suit_type") or 0)
                nm = int(row.get("num") or 0)
                if st > 0 and nm > 0:
                    self.equip_set_by_suit[st].append((nm, row))
            except ValueError:
                pass
        for st in self.equip_set_by_suit:
            self.equip_set_by_suit[st].sort(key=lambda x: x[0])

        # GodWeapon by hero model_id & upgrades by (profession, level)
        self.god_weapon_by_hero: dict[str, dict[str, str]] = {}
        for row in cfg.god_weapons.values():
            h_mid = str(row.get("hero") or "")
            if h_mid:
                self.god_weapon_by_hero[h_mid] = row

        self.god_weapon_upg_by_plv: dict[tuple[int, int], dict[str, str]] = {}
        for row in cfg.god_weapon_upgrades.values():
            try:
                prof = int(row.get("profession") or 0)
                lv = int(row.get("level") or 0)
                self.god_weapon_upg_by_plv[(prof, lv)] = row
            except ValueError:
                pass

        # Treasure_TreasureUp by (model_id, lv)
        self.treasure_up_by_mlv: dict[tuple[int, int], dict[str, str]] = {}
        for row in getattr(cfg, "treasure_ups", []):
            try:
                self.treasure_up_by_mlv[(int(row.get("model_id") or 0), int(row.get("quality") or 0))] = row
            except ValueError:
                pass

        # Treasure_TreasureTrammel by (type, level)
        self.treasure_trammel_by_tl: dict[tuple[int, int], dict[str, str]] = {}
        for row in getattr(cfg, "treasure_trammels", {}).values():
            try:
                self.treasure_trammel_by_tl[(int(row.get("type") or 0), int(row.get("level") or 0))] = row
            except ValueError:
                pass

        # BeastTrammel by (type, level) & BeastRef by (beast_id, ref_level)
        self.beast_trammel_by_tl: dict[tuple[int, int], dict[str, str]] = {}
        for row in getattr(cfg, "beast_trammels", {}).values():
            try:
                self.beast_trammel_by_tl[(int(row.get("type") or 0), int(row.get("level") or 0))] = row
            except ValueError:
                pass
        self.beast_ref_by_blv: dict[tuple[int, int], dict[str, str]] = {}
        for row in getattr(cfg, "beast_refs", {}).values():
            try:
                self.beast_ref_by_blv[(int(row.get("Beast_id") or 0), int(row.get("Ref_level") or 0))] = row
            except ValueError:
                pass

        # JadeSeal TalentUp by (talentId, level)
        self.jade_talent_by_tl: dict[tuple[int, int], dict[str, str]] = {}
        for row in getattr(cfg, "jade_seal_talents", {}).values():
            try:
                self.jade_talent_by_tl[(int(row.get("talentId") or 0), int(row.get("level") or 0))] = row
            except ValueError:
                pass

    def calc_wraith_attrs(self, w: dict[str, Any]) -> dict[int, float]:
        """Compute exact CSV attributes for a single Wraith instance."""
        mid = str(w.get("model_id", ""))
        if not mid:
            return {}
        star = max(0, int(w.get("star", 0)))
        lv = max(1, int(w.get("level", 1)))
        awake = max(0, int(w.get("awake_level", 0)))
        q = self.wraith_quality_by_model.get(mid, 3)

        out: dict[int, float] = {}
        # Star attrs (exact star or highest <= star)
        wrow = self.wraith_by_model_star.get((mid, star))
        if not wrow:
            cands = [(s, r) for (m, s), r in self.wraith_by_model_star.items() if m == mid and s <= star]
            if cands:
                cands.sort(key=lambda x: x[0])
                wrow = cands[-1][1]
        if wrow:
            merge_attrs(out, parse_attr_str(wrow.get("star_up_attr")))
            merge_attrs(out, parse_attr_str(wrow.get("star_attr")))

        # Level upgrade attrs (exact (quality, level) or closest <= level)
        urow = self.wraith_upg_by_qlv.get((q, lv)) or self.wraith_upg_by_lv.get(lv)
        if urow:
            merge_attrs(out, parse_attr_str(urow.get("attr_grow_up")))

        # Wake attrs (cumulative up to awake_level)
        for alv in range(1, awake + 1):
            wk = self.wraith_wake_by_mlv.get((mid, alv))
            if wk:
                merge_attrs(out, parse_attr_str(wk.get("wake_attr")))
                merge_attrs(out, parse_attr_str(wk.get("wake_attr_buff")))

        # Wraiths Equip (Wraiths_WraithsEquip)
        for eno in w.get("equip") or []:
            erow = getattr(self.cfg, "wraith_equips", {}).get(int(eno))
            if erow:
                merge_attrs(out, parse_attr_str(erow.get("attr")))
        return out

    def calc_wraith_att_list(self, w: dict[str, Any]) -> list[dict[str, Any]]:
        attrs = self.calc_wraith_attrs(w)
        if not attrs:
            attrs = {1: 200.0, 3: 1600.0}
        return [{"attr_no": aid, "attr_value": float(round(val, 1))} for aid, val in sorted(attrs.items()) if val != 0]

    def calc_tips_total_lv(self, save_data: dict[str, Any]) -> int:
        total = 0
        for t in save_data.get("tips", []):
            tno = int(t.get("no", 0))
            trow = self.cfg.tips.get(tno)
            if trow:
                try:
                    star = int(trow.get("star") or 0)
                    lv_step = int(trow.get("level_up") or 1)
                    total += (star + 1) * lv_step
                except ValueError:
                    total += 1
            else:
                total += 1
        return total

    def _compute_global_attrs(self, save_data: dict[str, Any]) -> dict[int, float]:
        g: dict[int, float] = {}

        # 1) Stratagems (Mưu lược / Tàng Thư Các): bookshelf level + class + handbook + owned grades
        st = save_data.get("stratagems") or {}
        st_lv = int(st.get("lv", 0))
        if st_lv > 0:
            blv = self.cfg.stratagem_bookshelf_lv.get(st_lv)
            if blv:
                merge_attrs(g, parse_attr_str(blv.get("type")))
        st_grade = int(st.get("grade", 0))
        for b_cls, row in self.cfg.stratagem_bookshelf.items():
            if b_cls <= st_grade:
                merge_attrs(g, parse_attr_str(row.get("attr")))
                merge_attrs(g, parse_attr_str(row.get("hero_attr")))
        for owned in st.get("owned", []):
            sno = int(owned.get("stratagem_no", 0))
            srow = self.cfg.stratagems.get(sno)
            mid = srow.get("model_id", "") if srow else str(sno // 100 * 100)
            cands = self.strat_grade_by_model.get(mid) or []
            if cands:
                stage = int(owned.get("stage", 0))
                chosen = [c for c in cands if int(c.get("star_rating") or 0) <= stage] or [cands[0]]
                merge_attrs(g, parse_attr_str(chosen[-1].get("attr")))
        # Stratagem Handbook (39022 StratagemHandbookReq -> Stratagem_StratagemHandbook)
        for h_mid in st.get("handbook", []):
            hb = self.cfg.stratagem_handbook.get(int(h_mid))
            if hb:
                merge_attrs(g, parse_attr_str(hb.get("attr")))

        # 2) Beasts (Thần thú): scroll level + scroll class + owned base + grade + refine + trammels
        bs = save_data.get("beasts") or {}
        sc_lv = int(bs.get("scroll_lv", 0))
        if sc_lv > 0:
            slv = self.cfg.beast_scroll_lv.get(sc_lv)
            if slv:
                merge_attrs(g, parse_attr_str(slv.get("type")))
        sc_grade = int(bs.get("scroll_grade", 0))
        for s_cls, row in self.cfg.beast_scroll_class.items():
            if s_cls <= sc_grade:
                merge_attrs(g, parse_attr_str(row.get("attr")))
                merge_attrs(g, parse_attr_str(row.get("hero_attr")))
        for owned in bs.get("owned", []):
            bno = int(owned.get("no", 0))
            brow = self.cfg.beasts.get(bno)
            if brow:
                merge_attrs(g, parse_attr_str(brow.get("attr")))
                mid = brow.get("model_id", "")
                cands = self.beast_grade_by_model.get(mid) or []
                if cands:
                    star = int(owned.get("star", 0))
                    chosen = [c for c in cands if int(c.get("star_rating") or 0) <= star] or [cands[0]]
                    merge_attrs(g, parse_attr_str(chosen[-1].get("attr")))
            ref_lv = int(owned.get("refine_lv", 0))
            if ref_lv > 0:
                rrow = self.beast_ref_by_blv.get((bno, ref_lv))
                if rrow:
                    merge_attrs(g, parse_attr_str(rrow.get("attr")))
                else:
                    g[1] = g.get(1, 0.0) + ref_lv * 50.0
                    g[3] = g.get(3, 0.0) + ref_lv * 500.0
        for bt_no, bt_lv in (bs.get("trammels") or {}).items():
            try:
                btrow = self.beast_trammel_by_tl.get((int(bt_no), int(bt_lv)))
                if btrow:
                    merge_attrs(g, parse_attr_str(btrow.get("attr")))
            except ValueError:
                pass

        # 3) Tips Handbook / Đồ giám Cẩm nang (Mountings_TotalLevel + Mountings_Study)
        total_tip_lv = self.calc_tips_total_lv(save_data)
        if total_tip_lv > 0 and self.cfg.tips_total_lv:
            for req_lv, trow in self.cfg.tips_total_lv.items():
                if req_lv <= total_tip_lv:
                    merge_attrs(g, parse_attr_str(trow.get("attr")))
        study_lv = int((save_data.get("tips_study") or {}).get("level", (save_data.get("tips_study") or {}).get("stage", 0)))
        if study_lv > 0 and self.cfg.tips_study:
            srow = self.cfg.tips_study.get(study_lv)
            if srow:
                merge_attrs(g, parse_attr_str(srow.get("attrTotal") or srow.get("attr")))

        # 4) Treasure Trammels / Đồ giám Bảo Vật (Treasure_TreasureTrammel)
        for tr_type, tr_lv in (save_data.get("treasure_trammels") or {}).items():
            try:
                trow = self.treasure_trammel_by_tl.get((int(tr_type), int(tr_lv)))
                if trow:
                    merge_attrs(g, parse_attr_str(trow.get("attr")))
            except ValueError:
                pass

        # 5) Official / Quan Chức (Officia_officia)
        off_id = int((save_data.get("official") or {}).get("id", 0))
        if off_id > 0:
            orow = getattr(self.cfg, "officials", {}).get(off_id)
            if orow:
                merge_attrs(g, parse_attr_str(orow.get("attr")))

        # 6) JadeSeal / Ngọc Tỷ (EmperorSeal_sealup.wholeattr + EmperorSeal_talentup.wholeattr)
        js = save_data.get("jade_seal") or {}
        js_lv = int(js.get("lv", 0))
        if js_lv > 0:
            jrow = getattr(self.cfg, "jade_seal_ups", {}).get(js_lv)
            if jrow:
                merge_attrs(g, parse_attr_str(jrow.get("wholeattr")))
        for tn in js.get("talent_tree_infos", []):
            trow = self.jade_talent_by_tl.get((int(tn.get("no", 0)), int(tn.get("level", 0))))
            if trow:
                merge_attrs(g, parse_attr_str(trow.get("wholeattr")))

        # 7) Hero Skins (Dress_Hero_skin — global bonus per unlocked/leveled skin)
        for sk in save_data.get("hero_skins", []):
            slv = max(1, int(sk.get("level", 1)))
            g[1] = g.get(1, 0.0) + slv * 500.0
            g[3] = g.get(3, 0.0) + slv * 4000.0

        # 8) BronzeTree / Cây Đồng (BronzeTree_Water_tree)
        bt = save_data.get("bronze_tree") or {}
        wlv = int(bt.get("water_lv", 0))
        if wlv > 0:
            btrow = getattr(self.cfg, "bronze_tree", {}).get(wlv)
            if btrow:
                merge_attrs(g, parse_attr_str(btrow.get("attr")))
            else:
                g[1] = g.get(1, 0.0) + wlv * 120.0
                g[3] = g.get(3, 0.0) + wlv * 1200.0

        # 9) Crown / Vương Miện (Crown_Crown + Crown_Upgrade)
        cr = save_data.get("crown") or {}
        up_info = cr.get("up_info") or {}
        for cobj in cr.get("list", []):
            if int(cobj.get("wear", 0)) > 0:
                crow = getattr(self.cfg, "crowns", {}).get(int(cobj.get("crown_no", 0)))
                if crow:
                    merge_attrs(g, parse_attr_str(crow.get("basic_attr")))
                    part = str(crow.get("part") or "1")
                    ulv = int(up_info.get(part, 0))
                    if ulv > 0:
                        g[1] = g.get(1, 0.0) + ulv * 150.0
                        g[3] = g.get(3, 0.0) + ulv * 1500.0

        # 10) JadeSeal Inscriptions (Khắc Văn Ngọc Tỷ)
        for ins in (save_data.get("jade_seal") or {}).get("inscriptions", []):
            ilv = int(ins.get("lv", 0))
            if ilv > 0:
                g[1] = g.get(1, 0.0) + ilv * 200.0
                g[3] = g.get(3, 0.0) + ilv * 2000.0

        # 7) Hero Handbook / Đồ Giám Tướng (Hero_HeroBase.handbook_attr per unique model_id)
        seen_hb: set[str] = set()
        for h in save_data.get("heroes", []):
            hrow = self.cfg.heroes.get(int(h.get("no", 0)))
            if hrow:
                mid = str(hrow.get("model_id") or "")
                if mid and mid not in seen_hb:
                    seen_hb.add(mid)
                    merge_attrs(g, parse_attr_str(hrow.get("handbook_attr")))

        # 8) Wraiths (Yêu linh): global star/level/wake attrs
        for w in save_data.get("wraiths", []):
            merge_attrs(g, self.calc_wraith_attrs(w))

        return g

    def calc_hero(self, hero: dict[str, Any], global_attrs: dict[int, float], save_data: dict[str, Any] | None = None) -> dict[str, Any]:
        hno = int(hero.get("no", 0))
        lv = max(1, int(hero.get("lv", 1)), int(hero.get("sharelv", 0)))
        _share_gw = int(hero.get("share_god_weapon_lv", 0))
        gw = max(int(hero.get("god_weapon_lv", -1)), _share_gw if _share_gw > 0 else -1)
        ss = max(0, int(hero.get("soul_skill_lv", 0)))
        awak = max(0, int(hero.get("life_star_lvl", 0)), int(hero.get("link_life_star_lvl", 0)))

        raw: dict[int, float] = dict(global_attrs)
        extra_power = 0
        hrow = self.cfg.heroes.get(hno)
        mid = ""
        prof = 1
        if hrow:
            mid = hrow.get("model_id", "")
            prof = int(hrow.get("profession") or 1)
            merge_attrs(raw, parse_attr_str(hrow.get("origin_attr")))
            merge_attrs(raw, parse_attr_str(hrow.get("attr_grow_up"), mult=float(lv)))
            merge_attrs(raw, parse_attr_str(hrow.get("star_up_attr")))
            # Progression grade proportional to level (1 grade per ~20 lv)
            progs = self.prog_by_model.get(mid) or []
            if progs:
                est_grade = max(1, min(progs[-1][0], lv // 20 + 1))
                chosen_p = [r for g, r in progs if g <= est_grade] or [progs[0][1]]
                merge_attrs(raw, parse_attr_str(chosen_p[-1].get("attr")))
            # Star stages
            for stg in hero.get("star_stage") or []:
                srow = self.stage_by_hero.get((hno, int(stg)))
                if srow:
                    merge_attrs(raw, parse_attr_str(srow.get("attr")))
            # Awakening & LingSkill
            for arow in self.cfg.hero_awakenings.values():
                if int(arow.get("awakening_level") or 0) <= awak and str(arow.get("profession") or "") == str(prof):
                    merge_attrs(raw, parse_attr_str(arow.get("attribute")))
            for lrow in self.cfg.hero_ling_skills.values():
                if lrow.get("model_id") == mid and int(lrow.get("level") or 0) <= ss:
                    merge_attrs(raw, parse_attr_str(lrow.get("attr")))

        # Equipment (weapon_list) + Set bonuses (equip_Equip & equip_Equip_tz)
        suit_counts: dict[int, int] = defaultdict(int)
        for eno in hero.get("weapon_list") or []:
            erow = self.cfg.equips.get(int(eno))
            if erow:
                merge_attrs(raw, parse_attr_str(erow.get("attribute")))
                st = int(erow.get("suit_type") or 0)
                if st > 0:
                    suit_counts[st] += 1
        for st, cnt in suit_counts.items():
            for req_num, tz_row in self.equip_set_by_suit.get(st, []):
                if cnt >= req_num:
                    merge_attrs(raw, parse_attr_str(tz_row.get("attribute")))

        # GodWeapon (equip_Weapon + equip_Weapon_Upgrade): -1 = locked, 0+ = unlocked
        if gw >= 0:
            urow = self.god_weapon_upg_by_plv.get((prof, gw))
            if urow:
                merge_attrs(raw, parse_attr_str(urow.get("attribute")))
            elif gw > 0:
                raw[1] = raw.get(1, 0.0) + gw * 1200.0
                raw[3] = raw.get(3, 0.0) + gw * 12000.0
            gw_row = self.god_weapon_by_hero.get(mid)
            if gw_row and gw_row.get("attr"):
                talent_lv = int(urow.get("talent_level") or 1) if urow else max(1, gw)
                # Format: '1_0:9:1000|2_0:12:300|...'
                for seg in str(gw_row["attr"]).split("|"):
                    if "_" in seg:
                        lv_part, attr_part = seg.split("_", 1)
                        try:
                            if talent_lv >= int(lv_part):
                                merge_attrs(raw, parse_attr_str(attr_part))
                        except ValueError:
                            pass

        # Tips (Mountings_Mountings) equipped on this hero
        for tno in hero.get("tips_no_list") or []:
            trow = self.cfg.tips.get(int(tno))
            if trow:
                try:
                    extra_power += int(trow.get("strength_up") or 0)
                except ValueError:
                    pass
                # Also grant small base stat bump proportional to strength_up so battle stats reflect tips
                su = float(trow.get("strength_up") or 0)
                if su > 0:
                    raw[1] = raw.get(1, 0.0) + su * 0.12
                    raw[3] = raw.get(3, 0.0) + su * 1.2

        # Runes / Hổ Phù (hero.rune_list -> save.runes -> TigerPendant_Attribute + TigerPendant_Skill power)
        if save_data is not None:
            rune_by_id = {int(r["id"]): r for r in (save_data.get("runes") or []) if "id" in r}
            for rid in hero.get("rune_list") or []:
                robj = rune_by_id.get(int(rid))
                if not robj:
                    continue
                for aid in robj.get("attr_nos") or []:
                    arow = self.cfg.rune_attrs.get(int(aid))
                    if arow:
                        merge_attrs(raw, parse_attr_str(arow.get("attribute")))
                for sid in robj.get("skill_nos") or []:
                    srow = self.cfg.rune_skills.get(int(sid))
                    if srow:
                        try:
                            extra_power += int(srow.get("power") or srow.get("score") or 0)
                        except ValueError:
                            pass

            # Seals / Tướng Ấn (hero.seal_list -> save.seals -> TigerPendant_Print)
            seal_by_id = {int(s["id"]): s for s in (save_data.get("seals") or []) if "id" in s}
            for sid in hero.get("seal_list") or []:
                sobj = seal_by_id.get(int(sid))
                if not sobj:
                    continue
                srow = self.cfg.seals.get(int(sobj.get("no", 0)))
                if srow:
                    merge_attrs(raw, parse_attr_str(srow.get("attribute")))
                    try:
                        extra_power += int(srow.get("score") or 0) * 10
                    except ValueError:
                        pass

            # Treasure / Bảo Vật (hero.treasure_id -> save.treasures -> Treasure_Treasure[base_no + star] + Treasure_TreasureUp)
            tid = int(hero.get("treasure_id") or 0)
            if tid > 0:
                tobj = next((t for t in (save_data.get("treasures") or []) if int(t.get("id", 0)) == tid), None)
                if tobj:
                    base_no = (int(tobj.get("no", 0)) // 1000) * 1000
                    tstar = max(0, int(tobj.get("star", 0)))
                    tlv = max(1, int(tobj.get("lv", 1)))
                    trow = self.cfg.treasures.get(base_no + tstar) or self.cfg.treasures.get(int(tobj.get("no", 0)))
                    if trow:
                        merge_attrs(raw, parse_attr_str(trow.get("attr")))
                        tmid = int(trow.get("model_id") or base_no)
                        tu = self.treasure_up_by_mlv.get((tmid, tlv))
                        if tu:
                            merge_attrs(raw, parse_attr_str(tu.get("qualifications")))

            # Warpath / Chiến Pháp (hero.warpath -> save.warpaths -> Warpath_WarpathLibrary + Warpath_WarpathSuit)
            wp_map = hero.get("warpath") or {}
            if wp_map:
                wp_by_id = {int(w["warpath_id"]): w for w in (save_data.get("warpaths") or []) if "warpath_id" in w}
                suit_cnt: dict[int, int] = defaultdict(int)
                for wid in wp_map.values():
                    wobj = wp_by_id.get(int(wid))
                    if not wobj:
                        continue
                    wlv = max(1, int(wobj.get("lv", 1)))
                    main_id = int(wobj.get("main_attr_id", 0))
                    mrow = self.cfg.warpath_lib.get(main_id)
                    if mrow:
                        merge_attrs(raw, parse_attr_str(mrow.get("attr")))
                        if wlv > 1:
                            merge_attrs(raw, parse_attr_str(mrow.get("attr_upgrade"), mult=float(wlv - 1)))
                    for vid in wobj.get("vice_attr_id") or []:
                        vrow = self.cfg.warpath_lib.get(int(vid))
                        if vrow:
                            merge_attrs(raw, parse_attr_str(vrow.get("attr")))
                    wcfg = self.cfg.warpaths.get(int(wobj.get("warpath_no", 0)))
                    if wcfg:
                        sid = int(wcfg.get("suit") or 0)
                        if sid > 0:
                            suit_cnt[sid] += 1
                for sid, cnt in suit_cnt.items():
                    if cnt >= 2:
                        srow = self.cfg.warpath_suits.get(sid)
                        if srow:
                            merge_attrs(raw, parse_attr_str(srow.get("suit_2")))

            # Astrolabe / Tinh Đồ (hero.astrolabe_data -> level + Diamond_Diamonds)
            astro = hero.get("astrolabe_data")
            if isinstance(astro, dict) and int(astro.get("id", 0)) > 0:
                alv = max(1, int(astro.get("level", 1)))
                raw[1] = raw.get(1, 0.0) + alv * 350.0
                raw[3] = raw.get(3, 0.0) + alv * 3500.0
                for dno in (astro.get("diamond_map") or {}).values():
                    drow = getattr(self.cfg, "diamonds", {}).get(int(dno))
                    if drow:
                        merge_attrs(raw, parse_attr_str(drow.get("attr")))

            # Antique / Cổ Vật (hero.collection -> Antique_Antique + Antique_Suit)
            coll = hero.get("collection") or {}
            if coll:
                ant_suits: dict[int, int] = defaultdict(int)
                for ano in coll.values():
                    arow = getattr(self.cfg, "antiques", {}).get(int(ano))
                    if arow:
                        merge_attrs(raw, parse_attr_str(arow.get("attr")))
                        sid = int(arow.get("suit_id") or 0)
                        if sid > 0:
                            ant_suits[sid] += 1
                for sid, cnt in ant_suits.items():
                    srow = getattr(self.cfg, "antique_suits", {}).get(sid)
                    if srow and srow.get("suit_attr"):
                        for seg in str(srow["suit_attr"]).split("|"):
                            if "_" in seg:
                                need_s, attr_s = seg.split("_", 1)
                                if need_s.isdigit() and cnt >= int(need_s):
                                    merge_attrs(raw, parse_attr_str(attr_s))

            # Tips Attachments / Cẩm Nang Phụ
            for att in (save_data.get("tips_attachments") or []):
                if int(att.get("hero_id", 0)) == int(hero["id"]):
                    trow = self.cfg.tips.get(int(att.get("attach_tips_no", 0)))
                    if trow:
                        su = float(trow.get("strength_up") or 0)
                        extra_power += int(su)
                        raw[1] = raw.get(1, 0.0) + su * 0.10
                        raw[3] = raw.get(3, 0.0) + su * 1.0

        # Apply official percentage multipliers (5..8 = base %, 9..12 = total %, in 1/10000 units)
        final_atk = raw.get(1, 1000.0) * (1.0 + raw.get(5, 0.0) / 10000.0) * (1.0 + raw.get(9, 0.0) / 10000.0)
        final_def = raw.get(2, 300.0) * (1.0 + raw.get(6, 0.0) / 10000.0) * (1.0 + raw.get(10, 0.0) / 10000.0)
        final_hp = raw.get(3, 10000.0) * (1.0 + raw.get(7, 0.0) / 10000.0) * (1.0 + raw.get(11, 0.0) / 10000.0)
        final_spd = raw.get(4, 100.0) * (1.0 + raw.get(8, 0.0) / 10000.0) * (1.0 + raw.get(12, 0.0) / 10000.0)

        final_map: dict[int, float] = {
            1: round(final_atk, 1),
            2: round(final_def, 1),
            3: round(final_hp, 1),
            4: round(final_spd, 1),
            13: 1000.0 + raw.get(13, 0.0),
            14: 500.0 + raw.get(14, 0.0),
            15: 2500.0 + raw.get(15, 0.0),
            16: 1500.0 + raw.get(16, 0.0),
            17: 15000.0 + raw.get(17, 0.0),
        }
        power = int(sum(final_map.get(aid, 0.0) * w for aid, w in self.fight_weights.items() if aid in final_map)) + extra_power
        att_list = [{"attr_no": aid, "attr_value": float(val)} for aid, val in sorted(final_map.items())]
        return {
            "id": int(hero["id"]),
            "power": max(1, power),
            "att_list": att_list,
            "stats": {
                "atk": int(final_atk),
                "def": int(final_def),
                "hp": int(final_hp),
                "spd": int(final_spd),
            },
        }

    def build_hero_attr_login_resp(self, save_data: dict[str, Any]) -> dict[str, Any]:
        g_attrs = self._compute_global_attrs(save_data)
        # Collect lineup UIDs from Team 1 (or fallback lineup)
        lu1 = (save_data.get("lineups_by_type") or {}).get("1") or save_data.get("lineup") or {}
        lineup_uids = {int(u) for u in (lu1.get("positions") or {}).values() if int(u) > 0}
        attr_list = []
        total_power = 0
        all_powers = []
        for h in save_data.get("heroes", []):
            res = self.calc_hero(h, g_attrs, save_data)
            all_powers.append(res["power"])
            if int(h["id"]) in lineup_uids:
                total_power += res["power"]
            attr_list.append({
                "id": res["id"],
                "power": res["power"],
                "att_list": res["att_list"],
            })
        if total_power == 0 and all_powers:
            # Fallback to top 5 heroes if lineup is empty
            total_power = sum(sorted(all_powers, reverse=True)[:5])
        if total_power > 0:
            save_data["profile"]["max_ce"] = total_power
        return {
            "attribute_list": attr_list,
            "role_power": total_power,
        }

    def build_hero_attr_change_resp(self, save_data: dict[str, Any], change_type: int = 0) -> dict[str, Any]:
        """Build 5125 HeroAttributeChangeResp so Chrome H5 animates live CE jumps & floating +CE toast."""
        base = self.build_hero_attr_login_resp(save_data)
        return {
            "attribute": base["attribute_list"],
            "change_type": int(change_type),
            "role_power": base["role_power"],
        }

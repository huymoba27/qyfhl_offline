# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/config_loader.py
# Unpacks Pack_Config (CN/VN) and indexes Heroes, Skills, Buffs, Stratagems, Beasts, Wraiths, Attributes

from __future__ import annotations

import csv
import gzip
import io
import pathlib
import struct
from typing import Any


DEFAULT_CN_PACK = pathlib.Path(r"c:\Users\nguyen\Downloads\tool\qyfhl\mods\cache\cn_pack_config.bin")
DEFAULT_VN_PACK = pathlib.Path(r"c:\Users\nguyen\Downloads\tool\qyfhl\mods\cache\vn_pack_config_orig.bin")


def unpack_pack_config(path: pathlib.Path) -> dict[str, list[bytes]]:
    data = path.read_bytes()
    pos = 0
    n = len(data)
    tables: dict[str, list[bytes]] = {}
    while pos < n:
        nlen = data[pos]
        pos += 1
        if nlen <= 0 or pos + nlen > n:
            break
        name = data[pos : pos + nlen].decode("utf-8", errors="replace")
        pos += nlen
        if pos >= n:
            break
        cnt = data[pos]
        pos += 1
        chunks: list[bytes] = []
        for _ in range(cnt):
            if pos + 4 > n:
                break
            clen = struct.unpack(">I", data[pos : pos + 4])[0]
            pos += 4
            chunks.append(data[pos : pos + clen])
            pos += clen
        tables[name] = chunks
    return tables


def parse_table_dicts(chunks: list[bytes], key_col: str = "id") -> dict[int, dict[str, str]]:
    raw = b"".join(gzip.decompress(c) for c in chunks).decode("utf-8", errors="replace")
    rows = list(csv.reader(io.StringIO(raw)))
    if not rows:
        return {}
    hdr = rows[0]
    try:
        kidx = hdr.index(key_col)
    except ValueError:
        kidx = 0
    out: dict[int, dict[str, str]] = {}
    for r in rows[1:]:
        if len(r) <= kidx:
            continue
        ks = r[kidx].strip()
        if not ks or not ks.lstrip("-").isdigit():
            continue
        out[int(ks)] = {hdr[i]: (r[i] if i < len(r) else "") for i in range(len(hdr))}
    return out


class GameConfig:
    """In-memory catalog loaded directly from Pack_Config binary."""

    def __init__(self, pack_path: pathlib.Path | None = None):
        if pack_path is None:
            pack_path = DEFAULT_VN_PACK if DEFAULT_VN_PACK.exists() else DEFAULT_CN_PACK
        self.pack_path = pathlib.Path(pack_path)
        self.heroes: dict[int, dict[str, str]] = {}
        self.skills: dict[int, dict[str, str]] = {}
        self.buffs: dict[int, dict[str, str]] = {}
        self.specials: dict[int, dict[str, str]] = {}
        self.stratagems: dict[int, dict[str, str]] = {}
        self.beasts: dict[int, dict[str, str]] = {}
        self.wraiths: dict[int, dict[str, str]] = {}
        self.wraith_models: dict[int, dict[str, str]] = {}
        self.wraith_pieces: dict[int, dict[str, str]] = {}
        self.wraith_upgrades: dict[int, dict[str, str]] = {}
        self.wraith_wakes: dict[int, dict[str, str]] = {}
        self.tips: dict[int, dict[str, str]] = {}
        self.tips_total_lv: dict[int, dict[str, str]] = {}
        self.tips_study: dict[int, dict[str, str]] = {}
        self.equips: dict[int, dict[str, str]] = {}
        self.equip_sets: dict[int, dict[str, str]] = {}
        self.god_weapons: dict[int, dict[str, str]] = {}
        self.god_weapon_upgrades: dict[int, dict[str, str]] = {}
        self.runes: dict[int, dict[str, str]] = {}
        self.rune_attrs: dict[int, dict[str, str]] = {}
        self.rune_skills: dict[int, dict[str, str]] = {}
        self.rune_synthesis: dict[int, dict[str, str]] = {}
        self.rune_hardening: dict[int, dict[str, str]] = {}
        self.seals: dict[int, dict[str, str]] = {}
        self.treasures: dict[int, dict[str, str]] = {}
        self.treasure_ups: list[dict[str, str]] = []
        self.treasure_trammels: dict[int, dict[str, str]] = {}
        self.treasure_pieces: dict[int, dict[str, str]] = {}
        self.warpaths: dict[int, dict[str, str]] = {}
        self.warpath_lib: dict[int, dict[str, str]] = {}
        self.warpath_upgrades: dict[int, dict[str, str]] = {}
        self.warpath_suits: dict[int, dict[str, str]] = {}
        self.warpath_pieces: dict[int, dict[str, str]] = {}
        self.officials: dict[int, dict[str, str]] = {}
        self.jade_seal_ups: dict[int, dict[str, str]] = {}
        self.antiques: dict[int, dict[str, str]] = {}
        self.antique_suits: dict[int, dict[str, str]] = {}
        self.crowns: dict[int, dict[str, str]] = {}
        self.crown_upgrades: dict[int, dict[str, str]] = {}
        self.bronze_tree: dict[int, dict[str, str]] = {}
        self.diamonds: dict[int, dict[str, str]] = {}
        self.hero_upgrades: dict[int, dict[str, str]] = {}
        self.hero_progression: dict[int, dict[str, str]] = {}
        self.hero_stages: dict[int, dict[str, str]] = {}
        self.hero_awakenings: dict[int, dict[str, str]] = {}
        self.hero_ling_skills: dict[int, dict[str, str]] = {}
        self.stratagem_grades: dict[int, dict[str, str]] = {}
        self.stratagem_bookshelf: dict[int, dict[str, str]] = {}
        self.stratagem_bookshelf_lv: dict[int, dict[str, str]] = {}
        self.stratagem_handbook: dict[int, dict[str, str]] = {}
        self.beast_grades: dict[int, dict[str, str]] = {}
        self.beast_refs: dict[int, dict[str, str]] = {}
        self.beast_trammels: dict[int, dict[str, str]] = {}
        self.beast_scroll_class: dict[int, dict[str, str]] = {}
        self.beast_scroll_lv: dict[int, dict[str, str]] = {}
        self.wraith_equips: dict[int, dict[str, str]] = {}
        self.jade_seal_talents: dict[int, dict[str, str]] = {}
        self.hero_skins: dict[int, dict[str, str]] = {}
        self.item_gifts: dict[int, dict[str, str]] = {}
        self.function_open: dict[int, dict[str, str]] = {}
        self.attributes: dict[int, dict[str, str]] = {}
        self.valid_wraith_models: set[int] = set()
        self.valid_tip_nos: set[int] = set()
        if self.pack_path.exists():
            self._load()

    def _load(self) -> None:
        raw_tables = unpack_pack_config(self.pack_path)
        specs = [
            ("Hero_HeroBase", "id", "heroes"),
            ("Hero_HeroUpgrades", "level", "hero_upgrades"),
            ("Hero_HeroProgression", "id", "hero_progression"),
            ("Hero_HeroStage", "id", "hero_stages"),
            ("Hero_HeroAwakening", "id", "hero_awakenings"),
            ("Hero_LingSkill", "id", "hero_ling_skills"),
            ("Skill_SkillTable", "ID", "skills"),
            ("Skill_SkillBuf", "ID", "buffs"),
            ("Skill_SkillSpecial", "EffectTypeid", "specials"),
            ("Stratagem_StratagemDevil", "id", "stratagems"),
            ("Stratagem_StratagemGrade", "id", "stratagem_grades"),
            ("Stratagem_BookshelfClass", "class", "stratagem_bookshelf"),
            ("Stratagem_BookshelfLevel", "level", "stratagem_bookshelf_lv"),
            ("Stratagem_StratagemHandbook", "id", "stratagem_handbook"),
            ("DivineBeast_DivineBeast", "id", "beasts"),
            ("DivineBeast_BeastGrade", "id", "beast_grades"),
            ("DivineBeast_BeastRef", "id", "beast_refs"),
            ("DivineBeast_BeastTrammel", "id", "beast_trammels"),
            ("DivineBeast_ScrollClass", "class", "beast_scroll_class"),
            ("DivineBeast_ScrollLevel", "level", "beast_scroll_lv"),
            ("Wraiths_Wraiths", "id", "wraiths"),
            ("Wraiths_WraithsModel", "model_id", "wraith_models"),
            ("Item_WraithsPieces", "id", "wraith_pieces"),
            ("Wraiths_WraithsUpgrade", "id", "wraith_upgrades"),
            ("Wraiths_WraithsWake", "id", "wraith_wakes"),
            ("Wraiths_WraithsEquip", "id", "wraith_equips"),
            ("Mountings_Mountings", "id", "tips"),
            ("Mountings_TotalLevel", "level", "tips_total_lv"),
            ("Mountings_Study", "stage", "tips_study"),
            ("equip_Equip", "id", "equips"),
            ("equip_Equip_tz", "id", "equip_sets"),
            ("equip_Weapon", "id", "god_weapons"),
            ("equip_Weapon_Upgrade", "id", "god_weapon_upgrades"),
            ("TigerPendant_TigerPendant", "id", "runes"),
            ("TigerPendant_Attribute", "id", "rune_attrs"),
            ("TigerPendant_Skill", "id", "rune_skills"),
            ("TigerPendant_Synthesis", "id", "rune_synthesis"),
            ("TigerPendant_hardening", "tigerpendant", "rune_hardening"),
            ("TigerPendant_Print", "id", "seals"),
            ("Treasure_Treasure", "id", "treasures"),
            ("Treasure_TreasureTrammel", "id", "treasure_trammels"),
            ("Item_TreasurePieces", "id", "treasure_pieces"),
            ("Warpath_Warpath", "id", "warpaths"),
            ("Warpath_WarpathLibrary", "id", "warpath_lib"),
            ("Warpath_WarpathUpgrade", "level", "warpath_upgrades"),
            ("Warpath_WarpathSuit", "id", "warpath_suits"),
            ("Item_WarpathPieces", "id", "warpath_pieces"),
            ("Officia_officia", "id", "officials"),
            ("EmperorSeal_sealup", "level", "jade_seal_ups"),
            ("EmperorSeal_talentup", "id", "jade_seal_talents"),
            ("Dress_Hero_skin", "id", "hero_skins"),
            ("Antique_Antique", "id", "antiques"),
            ("Antique_Suit", "suit_id", "antique_suits"),
            ("Crown_Crown", "id", "crowns"),
            ("Crown_Upgrade", "id", "crown_upgrades"),
            ("BronzeTree_Water_tree", "level", "bronze_tree"),
            ("Diamond_Diamonds", "id", "diamonds"),
            ("Item_Gift", "id", "item_gifts"),
            ("General_FunctionOpen", "id", "function_open"),
            ("Attribute_Attribute", "id", "attributes"),
        ]
        for tname, kcol, attr_name in specs:
            chunks = raw_tables.get(tname)
            if chunks:
                setattr(self, attr_name, parse_table_dicts(chunks, kcol))
        # Treasure_TreasureUp has composite key (model_id, quality=level)
        if "Treasure_TreasureUp" in raw_tables:
            raw_tu = b"".join(gzip.decompress(c) for c in raw_tables["Treasure_TreasureUp"]).decode("utf-8", errors="replace")
            rows_tu = list(csv.reader(io.StringIO(raw_tu)))
            if rows_tu:
                hdr_tu = rows_tu[0]
                self.treasure_ups = [
                    {hdr_tu[i]: (r[i] if i < len(r) else "") for i in range(len(hdr_tu))}
                    for r in rows_tu[1:]
                    if r and r[0].strip().isdigit()
                ]
        self.valid_wraith_models = {
            int(r["model_id"]) for r in self.wraiths.values()
            if str(r.get("model_id", "")).isdigit()
        } | set(self.wraith_models.keys()) | set(self.wraith_pieces.keys())
        self.valid_tip_nos = set(self.tips.keys())

    def hero_name(self, hero_no: int) -> str:
        row = self.heroes.get(int(hero_no))
        return row.get("name", f"Hero#{hero_no}") if row else f"Hero#{hero_no}"

    def beast_name(self, beast_no: int) -> str:
        row = self.beasts.get(int(beast_no))
        return row.get("name", f"Beast#{beast_no}") if row else f"Beast#{beast_no}"

    def stratagem_name(self, strat_no: int) -> str:
        row = self.stratagems.get(int(strat_no))
        return row.get("name", f"Strat#{strat_no}") if row else f"Strat#{strat_no}"

    def catalog_summary(self) -> dict[str, Any]:
        # Curated playable hero list (deduped by model_id, highest quality/id first)
        playable_heroes = []
        seen = set()
        for hid, r in sorted(self.heroes.items(), key=lambda kv: (-int(kv[1].get("quality") or 0), -kv[0])):
            if 100000 <= hid < 500000 and r.get("model", "").startswith("fight_"):
                key = (r.get("model_id"), r.get("name"))
                if key in seen:
                    continue
                seen.add(key)
                playable_heroes.append({
                    "id": hid,
                    "model_id": r.get("model_id", ""),
                    "name": r.get("name", str(hid)),
                    "country": int(r.get("country") or 0),
                    "profession": int(r.get("profession") or 0),
                    "quality": int(r.get("quality") or 0),
                    "star": int(r.get("star") or 0),
                })

        strat_list = [
            {"id": sid, "model_id": r.get("model_id", ""), "name": r.get("name", str(sid)), "quality": int(r.get("quality") or 0)}
            for sid, r in sorted(self.stratagems.items(), key=lambda kv: (-int(kv[1].get("quality") or 0), -kv[0]))
        ]
        beast_list = [
            {"id": bid, "model_id": r.get("model_id", ""), "name": r.get("name", str(bid)), "quality": int(r.get("quality") or 0)}
            for bid, r in sorted(self.beasts.items(), key=lambda kv: (-int(kv[1].get("quality") or 0), -kv[0]))
        ]
        wraith_list = [
            {"id": wid, "model_id": r.get("model_id", ""), "name": r.get("name", str(wid)), "quality": int(r.get("quality") or 0), "star": int(r.get("star") or 0)}
            for wid, r in sorted(self.wraiths.items(), key=lambda kv: (-int(kv[1].get("star") or 0), -kv[0]))
        ]
        return {
            "pack": str(self.pack_path.name),
            "counts": {
                "heroes": len(self.heroes),
                "playable_heroes": len(playable_heroes),
                "skills": len(self.skills),
                "buffs": len(self.buffs),
                "stratagems": len(self.stratagems),
                "beasts": len(self.beasts),
                "wraiths": len(self.wraiths),
            },
            "playable_heroes": playable_heroes[:250],
            "stratagems": strat_list,
            "beasts": beast_list,
            "wraiths": wraith_list[:150],
        }

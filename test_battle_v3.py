# Contract test for BattleEngine v0.3: StatCalculator stats + BuffManager + BuffChangeProto + 5 Enemy Presets
from __future__ import annotations

import copy
import pathlib

from battle_engine import BattleEngine, ENEMY_PRESETS
from config_loader import GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager

BASE = pathlib.Path(__file__).resolve().parent


def main() -> None:
    schema = ProtoSchema(BASE / "data" / "vn_MessageProto.proto")
    cfg = GameConfig()
    save = SaveManager(BASE / "save.json")
    engine = BattleEngine(cfg, seed=42)

    for key, preset in ENEMY_PRESETS.items():
        data = copy.deepcopy(save.data)
        data["enemy_preset"] = copy.deepcopy(preset)
        br = engine.simulate(data, max_rounds=15)
        summary = br.pop("_summary", {})
        raw = schema.encode("BattleResultResp", br)
        dec = schema.decode("BattleResultResp", raw)
        assert dec["type"] == 10005 and len(dec["round_list"]) >= 1
        # Verify BuffChangeProto emitted in battle
        buff_cnt = 0
        for g in br.get("game_list", []):
            buff_cnt += len(g.get("buff_change") or [])
        for rd in br.get("round_list", []):
            for ri in rd.get("round_ing", []) + rd.get("round_after", []):
                for act in ri.get("action", []):
                    buff_cnt += len(act.get("buff_change") or [])
        assert buff_cnt > 0, f"Preset {key} emitted 0 BuffChangeProto!"
        print(f"[PASS] Preset {key:12s} | rounds={summary['rounds']:2d} | winner={summary['winner']} | buffs={buff_cnt:2d} | kits={len(summary.get('kits_triggered',[]))} | proto={len(raw):,} B")

    # Dedicated 5v5 All-10 Linh/Hon showcase verifying every single one of the 10 kits triggers cleanly!
    d10 = copy.deepcopy(save.data)
    d10["heroes"] = [
        {"id": 5001, "no": 460119, "lv": 300, "god_weapon_lv": 20},  # Linh Tào Tháo
        {"id": 5002, "no": 460219, "lv": 300, "god_weapon_lv": 20},  # Linh Gia Cát Quả
        {"id": 5003, "no": 460319, "lv": 300, "god_weapon_lv": 20},  # Linh Tần Mục
        {"id": 5004, "no": 460419, "lv": 300, "god_weapon_lv": 20},  # Linh Tư Ấu U
        {"id": 5005, "no": 460519, "lv": 300, "god_weapon_lv": 20},  # Linh Dục Tú
    ]
    d10["lineup"] = {"type": 1, "array_id": 1, "positions": {"1": 5001, "2": 5002, "3": 5003, "4": 5004, "5": 5005}}
    d10["lineups_by_type"] = {"1": d10["lineup"]}
    d10["enemy_preset"] = {
        "name": "5 Linh/Hồn Team B",
        "lv": 200,
        "heroes": [
            {"pos": 1, "no": 460619, "lv": 300},  # Linh Tả Từ
            {"pos": 2, "no": 460719, "lv": 300},  # Linh Tôn Quyền
            {"pos": 3, "no": 460819, "lv": 300},  # Linh Lưu Bị
            {"pos": 4, "no": 460919, "lv": 300},  # Linh Trương Phi
            {"pos": 5, "no": 470119, "lv": 300},  # Hồn Triệu Vân
        ],
        "beasts": [400000],
        "stratagems": [716006, 715006],
    }
    br10 = engine.simulate(d10, max_rounds=15)
    s10 = br10.pop("_summary", {})
    raw10 = schema.encode("BattleResultResp", br10)
    expected_10 = [460100, 460200, 460300, 460400, 460500, 460600, 460700, 460800, 460900, 470100]
    assert s10["kits_triggered"] == expected_10, f"Missing kits: {set(expected_10) - set(s10['kits_triggered'])}"
    print(f"[PASS] ALL 10/10 LINH/HON KITS TRIGGERED: rounds={s10['rounds']} | winner={s10['winner']} | proto={len(raw10):,} B")

    print("ALL_BATTLE_V3_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

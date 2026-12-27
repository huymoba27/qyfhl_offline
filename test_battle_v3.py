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
        print(f"[PASS] Preset {key:12s} | rounds={summary['rounds']:2d} | winner={summary['winner']} | buffs={buff_cnt:2d} | proto={len(raw):,} B")

    print("ALL_BATTLE_V3_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

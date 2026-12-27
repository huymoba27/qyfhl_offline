# Black-box acceptance/regression tests for M3 (CN Mode & MsgID mapping)
from __future__ import annotations

import json
import pathlib
import re
import tempfile

from cn_mode import diff_vn_cn_msg_ids, load_profile
from config_loader import GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager

BASE = pathlib.Path(__file__).resolve().parent


def main() -> None:
    ws_save = BASE / "save.json"
    ws_save_cn = BASE / "save_cn.json"
    ws_save_mtime = ws_save.stat().st_mtime if ws_save.exists() else None
    ws_save_cn_existed = ws_save_cn.exists()

    # 1. Profile paths & invalid mode error
    vn_proto, vn_ids, vn_pack, vn_save = load_profile("VN")
    cn_proto, cn_ids, cn_pack, cn_save = load_profile("cn")
    for p in (vn_proto, vn_ids, vn_pack, cn_proto, cn_ids, cn_pack):
        assert p.exists(), f"Missing profile artifact: {p}"
    assert vn_save.name == "save.json"
    assert cn_save.name == "save_cn.json"

    try:
        load_profile("invalid_mode")
        raise AssertionError("Expected ValueError for invalid mode")
    except ValueError:
        pass
    print("[PASS] 1. load_profile('vn'/'cn') & ValueError on invalid mode")

    # 2. cn_msg_ids.json + cn_MessageProto.proto counts + ProtoSchema load
    cn_map = json.loads(cn_ids.read_text(encoding="utf-8"))
    assert isinstance(cn_map, dict) and len(cn_map) == 3120, f"Expected 3120 CN MsgIDs, got {len(cn_map)}"
    assert cn_map.get("7") == "HandshakeReq"
    assert cn_map.get("8") == "HandshakeResp"
    assert cn_map.get("40705") == "WarhorseQueryReq"
    assert cn_map.get("39285") == "HorseRaceInfoResp"

    raw_proto_txt = cn_proto.read_text(encoding="utf-8", errors="replace")
    raw_msg_decls = re.findall(r"\bmessage\s+[A-Za-z0-9_]+\s*\{", raw_proto_txt)
    assert len(raw_msg_decls) == 3813, f"Expected 3813 raw message declarations, got {len(raw_msg_decls)}"

    cn_schema = ProtoSchema(cn_proto, cn_ids)
    assert len(cn_schema.messages) == 3811, f"Expected 3811 parsed messages, got {len(cn_schema.messages)}"
    assert len(cn_schema.msg_id_to_name) >= 3120
    print(f"[PASS] 2. cn_msg_ids.json (3120 IDs) & ProtoSchema ({len(cn_schema.messages)} messages)")

    # 3. GameConfig(vn_pack) & GameConfig(cn_pack) + SaveManager in temp dir
    vn_cfg = GameConfig(vn_pack)
    cn_cfg = GameConfig(cn_pack)
    assert len(vn_cfg.heroes) > 100 and len(vn_cfg.beasts) > 10 and len(vn_cfg.stratagems) > 10
    assert len(cn_cfg.heroes) > 100 and len(cn_cfg.beasts) > 10 and len(cn_cfg.stratagems) > 10

    with tempfile.TemporaryDirectory() as td:
        tmp_save = pathlib.Path(td) / "save_cn.json"
        sm = SaveManager(tmp_save)
        assert tmp_save.exists() and len(sm.data.get("heroes") or []) >= 6
    print("[PASS] 3. GameConfig VN/CN packs & isolated SaveManager")

    # 4. diff_vn_cn_msg_ids() invariants
    diff = diff_vn_cn_msg_ids()
    assert diff["cn_count"] == 3120, f"Unexpected cn_count: {diff['cn_count']}"
    assert diff["vn_count"] == 2812, f"Unexpected vn_count: {diff['vn_count']}"
    assert diff["shared_same_id"] == 2785, f"Unexpected shared_same_id: {diff['shared_same_id']}"
    assert len(diff["cn_only"]) == 335, f"Unexpected len(cn_only): {len(diff['cn_only'])}"
    assert len(diff["vn_only"]) == 27, f"Unexpected len(vn_only): {len(diff['vn_only'])}"
    assert diff["reassigned_ids"] == [], f"Expected empty reassigned_ids, got {diff['reassigned_ids']}"
    print("[PASS] 4. diff_vn_cn_msg_ids() exact counts verified")

    # 5. Encode + decode sample packets on CN ProtoSchema (shared + CN-only MSG2)
    samples = [
        (2, {"id": 900000001, "nick_name": "CNTester", "lv": 200, "vip": 18, "unlock_six_hero": True}),
        (4355, {"shop_no": 10, "good_no": 100004, "amount": 2, "butler": 0}),
        (8, {"server_nonce": b"nonce123", "server_time": 1700000000, "server_sig": b"sig456"}),
        (40706, {"warhorse_info": {}, "buy_rec": {1: 2}}),
        (39285, {"open": True, "activity_id": 101, "daily_free_times": 3, "race_point": 500}),
    ]
    for pid, payload in samples:
        wire = cn_schema.encode_packet(pid, payload, code=0)
        dpid, _, dcode, dbody, _ = cn_schema.decode_packet(wire)
        assert dpid == pid and dcode == 0 and isinstance(dbody, dict), f"Packet round-trip failed for {pid}"
        for k, v in payload.items():
            if v:
                assert dbody.get(k) == v, f"Mismatch on pid={pid} field={k}: {dbody.get(k)} != {v}"
    print("[PASS] 5. CN ProtoSchema encode/decode round-trip (2, 4355, 8, 40706, 39285)")

    if ws_save_mtime is not None:
        assert ws_save.stat().st_mtime == ws_save_mtime, "Workspace save.json was touched!"
    if not ws_save_cn_existed:
        assert not ws_save_cn.exists(), "Workspace save_cn.json was created!"

    print("ALL_CN_MODE_TESTS_PASSED")


if __name__ == "__main__":
    main()

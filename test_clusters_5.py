# Contract test for all 5 clusters: Astrolabe, Crown, BronzeTree, Antique/Collection, TipsAttach+WarpathCompose+JadeInscription
from __future__ import annotations

import pathlib
import tempfile

from config_loader import GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager
from server import OfflineGameRouter

BASE = pathlib.Path(__file__).resolve().parent


def send(router: OfflineGameRouter, pid: int, body: dict) -> dict[int, dict]:
    raw = router.schema.encode_packet(pid, body, code=0)
    out = {}
    for f in router.handle_frame(raw):
        rpid, _, rcode, rbody, _ = router.schema.decode_packet(f)
        assert rcode == 0, f"Non-zero code for {rpid}: {rcode}"
        out[rpid] = rbody or {}
    return out


def main() -> None:
    schema = ProtoSchema(BASE / "data" / "vn_MessageProto.proto")
    cfg = GameConfig()
    assert len(cfg.crowns) >= 10 and len(cfg.bronze_tree) >= 100 and len(cfg.diamonds) >= 50

    with tempfile.TemporaryDirectory() as td:
        save = SaveManager(pathlib.Path(td) / "save.json")
        save.reset_clean_test_save()
        save.set_free_cost(False)
        router = OfflineGameRouter(schema, cfg, save)

        h = save.add_hero(410305, lv=150, god_weapon_lv=5)
        hid = h["id"]
        send(router, 1539, {"type": 1, "lineup_info": [{"lineup_id": 1, "hero_id": hid}], "array_id": 1})
        ce0 = save.data["profile"]["max_ce"]

        # 1. Astrolabe / Tinh Đồ (33537/33539/33559/33541)
        r_a = send(router, 33537, {"hero_id": hid, "use_book_id": 0})
        aid = int(r_a[33538]["astrolabe_data"]["id"])
        send(router, 33539, {"id": aid, "target_lv": 5})
        send(router, 33559, {"id": aid, "hole": 0, "skill_no": 10001})
        ce1 = save.data["profile"]["max_ce"]
        assert ce1 > ce0, f"Astrolabe CE fail: {ce0} -> {ce1}"
        print(f"[PASS] 1. TINH ĐỒ (Astrolabe 33537/33539/33559): CE {ce0:,} -> {ce1:,}")

        # 2. Crown / Vương Miện (38993/38995/38997/38999)
        cq = send(router, 38993, {})[38994]
        cid = int(next(iter(cq["crown_info"].keys())))
        send(router, 38995, {"crown_info": {1: cid}})
        send(router, 38997, {"part": [1]})
        send(router, 38999, {"part": 1})
        ce2 = save.data["profile"]["max_ce"]
        assert ce2 > ce1, f"Crown CE fail: {ce1} -> {ce2}"
        print(f"[PASS] 2. VƯƠNG MIỆN (Crown 38993..38999): CE {ce1:,} -> {ce2:,}")

        # 3. BronzeTree / Cây Đồng (17665/17669)
        assert 17666 in send(router, 17665, {"auto_reward": False})
        r_bt = send(router, 17669, {"type": 1, "up_lv": 5})
        assert r_bt[17670]["lv"] == 5 and 5125 in r_bt
        ce3 = save.data["profile"]["max_ce"]
        assert ce3 > ce2, f"BronzeTree CE fail: {ce2} -> {ce3}"
        print(f"[PASS] 3. CÂY ĐỒNG (BronzeTree 17665/17669): CE {ce2:,} -> {ce3:,}")

        # 4. Antique / Cổ Vật (37392/37394/37398)
        send(router, 37392, {"hero_id": hid, "index": 1, "no": 5411001})
        ce4 = save.data["profile"]["max_ce"]
        assert ce4 > ce3, f"Antique CE fail: {ce3} -> {ce4}"
        send(router, 37394, {"hero_id": hid, "index": 1})
        send(router, 37392, {"hero_id": hid, "index": 1, "no": 5411001})
        print(f"[PASS] 4. CỔ VẬT (Collection 37392/37394): CE {ce3:,} -> {ce4:,}")

        # 5. TipsAttachment (870/872) + WarpathCompose (29187) + JadeSealInscription (39247/39251/39255)
        send(router, 870, {"hero_id": hid, "master_tips_no": 510100, "attach_tips_no": 510101, "take_off_hero_id": 0})
        ce5a = save.data["profile"]["max_ce"]
        assert ce5a > ce4, f"TipsAttachment CE fail: {ce4} -> {ce5a}"
        r_wc = send(router, 29187, {"target_warpath_no": 2010102, "cost_warpath_id": []})
        assert 29188 in r_wc and r_wc[29188]["warpath_info"]["warpath_no"] == 2010102
        r_ji = send(router, 39251, {"page": 1, "seat": 1, "cost_ids": []})
        assert r_ji[39252]["lv"] == 1 and 5125 in r_ji
        ce5b = save.data["profile"]["max_ce"]
        assert ce5b > ce5a, f"JadeSealInscription CE fail: {ce5a} -> {ce5b}"
        print(f"[PASS] 5. CỤM 5 (TipsAttach + WarpathCompose + JadeInscription): CE {ce4:,} -> {ce5a:,} -> {ce5b:,}")

    print("ALL_5_CLUSTERS_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

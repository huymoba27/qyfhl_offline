# Contract tests for Hướng A: Hổ Phù (Rune), Bảo Vật (Treasure), Chiến Pháp (Warpath)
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


def prop_num(save: SaveManager, no: int) -> int:
    return sum(int(p["num"]) for p in save.data.get("props", []) if int(p["no"]) == no)


def main() -> None:
    schema = ProtoSchema(BASE / "data" / "vn_MessageProto.proto")
    cfg = GameConfig()
    assert len(cfg.runes) >= 10 and len(cfg.treasures) >= 50 and len(cfg.warpaths) >= 50

    with tempfile.TemporaryDirectory() as td:
        save = SaveManager(pathlib.Path(td) / "save.json")
        save.reset_clean_test_save()
        save.set_free_cost(False)
        router = OfflineGameRouter(schema, cfg, save)

        h = save.add_hero(410305, lv=100, god_weapon_lv=0)
        hid = h["id"]
        send(router, 1539, {"type": 1, "lineup_info": [{"lineup_id": 1, "hero_id": hid}], "array_id": 1})
        ce0 = save.data["profile"]["max_ce"]

        # 1. HỔ PHÙ (Rune): Query -> Dress -> Hardening (deducts 110020) -> TakeOff -> Dress
        r_info = send(router, 10241, {})[10242]
        assert len(r_info["rune_list"]) >= 2
        rid = int(r_info["rune_list"][0]["id"])
        send(router, 10249, {"id": rid, "hero_id": hid, "index": 0})
        ce_r1 = save.data["profile"]["max_ce"]
        assert ce_r1 > ce0, f"Rune dress did not raise CE: {ce0} -> {ce_r1}"

        mat_before = prop_num(save, 110020)
        r_hd = send(router, 10274, {"id": rid})[10275]
        assert r_hd["rune"]["no"] == 10006 and prop_num(save, 110020) < mat_before
        ce_r2 = save.data["profile"]["max_ce"]
        assert ce_r2 > ce_r1, f"Rune hardening did not raise CE: {ce_r1} -> {ce_r2}"
        send(router, 10264, {"id": rid, "hero_id": hid})
        assert save.get_hero(hid)["rune_list"][0] == 0
        send(router, 10249, {"id": rid, "hero_id": hid, "index": 0})
        print(f"[PASS] 1. HỔ PHÙ (Rune): Dress + Hardening (10005->10006) | CE {ce0:,} -> {ce_r1:,} -> {ce_r2:,}")

        # 2. BẢO VẬT (Treasure): Unlock (deducts 500000) -> Wear -> LvUp (deducts 100029) -> StarUp
        pc_before = prop_num(save, 500000)
        t_un = send(router, 26881, {"treasure_no": 500000})[26882]["treasure"]
        tid = int(t_un["id"])
        assert prop_num(save, 500000) < pc_before
        send(router, 26897, {"hero_id": hid, "treasure_id": tid})
        ce_t1 = save.data["profile"]["max_ce"]
        assert ce_t1 > ce_r2, f"Treasure wear did not raise CE: {ce_r2} -> {ce_t1}"

        exp_before = prop_num(save, 100029)
        send(router, 26885, {"id": tid})
        assert prop_num(save, 100029) < exp_before
        send(router, 26887, {"id": tid})
        ce_t2 = save.data["profile"]["max_ce"]
        assert ce_t2 > ce_t1, f"Treasure LvUp+StarUp did not raise CE: {ce_t1} -> {ce_t2}"
        print(f"[PASS] 2. BẢO VẬT (Treasure): Unlock + Wear + LvUp + StarUp | CE {ce_r2:,} -> {ce_t1:,} -> {ce_t2:,}")

        # 3. CHIẾN PHÁP (Warpath): Query -> Wear 2-piece set -> Upgrade (deducts 100001) -> PieceSynthesis
        wq = send(router, 29193, {})[29200]
        wids = list(wq["warpath_info"].keys())
        assert len(wids) >= 2
        send(router, 29185, {"hero_id": hid, "wear_info": [{"part": 1, "warpath_id": int(wids[0])}, {"part": 2, "warpath_id": int(wids[1])}]})
        ce_w1 = save.data["profile"]["max_ce"]
        assert ce_w1 > ce_t2, f"Warpath wear did not raise CE: {ce_t2} -> {ce_w1}"

        gold_before = prop_num(save, 100001)
        send(router, 29189, {"warpath_id": int(wids[0])})
        assert prop_num(save, 100001) < gold_before
        ce_w2 = save.data["profile"]["max_ce"]
        assert ce_w2 > ce_w1, f"Warpath upgrade did not raise CE: {ce_w1} -> {ce_w2}"

        r_syn = send(router, 29205, {"info": [{"piece_no": 2000100, "count": 1}]})[29206]
        assert len(r_syn["warpath_info"]) == 1
        print(f"[PASS] 3. CHIẾN PHÁP (Warpath): Wear 2-set + Upgrade + Synthesis | CE {ce_t2:,} -> {ce_w1:,} -> {ce_w2:,}")

    print("ALL_HUONG_A_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

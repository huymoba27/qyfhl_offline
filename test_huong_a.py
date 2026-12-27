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
        # Hardening 10006 -> 10007 -> 10008 (skill 1 +1 lv, skill 2 +1 lv)
        sk0_before = r_hd["rune"]["skill_nos"][0]
        r_hd2 = send(router, 10274, {"id": rid})[10275]
        assert r_hd2["rune"]["no"] == 10007 and r_hd2["rune"]["skill_nos"][0] != sk0_before
        r_hd3 = send(router, 10274, {"id": rid})[10275]
        assert r_hd3["rune"]["no"] == 10008

        # Lock attr[0] + Recast (10247) -> verify locked attr preserved + cost deducted -> Save (10257) + Abandon (10278)
        locked_a = r_hd3["rune"]["attr_nos"][0]
        send(router, 10276, {"id": rid, "lock_attr": [locked_a], "lock_skill": []})
        rc_mat0 = prop_num(save, 110019)
        r_rc = send(router, 10247, {"id": rid})[10248]
        assert r_rc["recast_attr_nos"][0] == locked_a and len(r_rc["recast_skill_nos"]) >= 2
        assert prop_num(save, 110019) < rc_mat0
        r_sv = send(router, 10257, {"id": rid})[10258]
        assert r_sv["attr_nos"] == r_rc["recast_attr_nos"]
        # Lucky Recast (10259) guarantees chosen skill
        r_lk = send(router, 10259, {"id": rid, "choose_skill_no": 76})[10260]
        assert r_lk["recast_skill_nos"][0] == 76
        send(router, 10278, {"id": rid})  # Abandon

        # Decompose second rune (10245) returns 110019
        rid2 = int(r_info["rune_list"][1]["id"])
        r_dec = send(router, 10245, {"id": rid2})[10246]
        assert len(r_dec["return_resources"]) >= 1

        ce_r2 = save.data["profile"]["max_ce"]
        assert ce_r1 > ce0 and ce_r2 > 0, f"Rune flow CE fail: {ce0} -> {ce_r1} -> {ce_r2}"
        send(router, 10264, {"id": rid, "hero_id": hid})
        assert save.get_hero(hid)["rune_list"][0] == 0
        send(router, 10249, {"id": rid, "hero_id": hid, "index": 1})
        print(f"[PASS] 1. HỔ PHÙ (Rune): Dress + Hardening (10005->10008) + Lock/Recast/Save/Lucky/Decompose | CE {ce0:,} -> {ce_r1:,} -> {ce_r2:,}")

        # 2. BẢO VẬT (Treasure): Unlock (deducts 500000) -> Wear -> LvUp (deducts 100029) -> StarUp (no stays 500000!)
        pc_before = prop_num(save, 500000)
        t_un = send(router, 26881, {"treasure_no": 500000})[26882]["treasure"]
        tid = int(t_un["id"])
        assert int(t_un["no"]) == 500000 and prop_num(save, 500000) < pc_before
        send(router, 26897, {"hero_id": hid, "treasure_id": tid})
        ce_t1 = save.data["profile"]["max_ce"]
        assert ce_t1 > ce_r2, f"Treasure wear did not raise CE: {ce_r2} -> {ce_t1}"

        exp_before = prop_num(save, 100029)
        send(router, 26885, {"id": tid})
        assert prop_num(save, 100029) < exp_before
        send(router, 26887, {"id": tid})
        tobj_after = next(t for t in save.data["treasures"] if t["id"] == tid)
        assert tobj_after["no"] == 500000 and tobj_after["star"] == 1, f"Treasure no mutated: {tobj_after}"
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

        # 4. ĐỒ GIÁM BẢO VẬT (TreasureTrammel) + 5125 HeroAttributeChangeResp live CE push
        r_tr1 = send(router, 26905, {"trammels_type": 1})
        assert 26912 in r_tr1 and r_tr1[26912]["lv"] == 1 and 5125 in r_tr1
        ce_tr1 = save.data["profile"]["max_ce"]
        assert ce_tr1 > ce_w2, f"TreasureTrammel unlock did not raise CE: {ce_w2} -> {ce_tr1}"
        r_tr2 = send(router, 26914, {"trammels_type": 1})
        assert 26915 in r_tr2 and r_tr2[26915]["lv"] == 2 and 5125 in r_tr2
        ce_tr2 = save.data["profile"]["max_ce"]
        assert ce_tr2 > ce_tr1, f"TreasureTrammel UpLv did not raise CE: {ce_tr1} -> {ce_tr2}"
        print(f"[PASS] 4. ĐỒ GIÁM BẢO VẬT (TreasureTrammel) + 5125 push: CE {ce_w2:,} -> {ce_tr1:,} -> {ce_tr2:,}")

        # 5. TƯỚNG ẤN (Seal): Activate (400001) -> LvUp (400001 -> 410001) -> Reset (21769)
        s_mat0 = prop_num(save, 400001)
        r_sa = send(router, 21763, {"hero_id": hid, "no": 400001, "pos": 0})
        assert 21764 in r_sa and 5125 in r_sa and prop_num(save, 400001) < s_mat0
        sid = int(r_sa[21764]["seal"]["id"])
        ce_s1 = save.data["profile"]["max_ce"]
        assert ce_s1 > ce_tr2, f"Seal activate did not raise CE: {ce_tr2} -> {ce_s1}"
        r_su = send(router, 21765, {"id": sid, "hero_id": hid})
        assert 21766 in r_su and r_su[21766]["seal"]["no"] == 410001
        ce_s2 = save.data["profile"]["max_ce"]
        assert ce_s2 > ce_s1, f"Seal LvUp did not raise CE: {ce_s1} -> {ce_s2}"
        r_sr = send(router, 21769, {"hero_id": hid, "id": sid})
        assert 21776 in r_sr and save.get_hero(hid)["seal_list"][0] == 0
        print(f"[PASS] 5. TƯỚNG ẤN (Seal): Activate + LvUp (400001->410001) + Reset | CE {ce_tr2:,} -> {ce_s1:,} -> {ce_s2:,}")

    print("ALL_HUONG_A_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

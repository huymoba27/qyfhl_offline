# Contract test suite for P0 (Wraiths + Sanitize), P1 (Full CSV Stat/CE), P2 (Equip + GodWeapon + CSV Cost Mode)
from __future__ import annotations

import pathlib
import tempfile

from config_loader import GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager
from server import OfflineGameRouter

BASE = pathlib.Path(__file__).resolve().parent


def send_req(router: OfflineGameRouter, pid: int, body: dict) -> dict[int, dict]:
    raw = router.schema.encode_packet(pid, body, code=0)
    frames = router.handle_frame(raw)
    out = {}
    for f in frames:
        rpid, _, rcode, rbody, _ = router.schema.decode_packet(f)
        assert rcode == 0, f"Non-zero code for {rpid}: {rcode}"
        out[rpid] = rbody or {}
    return out


def main() -> None:
    schema = ProtoSchema(BASE / "data" / "vn_MessageProto.proto")
    cfg = GameConfig()
    assert cfg.pack_path.name == "vn_pack_config_orig.bin", f"Expected VN pack, got {cfg.pack_path}"
    assert len(cfg.equips) > 50 and len(cfg.tips) > 100 and len(cfg.god_weapons) > 50 and len(cfg.wraith_pieces) > 15

    with tempfile.TemporaryDirectory() as td:
        sp = pathlib.Path(td) / "save.json"
        save = SaveManager(sp)
        save.reset_clean_test_save()
        # Inject junk wraiths & junk beast to verify P0 sanitizer
        save.data["wraiths"] = [
            {"id": 9001, "model_id": 5330016, "level": 1, "star": 1, "awake_level": 0, "equip": [], "hero": []},
            {"id": 9002, "model_id": 300001, "level": 1, "star": 1, "awake_level": 0, "equip": [], "hero": []},
        ]
        save.data["beasts"]["owned"].append({"no": 456005, "star": 1, "stage": 1, "resonance_no": 0, "refine_lv": 0})
        save.save()

        router = OfflineGameRouter(schema, cfg, save)
        assert len(router.save.data["wraiths"]) == 0, "P0 sanitizer failed to remove junk wraiths"
        assert len(router.save.data["beasts"]["owned"]) == 0, "P0 sanitizer failed to remove junk beast"
        print("[PASS] P0.1 Sanitize junk wraiths & beasts")

        # Add a VN hero (Tân Hiến Anh 410305, has GodWeapon in equip_Weapon!) and put on Team 1
        h = router.save.add_hero(410305, lv=1, god_weapon_lv=-1)
        hid = h["id"]
        send_req(router, 1539, {"type": 1, "lineup_info": [{"lineup_id": 1, "hero_id": hid}], "array_id": 1})
        ce0 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        assert ce0 > 0

        # P0.2 Wraiths: reject invalid pieces_no, accept valid VN pieces_no 5201000 (star=0, real CSV att_list, NO 35082!)
        r_bad = send_req(router, 35073, {"pieces_no": 5330016})
        assert 35074 in r_bad and not r_bad[35074].get("wraiths_info")
        assert len(router.save.data["wraiths"]) == 0

        r_ok = send_req(router, 35073, {"pieces_no": 5201000})
        assert 35074 in r_ok and 35082 not in r_ok, "35073 must NOT push redundant 35082"
        winfo = r_ok[35074]["wraiths_info"]
        wid = int(winfo["id"])
        assert int(winfo["model_id"]) == 5201000 and int(winfo["star"]) == 0
        # Real CSV attrs (not 12M fake!)
        atk_w = next((a["attr_value"] for a in winfo["att_list"] if a["attr_no"] == 1), 0)
        assert 0 < atk_w < 10000, f"Expected authentic CSV wraith ATK, got {atk_w}"

        # Upgrade Wraith lv, star, awake -> verify CE rises
        ce_w0 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        r_lv = send_req(router, 35075, {"id": wid})
        assert 35076 in r_lv and 35082 not in r_lv and r_lv[35076]["wraiths_info"]["level"] == 2
        r_st = send_req(router, 35077, {"id": wid})
        assert 35078 in r_st and r_st[35078]["wraiths_info"]["star"] == 1
        r_eq = send_req(router, 35083, {"wraiths_id": wid, "hero_id": [hid]})
        assert 35084 in r_eq and 277 in r_eq and 35082 not in r_eq
        ce_w1 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        assert ce_w1 > ce_w0, f"Wraith upgrade did not raise CE: {ce_w0} -> {ce_w1}"
        print(f"[PASS] P0.2 Wraiths activate/up/equip + real CSV attrs (CE {ce_w0} -> {ce_w1})")

        # P1 + P2.1: Tips (Mountings_Mountings) dress raises CE
        ce_t0 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        send_req(router, 855, {"tips_no": 510100})
        r_td = send_req(router, 853, {"no": 510100, "hero_id": hid, "index": 0})
        assert 854 in r_td and 1559 in r_td
        ce_t1 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        assert ce_t1 > ce_t0, f"Tips dress did not raise CE: {ce_t0} -> {ce_t1}"
        print(f"[PASS] P1.1 Tips CE sync ({ce_t0} -> {ce_t1})")

        # P2.2: Equipment Wear / OneKeyWear / TakeOff / OneKeyTakeOff (real VN Minh Quang set!)
        ce_e0 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        r_ow = send_req(router, 2055, {"hero_id": hid})
        assert 2056 in r_ow and len(r_ow[2056]["weapon_replace_list"]) == 4
        assert set(router.save.get_hero(hid)["weapon_list"]) == {19001700, 19001701, 19001702, 19001703}
        ce_e1 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        assert ce_e1 > ce_e0, f"Equip OneKeyWear did not raise CE: {ce_e0} -> {ce_e1}"

        r_to = send_req(router, 2053, {"hero_id": hid, "weapon_no": 19001700})
        assert 2054 in r_to and 19001700 not in router.save.get_hero(hid)["weapon_list"]
        r_wr = send_req(router, 2051, {"hero_id": hid, "weapon_no": 19001600})
        assert 2052 in r_wr and 19001600 in router.save.get_hero(hid)["weapon_list"]
        r_oto = send_req(router, 2057, {"hero_id": hid})
        assert 2064 in r_oto and len(router.save.get_hero(hid)["weapon_list"]) == 0
        # Re-equip full set
        send_req(router, 2055, {"hero_id": hid})
        print(f"[PASS] P2.1 Equip Wear/OneKeyWear/TakeOff/OneKeyTakeOff (CE {ce_e0} -> {ce_e1})")

        # P2.3: GodWeapon Unlock / UpLv / Reset + CSV Cost Deduction toggle!
        ce_g0 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        router.save.set_free_cost(False)
        stone_before = next(p["num"] for p in router.save.data["props"] if p["no"] == 200315)
        r_ugw = send_req(router, 12545, {"hero_id": hid})
        assert 12546 in r_ugw and r_ugw[12546]["lv"] == 0
        stone_after_unlock = next(p["num"] for p in router.save.data["props"] if p["no"] == 200315)
        assert stone_after_unlock < stone_before, "Free-Cost=OFF did not deduct GodWeapon unlock stone 200315"

        r_gwup = send_req(router, 12547, {"hero_id": hid})
        assert 12548 in r_gwup and r_gwup[12548]["lv"] == 1
        ce_g1 = router.stats.build_hero_attr_login_resp(router.save.data)["role_power"]
        assert ce_g1 > ce_g0, f"GodWeapon upgrade did not raise CE: {ce_g0} -> {ce_g1}"

        # Toggle Free-Cost back ON -> verify no deduction
        router.save.set_free_cost(True)
        stone_fc = next(p["num"] for p in router.save.data["props"] if p["no"] == 200315)
        send_req(router, 12547, {"hero_id": hid})
        assert next(p["num"] for p in router.save.data["props"] if p["no"] == 200315) == stone_fc
        r_gwr = send_req(router, 12549, {"hero_id": hid})
        assert 12550 in r_gwr and router.save.get_hero(hid)["god_weapon_lv"] == -1
        print(f"[PASS] P2.2 GodWeapon Unlock/UpLv/Reset + Free-Cost toggle (CE {ce_g0} -> {ce_g1}, stones {stone_before} -> {stone_after_unlock})")

    print("ALL_P0_P1_P2_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

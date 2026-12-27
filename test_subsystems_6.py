# Contract test for all 6 sub-systems: StratagemHandbook, TipsStudy, BeastTrammel+Refine, JadeSeal Talent/Wear, WraithsEquip, HeroSkin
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
    assert len(cfg.beast_trammels) >= 30 and len(cfg.jade_seal_talents) >= 500 and len(cfg.wraith_equips) >= 40 and len(cfg.hero_skins) >= 30

    with tempfile.TemporaryDirectory() as td:
        save = SaveManager(pathlib.Path(td) / "save.json")
        save.reset_clean_test_save()
        save.set_free_cost(False)
        router = OfflineGameRouter(schema, cfg, save)

        h = save.add_hero(410305, lv=150, god_weapon_lv=5)
        hid = h["id"]
        send(router, 1539, {"type": 1, "lineup_info": [{"lineup_id": 1, "hero_id": hid}], "array_id": 1})
        ce0 = save.data["profile"]["max_ce"]

        # 1. Stratagem Handbook (39022) + Wish (39012)
        send(router, 39012, {"wish_id": 700001})
        r_sh = send(router, 39022, {"model_id": [700000]})
        assert 39023 in r_sh and 5125 in r_sh
        ce1 = save.data["profile"]["max_ce"]
        assert ce1 > ce0, f"StratagemHandbook CE fail: {ce0} -> {ce1}"
        print(f"[PASS] 1. ĐỒ GIÁM KỲ MƯU (39022): CE {ce0:,} -> {ce1:,}")

        # 2. Tips Study (864/866/868)
        assert send(router, 864, {})[865]["level"] == 0
        send(router, 866, {"cost_data": [{"no": 510001, "num": 1}]})
        r_tsu = send(router, 868, {})
        assert r_tsu[869]["level"] == 1 and 5125 in r_tsu
        ce2 = save.data["profile"]["max_ce"]
        print(f"[PASS] 2. HỌC VIỆN CẨM NANG (864/866/868): level 0 -> 1 | CE {ce1:,} -> {ce2:,}")

        # 3. Beast Trammel (12809) + Beast Refine (12846)
        send(router, 12821, {"no": 400000})
        ce_b0 = save.data["profile"]["max_ce"]
        r_bt = send(router, 12809, {"no": 1})
        assert r_bt[12816]["lv"] == 1 and 5125 in r_bt
        ce_b1 = save.data["profile"]["max_ce"]
        r_br = send(router, 12846, {"beast_no": 400000})
        assert r_br[12847]["new_refine_lv"] == 1 and 5125 in r_br
        ce_b2 = save.data["profile"]["max_ce"]
        assert ce_b2 > ce_b1 > ce_b0, f"Beast Trammel/Refine CE fail: {ce_b0} -> {ce_b1} -> {ce_b2}"
        print(f"[PASS] 3. THẦN THÚ Duyên+Tinh Luyện (12809/12846): CE {ce_b0:,} -> {ce_b1:,} -> {ce_b2:,}")

        # 4. JadeSeal Wear (39173) + Talent Activate (39193) + Reset (39201)
        send(router, 39173, {"wear_list": [76100101], "line_up_type": 1})
        # Pick a talent node with non-zero wholeattr in EmperorSeal_talentup
        tal_id = next((int(r["talentId"]) for r in cfg.jade_seal_talents.values() if int(r.get("level") or 0) == 1 and r.get("wholeattr") not in ("", "0")), 10001)
        r_ta = send(router, 39193, {"no": tal_id})
        assert r_ta[39200]["level"] == 1 and 5125 in r_ta
        ce_js = save.data["profile"]["max_ce"]
        assert ce_js >= ce_b2
        send(router, 39201, {})
        print(f"[PASS] 4. NGỌC TỶ Đeo+Thiên Phú (39173/39193/39201, talent={tal_id}): CE {ce_b2:,} -> {ce_js:,}")

        # 5. Wraiths WearEquip (35085) + TakeOffEquip (35089)
        r_wa = send(router, 35073, {"pieces_no": 5201000})
        wid = int(r_wa[35074]["wraiths_info"]["id"])
        ce_w0 = save.data["profile"]["max_ce"]
        r_we = send(router, 35085, {"wraiths_id": wid, "equip_no": [5301001]})
        assert 5301001 in r_we[35086]["wraiths_info"]["equip"]
        ce_w1 = save.data["profile"]["max_ce"]
        assert ce_w1 > ce_w0, f"WraithsEquip CE fail: {ce_w0} -> {ce_w1}"
        r_wto = send(router, 35089, {"wraiths_id": wid, "equip_no": [5301001]})
        assert 5301001 not in (r_wto[35090]["wraiths_info"].get("equip") or [])
        print(f"[PASS] 5. TRANG BỊ YÊU LINH (35085/35089): CE {ce_w0:,} -> {ce_w1:,}")

        # 6. HeroSkin Unlock (18707) + Query (18695) + Wear (18705) + LvUp (18697)
        ce_s0 = save.data["profile"]["max_ce"]
        send(router, 18707, {"skin_no": 280003})
        sq = send(router, 18695, {"hero_id": hid})[18696]
        assert len(sq["skin_list"]) == 1
        sid = int(sq["skin_list"][0]["id"])
        send(router, 18705, {"hero_id": hid, "id": sid})
        send(router, 18697, {"id": sid})
        ce_s1 = save.data["profile"]["max_ce"]
        assert ce_s1 > ce_s0, f"HeroSkin CE fail: {ce_s0} -> {ce_s1}"
        print(f"[PASS] 6. TRANG PHỤC TƯỚNG (18695/18707/18705/18697): CE {ce_s0:,} -> {ce_s1:,}")

    print("ALL_6_SUBSYSTEMS_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

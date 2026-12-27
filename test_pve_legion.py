# Black-box acceptance/regression tests for M1 (PvE & Arena) and M2 (Legion & Shop)
from __future__ import annotations

import pathlib
import tempfile
from typing import Any, Callable

from config_loader import GameConfig
from handlers.legion_shop import handle_legion_shop
from handlers.pve_arena import handle_pve_arena
from proto_codec import ProtoSchema
from save_manager import SaveManager
from server import OfflineGameRouter

BASE = pathlib.Path(__file__).resolve().parent


def prop_qty(save: SaveManager, ptype: int, no: int) -> int:
    return sum(
        int(p.get("num", 0))
        for p in save.data.get("props", [])
        if int(p.get("type", 0)) == int(ptype) and int(p.get("no", 0)) == int(no)
    )


def set_prop_exact(save: SaveManager, ptype: int, no: int, amount: int) -> None:
    props = [
        p
        for p in save.data.get("props", [])
        if not (int(p.get("type", 0)) == int(ptype) and int(p.get("no", 0)) == int(no))
    ]
    if amount > 0:
        props.append({"type": int(ptype), "no": int(no), "num": int(amount)})
    save.data["props"] = props
    save.save()


def dispatch(
    router: OfflineGameRouter,
    handler: Callable[[OfflineGameRouter, int, dict[str, Any], list[tuple[int, dict[str, Any]]]], bool],
    pid: int,
    body: dict[str, Any] | None = None,
) -> dict[int, dict[str, Any]]:
    req_bytes = router.schema.encode_packet(pid, body or {}, code=0)
    dpid, _, dcode, dreq, _ = router.schema.decode_packet(req_bytes)
    assert dpid == pid and dcode == 0, f"Request round-trip failed for {pid}"
    replies: list[tuple[int, dict[str, Any]]] = []
    handled = handler(router, pid, dreq or {}, replies)
    assert handled is True, f"Handler returned False for pid={pid}"
    assert len(replies) >= 1, f"Handler produced no replies for pid={pid}"

    out: dict[int, dict[str, Any]] = {}
    for rpid, rbody in replies:
        raw_resp = router.schema.encode_packet(rpid, rbody, code=0)
        up_pid, _, up_code, up_body, _ = router.schema.decode_packet(raw_resp)
        assert up_pid == rpid and up_code == 0, f"Response round-trip failed for {rpid}"
        out[rpid] = up_body or {}
    return out


def test_risk(router: OfflineGameRouter) -> None:
    r_info = dispatch(router, handle_pve_arena, 4097)
    assert 4098 in r_info
    assert int(r_info[4098].get("risk_no", 0)) >= 1

    # Stage 1 challenge -> win -> risk_no advances, CSV output_resources granted
    xu0 = prop_qty(router.save, 1, 100001)
    adv0 = prop_qty(router.save, 1, 100004)
    r_c1 = dispatch(router, handle_pve_arena, 4103, {"no": 1, "is_hide": False})
    assert 4104 in r_c1
    br1 = r_c1[4104].get("battle_result") or {}
    assert br1.get("win_side") == 0, f"Expected Risk stage 1 win, got {br1.get('win_side')}"
    assert len(br1.get("round_list") or []) >= 1
    assert len(r_c1[4104].get("awards") or []) >= 1
    assert prop_qty(router.save, 1, 100001) > xu0
    assert prop_qty(router.save, 1, 100004) > adv0
    assert int(router.save.data["risk"]["risk_no"]) >= 2

    # Stage 10 challenge -> win -> risk_no advances to >= 11
    r_c10 = dispatch(router, handle_pve_arena, 4103, {"no": 10, "is_hide": False})
    assert 4104 in r_c10 and r_c10[4104]["battle_result"]["win_side"] == 0
    assert int(router.save.data["risk"]["risk_no"]) >= 11

    # Pass award (4113 id=1 pass=10) & one-key pass awards (4131)
    r_pa = dispatch(router, handle_pve_arena, 4113, {"no": 1})
    assert 4114 in r_pa and int(r_pa[4114].get("no", 0)) == 1
    assert len(r_pa[4114].get("awards") or []) >= 1
    r_okpa = dispatch(router, handle_pve_arena, 4131, {"noes": [1, 2]})
    assert 4132 in r_okpa

    # FastFight: 1st free (fast_fight_free_num=1), 2nd paid (50 KNB)
    knb0 = prop_qty(router.save, 1, 100002)
    r_ff1 = dispatch(router, handle_pve_arena, 4099)
    assert 4100 in r_ff1 and len(r_ff1[4100].get("awards") or []) >= 1
    assert prop_qty(router.save, 1, 100002) == knb0

    r_ff2 = dispatch(router, handle_pve_arena, 4099)
    assert 4100 in r_ff2 and len(r_ff2[4100].get("awards") or []) >= 1
    assert prop_qty(router.save, 1, 100002) == knb0 - 50

    # On-hoop idle rewards query (4119) & receive (4101)
    r_ohq = dispatch(router, handle_pve_arena, 4119)
    assert 4120 in r_ohq
    r_ohr = dispatch(router, handle_pve_arena, 4101)
    assert 4102 in r_ohr and len(r_ohr[4102].get("awards") or []) >= 1
    print("[PASS] Risk (4097/4103/4099/4113/4131/4119/4101)")


def test_arena(router: OfflineGameRouter) -> None:
    r_data = dispatch(router, handle_pve_arena, 8961)
    assert 8962 in r_data
    opps = r_data[8962].get("opponent_list") or []
    assert len(opps) >= 3
    opp_id = int(opps[0]["role_id"])

    r_ref = dispatch(router, handle_pve_arena, 8963)
    assert 8964 in r_ref and len(r_ref[8964].get("opponent_list") or []) >= 3

    # Arena challenge
    score_before = int(router.save.data["arena"]["self_score"])
    keys_before = prop_qty(router.save, 2, 110018)
    r_ch = dispatch(router, handle_pve_arena, 8969, {"opponent_id": opp_id})
    assert 8976 in r_ch
    resp_ch = r_ch[8976]
    assert len((resp_ch.get("resp") or {}).get("round_list") or []) >= 1
    assert len(resp_ch.get("rewards") or []) >= 1
    assert int(resp_ch.get("after_score", 0)) != int(resp_ch.get("before_score", -1)) or score_before == int(resp_ch.get("after_score", 0))
    if resp_ch["resp"].get("win_side") == 0:
        assert int(resp_ch["after_score"]) > int(resp_ch["before_score"])
        assert prop_qty(router.save, 2, 110018) >= keys_before + 1

    # Buy challenge item: 20 KNB per ticket
    knb0 = prop_qty(router.save, 1, 100002)
    tkt0 = prop_qty(router.save, 2, 110005)
    r_buy = dispatch(router, handle_pve_arena, 8979, {"num": 3})
    assert 8980 in r_buy and int(r_buy[8980].get("num", 0)) == 3
    assert prop_qty(router.save, 1, 100002) == knb0 - 60
    assert prop_qty(router.save, 2, 110005) == tkt0 + 3

    # Arena box query & open (needs 10 keys 2:110018)
    r_bq = dispatch(router, handle_pve_arena, 8965)
    assert 8966 in r_bq and len(r_bq[8966].get("locked_list") or []) >= 1
    router.save.add_prop(2, 110018, 10)
    router.save.save()
    keys_pre_open = prop_qty(router.save, 2, 110018)
    r_bo = dispatch(router, handle_pve_arena, 8967)
    assert 8968 in r_bo and int(r_bo[8968].get("opened_id", 0)) > 0
    assert prop_qty(router.save, 2, 110018) == keys_pre_open - 10
    print("[PASS] Arena (8961/8963/8969/8979/8965/8967)")


def test_instance(router: OfflineGameRouter) -> None:
    r_q = dispatch(router, handle_pve_arena, 8193)
    assert 8194 in r_q and len(r_q[8194].get("info_list") or []) == 4

    # First clear stage 1 (first_rewards: 1:100004:400000 + rewards: 1:100004:80000 = 480000)
    adv0 = prop_qty(router.save, 1, 100004)
    r_c1 = dispatch(router, handle_pve_arena, 8195, {"no": 1})
    assert 8196 in r_c1
    assert r_c1[8196]["battle_result"]["win_side"] == 0
    adv1 = prop_qty(router.save, 1, 100004)
    assert adv1 - adv0 == 480000, f"Expected first+normal reward 480000, got {adv1 - adv0}"

    # Repeat stage 1 -> only normal rewards (80000)
    r_c1b = dispatch(router, handle_pve_arena, 8195, {"no": 1})
    assert 8196 in r_c1b
    adv2 = prop_qty(router.save, 1, 100004)
    assert adv2 - adv1 == 80000, f"Expected repeat reward 80000, got {adv2 - adv1}"

    # Sweep: 2 free_times then paid (50 KNB)
    knb0 = prop_qty(router.save, 1, 100002)
    r_sw1 = dispatch(router, handle_pve_arena, 8197, {"no": 1})
    assert 8198 in r_sw1 and len(r_sw1[8198].get("awards") or []) >= 1
    assert prop_qty(router.save, 1, 100002) == knb0
    r_sw2 = dispatch(router, handle_pve_arena, 8197, {"no": 1})
    assert 8198 in r_sw2
    r_sw3 = dispatch(router, handle_pve_arena, 8197, {"no": 1})
    assert 8198 in r_sw3 and prop_qty(router.save, 1, 100002) == knb0 - 50

    # ClickSweep (8199)
    r_cs = dispatch(router, handle_pve_arena, 8199, {"sweep_params": [{"type": 1, "count": 1}], "butler": 0})
    assert 8200 in r_cs and len(r_cs[8200].get("awards") or []) >= 1
    print("[PASS] Instance (8193/8195/8197/8199)")


def test_world_boss(router: OfflineGameRouter) -> None:
    r_info = dispatch(router, handle_pve_arena, 20481)
    assert 20482 in r_info and int(r_info[20482].get("boss_id", 0)) >= 1
    rem0 = int(r_info[20482].get("remain_count", 0))

    r_ch = dispatch(router, handle_pve_arena, 20483, {"butler": 0})
    assert 20484 in r_ch
    wb_ch = r_ch[20484]
    assert len((wb_ch.get("battle_result") or {}).get("round_list") or []) >= 1
    assert int(wb_ch.get("max_hurt", 0)) > 0
    assert int(wb_ch.get("total_hurt", 0)) >= int(wb_ch.get("max_hurt", 0))
    assert int(wb_ch.get("remain_count", 0)) == max(0, rem0 - 1)
    assert len(wb_ch.get("awards") or []) >= 1

    # Buy challenge count (first buy costs 1:100002:200)
    knb0 = prop_qty(router.save, 1, 100002)
    rem_pre = int(wb_ch.get("remain_count", 0))
    r_buy = dispatch(router, handle_pve_arena, 20487, {"butler": 0})
    assert 20488 in r_buy
    assert int(r_buy[20488].get("buy_count", 0)) == 1
    assert int(r_buy[20488].get("remain_count", 0)) == rem_pre + 1
    assert prop_qty(router.save, 1, 100002) == knb0 - 200

    # Receive server hurt award (id=1) & sweep
    r_ha = dispatch(router, handle_pve_arena, 20485, {"no": 1})
    assert 20486 in r_ha and 1 in (r_ha[20486].get("no") or [])
    r_sw = dispatch(router, handle_pve_arena, 20489, {"butler": 0})
    assert 20496 in r_sw and len(r_sw[20496].get("awards") or []) >= 1
    print("[PASS] WorldBoss (20481/20483/20487/20485/20489)")


def test_legion(router: OfflineGameRouter) -> None:
    # Create legion -> deducts 1:100002:500, sets profile.legion_id
    knb0 = prop_qty(router.save, 1, 100002)
    r_cr = dispatch(router, handle_legion_shop, 9219, {
        "head_image": 1,
        "legion_name": "KunGuild",
        "notice": "Offline",
        "join_lv": 1,
        "check_type": 1,
        "flag_image": 1,
    })
    assert 9220 in r_cr
    lid = int(r_cr[9220].get("legion_id", 0))
    assert lid > 0 and r_cr[9220].get("legion_name") == "KunGuild"
    assert int(router.save.data["profile"]["legion_id"]) == lid
    assert prop_qty(router.save, 1, 100002) == knb0 - 500

    r_iq = dispatch(router, handle_legion_shop, 9235, {"legion_id": lid})
    assert 9236 in r_iq and int(r_iq[9236]["legion_info"]["id"]) == lid

    r_sr = dispatch(router, handle_legion_shop, 9217, {"content": "Kun"})
    assert 9218 in r_sr and any(int(x["legion_id"]) == lid for x in (r_sr[9218].get("search_list") or []))

    # Donate 1 (costs 1:100001:200000) & Donate 2 (costs 1:100002:300), grants 1:100017
    xu0 = prop_qty(router.save, 1, 100001)
    contrib0 = prop_qty(router.save, 1, 100017)
    r_d1 = dispatch(router, handle_legion_shop, 9265, {"no": 1, "butler": 0})
    assert 9266 in r_d1 and len(r_d1[9266].get("awards") or []) >= 1
    assert prop_qty(router.save, 1, 100001) == xu0 - 200000
    assert prop_qty(router.save, 1, 100017) > contrib0

    knb1 = prop_qty(router.save, 1, 100002)
    r_d2 = dispatch(router, handle_legion_shop, 9265, {"no": 2, "butler": 0})
    assert 9266 in r_d2 and prop_qty(router.save, 1, 100002) == knb1 - 300
    # Reach >= 500 today_donate for Legion_Donate_award[1] (value=500)
    dispatch(router, handle_legion_shop, 9265, {"no": 2, "butler": 0})
    dispatch(router, handle_legion_shop, 9265, {"no": 2, "butler": 0})

    # Donate award box
    r_da = dispatch(router, handle_legion_shop, 9267, {"no": 1})
    assert 9268 in r_da and 1 in (r_da[9268].get("no") or [])

    # Legion skills: query (16901), up lv (16897) deducts consume, reset (16899) refunds reset_payback
    r_sk0 = dispatch(router, handle_legion_shop, 16901)
    assert 16902 in r_sk0
    xu_sk = prop_qty(router.save, 1, 100001)
    c_sk = prop_qty(router.save, 1, 100017)
    r_up = dispatch(router, handle_legion_shop, 16897, {"type": 1})
    assert 16898 in r_up and int(r_up[16898].get("lv", 0)) == 1 and int(r_up[16898].get("type", 0)) == 1
    assert prop_qty(router.save, 1, 100001) == xu_sk - 10000
    assert prop_qty(router.save, 1, 100017) == c_sk - 1000

    r_rst = dispatch(router, handle_legion_shop, 16899, {"type": 1})
    assert 16900 in r_rst and len(r_rst[16900].get("pay_back_list") or []) >= 1
    assert prop_qty(router.save, 1, 100001) == xu_sk
    assert prop_qty(router.save, 1, 100017) == c_sk

    # Also verify Legion Skill type=3 level 1 fallback (VN CSV row 480 newline quirk)
    r_up3 = dispatch(router, handle_legion_shop, 16897, {"type": 3})
    assert 16898 in r_up3 and int(r_up3[16898].get("lv", 0)) == 1 and int(r_up3[16898].get("type", 0)) == 3
    r_rst3 = dispatch(router, handle_legion_shop, 16899, {"type": 3})
    assert 16900 in r_rst3 and len(r_rst3[16900].get("pay_back_list") or []) >= 1

    # Disband (9253) -> resets legion_id to 0, then quick join (9223) + quit (9251)
    r_dis = dispatch(router, handle_legion_shop, 9253)
    assert 9254 in r_dis and int(router.save.data["profile"]["legion_id"]) == 0
    r_qj = dispatch(router, handle_legion_shop, 9223)
    assert 9224 in r_qj and int(r_qj[9224].get("legion_id", 0)) > 0
    r_qt = dispatch(router, handle_legion_shop, 9251)
    assert 9252 in r_qt and int(router.save.data["profile"]["legion_id"]) == 0
    print("[PASS] Legion (9219/9235/9217/9265/9267/16901/16897/16899/9253/9223/9251)")


def test_shop(router: OfflineGameRouter) -> None:
    # Query shops 10, 20, 60
    r_s10 = dispatch(router, handle_legion_shop, 4353, {"shop_no": 10})
    r_s20 = dispatch(router, handle_legion_shop, 4353, {"shop_no": 20})
    r_s60 = dispatch(router, handle_legion_shop, 4353, {"shop_no": 60})
    assert 4354 in r_s10 and len(r_s10[4354].get("goods") or []) >= 5
    assert 4354 in r_s20 and len(r_s20[4354].get("goods") or []) >= 1
    assert 4354 in r_s60 and len(r_s60[4354].get("goods") or []) >= 1

    # Shop 10: good 100004 (pl_num=5, consume 1:100002:30, goods 6:300008:1), amount=2 -> exact 60 KNB, +2 of 6:300008
    knb0 = prop_qty(router.save, 1, 100002)
    g0 = prop_qty(router.save, 6, 300008)
    r_b4 = dispatch(router, handle_legion_shop, 4355, {"shop_no": 10, "good_no": 100004, "amount": 2, "butler": 0})
    assert 4356 in r_b4 and len(r_b4[4356].get("props") or []) >= 1
    assert prop_qty(router.save, 1, 100002) == knb0 - 60
    assert prop_qty(router.save, 6, 300008) == g0 + 2

    # Shop 10: good 100005 (pl_num=-1, consume 1:100002:50, goods 2:110013:1), amount=2 -> exact 100 KNB, +2 of 2:110013
    knb1 = prop_qty(router.save, 1, 100002)
    p0 = prop_qty(router.save, 2, 110013)
    r_b5 = dispatch(router, handle_legion_shop, 4355, {"shop_no": 10, "good_no": 100005, "amount": 2, "butler": 0})
    assert 4356 in r_b5 and len(r_b5[4356].get("props") or []) >= 1
    assert prop_qty(router.save, 1, 100002) == knb1 - 100
    assert prop_qty(router.save, 2, 110013) == p0 + 2

    # Purchase limit enforcement on 100002 (pl_num=1): amount=2 rejected, then amount=1 succeeds, then 2nd buy=1 rejected
    knb2 = prop_qty(router.save, 1, 100002)
    item0 = prop_qty(router.save, 2, 110001)
    r_over = dispatch(router, handle_legion_shop, 4355, {"shop_no": 10, "good_no": 100002, "amount": 2, "butler": 0})
    assert 4356 in r_over and len(r_over[4356].get("props") or []) == 0
    assert prop_qty(router.save, 1, 100002) == knb2 and prop_qty(router.save, 2, 110001) == item0

    r_ok1 = dispatch(router, handle_legion_shop, 4355, {"shop_no": 10, "good_no": 100002, "amount": 1, "butler": 0})
    assert 4356 in r_ok1 and len(r_ok1[4356].get("props") or []) == 1
    assert prop_qty(router.save, 1, 100002) == knb2 - 20 and prop_qty(router.save, 2, 110001) == item0 + 1

    r_over2 = dispatch(router, handle_legion_shop, 4355, {"shop_no": 10, "good_no": 100002, "amount": 1, "butler": 0})
    assert 4356 in r_over2 and len(r_over2[4356].get("props") or []) == 0
    assert prop_qty(router.save, 1, 100002) == knb2 - 20 and prop_qty(router.save, 2, 110001) == item0 + 1

    # Buy Xu (1:100001) item from Shop 20 (refresh if needed until an Xu item is rolled)
    from config_loader import parse_table_dicts, unpack_pack_config
    sg_tbl = parse_table_dicts(unpack_pack_config(router.cfg.pack_path)["Shop_Goods"], "id")
    g20_list = r_s20[4354]["goods"]
    xu_good = next(
        (g for g in g20_list if str((sg_tbl.get(int(g["good_no"])) or {}).get("consume", "")).startswith("1:100001:")),
        None,
    )
    for _ in range(5):
        if xu_good is not None:
            break
        g20_list = dispatch(router, handle_legion_shop, 4357, {"shop_no": 20})[4358]["goods"]
        xu_good = next(
            (g for g in g20_list if str((sg_tbl.get(int(g["good_no"])) or {}).get("consume", "")).startswith("1:100001:")),
            None,
        )
    if xu_good is not None:
        g20_no = int(xu_good["good_no"])
        xu_cost = int(sg_tbl[g20_no]["consume"].split(":")[2])
        xu_pre = prop_qty(router.save, 1, 100001)
        r_b20 = dispatch(router, handle_legion_shop, 4355, {"shop_no": 20, "good_no": g20_no, "amount": 1, "butler": 0})
        assert 4356 in r_b20 and len(r_b20[4356].get("props") or []) >= 1
        assert prop_qty(router.save, 1, 100001) == xu_pre - xu_cost
    else:
        g20_no = int(g20_list[0]["good_no"])
        r_b20 = dispatch(router, handle_legion_shop, 4355, {"shop_no": 20, "good_no": g20_no, "amount": 1, "butler": 0})
        assert 4356 in r_b20 and len(r_b20[4356].get("props") or []) >= 1

    r_fr = dispatch(router, handle_legion_shop, 4357, {"shop_no": 20})
    assert 4358 in r_fr and int(r_fr[4358].get("free_refresh_num", 0)) >= 1
    knb3 = prop_qty(router.save, 1, 100002)
    r_pr = dispatch(router, handle_legion_shop, 4359, {"shop_no": 20})
    assert 4360 in r_pr and int(r_pr[4360].get("pay_refresh_num", 0)) == 1
    assert prop_qty(router.save, 1, 100002) == knb3 - 20

    # Insufficient currency guard: set KNB to 10 (< 50 needed for 100005), state untouched!
    set_prop_exact(router.save, 1, 100002, 10)
    p_ins = prop_qty(router.save, 2, 110013)
    r_ins = dispatch(router, handle_legion_shop, 4355, {"shop_no": 10, "good_no": 100005, "amount": 1, "butler": 0})
    assert 4356 in r_ins and len(r_ins[4356].get("props") or []) == 0
    assert prop_qty(router.save, 1, 100002) == 10
    assert prop_qty(router.save, 2, 110013) == p_ins
    print("[PASS] Shop (4353/4355/4357/4359 + limits + insufficient currency guard)")


def main() -> None:
    ws_save = BASE / "save.json"
    ws_save_mtime = ws_save.stat().st_mtime if ws_save.exists() else None
    ws_save_bytes = ws_save.read_bytes() if ws_save.exists() else None

    schema = ProtoSchema(BASE / "data" / "vn_MessageProto.proto")
    cfg = GameConfig()

    with tempfile.TemporaryDirectory() as td:
        sp = pathlib.Path(td) / "save.json"
        save = SaveManager(sp)
        save.set_free_cost(False)
        router = OfflineGameRouter(schema, cfg, save)

        test_risk(router)
        test_arena(router)
        test_instance(router)
        test_world_boss(router)
        test_legion(router)
        test_shop(router)

    if ws_save_mtime is not None:
        assert ws_save.stat().st_mtime == ws_save_mtime and ws_save.read_bytes() == ws_save_bytes, (
            "Workspace save.json was modified!"
        )
    print("ALL_PVE_LEGION_TESTS_PASSED")


if __name__ == "__main__":
    main()

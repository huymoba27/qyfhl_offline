# Contract test for Mega-Sprint Block 1: JadeSeal, Official, HeroBook, HeroLifeStarUp + 5125 live CE push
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
    assert len(cfg.officials) >= 40 and len(cfg.jade_seal_ups) >= 100 and len(cfg.antiques) >= 100

    with tempfile.TemporaryDirectory() as td:
        save = SaveManager(pathlib.Path(td) / "save.json")
        save.reset_clean_test_save()
        save.set_free_cost(False)
        router = OfflineGameRouter(schema, cfg, save)

        h = save.add_hero(410305, lv=200, god_weapon_lv=10)
        hid = h["id"]
        send(router, 1539, {"type": 1, "lineup_info": [{"lineup_id": 1, "hero_id": hid}], "array_id": 1})
        ce0 = save.data["profile"]["max_ce"]

        # 1. Official / Quan Chức (22785/22787/22789)
        assert send(router, 22785, {})[22786]["id"] == 1
        r_off = send(router, 22787, {})
        assert r_off[22788]["id"] == 2 and 5125 in r_off
        ce1 = save.data["profile"]["max_ce"]
        assert ce1 > ce0, f"Official UpLv did not raise CE: {ce0} -> {ce1}"
        r_or = send(router, 22789, {"id": 2})
        assert r_or[22790]["id"] == 2 and 514 in r_or
        print(f"[PASS] 1. QUAN CHỨC (Official 1->2): CE {ce0:,} -> {ce1:,}")

        # 2. JadeSeal / Ngọc Tỷ (39169/39171) -> deducts 110241 + raises CE
        js_mat0 = prop_num(save, 110241)
        r_js = send(router, 39171, {})
        assert r_js[39172]["lv"] == 1 and 5125 in r_js and prop_num(save, 110241) < js_mat0
        ce2 = save.data["profile"]["max_ce"]
        assert ce2 > ce1, f"JadeSeal UpLv did not raise CE: {ce1} -> {ce2}"
        print(f"[PASS] 2. NGỌC TỶ (JadeSeal 0->1): CE {ce1:,} -> {ce2:,} | 110241: {js_mat0:,} -> {prop_num(save, 110241):,}")

        # 3. HeroLifeStarUp / Thức Tỉnh Tướng (1036/1038) -> deducts 110033 + raises CE
        save.get_hero(hid)["life_star_lvl"] = 0
        ce2 = router.stats.build_hero_attr_login_resp(save.data)["role_power"]
        aw_mat0 = prop_num(save, 110033)
        r_aw = send(router, 1036, {"hero_id": hid, "lv": 1})
        assert r_aw[1037]["lv"] == 1 and 5125 in r_aw and prop_num(save, 110033) < aw_mat0
        ce3 = save.data["profile"]["max_ce"]
        assert ce3 > ce2, f"HeroLifeStarUp did not raise CE: {ce2} -> {ce3}"
        send(router, 1038, {"hero_id": hid})
        assert save.get_hero(hid)["life_star_lvl"] == 0
        print(f"[PASS] 3. THỨC TỈNH TƯỚNG (LifeStar 0->1 + Reset): CE {ce2:,} -> {ce3:,}")

        # 4. HeroBook / Đồ Giám Tướng (8449/8451)
        bq = send(router, 8449, {})[8450]
        assert len(bq["hero_book_list"]) == 1
        r_ba = send(router, 8451, {"hero_no": 410305})
        assert r_ba[8452]["hero_book"]["is_get_award"] == 1 and len(r_ba[8452]["awards"]) == 1
        print("[PASS] 4. ĐỒ GIÁM TƯỚNG (HeroBook Query + Award) OK")

    print("ALL_MEGA_BLOCK1_CONTRACT_TESTS_PASSED")


if __name__ == "__main__":
    main()

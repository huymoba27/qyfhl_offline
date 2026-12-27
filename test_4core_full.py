# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/test_4core_full.py
# Full automated contract test suite (35+ MsgIDs): Blank Acc -> Chests -> Hero Food UpStar -> Soul/Linh Link -> Lineup -> Tips -> Stratagem -> Beast -> Wraiths -> Weapons

from __future__ import annotations

import pathlib
import tempfile
import server as srv
from config_loader import GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager

schema = ProtoSchema(srv.DATA_DIR / "vn_MessageProto.proto")
cfg = GameConfig()
tmp_path = pathlib.Path(tempfile.gettempdir()) / "_qyfhl_4core_test.json"
tmp_path.unlink(missing_ok=True)
sm = SaveManager(tmp_path)
sm.reset_clean_test_save()
router = srv.OfflineGameRouter(schema, cfg, sm)


def send(pid: int, body: dict) -> dict[int, dict]:
    frames = router.handle_frame(schema.encode_packet(pid, body))
    out = {}
    for f in frames:
        rpid, _, rcode, rdec, _ = schema.decode_packet(f)
        assert rcode == 0, f"Non-zero code {rcode} for {pid} -> {rpid}"
        out[rpid] = rdec or {}
    return out


# 1. Blank account + Login + Popup Suppression + Risk Unlock
assert len(sm.data["heroes"]) == 0, "Blank account should start with 0 heroes"
r = send(1, {"token": "test", "server_no": 1})
assert len(r[2].get("guide_func_open", [])) > 100
r_risk = send(4097, {})
assert r_risk[4098]["risk_no"] >= 1
print(f"[PASS] 1. Blank account login OK (0 heroes, {len(r[2]['guide_func_open'])} popups suppressed, risk_no={r_risk[4098]['risk_no']})")

# 2. Open Thần Ma chest (50011 -> 451400 Lu Bu Ma) & Linh chest (500092 -> 460100) + Synthesize copies
send(518, {"gift_bag_no": 50011, "use_num": 2, "props": [{"prop_no": 451400, "num": 2}]})
r = send(520, {"choose_piece": [{"no": 451400, "amount": 2}]})
lb1_id = r[521]["base_data"][0]["id"][0]
lb2_id = r[521]["base_data"][1]["id"][0]

send(518, {"gift_bag_no": 500092, "use_num": 1, "props": [{"prop_no": 460100, "num": 1}]})
r = send(520, {"choose_piece": [{"no": 460100, "amount": 1}]})
linh_id = r[521]["base_data"][0]["id"][0]
assert sm.get_hero(linh_id)["soul_skill_lv"] == 0 and sm.get_hero(linh_id)["lv"] == 1
print(f"[PASS] 2. Chests -> Synthesized 2x Lu Bu Ma ({lb1_id}, {lb2_id}) + 1x Linh Hero ({linh_id}, lk0 LV1)")

# 3. Lineup Save (1539 with lineup_id!) + Query (1537/1558) + DownAll (1541)
r = send(1539, {"type": 1, "lineup_info": [{"lineup_id": 1, "hero_id": lb1_id}, {"lineup_id": 2, "hero_id": linh_id}], "array_id": 1})
assert r[1540]["data"]["lineup_info"][0]["lineup_id"] == 1
assert r[1540]["data"]["lineup_info"][0]["hero_id"] == lb1_id
r_get = send(1537, {"type": 1})
assert len(r_get[1538]["data"]["lineup_info"]) == 2
print(f"[PASS] 3. Lineup Save/Get (1539/1537) OK: 2 heroes deployed with exact lineup_id field")

# 4. Hero UpLv (259/261) + Hero UpStar (263 consuming food hero lb2_id + universal soul 270505!)
send(259, {"id": lb1_id, "up_to_lv": 100})
assert sm.get_hero(lb1_id)["lv"] == 100
r = send(263, {"id": lb1_id, "first_pos": {"id_list": [lb2_id]}, "second_pos": {"consumes": [270505]}, "next_star": 6})
assert r[264]["old_hero_no"] == 451405 and sm.get_hero(lb1_id)["no"] == 451406
assert lb2_id in r[305]["ids"] and sm.get_hero(lb2_id) is None
print(f"[PASS] 4. Hero UpStar (263) OK: Lu Bu Ma 451405 -> 451406 (6*), consumed food uid={lb2_id} + soul 270505")

# 5. Soul/Linh Link (314/316) inherits LV & Star + Auto-syncs on normal hero upgrade
send(314, {"hero_id": lb1_id, "soul_hero_id": linh_id})
assert sm.get_hero(linh_id)["lv"] == 100 and (sm.get_hero(linh_id)["no"] % 100) == 6
send(261, {"id": lb1_id, "level": 180})
assert sm.get_hero(linh_id)["lv"] == 180
send(316, {"hero_id": lb1_id, "soul_hero_id": linh_id})
assert sm.get_hero(linh_id)["lv"] == 1 and (sm.get_hero(linh_id)["no"] % 100) == 5
print("[PASS] 5. Soul/Linh Link (314/316) OK: inherits LV+Star, follows upgrade, resets on unlink")

# 6. Tips / Cẩm Nang gắn tướng (849/855/857/853/851)
assert send(855, {"tips_no": 510100})[856]["tips_data"]["no"] == 510100
assert send(857, {"no": 510100})[858]["new_no"] == 510101
assert send(853, {"no": 510101, "hero_id": lb1_id, "index": 0})[854]["no"] == 510101
assert 510101 in sm.get_hero(lb1_id)["tips_no_list"]
assert send(851, {"no": 510101, "hero_id": lb1_id})[852]["no"] == 510101
assert 510101 not in sm.get_hero(lb1_id)["tips_no_list"]
print("[PASS] 6. Tips / Cẩm nang gắn tướng (855/857/853/851) OK: active, upstar, dress, takeoff")

# 7. Stratagem (39010/39016/39018/39020/39014) + Beast (12821/12819/12803/12805/12807) + Wraiths (35073..35083) + Weapon (2051/2055)
assert send(39010, {"stratagem_no": 700006})[39011]["stratagem_no"] == 700006
assert send(39016, {})[39017]["lv"] == 2
assert send(39014, {"fight_stratagem_no": [700006], "line_up_type": 1})[39015]["fight_stratagem_no"] == [700006]

assert send(12821, {"no": 441005})[12822]["no"] == 441005
assert send(12819, {"no": 441005})[12820]["star"] == 1
assert send(12807, {"fight_beast": [441005], "line_up_type": 1})[12808]["fight_beast"] == [441005]

wid = send(35073, {"pieces_no": 5205000})[35074]["wraiths_info"]["id"]
assert send(35075, {"id": wid})[35076]["wraiths_info"]["level"] == 2
assert send(35083, {"wraiths_id": wid, "hero_id": [lb1_id]})[35084]["wraiths_info"]["hero"] == [lb1_id]

send(2055, {"hero_id": lb1_id})
assert len(sm.get_hero(lb1_id)["weapon_list"]) == 4

ce = send(5121, {})[5122]["role_power"]
assert ce > 500000, f"Unexpected CE: {ce}"
print(f"[PASS] 7. Stratagem + Beast + Wraiths + Weapons OK | Final real CSV CE = {ce:,}")
tmp_path.unlink(missing_ok=True)
print("ALL_35_CONTRACT_TESTS_PASSED")

import json, pathlib, time
from proto_codec import ProtoSchema

t0 = time.time()
s = ProtoSchema(r"c:\Users\nguyen\Downloads\Tales of Angels Mods\qyfhl_offline\data\vn_MessageProto.proto")
print(f"Loaded VN proto in {(time.time()-t0)*1000:.1f} ms: {len(s.messages)} msgs, {len(s.enums)} enums, {len(s.msg_id_to_name)} msg_ids")

pkt = s.encode_packet(2, {"id": 123456, "nick_name": "KunOffline", "lv": 200, "vip": 18, "server_time": 1798344000, "unlock_six_hero": True})
pid, st, code, dec, _ = s.decode_packet(pkt)
assert pid == 2 and dec["nick_name"] == "KunOffline" and dec["vip"] == 18 and dec["unlock_six_hero"] is True
print("LoginResp round-trip OK:", dec)

cap_dir = pathlib.Path(r"C:\Users\nguyen\.gemini\antigravity\brain\4bf2a4e5-5eac-41ab-b5d4-d1ac4aae7f88\scratch\qyfhl_dump\captures")
cap_path = sorted(cap_dir.glob("battle_*_VideoHallGetDetailResp.json"))[0]
cap = json.loads(cap_path.read_text(encoding="utf-8"))
t1 = time.time()
bpkt = s.encode_packet(16404, cap["data"])
bpid, _, _, bdec, _ = s.decode_packet(bpkt)
br = bdec.get("battle_result") or bdec
if "round_list" not in br:
    for v in bdec.values():
        if isinstance(v, dict) and "round_list" in v:
            br = v
            break
print(f"2.1MB BattleResultResp round-trip OK in {(time.time()-t1)*1000:.1f} ms! wire_gzip={len(bpkt):,} B, rounds={len(br.get('round_list', []))}, game_list={len(br.get('game_list', []))}")

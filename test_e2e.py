import json, socketserver, threading, time, urllib.request
from config_loader import GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager
import server as srv

# 1. Init core components
schema = ProtoSchema(srv.DATA_DIR / "vn_MessageProto.proto")
cfg = GameConfig()
cat = cfg.catalog_summary()
save = SaveManager()
router = srv.OfflineGameRouter(schema, cfg, save)

print(f"[OK] Catalog: {cat['pack']} -> {cat['counts']}")

# 2. Test core WS packet routing (Login, Hero, Prop, Lineup, Stratagem, Beast, HumanRoyal)
for req_id, body, expect_resp_id in [
    (1, {"token": "offline", "server_no": 1}, 2),
    (112, {}, 113),
    (257, {}, 258),
    (513, {}, 514),
    (1558, {}, 1559),
    (39008, {}, 39009),
    (12801, {}, 12802),
    (5980, {}, 5981),
]:
    wire_req = schema.encode_packet(req_id, body)
    frames = router.handle_frame(wire_req)
    assert len(frames) >= 1, f"No reply for {req_id}"
    rpid, _, rcode, rdec, _ = schema.decode_packet(frames[0])
    assert rpid == expect_resp_id and rcode == 0, f"Bad reply for {req_id}: {rpid}/{rcode}"
    print(f"[OK] WS {req_id:5d} -> {rpid:5d} ({schema.msg_id_to_name[rpid]}) keys={list((rdec or {}).keys())[:6]}")

# 3. Test HTTP GM API + Battle Engine v0.1 simulation + Protobuf BattleResultResp encoding
test_port = 18899
httpd = socketserver.ThreadingTCPServer(("127.0.0.1", test_port), srv.make_http_handler(router, cat))
t = threading.Thread(target=httpd.serve_forever, daemon=True)
t.start()
try:
    st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{test_port}/api/state", timeout=5).read().decode())
    assert len(st["save"]["heroes"]) >= 6
    req = urllib.request.Request(f"http://127.0.0.1:{test_port}/api/battle/simulate", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
    bres = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
    assert bres["ok"] and bres["proto_bytes"] > 1000
    print(f"[OK] HTTP /api/battle/simulate -> winner={bres['summary']['winner']}, rounds={bres['summary']['rounds']}, proto_bytes={bres['proto_bytes']:,}")
finally:
    httpd.shutdown()
    httpd.server_close()

print("ALL_E2E_PASSED")

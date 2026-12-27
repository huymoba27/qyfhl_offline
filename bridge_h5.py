# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/bridge_h5.py
# Zero-restriction CDP WebSocket bridge: intercepts H5 game WebSocket inside Chrome iframe
# and tunnels binary protobuf frames directly to local ws://127.0.0.1:18888 (bypasses HTTPS->ws Mixed Content & PNA).

from __future__ import annotations

import base64
import json
import sys
import time
import urllib.request

sys.path.insert(0, r"c:\Users\nguyen\Downloads\tool\qyfhl")
from core.cdp import SimpleCDP

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import server as srv
from config_loader import GameConfig
from proto_codec import ProtoSchema
from save_manager import SaveManager

BRIDGE_JS = r"""
(() => {
    if (window.__qyfhlActiveWS && window.__qyfhlActiveWS.readyState === 1 && typeof window.__qyfhlInject === 'function') {
        return { ok: true, mode: 'cdp-bridge-reattached', scene: (window.cc && cc.director && cc.director.getScene()) ? cc.director.getScene().name : null };
    }
    if (!window.__origWebSocket) {
        window.__origWebSocket = window.WebSocket;
    }
    window.__qyfhlOutbox = [];
    window.__qyfhlActiveWS = null;
    window.__qyfhlWsId = 0;

    function toB64(bytes) {
        let bin = '';
        const chunk = 0x8000;
        for (let i = 0; i < bytes.length; i += chunk) {
            bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
        }
        return btoa(bin);
    }

    function b64ToAb(b64) {
        const bin = atob(b64);
        const len = bin.length;
        const arr = new Uint8Array(len);
        for (let i = 0; i < len; i++) arr[i] = bin.charCodeAt(i);
        return arr.buffer;
    }

    window.__qyfhlInject = (b64) => {
        const ws = window.__qyfhlActiveWS;
        if (!ws || ws.readyState !== 1) return false;
        const data = b64ToAb(b64);
        const ev = new MessageEvent('message', { data });
        try { if (typeof ws.onmessage === 'function') ws.onmessage(ev); } catch (e) { console.error('[QYFHL Bridge] onmessage err:', e); }
        ws._listeners.message.forEach(fn => { try { fn(ev); } catch (e) { console.error(e); } });
        return true;
    };

    class OfflineBridgeWS {
        constructor(url, protocols) {
            this.url = String(url || '');
            this.protocol = '';
            this.extensions = '';
            this.bufferedAmount = 0;
            this.binaryType = 'arraybuffer';
            this.readyState = 0; // CONNECTING
            this.onopen = null;
            this.onmessage = null;
            this.onerror = null;
            this.onclose = null;
            this._listeners = { open: [], message: [], error: [], close: [] };
            this._id = ++window.__qyfhlWsId;
            window.__qyfhlActiveWS = this;
            console.log('[QYFHL Offline Bridge] Hijacked WS #' + this._id + ':', this.url);
            setTimeout(() => {
                if (this.readyState !== 0) return;
                this.readyState = 1; // OPEN
                const ev = new Event('open');
                try { if (typeof this.onopen === 'function') this.onopen(ev); } catch (e) { console.error(e); }
                this._listeners.open.forEach(fn => { try { fn(ev); } catch (e) { console.error(e); } });
            }, 30);
        }
        addEventListener(type, fn) {
            if (this._listeners[type]) this._listeners[type].push(fn);
        }
        removeEventListener(type, fn) {
            if (!this._listeners[type]) return;
            this._listeners[type] = this._listeners[type].filter(x => x !== fn);
        }
        send(data) {
            if (this.readyState !== 1) return;
            if (data instanceof ArrayBuffer) {
                window.__qyfhlOutbox.push(toB64(new Uint8Array(data)));
            } else if (ArrayBuffer.isView(data)) {
                window.__qyfhlOutbox.push(toB64(new Uint8Array(data.buffer, data.byteOffset, data.byteLength)));
            } else {
                console.warn('[QYFHL Bridge] Non-binary send ignored:', typeof data);
            }
        }
        close(code = 1000, reason = '') {
            if (this.readyState === 3) return;
            this.readyState = 3; // CLOSED
            const ev = new CloseEvent('close', { code, reason, wasClean: true });
            try { if (typeof this.onclose === 'function') this.onclose(ev); } catch (e) {}
            this._listeners.close.forEach(fn => { try { fn(ev); } catch (e) {} });
        }
    }
    OfflineBridgeWS.CONNECTING = 0;
    OfflineBridgeWS.OPEN = 1;
    OfflineBridgeWS.CLOSING = 2;
    OfflineBridgeWS.CLOSED = 3;

    window.WebSocket = OfflineBridgeWS;
    window.__qyfhlOfflineRedirect = 'cdp-bridge://local';
    return { ok: true, mode: 'cdp-bridge', scene: (window.cc && cc.director && cc.director.getScene()) ? cc.director.getScene().name : null };
})()
"""


def main() -> None:
    proto_file = srv.DATA_DIR / "vn_MessageProto.proto"
    schema = ProtoSchema(proto_file)
    cfg = GameConfig()
    save = SaveManager()
    router = srv.OfflineGameRouter(schema, cfg, save)
    drain_expr = "(() => { if (!window.__qyfhlOfflineRedirect) return '__REINSTALL__'; const q = window.__qyfhlOutbox || []; if (!q.length) return []; window.__qyfhlOutbox = []; return q; })()"

    while True:
        cdp = None
        try:
            tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=5).read().decode("utf-8"))
            target = next((t for t in tabs if "h5-t023.playserver.vn" in t.get("url", "")), None)
            if not target:
                time.sleep(2.0)
                continue
            cdp = SimpleCDP(target["webSocketDebuggerUrl"], timeout=15.0)
            res = cdp.call("Runtime.evaluate", {"expression": BRIDGE_JS, "returnByValue": True})
            print("[BRIDGE] Installed:", res.get("result", {}).get("value"), flush=True)
            print("[BRIDGE] Pumping frames between Chrome H5 <-> OfflineGameRouter...", flush=True)
            while True:
                r = cdp.call("Runtime.evaluate", {"expression": drain_expr, "returnByValue": True})
                val = r.get("result", {}).get("value")
                if val == "__REINSTALL__":
                    res = cdp.call("Runtime.evaluate", {"expression": BRIDGE_JS, "returnByValue": True})
                    print("[BRIDGE] Auto-reinstalled after reload:", res.get("result", {}).get("value"), flush=True)
                    continue
                frames = val or []
                for b64_in in frames:
                    raw_in = base64.b64decode(b64_in)
                    pid, _, _, _, _ = schema.decode_packet(raw_in)
                    mname = schema.msg_id_to_name.get(pid, f"Unknown_{pid}")
                    if pid not in (112, 5889):
                        print(f"  [C->S] {pid:6d} {mname} ({len(raw_in)} B)", flush=True)
                    out_frames = router.handle_frame(raw_in)
                    for raw_out in out_frames:
                        rpid, _, _, _, _ = schema.decode_packet(raw_out)
                        rmname = schema.msg_id_to_name.get(rpid, f"Unknown_{rpid}")
                        if rpid not in (113, 5890):
                            print(f"  [S->C] {rpid:6d} {rmname} ({len(raw_out)} B)", flush=True)
                        b64_out = base64.b64encode(raw_out).decode("ascii")
                        cdp.call("Runtime.evaluate", {"expression": f"window.__qyfhlInject({json.dumps(b64_out)})", "returnByValue": True})
                        if rpid == 258:
                            cdp.call("Runtime.evaluate", {"expression": "setTimeout(() => { const lv = window.cc && cc.find('RootNode/PB_LoadingView'); if (lv) lv.active = false; }, 1200);", "returnByValue": True})
                            cdp.call("Runtime.evaluate", {"expression": "if (!window.__qyfhlNoPopup) { window.__qyfhlNoPopup = setInterval(() => { try { for (const p of ['Canvas/PopPanel', 'Canvas/StrongPanel', 'Canvas/HighPanelUI']) { const node = window.cc && cc.find(p); if (node && node.children) node.children.forEach(c => { if (c.active && /FunctionOpen|FuncOpen|OpenTip|GuideFunc|NewFunction/i.test(c.name)) c.active = false; }); } } catch(e) {} }, 400); }", "returnByValue": True})
                time.sleep(0.025)
        except KeyboardInterrupt:
            print("[BRIDGE] Stopped.")
            break
        except Exception as exc:
            print(f"[BRIDGE] Reconnecting after error: {exc}", flush=True)
            time.sleep(1.5)
        finally:
            if cdp:
                try:
                    cdp.close()
                except Exception:
                    pass


if __name__ == "__main__":
    main()

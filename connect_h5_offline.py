# c:/Users/nguyen/Downloads/Tales of Angels Mods/qyfhl_offline/connect_h5_offline.py
# Connects to Chrome H5 (CDP 9222) and redirects game WebSocket traffic to local offline server ws://127.0.0.1:18888

from __future__ import annotations

import json
import sys
import urllib.request

sys.path.insert(0, r"c:\Users\nguyen\Downloads\tool\qyfhl")
from core.cdp import SimpleCDP


REDIRECT_JS = r"""
(() => {
    const LOCAL_WS = "ws://127.0.0.1:18888";
    if (!window.__origWebSocket) {
        window.__origWebSocket = window.WebSocket;
    }
    const OrigWS = window.__origWebSocket;
    window.WebSocket = function(url, protocols) {
        const sUrl = String(url || "");
        const target = (sUrl.includes("playserver") || sUrl.includes("ninthpalace") || sUrl.startsWith("wss://"))
            ? LOCAL_WS
            : sUrl;
        console.log("[QYFHL Offline] Redirecting WS:", sUrl, "->", target);
        return protocols ? new OrigWS(target, protocols) : new OrigWS(target);
    };
    window.WebSocket.prototype = OrigWS.prototype;
    window.WebSocket.CONNECTING = OrigWS.CONNECTING;
    window.WebSocket.OPEN = OrigWS.OPEN;
    window.WebSocket.CLOSING = OrigWS.CLOSING;
    window.WebSocket.CLOSED = OrigWS.CLOSED;
    window.__qyfhlOfflineRedirect = LOCAL_WS;
    return { ok: true, redirect_to: LOCAL_WS };
})()
"""


def attach_redirect(cdp_port: int = 9222) -> dict:
    tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list", timeout=5).read().decode("utf-8"))
    target = next((t for t in tabs if "h5-t023.playserver.vn" in t.get("url", "") or "card2-h5" in t.get("url", "")), None)
    if not target:
        raise RuntimeError(f"Không tìm thấy tab game H5 trên Chrome CDP cổng {cdp_port}")
    cdp = SimpleCDP(target["webSocketDebuggerUrl"], timeout=15.0)
    try:
        # Install both on current document and on future reloads via Page.addScriptToEvaluateOnNewDocument
        cdp.call("Page.enable", {})
        cdp.call("Page.addScriptToEvaluateOnNewDocument", {"source": REDIRECT_JS})
        res = cdp.call("Runtime.evaluate", {"expression": REDIRECT_JS, "returnByValue": True})
        return res.get("result", {}).get("value") or res
    finally:
        cdp.close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9222
    print(json.dumps(attach_redirect(port), ensure_ascii=False))

"""
FastAPI backend — serves web UI and handles capture control.

Endpoints:
  GET  /          → UI
  POST /start     → start recording
  POST /stop      → stop recording early
  GET  /status    → current state JSON
  WS   /ws        → real-time state updates to UI
"""
import asyncio, logging, threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

from capture.config import UI_HOST, UI_PORT
from capture.pipeline.session import CaptureSession

log = logging.getLogger(__name__)
app = FastAPI()

# ── Global state ──────────────────────────────────────────────────
state = {
    "status":     "idle",    # idle | recording | converting | uploading | complete | error
    "message":    "Ready",
    "session_id": None,
    "files":      {},
    "progress":   0,
}

_session:    Optional[CaptureSession] = None
_ws_clients  = set()
_ws_lock     = threading.Lock()


def _set_state(**kwargs):
    state.update(kwargs)
    _broadcast(state.copy())


def _broadcast(data: dict):
    """Push state to all connected WebSocket clients."""
    import json
    msg = json.dumps({k: str(v) if not isinstance(v, (str, int, float, bool, type(None), dict, list)) else v
                      for k, v in data.items()})
    with _ws_lock:
        dead = set()
        for ws in _ws_clients:
            try:
                asyncio.run_coroutine_threadsafe(ws.send_text(msg), _loop)
            except: dead.add(ws)
        _ws_clients.difference_update(dead)


_loop: asyncio.AbstractEventLoop = None


# ── WebSocket ─────────────────────────────────────────────────────
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    global _loop
    _loop = asyncio.get_event_loop()
    await ws.accept()
    with _ws_lock: _ws_clients.add(ws)
    try:
        await ws.send_text(__import__('json').dumps(state))
        while True: await ws.receive_text()
    except WebSocketDisconnect:
        with _ws_lock: _ws_clients.discard(ws)


# ── Recording ─────────────────────────────────────────────────────
@app.post("/start")
def start_recording():
    global _session
    if state["status"] not in ("idle", "complete", "error"):
        return JSONResponse({"error": "Already recording or converting"}, 400)

    def _on_state(s, detail):
        _set_state(status=s, message=detail)

    def _on_complete(session_id, files):
        _set_state(status="complete", message=f"Session {session_id} complete",
                   session_id=session_id, files=files)

    _session = CaptureSession(on_state_change=_on_state, on_complete=_on_complete)
    _session.start()
    return {"ok": True}


@app.post("/stop")
def stop_recording():
    if _session and _session.is_running():
        _session.stop_early()
        return {"ok": True}
    return JSONResponse({"error": "Not recording"}, 400)


# ── Status ────────────────────────────────────────────────────────
@app.get("/status")
def get_status():
    return state


# ── GPIO bridge (called by capture_daemon.py) ─────────────────────
@app.post("/gpio/start")
def gpio_start():
    return start_recording()


# ── Serve UI ──────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
def serve_ui():
    ui_path = Path(__file__).parent / "index.html"
    return HTMLResponse(ui_path.read_text())


def run():
    uvicorn.run(app, host=UI_HOST, port=UI_PORT, log_level="warning")

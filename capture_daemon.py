#!/usr/bin/env python3
"""
Capture Daemon — entry point, runs on Pi boot as systemd service.
Starts the FastAPI web server and watches GPIO buttons.

Wiring:
  SW2 (Start Rec) : GPIO 27 (Pin 13) → GND (Pin 6)
  SW1 (Stop Rec)  : GPIO 17 (Pin 11) → GND (Pin 6)
  L1  (Red LED)   : GPIO 22 (Pin 15) → GND (Pin 6)
  L2  (Green LED) : GPIO 5  (Pin 29) → GND (Pin 6)
  Buzzer          : GPIO 26 (Pin 37) → GND (Pin 6)
"""
import sys, os, time, signal, threading, logging, requests
sys.path.insert(0, os.path.dirname(__file__))

from capture.config import (
    PIN_START_REC, PIN_STOP_REC, PIN_LED_REC,
    PIN_LED_DONE, PIN_BUZZER, DEBOUNCE_S, UI_PORT
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("daemon")
BASE_URL = f"http://127.0.0.1:{UI_PORT}"

TOTAL_SESSIONS = 30
BUFFER_SECONDS = 5

# ── GPIO ──────────────────────────────────────────────────────────
try:
    import lgpio
    h = lgpio.gpiochip_open(0)
    lgpio.gpio_claim_input(h, PIN_START_REC, lgpio.SET_PULL_UP)
    lgpio.gpio_claim_input(h, PIN_STOP_REC,  lgpio.SET_PULL_UP)
    lgpio.gpio_claim_output(h, PIN_LED_REC,  0)
    lgpio.gpio_claim_output(h, PIN_LED_DONE, 0)
    lgpio.gpio_claim_output(h, PIN_BUZZER,   0)
    GPIO_OK = True
    log.info(f"GPIO ready — START=GPIO{PIN_START_REC} STOP=GPIO{PIN_STOP_REC}")
except Exception as e:
    log.warning(f"GPIO unavailable: {e} — buttons disabled, use web UI only")
    GPIO_OK = False
    h = None

_daemon_stop    = threading.Event()
_loop_stop      = threading.Event()   # set by SW1 or /stop to end session loop
_loop_running   = threading.Event()   # set when loop is active


# ── GPIO helpers ──────────────────────────────────────────────────
def set_led(pin: int, state: bool):
    if GPIO_OK:
        try:
            lgpio.gpio_write(h, pin, 1 if state else 0)
        except Exception as e:
            log.warning(f"LED write failed: {e}")


def beep(count: int = 1, duration: float = 0.15):
    if GPIO_OK:
        for i in range(count):
            try:
                lgpio.gpio_write(h, PIN_BUZZER, 1)
                time.sleep(duration)
                lgpio.gpio_write(h, PIN_BUZZER, 0)
                if i < count - 1:
                    time.sleep(0.15)
            except Exception as e:
                log.warning(f"Buzzer failed: {e}")


def blink_led(pin: int, duration: float, on_time: float = 0.2, off_time: float = 0.2):
    """Blink an LED for a given duration."""
    deadline = time.time() + duration
    while time.time() < deadline:
        set_led(pin, True)
        time.sleep(min(on_time, deadline - time.time()))
        set_led(pin, False)
        time.sleep(min(off_time, deadline - time.time()))


# ── Session loop ──────────────────────────────────────────────────
def _post(path: str):
    try:
        r = requests.post(f"{BASE_URL}{path}", timeout=3)
        log.info(f"→ {path}: {r.status_code}")
    except Exception as e:
        log.warning(f"→ {path} failed: {e}")


def run_session_loop():
    """Run 30 sessions with 5s buffer between each. Stop early if SW1 pressed."""
    from capture.pipeline.session import CaptureSession

    _loop_running.set()
    _loop_stop.clear()

    log.info(f"Starting session loop — {TOTAL_SESSIONS} sessions")

    for i in range(TOTAL_SESSIONS):
        if _loop_stop.is_set():
            log.info("Loop stop requested — exiting loop.")
            break

        log.info(f"Session {i+1}/{TOTAL_SESSIONS} starting...")

        # Notify web UI
        _post("/gpio/start")

        def on_state(state, detail):
            if state == 'recording':
                set_led(PIN_LED_REC,  False)   # Red OFF
                set_led(PIN_LED_DONE, True)    # Green ON
            elif state in ('stopping', 'uploading', 'complete', 'error'):
                set_led(PIN_LED_DONE, False)   # Green OFF

        session = CaptureSession(on_state_change=on_state)

        # Beep once — recording starts
        threading.Thread(target=beep, args=(1,), daemon=True).start()

        session.start()
        session.wait()

        # Beep twice — recording stopped
        threading.Thread(target=beep, args=(2,), daemon=True).start()

        # Notify web UI session ended
        _post("/gpio/stop")

        if _loop_stop.is_set() or i == TOTAL_SESSIONS - 1:
            break

        # 5s buffer — Red LED blinks
        log.info(f"Buffer {BUFFER_SECONDS}s before next session...")
        set_led(PIN_LED_REC, False)
        blink_led(PIN_LED_REC, BUFFER_SECONDS, on_time=0.2, off_time=0.2)

    # Loop ended — Red LED back ON (idle)
    set_led(PIN_LED_REC,  True)
    set_led(PIN_LED_DONE, False)
    _loop_running.clear()
    log.info("Session loop complete.")


# ── GPIO button loop ──────────────────────────────────────────────
def gpio_loop():
    if not GPIO_OK:
        return

    # Red LED ON at startup — idle
    set_led(PIN_LED_REC, True)

    prev_start = 1
    prev_stop  = 1
    last_start = 0
    last_stop  = 0

    while not _daemon_stop.is_set():
        now = time.time()
        try:
            cur_start = lgpio.gpio_read(h, PIN_START_REC)
            cur_stop  = lgpio.gpio_read(h, PIN_STOP_REC)
        except Exception as e:
            log.error(f"GPIO read error: {e}")
            time.sleep(0.5)
            continue

        # SW2 falling edge → start loop
        if prev_start == 1 and cur_start == 0 and (now - last_start) > DEBOUNCE_S:
            last_start = now
            if not _loop_running.is_set():
                log.info("SW2 pressed → starting session loop")
                threading.Thread(target=run_session_loop, daemon=True).start()
            else:
                log.info("SW2 pressed but loop already running — ignored")

        # SW1 falling edge → stop loop
        if prev_stop == 1 and cur_stop == 0 and (now - last_stop) > DEBOUNCE_S:
            last_stop = now
            if _loop_running.is_set():
                log.info("SW1 pressed → stopping loop after current session")
                _loop_stop.set()
            else:
                log.info("SW1 pressed but no loop running — ignored")

        prev_start = cur_start
        prev_stop  = cur_stop
        time.sleep(0.01)


# ── Upload sweep ──────────────────────────────────────────────────
UPLOAD_SWEEP_INTERVAL = 300

def upload_sweep_loop():
    from capture.pipeline.session import sweep_and_upload
    while not _daemon_stop.is_set():
        try:
            sweep_and_upload()
        except Exception as e:
            log.error(f"Upload sweep error: {e}")
        _daemon_stop.wait(timeout=UPLOAD_SWEEP_INTERVAL)


# ── Web UI endpoints (mirrors GPIO) ───────────────────────────────
def register_loop_endpoints(app):
    from fastapi.responses import JSONResponse

    @app.post("/gpio/start")
    def gpio_start():
        if not _loop_running.is_set():
            threading.Thread(target=run_session_loop, daemon=True).start()
            return {"ok": True}
        return JSONResponse({"error": "Loop already running"}, 400)

    @app.post("/gpio/stop")
    def gpio_stop():
        if _loop_running.is_set():
            _loop_stop.set()
            return {"ok": True}
        return JSONResponse({"error": "No loop running"}, 400)


# ── Shutdown ──────────────────────────────────────────────────────
def shutdown(signum, frame):
    log.info("Shutting down daemon...")
    _daemon_stop.set()
    _loop_stop.set()
    if GPIO_OK:
        set_led(PIN_LED_REC,  False)
        set_led(PIN_LED_DONE, False)
        lgpio.gpiochip_close(h)
    sys.exit(0)


# ── Main ──────────────────────────────────────────────────────────
def main():
    signal.signal(signal.SIGINT,  shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    log.info("=" * 50)
    log.info("Egocentric Capture Daemon starting")
    log.info(f"Web UI: http://localhost:{UI_PORT}")
    log.info("=" * 50)

    threading.Thread(target=gpio_loop,         daemon=True).start()
    threading.Thread(target=upload_sweep_loop, daemon=True).start()

    from capture.ui.server import app, run
    register_loop_endpoints(app)
    run()

if __name__ == "__main__":
    main()

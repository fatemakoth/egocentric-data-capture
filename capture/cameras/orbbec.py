"""
Orbbec recorder — uses ob_recorder_headless binary.
Records depth + color in a single .bag file via SDK.
Firmware v1.5.02 required (fixes USB reset bug on Gemini 2L).
"""
import os, time, subprocess, threading, logging
log = logging.getLogger(__name__)

ORBBEC_PID = "0673"

def wait_for_camera(timeout=30):
    log.info("Waiting for camera to be ready...")
    deadline = time.time() + timeout
    found = 0
    while time.time() < deadline:
        r = subprocess.run(["lsusb"], capture_output=True, text=True)
        if ORBBEC_PID in r.stdout:
            found += 1
            if found >= 3:
                log.info("Camera stable and ready!")
                return True
        else:
            found = 0
        time.sleep(1)
    log.error("Camera not found after timeout!")
    return False


class OrbbecRecorder:
    def __init__(self, bag_path: str, orbbec_rec: str, orbbec_lib: str):
        self.bag_path   = bag_path
        self.orbbec_rec = orbbec_rec
        self.orbbec_lib = orbbec_lib
        self._proc      = None

    def start(self) -> bool:
        if not wait_for_camera():
            return False

        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = self.orbbec_lib
        env["QT_QPA_PLATFORM"] = "offscreen"

        try:
            self._proc = subprocess.Popen(
                [self.orbbec_rec, self.bag_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                env=env,
                close_fds=True
            )
        except Exception as e:
            log.error(f"Failed to launch recorder: {e}")
            return False

        if not self._read_until("started", timeout=20):
            log.error("Recorder did not start")
            self.stop()
            return False

        log.info(f"Orbbec recording -> {self.bag_path}")
        threading.Thread(target=self._drain, daemon=True).start()
        return True

    def stop(self):
        if self._proc:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
                log.info(f"Orbbec bag saved -> {self.bag_path}")
            except Exception:
                self._proc.kill()
                log.warning("Orbbec: force killed")
            self._proc = None

    def _read_until(self, keyword, timeout=30):
        buf, deadline = b"", time.time() + timeout
        while time.time() < deadline:
            try:
                chunk = self._proc.stdout.read1(4096)
                if chunk:
                    buf += chunk
                    log.info(f"[orbbec] {chunk.decode('utf-8', errors='ignore').strip()}")
                    if keyword.encode() in buf:
                        return True
            except OSError:
                break
            time.sleep(0.05)
        return False

    def _drain(self):
        while self._proc:
            try:
                chunk = self._proc.stdout.read1(4096)
                if chunk:
                    log.info(f"[orbbec] {chunk.decode('utf-8', errors='ignore').strip()}")
            except OSError:
                break

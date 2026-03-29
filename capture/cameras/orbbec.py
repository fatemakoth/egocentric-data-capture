"""
Hybrid Orbbec recorder:
- Depth: Orbbec SDK bag via ob_simple binary (depth only)
- Color: ffmpeg directly from /dev/video4 (stable after SDK USB reset)
No IR recording.
"""
import os, time, subprocess, threading, logging
log = logging.getLogger(__name__)

ORBBEC_PID   = "0673"
COLOR_DEVICE = "/dev/video4"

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
        self.color_path = bag_path.replace(".bag", "_color.mp4")
        self.orbbec_rec = orbbec_rec
        self.orbbec_lib = orbbec_lib
        self._sdk_proc  = None
        self._col_proc  = None

    def start(self) -> bool:
        if not wait_for_camera():
            return False

        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = self.orbbec_lib
        env["QT_QPA_PLATFORM"] = "offscreen"

        try:
            self._sdk_proc = subprocess.Popen(
                [self.orbbec_rec, self.bag_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                env=env,
                close_fds=True
            )
        except Exception as e:
            log.error(f"SDK launch failed: {e}")
            return False

        if not self._read_until("started", timeout=20):
            log.error("SDK recorder did not start")
            self.stop()
            return False

        # Wait for firmware USB reset to complete
        log.info("Waiting for camera to stabilize after USB reset...")
        time.sleep(5)
        wait_for_camera(timeout=15)
        time.sleep(1)

        # Start color via ffmpeg
        try:
            self._col_proc = subprocess.Popen([
                "ffmpeg", "-y",
                "-f", "v4l2", "-input_format", "mjpeg",
                "-video_size", "1280x720", "-framerate", "30",
                "-i", COLOR_DEVICE,
                "-vcodec", "copy",
                self.color_path
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            log.info(f"Color capture started -> {self.color_path}")
        except Exception as e:
            log.warning(f"Color capture failed: {e}")

        threading.Thread(target=self._drain, daemon=True).start()
        log.info(f"Orbbec recording -> {self.bag_path}")
        return True

    def stop(self):
        if self._col_proc:
            self._col_proc.terminate()
            try:
                self._col_proc.wait(timeout=5)
            except Exception:
                self._col_proc.kill()
            self._col_proc = None
            if os.path.exists(self.color_path):
                log.info(f"Color saved -> {self.color_path} ({os.path.getsize(self.color_path)/1e6:.1f} MB)")

        if self._sdk_proc:
            self._sdk_proc.terminate()
            try:
                self._sdk_proc.wait(timeout=10)
                log.info(f"Orbbec bag saved -> {self.bag_path}")
            except Exception:
                self._sdk_proc.kill()
                log.warning("SDK force killed")
            self._sdk_proc = None

    def _read_until(self, keyword, timeout=30):
        buf, deadline = b"", time.time() + timeout
        while time.time() < deadline:
            try:
                chunk = self._sdk_proc.stdout.read1(4096)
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
        while self._sdk_proc:
            try:
                chunk = self._sdk_proc.stdout.read1(4096)
                if chunk:
                    log.info(f"[orbbec] {chunk.decode('utf-8', errors='ignore').strip()}")
            except OSError:
                break

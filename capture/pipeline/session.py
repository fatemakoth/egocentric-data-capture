"""
Session orchestrator — records with Orbbec only.
Handles start/stop and post-processing trigger.
"""
import os, time, threading, logging
from datetime import datetime
from pathlib import Path

from capture.config import (
    OUTPUT_DIR, ORBBEC_REC, ORBBEC_LIB, CAPTURE_DURATION,
    GDRIVE_CREDENTIALS, GDRIVE_FOLDER_ID,
)
from capture.cameras.orbbec import OrbbecRecorder
from capture.pipeline.postprocess import convert_bag, make_combined

log = logging.getLogger(__name__)

MANIFEST_FILE = os.path.join(OUTPUT_DIR, ".uploaded_sessions")


def _drive_service():
    """Build and return an authenticated Google Drive service, or None on failure."""
    try:
        from googleapiclient.discovery import build
        from google.oauth2 import service_account
    except ImportError:
        log.error("Google Drive upload requires: pip install google-api-python-client google-auth")
        return None
    try:
        creds = service_account.Credentials.from_service_account_file(
            GDRIVE_CREDENTIALS,
            scopes=["https://www.googleapis.com/auth/drive.file"],
        )
        return build("drive", "v3", credentials=creds)
    except Exception as e:
        log.error(f"Drive auth failed: {e}")
        return None


def upload_to_drive(session_id: str, files: dict) -> bool:
    """
    Upload all files for a session to Google Drive.
    Creates a subfolder named session_id inside GDRIVE_FOLDER_ID.
    Marks the session in the manifest on success. Returns True if successful.
    """
    if not GDRIVE_FOLDER_ID:
        return False

    if _is_uploaded(session_id):
        log.info(f"Session {session_id} already uploaded, skipping.")
        return True

    service = _drive_service()
    if not service:
        return False

    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        return False

    # Create a session subfolder in the target Drive folder
    try:
        folder_meta = {
            "name": session_id,
            "mimeType": "application/vnd.google-apps.folder",
            "parents": [GDRIVE_FOLDER_ID],
        }
        folder = service.files().create(body=folder_meta, fields="id").execute()
        folder_id = folder["id"]
        log.info(f"Drive folder created: {session_id} ({folder_id})")
    except Exception as e:
        log.error(f"Drive folder creation failed: {e}")
        return False

    success = True
    for key, path in files.items():
        if not path or not Path(path).exists():
            continue
        try:
            file_meta = {"name": Path(path).name, "parents": [folder_id]}
            media = MediaFileUpload(path, resumable=True)
            service.files().create(body=file_meta, media_body=media, fields="id").execute()
            log.info(f"Uploaded {key}: {Path(path).name}")
        except Exception as e:
            log.error(f"Upload failed for {key} ({path}): {e}")
            success = False

    if success:
        _mark_uploaded(session_id)
    return success


def _is_uploaded(session_id: str) -> bool:
    try:
        if not os.path.exists(MANIFEST_FILE):
            return False
        with open(MANIFEST_FILE) as f:
            return session_id in f.read().splitlines()
    except Exception:
        return False


def _mark_uploaded(session_id: str):
    try:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        with open(MANIFEST_FILE, 'a') as f:
            f.write(session_id + "\n")
    except Exception as e:
        log.error(f"Failed to write manifest: {e}")


def sweep_and_upload():
    """
    Scan OUTPUT_DIR for completed sessions not yet uploaded and upload them.
    Called at startup and periodically by the background sweep thread.
    """
    if not GDRIVE_FOLDER_ID:
        return

    try:
        meta_files = sorted(Path(OUTPUT_DIR).glob("session_*.txt"))
    except Exception:
        return

    for meta_path in meta_files:
        # session_id is the part between "session_" and ".txt"
        session_id = meta_path.stem[len("session_"):]
        if _is_uploaded(session_id):
            continue

        # Parse the meta file to get the file paths
        files = {}
        try:
            for line in meta_path.read_text().splitlines():
                if '=' in line:
                    k, v = line.split('=', 1)
                    files[k] = None if v.strip() == 'skipped' else v.strip()
        except Exception as e:
            log.error(f"Could not read meta file {meta_path}: {e}")
            continue

        log.info(f"Sweep: uploading session {session_id}...")
        upload_to_drive(session_id, files)


class CaptureSession:
    """One complete recording session — start → record → postprocess."""

    def __init__(self, on_state_change=None, on_complete=None):
        """
        on_state_change(state: str, detail: str) — UI callback
        on_complete(session_id: str, files: dict) — called when fully done
        States: 'recording' | 'converting' | 'uploading' | 'complete' | 'error'
        """
        self.on_state_change = on_state_change
        self.on_complete     = on_complete
        self._stop           = threading.Event()
        self._thread         = None
        self.session_id      = None
        self.files           = {}

    def start(self):
        """Launch session in background thread."""
        self._stop.clear()
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop_early(self):
        """Request early stop (stop button pressed)."""
        self._stop.set()

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def _state(self, state: str, detail: str = ""):
        log.info(f"[session] {state}: {detail}")
        if self.on_state_change:
            self.on_state_change(state, detail)

    def _run(self):
        s   = self.session_id
        out = OUTPUT_DIR
        os.makedirs(out, exist_ok=True)

        bag_out      = f"{out}/orbbec_{s}.bag"
        obc_color    = f"{out}/orbbec_color_{s}.mp4"
        obc_depth    = f"{out}/orbbec_depth_{s}.mp4"
        combined_out = f"{out}/combined_{s}.mp4"
        meta_out     = f"{out}/session_{s}.txt"

        orbbec = OrbbecRecorder(bag_out, ORBBEC_REC, ORBBEC_LIB)

        orbbec_started = threading.Event()
        orbbec_ok      = [False]

        def _orbbec_thread():
            ok = orbbec.start()
            orbbec_ok[0] = ok
            orbbec_started.set()
            if ok:
                self._stop.wait(timeout=CAPTURE_DURATION)
                self._stop.set()
                orbbec.stop()
            else:
                self._stop.set()

        threading.Thread(target=_orbbec_thread, daemon=True).start()

        if not orbbec_started.wait(timeout=30):
            self._state('error', "Orbbec did not start in time")
            self._stop.set()
            return

        if not orbbec_ok[0]:
            self._state('error', "Orbbec recorder failed to start")
            return

        self._state('recording', f"Session {s} — {CAPTURE_DURATION}s")
        self._stop.wait(timeout=CAPTURE_DURATION + 5)
        self._stop.set()

        # ── Post-processing ───────────────────────────────────────
        self._state('converting', "Converting bag → MP4...")
        bag_ok = convert_bag(bag_out, obc_color, obc_depth)

        self._state('converting', "Building combined grid...")
        make_combined(
            orbbec_color=obc_color if bag_ok else None,
            orbbec_depth=obc_depth if bag_ok else None,
            out_path=combined_out,
        )

        # ── Meta file ─────────────────────────────────────────────
        self.files = {
            'bag':      bag_out,
            'color':    obc_color    if bag_ok else None,
            'depth':    obc_depth    if bag_ok else None,
            'combined': combined_out,
        }
        with open(meta_out, 'w') as f:
            for k, v in self.files.items():
                f.write(f"{k}={v or 'skipped'}\n")
            f.write(f"duration_sec={CAPTURE_DURATION}\n")

        # ── Upload to Google Drive ────────────────────────────────
        if GDRIVE_FOLDER_ID:
            self._state('uploading', "Uploading to Google Drive...")
            upload_to_drive(s, self.files)

        self._state('complete', f"Session {s} done")
        if self.on_complete:
            self.on_complete(s, self.files)

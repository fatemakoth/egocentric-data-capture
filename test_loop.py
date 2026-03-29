"""Quick loop test — 3 sessions x 10s."""
import time, logging, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from capture.config import (OUTPUT_DIR, ORBBEC_REC, ORBBEC_LIB,
                             S3_BUCKET, S3_REGION)
from capture.cameras.orbbec import OrbbecRecorder
from capture.pipeline.session import upload_in_background

logging.basicConfig(level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

SESSIONS    = 3
DURATION_S  = 10
BUFFER_S    = 10
MIN_COLOR_MB = 5.0   # color MP4 must be at least this big
MIN_BAG_KB   = 8.0   # bag can be tiny (depth-only after reset)

os.makedirs(OUTPUT_DIR, exist_ok=True)

log.info("=" * 50)
log.info(f"Loop test — {SESSIONS} sessions x {DURATION_S}s")
log.info("=" * 50)

for i in range(1, SESSIONS + 1):
    ts = time.strftime("%Y%m%d_%H%M%S")
    bag_path = os.path.join(OUTPUT_DIR, f"loop_{ts}.bag")
    log.info(f"Session {i}/{SESSIONS} starting — {bag_path}")

    rec = OrbbecRecorder(bag_path, ORBBEC_REC, ORBBEC_LIB)
    if not rec.start():
        log.error("Failed to start recorder, skipping session")
        continue

    log.info(f"Recording for {DURATION_S}s...")
    time.sleep(DURATION_S)

    log.info("Stopping recorder...")
    rec.stop()

    # Check color file
    color_path = bag_path.replace(".bag", "_color.mp4")
    color_mb = os.path.getsize(color_path) / 1e6 if os.path.exists(color_path) else 0
    bag_kb   = os.path.getsize(bag_path) / 1e3 if os.path.exists(bag_path) else 0

    log.info(f"Color: {color_mb:.1f} MB | Depth bag: {bag_kb:.1f} KB")

    if color_mb < MIN_COLOR_MB:
        log.error(f"Color too small ({color_mb:.1f} MB) — session failed!")
    else:
        log.info(f"Session {i} OK — uploading to S3...")
        session_id = ts
        upload_in_background(bag_path, session_id)

    if i < SESSIONS:
        log.info(f"Buffer {BUFFER_S}s before next session...")
        time.sleep(BUFFER_S)

log.info("Loop test complete.")

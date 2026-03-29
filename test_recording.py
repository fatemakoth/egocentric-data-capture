#!/usr/bin/env python3
"""
Standalone test — records one 60s session, saves to SSD, uploads to S3.
No daemon, no GPIO, no web UI.
"""
import sys, os, time, logging
sys.path.insert(0, os.path.dirname(__file__))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("test")

from capture.config import OUTPUT_DIR, ORBBEC_REC, ORBBEC_LIB
from capture.cameras.orbbec import OrbbecRecorder
from capture.pipeline.session import _upload_and_delete
from datetime import datetime
from pathlib import Path

SESSION_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
BAG_PATH   = f"{OUTPUT_DIR}/test_{SESSION_ID}.bag"
DURATION   = 60

os.makedirs(OUTPUT_DIR, exist_ok=True)

log.info("=" * 50)
log.info(f"Test recording starting — {DURATION}s")
log.info(f"Output: {BAG_PATH}")
log.info("=" * 50)

# ── Record ────────────────────────────────────────────────────────
orbbec = OrbbecRecorder(BAG_PATH, ORBBEC_REC, ORBBEC_LIB)

log.info("Starting Orbbec recorder...")
if not orbbec.start():
    log.error("Failed to start Orbbec recorder. Is the camera connected?")
    sys.exit(1)

log.info(f"Recording for {DURATION} seconds... (Ctrl+C to stop early)")
try:
    time.sleep(DURATION)
except KeyboardInterrupt:
    log.info("Interrupted — stopping early...")

log.info("Stopping recorder and flushing bag...")
orbbec.stop()

# ── Check file size ───────────────────────────────────────────────
size = Path(BAG_PATH).stat().st_size if Path(BAG_PATH).exists() else 0
log.info(f"Bag file size: {size / (1024*1024):.2f} MB")

if size < 100_000:
    log.error("Bag file is too small — recording likely failed!")
    sys.exit(1)

log.info("Recording looks good!")

# ── Upload to S3 ──────────────────────────────────────────────────
log.info("Uploading to S3...")
_upload_and_delete(SESSION_ID, BAG_PATH)

log.info("=" * 50)
log.info("Test complete!")
log.info("=" * 50)

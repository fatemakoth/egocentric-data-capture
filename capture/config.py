"""
Central config — edit this file only for hardware changes.
"""
import os
from dotenv import load_dotenv

# Load .env file for AWS credentials
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# ── Paths ─────────────────────────────────────────────────────────
OUTPUT_DIR = "/mnt/ssd/recordings"
ORBBEC_REC   = os.path.expanduser('~/ob_recorder_headless')
ORBBEC_LIB = os.path.expanduser("~/OrbbecSDK_fresh/OrbbecSDK_C_C++_v1.10.27_20250925_0549823_linux_arm64_release/OrbbecSDK_v1.10.27/Example/bin")

# ── Capture settings ──────────────────────────────────────────────
FPS              = 30
CAPTURE_DURATION = 60    # seconds — fixed 1-minute sessions

# ── GPIO pins ─────────────────────────────────────────────────────
PIN_START_REC = 27   # SW2 — start recording (Pin 13)
PIN_STOP_REC  = 17   # SW1 — stop recording  (Pin 11)
PIN_LED_REC   = 22   # L1  — ON while recording (Pin 15)
PIN_LED_DONE  = 5    # L2  — ON when recording complete (Pin 29)
PIN_BUZZER    = 26   # Buzzer — beep on recording start (Pin 37)
DEBOUNCE_S    = 0.05

# ── AWS S3 upload ─────────────────────────────────────────────────
S3_BUCKET             = "autocapture-videos"
S3_REGION             = "ap-south-1"
AWS_ACCESS_KEY_ID     = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")

# ── Web UI ────────────────────────────────────────────────────────
UI_HOST = "0.0.0.0"
UI_PORT = 8080

# ── Combined grid tile size ───────────────────────────────────────
TILE_W = 640
TILE_H = 360

"""
Central config — edit this file only for hardware changes.
"""
import os

# ── Paths ─────────────────────────────────────────────────────────
OUTPUT_DIR   = "/mnt/ssd/recordings"
ORBBEC_REC   = os.path.expanduser("~/ob_examples_build/bin/ob_device_record_nogui")
ORBBEC_LIB   = os.path.expanduser(
    "~/OrbbecSDK_fresh/OrbbecSDK_v2.7.6_202602021228_d712cda_linux_arm64/lib")

# ── Capture settings ──────────────────────────────────────────────
FPS              = 30
CAPTURE_DURATION = 60    # seconds — fixed 1-minute sessions

# ── GPIO pins ─────────────────────────────────────────────────────
PIN_START_REC = 27    # button — start recording  (GPIO27, Pin 13)
DEBOUNCE_S    = 0.05

# ── Google Drive upload ───────────────────────────────────────────
# Set GDRIVE_FOLDER_ID to enable automatic upload after each session.
# GDRIVE_CREDENTIALS: path to a service account JSON key file.
# Share your Drive folder with the service account email to grant access.
GDRIVE_CREDENTIALS = "/home/pi/fatemakoth01@gmailcom.json"
GDRIVE_FOLDER_ID   = "1YJNMUwoExSapNB1yBRvOoyEFe27OaF7X"

# ── Web UI ────────────────────────────────────────────────────────
UI_HOST = "0.0.0.0"
UI_PORT = 8080

# ── Combined grid tile size ───────────────────────────────────────
TILE_W = 640
TILE_H = 360

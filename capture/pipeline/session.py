"""Session pipeline: record → upload both depth bag + color mp4 → delete."""
import os, time, logging, threading, boto3
from botocore.exceptions import ClientError
from capture.config import S3_BUCKET, S3_REGION, OUTPUT_DIR

log = logging.getLogger(__name__)

def _s3_client():
    return boto3.client("s3", region_name=S3_REGION)

def _upload_file(local_path: str, s3_key: str) -> bool:
    if not os.path.exists(local_path):
        log.warning(f"File not found, skipping upload: {local_path}")
        return False
    sz = os.path.getsize(local_path)
    log.info(f"Uploading {local_path} → s3://{S3_BUCKET}/{s3_key}")
    try:
        s3 = _s3_client()
        s3.upload_file(local_path, S3_BUCKET, s3_key)
        s3.head_object(Bucket=S3_BUCKET, Key=s3_key)
        log.info(f"S3 upload verified: {s3_key}")
        os.remove(local_path)
        log.info(f"Deleted from SSD: {local_path}")
        return True
    except Exception as e:
        log.error(f"Upload failed for {local_path}: {e}")
        return False

def upload_session(bag_path: str, session_id: str):
    """Upload depth bag and color mp4 for a session, delete after verified upload."""
    color_path = bag_path.replace(".bag", "_color.mp4")
    prefix = f"sessions/{session_id}"

    _upload_file(bag_path,   f"{prefix}/{os.path.basename(bag_path)}")
    _upload_file(color_path, f"{prefix}/{os.path.basename(color_path)}")

def upload_in_background(bag_path: str, session_id: str):
    t = threading.Thread(target=upload_session, args=(bag_path, session_id), daemon=True)
    t.start()
    return t

def sweep_and_upload():
    """Upload any leftover files from previous runs."""
    for f in os.listdir(OUTPUT_DIR):
        if f.endswith(".bag") or f.endswith("_color.mp4"):
            path = os.path.join(OUTPUT_DIR, f)
            session_id = f.split("_")[1] if "_" in f else "unknown"
            upload_in_background(path, session_id)

"""Session pipeline: upload bag to S3, delete after verified."""
import os, logging, threading
import boto3

log = logging.getLogger(__name__)
from capture.config import S3_BUCKET, S3_REGION, OUTPUT_DIR

def _upload_file(local_path: str, s3_key: str) -> bool:
    if not os.path.exists(local_path):
        log.warning(f"File not found: {local_path}")
        return False
    log.info(f"Uploading {local_path} → s3://{S3_BUCKET}/{s3_key}")
    try:
        s3 = boto3.client("s3", region_name=S3_REGION)
        with open(local_path, "rb") as f:
            s3.put_object(Bucket=S3_BUCKET, Key=s3_key, Body=f)
        s3.head_object(Bucket=S3_BUCKET, Key=s3_key)
        log.info(f"S3 upload verified: {s3_key}")
        os.remove(local_path)
        log.info(f"Deleted from SSD: {local_path}")
        return True
    except Exception as e:
        log.error(f"Upload failed for {local_path}: {e}")
        return False

def upload_session(bag_path: str, session_id: str):
    prefix = f"sessions/{session_id}"
    _upload_file(bag_path, f"{prefix}/{os.path.basename(bag_path)}")

def upload_in_background(bag_path: str, session_id: str):
    t = threading.Thread(target=upload_session, args=(bag_path, session_id), daemon=False)
    t.start()
    return t

def sweep_and_upload():
    for f in os.listdir(OUTPUT_DIR):
        if f.endswith(".bag"):
            path = os.path.join(OUTPUT_DIR, f)
            session_id = f.replace("loop_", "").replace(".bag", "")
            upload_in_background(path, session_id)

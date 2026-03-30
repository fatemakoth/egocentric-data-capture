"""
Orbbec Bag Frame -> MP4 Converter
===================================
Converts pre-exported frames (color .jpg + depth .raw) into MP4 videos.

Step 1: Export frames from bag on the Pi using bag_to_png binary
Step 2: Transfer the exported folder to Windows
Step 3: Run this script on the exported folder

Requirements:
    pip install numpy opencv-python

Usage:
    python frames_to_mp4.py "E:/bag_export"              # single folder
    python frames_to_mp4.py "E:/all_sessions"  --batch  # batch all subfolders
    python frames_to_mp4.py "E:/bag_export" --fps 30
"""

import sys
import os
import cv2
import struct
import argparse
import shutil
import subprocess
import numpy as np
from pathlib import Path

DEFAULT_FPS = 30


def has_nvenc():
    f = shutil.which("ffmpeg")
    if not f:
        return False
    try:
        r = subprocess.run(
            [f, "-hide_banner", "-encoders"],
            capture_output=True, text=True, timeout=5,
        )
        return "h264_nvenc" in r.stdout
    except:
        return False


def make_encoder(path, w, h, fps, use_gpu=True):
    for fourcc_str in (["h264"] if use_gpu else []) + ["avc1", "mp4v"]:
        cc = cv2.VideoWriter_fourcc(*fourcc_str)
        writer = cv2.VideoWriter(str(path), cc, fps, (w, h))
        if writer.isOpened():
            return writer
        writer.release()
    raise RuntimeError(f"Cannot open encoder for {path}")


def load_depth_raw(path):
    with open(path, 'rb') as f:
        w = struct.unpack('<I', f.read(4))[0]
        h = struct.unpack('<I', f.read(4))[0]
        arr = np.frombuffer(f.read(), dtype=np.uint16).reshape((h, w))
    return arr


def depth_to_colormap(arr, d_min, d_max, target_w=None, target_h=None):
    h, w = arr.shape
    if target_h and target_w and (h != target_h or w != target_w):
        arr = cv2.resize(
            arr.astype(np.float32), (target_w, target_h),
            interpolation=cv2.INTER_NEAREST
        ).astype(np.uint16)
    clipped = np.clip(arr.astype(np.float32), d_min, d_max)
    scaled  = (255.0 - ((clipped - d_min) / (d_max - d_min) * 255.0)).astype(np.uint8)
    colormap = cv2.applyColorMap(scaled, cv2.COLORMAP_JET)
    colormap[arr == 0] = 0
    return colormap


def convert_folder(folder, output_dir, fps=DEFAULT_FPS, use_gpu=True):
    folder = Path(folder)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    color_files = sorted(folder.glob("color_*.jpg"))
    depth_files = sorted(folder.glob("depth_*.raw"))

    print(f"\n{'='*60}")
    print(f"Processing: {folder.name}")
    print(f"  Color frames: {len(color_files)}")
    print(f"  Depth frames: {len(depth_files)}")
    print(f"{'='*60}")

    if not color_files:
        print("  ERROR: No color frames found. Skipping.")
        return
    if not depth_files:
        print("  ERROR: No depth frames found. Skipping.")
        return

    print("  Computing depth range...")
    d_mins, d_maxs = [], []
    sample = depth_files[::max(1, len(depth_files)//20)]
    for dp in sample:
        arr = load_depth_raw(dp)
        valid = arr[arr > 0]
        if len(valid) > 0:
            d_mins.append(np.percentile(valid, 2))
            d_maxs.append(np.percentile(valid, 98))

    d_min = int(np.median(d_mins)) if d_mins else 200
    d_max = int(np.median(d_maxs)) if d_maxs else 3000
    print(f"  Depth range: {d_min}-{d_max} mm")

    depth_index = {}
    for dp in depth_files:
        num = int(dp.stem.split('_')[1])
        depth_index[num] = dp
    depth_nums = sorted(depth_index.keys())

    color_out = output_dir / f"{folder.name}_color.mp4"
    depth_out = output_dir / f"{folder.name}_depth.mp4"

    color_writer = None
    depth_writer = None
    count = 0
    skipped = 0

    print("  Writing MP4s...")
    for cf in color_files:
        frame_num = int(cf.stem.split('_')[1])
        frame_color = cv2.imread(str(cf))
        if frame_color is None:
            skipped += 1
            continue
        c_h, c_w = frame_color.shape[:2]

        if not depth_nums:
            skipped += 1
            continue
        closest_num = min(depth_nums, key=lambda x: abs(x - frame_num))
        arr = load_depth_raw(depth_index[closest_num])
        frame_depth = depth_to_colormap(arr, d_min, d_max, target_w=c_w, target_h=c_h)

        if frame_depth is None:
            skipped += 1
            continue

        if color_writer is None:
            color_writer = make_encoder(color_out, c_w, c_h, fps, use_gpu)
            depth_writer = make_encoder(depth_out, c_w, c_h, fps, use_gpu)
            print(f"  Encoder ready: {c_w}x{c_h} @ {fps}fps")

        color_writer.write(frame_color)
        depth_writer.write(frame_depth)
        count += 1

        if count % 100 == 0:
            print(f"  Frames written: {count}", end="\r")

    if color_writer:
        color_writer.release()
    if depth_writer:
        depth_writer.release()

    print(f"\n  Done! {count} frames written." + (f" ({skipped} skipped)" if skipped else ""))
    print(f"  Color -> {color_out}")
    print(f"  Depth -> {depth_out}")


def main():
    parser = argparse.ArgumentParser(
        description="Convert exported bag frames to MP4",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python frames_to_mp4.py "E:/bag_export"
  python frames_to_mp4.py "E:/all_sessions" --batch
  python frames_to_mp4.py "E:/bag_export" --fps 15
        """
    )
    parser.add_argument("input", help="Folder with color_*.jpg and depth_*.raw files")
    parser.add_argument("--fps", type=int, default=DEFAULT_FPS)
    parser.add_argument("--batch", action="store_true", help="Process all subfolders")
    args = parser.parse_args()

    use_gpu = has_nvenc()
    print("GPU: NVENC detected." if use_gpu else "GPU: Not available, using CPU.")

    input_path = Path(args.input)

    if args.batch:
        folders = [f for f in sorted(input_path.iterdir()) if f.is_dir()]
        if not folders:
            print(f"No subfolders found in {input_path}")
            sys.exit(1)
        print(f"Batch mode: {len(folders)} folder(s) found")
        output_dir = input_path / "output"
        for i, folder in enumerate(folders, 1):
            print(f"\n[{i}/{len(folders)}] {folder.name}")
            convert_folder(folder, output_dir, fps=args.fps, use_gpu=use_gpu)
    else:
        output_dir = input_path.parent / "output"
        convert_folder(input_path, output_dir, fps=args.fps, use_gpu=use_gpu)

    print(f"\nAll done!")


if __name__ == "__main__":
    main()

# Tools

## ob_recorder_headless
Records depth (Y16) + color (MJPG) to a .bag file using Orbbec SDK v1.10.27.
Requires firmware v1.5.02 on Gemini 2L.

### Compile on Pi:
```bash
SDK_DIR=~/OrbbecSDK_fresh/OrbbecSDK_C_C++_v1.10.27_20250925_0549823_linux_arm64_release/OrbbecSDK_v1.10.27
g++ -std=c++14 -I${SDK_DIR}/SDK/include -L${SDK_DIR}/Example/bin \
    -Wl,-rpath,${SDK_DIR}/Example/bin \
    ob_recorder_headless.cpp -lOrbbecSDK -o ~/ob_recorder_headless
```

### Usage:
```bash
~/ob_recorder_headless /mnt/ssd/recordings/session.bag
```

## bag_to_png
Exports frames from a .bag file using SDK playback.
Outputs color_XXXXXX.jpg and depth_XXXXXX.raw files.

### Compile on Pi:
```bash
SDK_DIR=~/OrbbecSDK_fresh/OrbbecSDK_C_C++_v1.10.27_20250925_0549823_linux_arm64_release/OrbbecSDK_v1.10.27
g++ -std=c++14 -I${SDK_DIR}/SDK/include -L${SDK_DIR}/Example/bin \
    -Wl,-rpath,${SDK_DIR}/Example/bin \
    bag_to_png.cpp -lOrbbecSDK -o ~/bag_to_png
```

### Usage:
```bash
SDK_LIB=~/OrbbecSDK_fresh/.../Example/bin
LD_LIBRARY_PATH=$SDK_LIB ~/bag_to_png session.bag /output/folder
```

## frames_to_mp4.py
Windows script to convert exported frames to MP4 videos.

### Requirements:
```
pip install numpy opencv-python
```

### Usage:
```
python frames_to_mp4.py "E:/export_folder"
python frames_to_mp4.py "E:/all_sessions" --batch
```

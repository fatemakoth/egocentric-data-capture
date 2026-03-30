#include "libobsensor/hpp/Pipeline.hpp"
#include "libobsensor/hpp/Error.hpp"
#include "libobsensor/hpp/Frame.hpp"
#include "libobsensor/hpp/StreamProfile.hpp"
#include <iostream>
#include <fstream>
#include <string>
#include <iomanip>
#include <sstream>

int main(int argc, char** argv) try {
    if (argc < 3) {
        std::cerr << "Usage: bag_to_png <input.bag> <output_dir>" << std::endl;
        return 1;
    }
    std::string bagPath = argv[1];
    std::string outDir  = argv[2];

    ob::Pipeline pipe(bagPath.c_str());

    // For playback, just start without config - uses recorded streams
    pipe.start();

    int frame_idx = 0;
    int empty_count = 0;

    while (empty_count < 10) {
        auto frameset = pipe.waitForFrames(1000);
        if (!frameset) {
            empty_count++;
            continue;
        }
        empty_count = 0;

        // Save color frame as JPEG
        auto colorFrame = frameset->getFrame(OB_FRAME_COLOR);
        if (colorFrame) {
            std::ostringstream path;
            path << outDir << "/color_" << std::setw(6) << std::setfill('0') << frame_idx << ".jpg";
            auto* data = (uint8_t*)colorFrame->data();
            std::ofstream f(path.str(), std::ios::binary);
            f.write((char*)data, colorFrame->dataSize());
        }

        // Save depth frame as raw uint16 binary
        auto depthFrame = frameset->getFrame(OB_FRAME_DEPTH);
        if (depthFrame) {
            std::ostringstream path;
            path << outDir << "/depth_" << std::setw(6) << std::setfill('0') << frame_idx << ".raw";
            auto vf = depthFrame->as<ob::VideoFrame>();
            int w = vf->width();
            int h = vf->height();
            auto* data = (uint16_t*)depthFrame->data();
            std::ofstream f(path.str(), std::ios::binary);
            // Write width, height then raw uint16 pixels
            f.write((char*)&w, 4);
            f.write((char*)&h, 4);
            f.write((char*)data, w * h * 2);
        }

        if (frame_idx % 30 == 0)
            std::cout << "Exported frame " << frame_idx << std::endl;

        frame_idx++;
    }

    pipe.stop();
    std::cout << "Done! Exported " << frame_idx << " frames." << std::endl;
    return 0;
}
catch(ob::Error& e) {
    std::cerr << "Error: " << e.getMessage() << std::endl;
    return 1;
}

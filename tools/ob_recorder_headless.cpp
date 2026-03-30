#include "libobsensor/hpp/Pipeline.hpp"
#include "libobsensor/hpp/Error.hpp"
#include "libobsensor/hpp/StreamProfile.hpp"
#include <iostream>
#include <csignal>
#include <thread>
#include <atomic>
#include <chrono>

std::atomic<bool> running{true};
void handle_signal(int) { running = false; }

int main(int argc, char **argv) try {
    if (argc < 2) {
        std::cerr << "Usage: ob_recorder <output.bag>" << std::endl;
        return 1;
    }
    std::string bagPath = argv[1];
    signal(SIGTERM, handle_signal);
    signal(SIGINT,  handle_signal);

    ob::Pipeline pipe;
    auto config = std::make_shared<ob::Config>();

    // Enable depth at Y16 1280x800 30fps
    try {
        auto profiles = pipe.getStreamProfileList(OB_SENSOR_DEPTH);
        std::shared_ptr<ob::StreamProfile> depthProfile;
        for (int i = 0; i < profiles->count(); i++) {
            auto p = profiles->getProfile(i)->as<ob::VideoStreamProfile>();
            if (p->format() == OB_FORMAT_Y16 &&
                p->width()  == 1280 &&
                p->height() == 800  &&
                p->fps()    == 30) {
                depthProfile = p;
                break;
            }
        }
        if (!depthProfile) {
            std::cerr << "Y16 1280x800 30fps not found, using default depth" << std::endl;
            depthProfile = profiles->getProfile(OB_PROFILE_DEFAULT);
        }
        config->enableStream(depthProfile);
        std::cout << "Depth enabled: Y16 1280x800 30fps" << std::endl;
    } catch(ob::Error &e) {
        std::cerr << "Depth failed: " << e.getMessage() << std::endl;
        return 1;
    }

    // Enable color at MJPG 1280x720 30fps
    try {
        auto profiles = pipe.getStreamProfileList(OB_SENSOR_COLOR);
        std::shared_ptr<ob::StreamProfile> colorProfile;
        for (int i = 0; i < profiles->count(); i++) {
            auto p = profiles->getProfile(i)->as<ob::VideoStreamProfile>();
            if (p->format() == OB_FORMAT_MJPG &&
                p->width()  == 1280 &&
                p->height() == 720  &&
                p->fps()    == 30) {
                colorProfile = p;
                break;
            }
        }
        if (!colorProfile) {
            std::cerr << "MJPG 1280x720 30fps not found, using default color" << std::endl;
            colorProfile = profiles->getProfile(OB_PROFILE_DEFAULT);
        }
        config->enableStream(colorProfile);
        std::cout << "Color enabled: MJPG 1280x720 30fps" << std::endl;
    } catch(...) {
        std::cout << "Color not available, continuing without color" << std::endl;
    }

    pipe.start(config);
    pipe.startRecord(bagPath.c_str());

    std::cout << "Streams and recorder have started!" << std::endl;
    std::cout << "Recording to: " << bagPath << std::endl;

    while (running) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }

    std::cout << "Stopping recorder..." << std::endl;
    pipe.stopRecord();
    pipe.stop();
    std::cout << "Recording saved to: " << bagPath << std::endl;
    return 0;
}
catch(ob::Error &e) {
    std::cerr << "Error: " << e.getMessage() << std::endl;
    return 1;
}

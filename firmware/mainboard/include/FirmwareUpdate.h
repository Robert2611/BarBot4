// Writing a new firmware image to the other OTA slot and booting it (B-038).
//
// The ESP32 part is in src/FirmwareUpdate.cpp (Arduino's Update library and
// the bootloader's rollback). The native replay stubs this class, so
// ProtocolCommands.cpp, which receives the image, runs on the host.
//
// Rollback: a new image starts "pending". The first command the Pi sends
// after the restart confirms it (the board homed and the Pi can talk to it).
// Without a confirmation the board restarts after CONFIRM_TIMEOUT_MS, and the
// bootloader goes back to the old image, as it does on any reset or crash
// before the confirmation.
#ifndef FIRMWARE_UPDATE_H
#define FIRMWARE_UPDATE_H

#include <stddef.h>
#include <stdint.h>

class FirmwareUpdate
{
public:
    // how long a new image may run without a command from the Pi
    static const unsigned long CONFIRM_TIMEOUT_MS = 180000UL;
    // how long after DONE the board restarts, so the line still goes out
    static const unsigned long RESTART_DELAY_MS = 500UL;

    // start writing an image of this size to the other slot
    bool begin(size_t size);
    // write the next part of the image
    bool write(const uint8_t *data, size_t length);
    // check the whole image and boot it at the next restart
    bool end();
    // give up the image being written
    void abort();
    // the Update library's error code of the last failure
    int error();
    // restart RESTART_DELAY_MS from now (done in update())
    void restartSoon();
    // call regularly: restarts when due, confirms a pending image once the Pi
    // sent a command, and restarts (rolls back) when none came in time
    void update(bool command_received);
};

#endif

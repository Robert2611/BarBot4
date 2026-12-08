// ESP32 part of FirmwareUpdate (B-038), see include/FirmwareUpdate.h
#include "FirmwareUpdate.h"
#include "Arduino.h"
#include "Update.h"
#include "esp_ota_ops.h"

// The Arduino core confirms a new image right at startup unless this returns
// true; we confirm it ourselves once the Pi has talked to the board. The core
// declares it weak in a C file (esp32-hal-misc.c), so it needs C linkage.
extern "C" bool verifyRollbackLater()
{
    return true;
}

static unsigned long restart_at = 0;
static bool restart_due = false;
static bool checked_pending = false;
static bool pending = false;

static bool runningImageIsPending()
{
    esp_ota_img_states_t state;
    return esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK &&
           state == ESP_OTA_IMG_PENDING_VERIFY;
}

bool FirmwareUpdate::begin(size_t size)
{
    return Update.begin(size, U_FLASH);
}

bool FirmwareUpdate::write(const uint8_t *data, size_t length)
{
    return Update.write(const_cast<uint8_t *>(data), length) == length;
}

bool FirmwareUpdate::end()
{
    // checks the image (magic, checksum, appended SHA-256) and sets it to boot
    return Update.end(true);
}

void FirmwareUpdate::abort()
{
    Update.abort();
}

int FirmwareUpdate::error()
{
    return Update.getError();
}

void FirmwareUpdate::restartSoon()
{
    restart_at = millis() + RESTART_DELAY_MS;
    restart_due = true;
}

void FirmwareUpdate::update(bool command_received)
{
    if (restart_due && (long)(millis() - restart_at) >= 0)
        ESP.restart();
    if (!checked_pending)
    {
        checked_pending = true;
        pending = runningImageIsPending();
        if (pending)
            Serial.println("New firmware, waiting for the Pi to confirm it");
    }
    if (!pending)
        return;
    if (command_received)
    {
        esp_ota_mark_app_valid_cancel_rollback();
        pending = false;
        Serial.println("New firmware confirmed");
    }
    else if (millis() > CONFIRM_TIMEOUT_MS)
    {
        Serial.println("New firmware not confirmed, going back to the old one");
        esp_ota_mark_app_invalid_rollback_and_reboot();
    }
}

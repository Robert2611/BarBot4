// Generated from protocol/protocol.yaml by protocol/generate.py. Do not edit.
// Values shared by the Pi, the mainboard and the extension boards.
#ifndef BARBOT_PROTOCOL_SPEC_H
#define BARBOT_PROTOCOL_SPEC_H

// --- firmware version: v<major>.<minor>.<patch> as one number
#define FIRMWARE_VERSION_MAJOR_FACTOR 10000L
#define FIRMWARE_VERSION_MINOR_FACTOR 100L
#define FIRMWARE_COMMIT_HEX_DIGITS 7

// --- Pi <-> mainboard commands (Bluetooth, text)
// PROTOCOL_CMD_<NAME>: the name on the wire
// PROTOCOL_<NAME>_PARAM_COUNT: the number of parameters
// PROTOCOL_<NAME>_<PARAMETER>_MIN/_MAX: the accepted range, inclusive
#define PROTOCOL_CMD_ABORT "ABORT"

// --- UpdateFirmware: acknowledged every CHUNK_SIZE bytes, ended by a pause of TIMEOUT_MS
#define PROTOCOL_FIRMWARE_UPDATE_CHUNK_SIZE 448
#define PROTOCOL_FIRMWARE_UPDATE_TIMEOUT_MS 3000UL

// Do: Test command, finishes after the given time.
#define PROTOCOL_CMD_DELAY "Delay"
#define PROTOCOL_DELAY_PARAM_COUNT 1
#define PROTOCOL_DELAY_DURATION_MIN 1L
#define PROTOCOL_DELAY_DURATION_MAX 4999L

// Do: Pump the weight from a port into the glass.
#define PROTOCOL_CMD_DRAFT "Draft"
#define PROTOCOL_DRAFT_PARAM_COUNT 2
#define PROTOCOL_DRAFT_PORT_MIN 0L
#define PROTOCOL_DRAFT_PORT_MAX 11L
#define PROTOCOL_DRAFT_WEIGHT_MIN 1L
#define PROTOCOL_DRAFT_WEIGHT_MAX 399L

// Do: Crush ice into the glass.
#define PROTOCOL_CMD_CRUSH "Crush"
#define PROTOCOL_CRUSH_PARAM_COUNT 1
#define PROTOCOL_CRUSH_WEIGHT_MIN 1L
#define PROTOCOL_CRUSH_WEIGHT_MAX 399L

// Do: Dispense sugar into the glass.
#define PROTOCOL_CMD_SUGAR "Sugar"
#define PROTOCOL_SUGAR_PARAM_COUNT 1
#define PROTOCOL_SUGAR_WEIGHT_MIN 1L
#define PROTOCOL_SUGAR_WEIGHT_MAX 399L

// Do: Stir the drink. Durations above 255 s stir for 255 s.
#define PROTOCOL_CMD_MIX "Mix"
#define PROTOCOL_MIX_PARAM_COUNT 1
#define PROTOCOL_MIX_DURATION_MIN 1L

// Do: Run one pump for the given time, without weighing.
#define PROTOCOL_CMD_CLEAN "Clean"
#define PROTOCOL_CLEAN_PARAM_COUNT 2
#define PROTOCOL_CLEAN_PORT_MIN 0L
#define PROTOCOL_CLEAN_PORT_MAX 11L
#define PROTOCOL_CLEAN_DURATION_MIN 101L
#define PROTOCOL_CLEAN_DURATION_MAX 10000L

// Do: Drop a straw into the glass.
#define PROTOCOL_CMD_STRAW "Straw"
#define PROTOCOL_STRAW_PARAM_COUNT 0

// Do: Move the platform to its home position.
#define PROTOCOL_CMD_HOME "Home"

// Do: Receive a new firmware image of the given size over the connection and boot it (see firmware_update). Only while idle. The board restarts after DONE and keeps the old firmware if the new one isn't confirmed: it is confirmed by the first command the Pi sends after the restart.
#define PROTOCOL_CMD_UPDATE_FIRMWARE "UpdateFirmware"
#define PROTOCOL_UPDATE_FIRMWARE_PARAM_COUNT 1
#define PROTOCOL_UPDATE_FIRMWARE_SIZE_MIN 1L
#define PROTOCOL_UPDATE_FIRMWARE_SIZE_MAX 1310720L

// Do: Move the platform to a position.
#define PROTOCOL_CMD_MOVE "Move"
#define PROTOCOL_MOVE_PARAM_COUNT 1
#define PROTOCOL_MOVE_POSITION_MIN 0L
#define PROTOCOL_MOVE_POSITION_MAX 4999L

// Set: Set the LED mode of the platform (platform_led_modes). The board waits for the balance board; NAK if it doesn't answer.
#define PROTOCOL_CMD_PLATFORM_LED "PlatformLED"
#define PROTOCOL_PLATFORM_LED_PARAM_COUNT 1
#define PROTOCOL_PLATFORM_LED_MODE_MIN 0L
#define PROTOCOL_PLATFORM_LED_MODE_MAX 9L

// Set: Maximum speed of the platform.
#define PROTOCOL_CMD_SET_SPEED "SetSpeed"
#define PROTOCOL_SET_SPEED_PARAM_COUNT 1
#define PROTOCOL_SET_SPEED_SPEED_MIN 1L
#define PROTOCOL_SET_SPEED_SPEED_MAX 4999L

// Set: Maximum acceleration of the platform.
#define PROTOCOL_CMD_SET_ACCEL "SetAccel"
#define PROTOCOL_SET_ACCEL_PARAM_COUNT 1
#define PROTOCOL_SET_ACCEL_ACCELERATION_MIN 1L
#define PROTOCOL_SET_ACCEL_ACCELERATION_MAX 4999L

// Set: Calibration factor of the balance.
#define PROTOCOL_CMD_SET_BALANCE_CALIBRATION "SetBalanceCalibration"
#define PROTOCOL_SET_BALANCE_CALIBRATION_PARAM_COUNT 1

// Set: Offset (tare) of the balance.
#define PROTOCOL_CMD_SET_BALANCE_OFFSET "SetBalanceOffset"
#define PROTOCOL_SET_BALANCE_OFFSET_PARAM_COUNT 1

// Set: Power of the pumps for the following drafts.
#define PROTOCOL_CMD_SET_PUMP_POWER "SetPumpPower"
#define PROTOCOL_SET_PUMP_POWER_PARAM_COUNT 1
#define PROTOCOL_SET_PUMP_POWER_POWER_MIN 1L
#define PROTOCOL_SET_PUMP_POWER_POWER_MAX 100L

// Set: Set the mode of the LED strip (led_modes).
#define PROTOCOL_CMD_SET_LED "SetLED"
#define PROTOCOL_SET_LED_PARAM_COUNT 1
#define PROTOCOL_SET_LED_MODE_MIN 0L
#define PROTOCOL_SET_LED_MODE_MAX 13L

// Set: The colour of the strip modes that show one (COLOR_DRAFT, PROGRESS, COLOR_PULSE), e.g. the colour of the ingredient that is poured (B-056).
#define PROTOCOL_CMD_SET_LED_COLOR "SetLEDColor"
#define PROTOCOL_SET_LED_COLOR_PARAM_COUNT 3
#define PROTOCOL_SET_LED_COLOR_RED_MIN 0L
#define PROTOCOL_SET_LED_COLOR_RED_MAX 255L
#define PROTOCOL_SET_LED_COLOR_GREEN_MIN 0L
#define PROTOCOL_SET_LED_COLOR_GREEN_MAX 255L
#define PROTOCOL_SET_LED_COLOR_BLUE_MIN 0L
#define PROTOCOL_SET_LED_COLOR_BLUE_MAX 255L

// Set: How much of the drink is done, shown by the strip mode PROGRESS (B-056).
#define PROTOCOL_CMD_SET_LED_PROGRESS "SetLEDProgress"
#define PROTOCOL_SET_LED_PROGRESS_PARAM_COUNT 1
#define PROTOCOL_SET_LED_PROGRESS_PROGRESS_MIN 0L
#define PROTOCOL_SET_LED_PROGRESS_PROGRESS_MAX 100L

// Get: Whether no command runs.
#define PROTOCOL_CMD_IS_IDLE "IsIdle"

// Get: The firmware version.
#define PROTOCOL_CMD_GET_FIRMWARE_VERSION "GetFirmwareVersion"

// Get: The commit the firmware was built from.
#define PROTOCOL_CMD_GET_FIRMWARE_COMMIT "GetFirmwareCommit"

// Get: The weight on the balance.
#define PROTOCOL_CMD_GET_WEIGHT "GetWeight"

// Get: Whether a glass stands on the platform.
#define PROTOCOL_CMD_HAS_GLAS "HasGlas"

// Get: Ping the extension boards.
#define PROTOCOL_CMD_GET_CONNECTED_BOARDS "GetConnectedBoards"

// --- error codes: the error states of BarBotState_t, after Error = 32
// (firmware/mainboard/include/StateMachine.h). Never renumbered.
#define PROTOCOL_ERROR_STATES \
    ErrorIngredientEmpty = 33, /* The weight stopped rising while drafting. */ \
    ErrorCommunicationToBalance = 34, /* The balance board sent no data. */ \
    ErrorI2C = 35, /* An extension board did not answer on the I2C bus. */ \
    ErrorStrawsEmpty = 36, /* The straw board reported no success. */ \
    ErrorGlasRemoved = 37, /* The glass was taken off the platform. */ \
    ErrorMixingFailed = 38, /* The mixer reported no success. */ \
    ErrorCrusherCoverOpen = 39, /* The crusher cover is open. */ \
    ErrorCrusherTimeout = 40, /* Crushing took too long. */ \
    ErrorCommandAborted = 41, /* The Pi sent ABORT. */ \
    ErrorSugarDispenserTimeout = 42, /* Dispensing sugar took too long. */ \
    ErrorFirmwareUpdateTimeout = 43, /* The firmware image stopped arriving. */ \
    ErrorFirmwareUpdateFailed = 44, /* Writing or checking the firmware image failed. */ \

// --- mainboard LED strip modes (SetLED)
enum LEDType
{
    LED_TYPE_OFF = 0,
    LED_TYPE_CONTINOUS = 1,
    LED_TYPE_BLINK = 2,
    LED_TYPE_RAINBOW = 3,
    LED_TYPE_POSITION_WATERFALL = 4,
    LED_TYPE_DRAFT_POSITION = 5,
    LED_TYPE_BREATHING = 6,
    LED_TYPE_RAINBOW_SLOW = 7,
    LED_TYPE_DRINK_READY = 8,
    LED_TYPE_TWINKLE = 9,
    LED_TYPE_COLOR_DRAFT = 10,
    LED_TYPE_PROGRESS = 11,
    LED_TYPE_COLOR_PULSE = 12,
    LED_TYPE_ERROR_PULSE = 13,
};
// modes 0 to LED_TYPE_COUNT - 1 exist; SetLED accepts more (its range in the spec)
#define LED_TYPE_COUNT 14

// --- platform LED modes (PlatformLED, balance board)
#define BALANCE_LED_TYPE_OFF 0
#define BALANCE_LED_TYPE_CONTINOUS 1
#define BALANCE_LED_TYPE_BLINK 2
#define BALANCE_LED_TYPE_ROTATE 3
#define BALANCE_LED_TYPE_PULSING 4
#define BALANCE_LED_TYPE_CHASE 5
#define BALANCE_LED_TYPE_COUNT 6

// --- I2C: mainboard <-> extension boards
#define WIREPROTOCOL_CMD_PING 254

// Balance: HX711 load cell and the platform LEDs. Required.
#define BALANCE_BOARD_ADDRESS 0x01
#define BALANCE_CMD_HAS_NEW_DATA 1
#define BALANCE_CMD_GET_DATA 2
#define BALANCE_CMD_SET_LED_TYPE 3
#define BALANCE_CMD_GET_DATA_RAW 11

// Mixer: Stirrer.
#define MIXER_BOARD_ADDRESS 0x02
#define MIXER_CMD_START_MIXING 1
#define MIXER_CMD_GET_IS_MIXING 2
#define MIXER_CMD_GET_SUCCESSFUL 3

// Straw: Straw dispenser.
#define STRAW_BOARD_ADDRESS 0x03
#define STRAW_CMD_DISPENSE 1
#define STRAW_CMD_GET_IS_DISPENSING 2
#define STRAW_CMD_GET_SUCCESSFUL 3

// Crusher: Ice crusher.
#define CRUSHER_BOARD_ADDRESS 0x04
#define CRUSHER_CMD_START_CRUSHING 1
#define CRUSHER_CMD_STOP_CRUSHING 2
#define CRUSHER_CMD_GET_ERROR 3
#define CRUSHER_ERROR_NO_ERROR 0
#define CRUSHER_ERROR_COVER_OPEN 1
#define CRUSHER_ERROR_TIMEOUT 2

// Sugar: Sugar dispenser.
#define SUGAR_BOARD_ADDRESS 0x05
#define SUGAR_CMD_START_DISPENSING 1
#define SUGAR_CMD_STOP_DISPENSING 2
#define SUGAR_CMD_GET_ERROR 3
#define SUGAR_ERROR_NO_ERROR 0
#define SUGAR_ERROR_TIMEOUT 1

#endif

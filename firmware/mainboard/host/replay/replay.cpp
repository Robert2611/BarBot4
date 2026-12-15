// Native replay harness for the Pi <-> mainboard protocol (B-016).
//
// Runs the real Protocol.cpp and the real command table (ProtocolCommands.cpp)
// against stubbed hardware classes. test_firmware_replay.py drives it with the
// transcripts in protocol/transcripts/. It reads one instruction per line on
// stdin and answers with the lines the mainboard sent ("OUT <line>"), problems
// ("FAIL <text>") and "END" after each instruction:
//
//   started 0|1                 is homing finished (default 1)
//   weight <n>                  what the balance reports
//   ping_result <n>             result of pinging the boards
//   outcome done                how a started command ends (default)
//   outcome error <code> <p>    ... or with this error and parameter
//   busy                        the state machine is busy (IsIdle answers 0)
//   feed <hex>                  bytes sent by the Pi, available all at once
//   step <ms>                   advance the clock, run one protocol step
//   finish                      the running command reaches its outcome
//                               (UpdateFirmware: the clock passes its timeout)
//   update_begin_fails          UpdateFirmware can't start writing an image
//   written                     OUT the image bytes written so far, as hex
//   restarting                  OUT 1 if the board is about to restart, else 0
//   version                     OUT the GetFirmwareVersion value of this build
//   commit                      OUT the GetFirmwareCommit value of this build
#include <iostream>
#include <string>
#include <sstream>

#include "Arduino.h"
#include "Protocol.h"
#include "ProtocolCommands.h"
#include "StateMachine.h"
#include "BalanceBoard.h"
#include "LEDController.h"
#include "FirmwareUpdate.h"
#include "Shared.h"

// --- what the stubs report ------------------------------------------------
// (prefixed, because inside StateMachine methods a plain name like
// ping_result would mean the private member of the real class)
static bool stub_started = true;
static BarBotState_t stub_state = Idle; // what StateMachine::get_state() returns
static float stub_weight = 0;
static uint16_t stub_ping_result = 0;
static bool stub_outcome_is_error = false;
static int stub_outcome_code = 0;
static long stub_outcome_param = 0;
static bool stub_abort_requested = false;
static bool stub_update_begin_fails = false;
static std::string stub_update_written;
static bool stub_update_restarting = false;
static std::string failures;

static void fail(const std::string &text) { failures += "FAIL " + text + "\n"; }

// --- the Bluetooth serial ------------------------------------------------
class FakeStream : public Stream
{
public:
    std::string input;
    std::string output;
    size_t write(uint8_t c) override
    {
        output += (char)c;
        return 1;
    }
    int available() override { return (int)input.size(); }
    int read() override
    {
        if (input.empty()) return -1;
        char c = input[0];
        input.erase(0, 1);
        return (uint8_t)c;
    }
};

// --- stubbed hardware classes (same names as the real ones) --------------
BalanceBoard::BalanceBoard() {}
void BalanceBoard::setCalibration(float) {}
void BalanceBoard::setOffset(float) {}
float BalanceBoard::getWeight() { return stub_weight; }

LEDController::LEDController() {}
void LEDController::setType(int) {}
void LEDController::setColor(byte, byte, byte) {}
void LEDController::setProgress(int) {}

StateMachine::StateMachine(BalanceBoard *, MixerBoard *, StrawBoard *, CrusherBoard *, SugarBoard *, MCP23X17 *, BluetoothSerial *) {}
BarBotState_t StateMachine::get_state() { return stub_state; }
bool StateMachine::is_started() { return stub_started; }
void StateMachine::request_abort() { stub_abort_requested = true; }
void StateMachine::reset_error() { stub_state = Idle; }
float StateMachine::get_last_draft_remaining_weight() { return stub_outcome_param; }
uint16_t StateMachine::get_ping_result() { return stub_ping_result; }
void StateMachine::set_max_speed(float) {}
void StateMachine::set_max_accel(float) {}
void StateMachine::set_pump_power(byte) {}
// Do commands: busy until the test says "finish"
void StateMachine::start_delay(long) { stub_state = Delay; }
void StateMachine::start_draft(int, float) { stub_state = Drafting; }
void StateMachine::start_crushing(float) { stub_state = CrushingIce; }
void StateMachine::start_dispensing_sugar(float) { stub_state = DispensingSugar; }
void StateMachine::start_mixing(long) { stub_state = Mixing; }
void StateMachine::start_clean(int, unsigned long) { stub_state = Cleaning; }
void StateMachine::start_dispense_straw() { stub_state = DispenseStraw; }
void StateMachine::start_homing() { stub_state = HomingRough; }
void StateMachine::start_moveto(long) { stub_state = MoveToPos; }
// commands the firmware waits for while answering: finish at once
void StateMachine::start_set_balance_LED(byte)
{
    stub_state = stub_outcome_is_error ? (BarBotState_t)stub_outcome_code : Idle;
}
void StateMachine::start_ping_all()
{
    stub_state = stub_outcome_is_error ? (BarBotState_t)stub_outcome_code : Idle;
}

// UpdateFirmware: writes go to stub_update_written; the image check fails
// when the outcome is error 44 (its parameter is the error code)
bool FirmwareUpdate::begin(size_t) { return !stub_update_begin_fails; }
bool FirmwareUpdate::write(const uint8_t *data, size_t length)
{
    stub_update_written.append((const char *)data, length);
    return true;
}
bool FirmwareUpdate::end() { return !(stub_outcome_is_error && stub_outcome_code == ErrorFirmwareUpdateFailed); }
void FirmwareUpdate::abort() {}
int FirmwareUpdate::error() { return (int)stub_outcome_param; }
void FirmwareUpdate::restartSoon() { stub_update_restarting = true; }
void FirmwareUpdate::update(bool) {}

// --- the objects ProtocolCommands.cpp uses -------------------------------
FakeStream bluetooth;
BalanceBoard balance;
LEDController LEDContr;
StateMachine state_m(&balance, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr);
Protocol protocol(&bluetooth);
FirmwareUpdate firmware_update;

static void finish()
{
    if (stub_outcome_is_error && stub_outcome_code == ErrorFirmwareUpdateTimeout)
    {
        // UpdateFirmware ends by itself when no data comes for this long
        fakeAdvanceMillis(PROTOCOL_FIRMWARE_UPDATE_TIMEOUT_MS + 1);
        return;
    }
    if (stub_state == Idle || stub_state > Error)
    {
        fail("finish: no command is running");
        return;
    }
    if (!stub_outcome_is_error)
    {
        stub_state = Idle;
        return;
    }
    if (stub_outcome_code == ErrorCommandAborted && !stub_abort_requested)
    {
        fail("finish: the command was aborted, but ABORT never reached the state machine");
        return;
    }
    stub_state = (BarBotState_t)stub_outcome_code;
}

static void flush_output()
{
    std::string &out = bluetooth.output;
    size_t end;
    while ((end = out.find('\n')) != std::string::npos)
    {
        std::string line = out.substr(0, end);
        out.erase(0, end + 1);
        if (line.empty() || line.back() != '\r')
            fail("line without \\r\\n ending: " + line);
        else
            line.pop_back();
        std::cout << "OUT " << line << "\n";
    }
    std::cout << failures << "END" << std::endl;
    failures.clear();
}

static std::string to_hex(const std::string &bytes)
{
    static const char digits[] = "0123456789abcdef";
    std::string hex;
    for (unsigned char c : bytes)
    {
        hex += digits[c >> 4];
        hex += digits[c & 15];
    }
    return hex;
}

static std::string from_hex(const std::string &hex)
{
    std::string bytes;
    for (size_t i = 0; i + 1 < hex.size(); i += 2)
        bytes += (char)std::stoi(hex.substr(i, 2), nullptr, 16);
    return bytes;
}

int main()
{
    addCommands();
    flush_output(); // the heartbeat the Protocol constructor sends
    std::string line;
    while (std::getline(std::cin, line))
    {
        std::istringstream in(line);
        std::string op;
        in >> op;
        if (op == "started") { int v; in >> v; stub_started = v != 0; }
        else if (op == "weight") { in >> stub_weight; }
        else if (op == "ping_result") { in >> stub_ping_result; }
        else if (op == "busy") { stub_state = Delay; }
        else if (op == "outcome")
        {
            std::string kind;
            in >> kind;
            stub_outcome_is_error = kind == "error";
            if (stub_outcome_is_error) in >> stub_outcome_code >> stub_outcome_param;
        }
        else if (op == "feed") { std::string hex; in >> hex; bluetooth.input += from_hex(hex); }
        else if (op == "step") { unsigned long ms; in >> ms; fakeAdvanceMillis(ms); updateProtocol(); }
        else if (op == "finish") { finish(); }
        else if (op == "update_begin_fails") { stub_update_begin_fails = true; }
        else if (op == "written") { std::cout << "OUT " << to_hex(stub_update_written) << "\n"; }
        else if (op == "restarting") { std::cout << "OUT " << (stub_update_restarting ? 1 : 0) << "\n"; }
        else if (op == "version") { std::cout << "OUT " << firmwareVersionToLong(FIRMWARE_VERSION) << "\n"; }
        else if (op == "commit") { std::cout << "OUT " << firmwareCommitToLong(FIRMWARE_COMMIT) << "\n"; }
        else fail("unknown instruction: " + line);
        flush_output();
    }
    return 0;
}

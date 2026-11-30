// Native tests for the real StateMachine (B-026), with simulated I2C boards.
// Run from firmware/mainboard: pio test -e native
#include <unity.h>
#include <new>
#include <vector>

// The native env builds no project sources for tests (test_build_src = no,
// replay.cpp has its own main), so compile the code under test here.
#include "../../host/fakes/Arduino.cpp"
#include "../../../shared/WireProtocol/WireProtocol.cpp"
#include "../../src/BalanceBoard.cpp"
#include "../../src/CrusherBoard.cpp"
#include "../../src/MixerBoard.cpp"
#include "../../src/StrawBoard.cpp"
#include "../../src/SugarBoard.cpp"
#include "../../src/StateMachine.cpp"

// --- the pump port expander: only the registers the state machine writes ---
static uint8_t mcp_registers[32];
MCP23X17::MCP23X17(TwoWire *) {}
void MCP23X17::begin() { mcp_registers[MCP23X17_IODIRA] = 0xFF; }
uint8_t MCP23X17::readRegister(uint8_t addr) { return mcp_registers[addr]; }
void MCP23X17::writeRegister(uint8_t addr, uint8_t value) { mcp_registers[addr] = value; }

// --- simulated extension boards on the I2C bus -----------------------------
struct Boards
{
    // balance: the weight in g it reports with every new value
    float weight = 0;
    // crusher: the commands it received, in order
    std::vector<uint8_t> crusher_commands;
    uint8_t crusher_error = CRUSHER_ERROR_NO_ERROR;

    // the getter command each board was last sent
    uint8_t last_command[WIREPROTOCOL_MAX_BOARDS] = {};

    uint8_t transmission(uint8_t address, const std::vector<uint8_t> &bytes)
    {
        if (bytes.empty() || address >= WIREPROTOCOL_MAX_BOARDS) return 2;
        last_command[address] = bytes[0];
        if (address == CRUSHER_BOARD_ADDRESS && bytes[0] != CRUSHER_CMD_GET_ERROR)
            crusher_commands.push_back(bytes[0]);
        return 0;
    }

    std::vector<uint8_t> request(uint8_t address)
    {
        uint8_t command = last_command[address];
        if (address == BALANCE_BOARD_ADDRESS && command == BALANCE_CMD_HAS_NEW_DATA)
            return {1};
        if (address == BALANCE_BOARD_ADDRESS && command == BALANCE_CMD_GET_DATA)
        {
            // inverse of BalanceBoard::getWeight() with the calibration the
            // StateMachine constructor sets
            float raw = weight * -1040.0f + -123865.0f;
            uint8_t b[sizeof(float)];
            memcpy(b, &raw, sizeof(float));
            return std::vector<uint8_t>(b, b + sizeof(float));
        }
        if (address == CRUSHER_BOARD_ADDRESS && command == CRUSHER_CMD_GET_ERROR)
            return {crusher_error};
        return {};
    }
};

static Boards *boards;
static BalanceBoard *balance;
static MixerBoard *mixer;
static StrawBoard *straw;
static CrusherBoard *crusher;
static SugarBoard *sugar;
static MCP23X17 *mcp;
static StateMachine *sm;
// on the ESP32 the StateMachine is a global, so the members its constructor
// doesn't set start as zero: give it zeroed memory here as well
alignas(StateMachine) static unsigned char sm_memory[sizeof(StateMachine)];

void setUp()
{
    Wire.reset();
    memset(mcp_registers, 0, sizeof(mcp_registers));
    boards = new Boards();
    Wire.on_transmission = [](uint8_t a, const std::vector<uint8_t> &b) { return boards->transmission(a, b); };
    Wire.on_request = [](uint8_t a) { return boards->request(a); };
    balance = new BalanceBoard();
    mixer = new MixerBoard();
    straw = new StrawBoard();
    crusher = new CrusherBoard();
    sugar = new SugarBoard();
    mcp = new MCP23X17(&Wire);
    memset(sm_memory, 0, sizeof(sm_memory));
    sm = new (sm_memory) StateMachine(balance, mixer, straw, crusher, sugar, mcp, nullptr);
    // like after homing: the platform at 0 and idle
}

void tearDown()
{
    sm->~StateMachine();
    delete mcp;
    delete sugar;
    delete crusher;
    delete straw;
    delete mixer;
    delete balance;
    delete boards;
    Wire.reset();
}

// run update() (one ms apart) until the state is reached
static void run_until(BarBotState_t state, int max_updates = 100000)
{
    for (int i = 0; i < max_updates && sm->get_state() != state; i++)
    {
        fakeAdvanceMillis(1);
        sm->update();
    }
    TEST_ASSERT_EQUAL_INT_MESSAGE(state, sm->get_state(), "state not reached");
}

static void run_updates(int count)
{
    for (int i = 0; i < count; i++)
    {
        fakeAdvanceMillis(1);
        sm->update();
    }
}

// a glass on the platform, and the idle loop has read the balance
static void put_glass()
{
    boards->weight = 400;
    run_updates(10);
    TEST_ASSERT_FLOAT_WITHIN(0.01f, 400, balance->getWeight());
}

static void start_crushing_with_glass()
{
    put_glass();
    sm->start_crushing(50);
    run_until(CrushingIce);
    TEST_ASSERT_EQUAL_UINT8(1, boards->crusher_commands.size());
    TEST_ASSERT_EQUAL_UINT8(CRUSHER_CMD_START_CRUSHING, boards->crusher_commands.back());
}

void test_crushing_stops_the_crusher_when_the_weight_is_reached()
{
    start_crushing_with_glass();
    run_updates(10);
    TEST_ASSERT_EQUAL_INT(CrushingIce, sm->get_state());
    boards->weight = 451;
    run_until(Idle);
    TEST_ASSERT_EQUAL_UINT8(CRUSHER_CMD_STOP_CRUSHING, boards->crusher_commands.back());
}

void test_abort_while_crushing_stops_the_crusher()
{
    start_crushing_with_glass();
    run_updates(10);
    sm->request_abort();
    run_until(ErrorCommandAborted);
    TEST_ASSERT_EQUAL_UINT8(2, boards->crusher_commands.size());
    TEST_ASSERT_EQUAL_UINT8(CRUSHER_CMD_STOP_CRUSHING, boards->crusher_commands.back());
}

void test_abort_while_drafting_stops_the_pumps()
{
    put_glass();
    sm->start_draft(3, 50);
    run_until(Drafting);
    TEST_ASSERT_EQUAL_UINT8(1 << 3, mcp_registers[MCP23X17_GPIOA]);
    TEST_ASSERT_NOT_EQUAL(0, fakeLedcDuty(LEDC_CHANNEL_PUMP));
    sm->request_abort();
    run_until(ErrorCommandAborted);
    TEST_ASSERT_EQUAL_UINT8(0, mcp_registers[MCP23X17_GPIOA]);
    TEST_ASSERT_EQUAL_UINT8(0, mcp_registers[MCP23X17_GPIOB]);
    TEST_ASSERT_EQUAL_UINT32(0, fakeLedcDuty(LEDC_CHANNEL_PUMP));
}

int main(int, char **)
{
    UNITY_BEGIN();
    RUN_TEST(test_crushing_stops_the_crusher_when_the_weight_is_reached);
    RUN_TEST(test_abort_while_crushing_stops_the_crusher);
    RUN_TEST(test_abort_while_drafting_stops_the_pumps);
    return UNITY_END();
}

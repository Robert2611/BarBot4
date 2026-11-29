// Native tests for the I2C encoding in firmware/shared/WireProtocol (B-016).
// Run from firmware/mainboard: pio test -e native
#include <unity.h>
#include <cstring>
#include <vector>

#include "Wire.h"
#include "WireProtocol.h"

// The native env builds no project sources for tests (test_build_src = no,
// replay.cpp has its own main), so compile the code under test here.
#include "../../host/fakes/Arduino.cpp"
#include "../../../shared/WireProtocol/WireProtocol.cpp"

static std::vector<uint8_t> bytes(std::initializer_list<uint8_t> list) { return std::vector<uint8_t>(list); }

static std::vector<uint8_t> float_bytes(float value)
{
    uint8_t raw[sizeof(float)];
    memcpy(raw, &value, sizeof(float));
    return std::vector<uint8_t>(raw, raw + sizeof(float));
}

static void assert_written(const std::vector<uint8_t> &expected)
{
    TEST_ASSERT_EQUAL_size_t(expected.size(), Wire.written.size());
    if (!expected.empty())
        TEST_ASSERT_EQUAL_UINT8_ARRAY(expected.data(), Wire.written.data(), expected.size());
}

void setUp() { Wire.reset(); }
void tearDown() {}

void test_send_command_writes_the_command_byte()
{
    TEST_ASSERT_EQUAL_UINT8(0, WireProtocol::sendCommand(0x04, 1));
    TEST_ASSERT_EQUAL_UINT8(0x04, Wire.transmission_address);
    TEST_ASSERT_EQUAL_INT(1, Wire.transmissions);
    assert_written(bytes({1}));
}

void test_send_command_writes_data_after_the_command()
{
    uint8_t data[] = {10, 20, 30};
    WireProtocol::sendCommand(0x02, 1, data, 3);
    assert_written(bytes({1, 10, 20, 30}));
}

void test_send_command_with_one_data_byte()
{
    WireProtocol::sendCommand(0x01, 3, (uint8_t)5);
    assert_written(bytes({3, 5}));
}

void test_send_command_returns_the_transmission_error()
{
    Wire.end_transmission_result = 2; // address not acknowledged
    TEST_ASSERT_EQUAL_UINT8(2, WireProtocol::sendCommand(0x05, 1));
}

void test_send_float_writes_the_four_raw_bytes()
{
    TEST_ASSERT_EQUAL_UINT8(4, WireProtocol::sendFloat(-12.5f));
    assert_written(float_bytes(-12.5f));
}

void test_get_bool_reads_one_byte()
{
    Wire.answer = bytes({1});
    bool result = false;
    TEST_ASSERT_TRUE(WireProtocol::getBool(0x02, 2, &result));
    TEST_ASSERT_TRUE(result);
    TEST_ASSERT_EQUAL_UINT8(0x02, Wire.requested_address);
    assert_written(bytes({2}));
}

void test_get_bool_fails_without_answer()
{
    bool result = false;
    TEST_ASSERT_FALSE(WireProtocol::getBool(0x02, 2, &result));
}

void test_get_bool_fails_when_the_command_is_not_acknowledged()
{
    Wire.end_transmission_result = 2;
    Wire.answer = bytes({1});
    bool result = false;
    TEST_ASSERT_FALSE(WireProtocol::getBool(0x02, 2, &result));
    TEST_ASSERT_FALSE(result);
}

void test_get_byte_reads_one_byte()
{
    Wire.answer = bytes({42});
    uint8_t result = 0;
    TEST_ASSERT_TRUE(WireProtocol::getByte(0x04, 3, &result));
    TEST_ASSERT_EQUAL_UINT8(42, result);
}

void test_get_byte_fails_when_the_command_is_not_acknowledged()
{
    Wire.end_transmission_result = 3;
    Wire.answer = bytes({42});
    uint8_t result = 0;
    TEST_ASSERT_FALSE(WireProtocol::getByte(0x04, 3, &result));
}

void test_get_float_decodes_the_four_raw_bytes()
{
    Wire.answer = float_bytes(312.25f);
    float result = 0;
    TEST_ASSERT_TRUE(WireProtocol::getFloat(0x01, 2, &result));
    TEST_ASSERT_EQUAL_FLOAT(312.25f, result);
    assert_written(bytes({2}));
}

void test_get_float_fails_on_a_short_answer()
{
    Wire.answer = bytes({1, 2, 3});
    float result = 7;
    TEST_ASSERT_FALSE(WireProtocol::getFloat(0x01, 2, &result));
    TEST_ASSERT_EQUAL_FLOAT(7, result);
}

void test_ping_sends_254_and_expects_the_address_back()
{
    Wire.answer = bytes({0x03});
    TEST_ASSERT_TRUE(WireProtocol::ping(0x03));
    assert_written(bytes({WIREPROTOCOL_CMD_PING}));
    TEST_ASSERT_EQUAL_UINT8(254, WIREPROTOCOL_CMD_PING);
}

void test_ping_fails_when_another_address_answers()
{
    Wire.answer = bytes({0x02});
    TEST_ASSERT_FALSE(WireProtocol::ping(0x03));
}

void test_ping_fails_without_answer()
{
    TEST_ASSERT_FALSE(WireProtocol::ping(0x03));
}

int main()
{
    UNITY_BEGIN();
    RUN_TEST(test_send_command_writes_the_command_byte);
    RUN_TEST(test_send_command_writes_data_after_the_command);
    RUN_TEST(test_send_command_with_one_data_byte);
    RUN_TEST(test_send_command_returns_the_transmission_error);
    RUN_TEST(test_send_float_writes_the_four_raw_bytes);
    RUN_TEST(test_get_bool_reads_one_byte);
    RUN_TEST(test_get_bool_fails_without_answer);
    RUN_TEST(test_get_bool_fails_when_the_command_is_not_acknowledged);
    RUN_TEST(test_get_byte_reads_one_byte);
    RUN_TEST(test_get_byte_fails_when_the_command_is_not_acknowledged);
    RUN_TEST(test_get_float_decodes_the_four_raw_bytes);
    RUN_TEST(test_get_float_fails_on_a_short_answer);
    RUN_TEST(test_ping_sends_254_and_expects_the_address_back);
    RUN_TEST(test_ping_fails_when_another_address_answers);
    RUN_TEST(test_ping_fails_without_answer);
    return UNITY_END();
}

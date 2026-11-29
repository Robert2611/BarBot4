// The native fakes must format like the real Arduino core on the 32-bit ESP32,
// otherwise the transcript replay would expect wrong lines.
// Run from firmware/mainboard: pio test -e native
#include <unity.h>
#include <string>

#include "Arduino.h"

// compiled here, the native env builds no project sources for tests
#include "../../host/fakes/Arduino.cpp"

class Capture : public Print
{
public:
    std::string text;
    size_t write(uint8_t c) override
    {
        text += (char)c;
        return 1;
    }
};

static Capture out;

void setUp() { out.text.clear(); }
void tearDown() {}

void test_println_ends_with_cr_lf()
{
    out.println("ACK Draft");
    TEST_ASSERT_EQUAL_STRING("ACK Draft\r\n", out.text.c_str());
}

void test_decimal_numbers_keep_their_sign()
{
    out.print(-5);
    out.print(" ");
    out.print(-119L);
    out.print(" ");
    out.print(2147483647L);
    TEST_ASSERT_EQUAL_STRING("-5 -119 2147483647", out.text.c_str());
}

void test_unsigned_long_is_32_bit_unsigned()
{
    out.print(4294967295UL);
    TEST_ASSERT_EQUAL_STRING("4294967295", out.text.c_str());
}

void test_hex_is_32_bit_unsigned_upper_case()
{
    out.print(255, HEX);
    out.print(" ");
    out.print(-1L, HEX);
    TEST_ASSERT_EQUAL_STRING("FF FFFFFFFF", out.text.c_str());
}

void test_floats_print_like_arduino()
{
    out.print(1.5); // 2 decimals by default
    out.print(" ");
    // Arduino rounds by adding half a digit in double precision, so these
    // differ from printf("%.2f"), which gives 0.12 and 0.38
    out.print(0.125);
    out.print(" ");
    out.print(0.375);
    out.print(" ");
    out.print(-2.5, 0);
    TEST_ASSERT_EQUAL_STRING("1.50 0.13 0.37 -3", out.text.c_str());
}

void test_string_parses_a_version()
{
    String version("v4.7.0");
    TEST_ASSERT_TRUE(version.startsWith("v"));
    TEST_ASSERT_EQUAL_INT(2, version.indexOf('.'));
    TEST_ASSERT_EQUAL_INT(4, version.substring(1, 2).toInt());
    TEST_ASSERT_EQUAL_STRING("7.0", version.substring(3).c_str());
}

void test_millis_follows_the_fake_clock()
{
    unsigned long start = millis();
    fakeAdvanceMillis(301);
    delay(5);
    TEST_ASSERT_EQUAL_UINT32(306, millis() - start);
}

int main()
{
    UNITY_BEGIN();
    RUN_TEST(test_println_ends_with_cr_lf);
    RUN_TEST(test_decimal_numbers_keep_their_sign);
    RUN_TEST(test_unsigned_long_is_32_bit_unsigned);
    RUN_TEST(test_hex_is_32_bit_unsigned_upper_case);
    RUN_TEST(test_floats_print_like_arduino);
    RUN_TEST(test_string_parses_a_version);
    RUN_TEST(test_millis_follows_the_fake_clock);
    return UNITY_END();
}

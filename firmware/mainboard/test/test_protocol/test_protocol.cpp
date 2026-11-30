// Native tests for the line handling in Protocol.cpp (B-010).
// Run from firmware/mainboard: pio test -e native
#include <unity.h>
#include <string>


// The native env builds no project sources for tests (test_build_src = no,
// replay.cpp has its own main), so compile the code under test here.
#include "../../host/fakes/Arduino.cpp"
#include "../../src/Protocol.cpp" // also includes Protocol.h, which has no include guard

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

// Guard bytes on both sides of the Protocol object: a write past its
// message buffer changes them (or the members behind the buffer).
struct Guarded
{
    uint8_t before[64];
    Protocol protocol;
    uint8_t after[256];
    Guarded(Stream *stream) : protocol(stream)
    {
        memset(before, 0xA5, sizeof(before));
        memset(after, 0xA5, sizeof(after));
    }
    bool intact() const
    {
        for (uint8_t b : before)
            if (b != 0xA5) return false;
        for (uint8_t b : after)
            if (b != 0xA5) return false;
        return true;
    }
};

static FakeStream *stream;
static Guarded *guarded;

static bool start_ok(int, char **, long *result)
{
    *result = 7;
    return true;
}

static void feed(const std::string &text)
{
    stream->output.clear();
    stream->input = text;
    guarded->protocol.update();
}

void setUp()
{
    stream = new FakeStream();
    guarded = new Guarded(stream);
    guarded->protocol.addGetCommand("Ping", start_ok);
    guarded->protocol.setAcceptsCommand(true);
}

void tearDown()
{
    delete guarded;
    delete stream;
}

void test_a_normal_line_is_processed()
{
    feed("Ping\r");
    TEST_ASSERT_EQUAL_STRING("ACK Ping 7\r\n", stream->output.c_str());
}

void test_the_longest_line_that_fits_is_processed()
{
    // PROTOCOL_MAX_MSG_SIZE - 1 characters plus the terminating '\0'
    std::string line = "Ping " + std::string(PROTOCOL_MAX_MSG_SIZE - 1 - 5, '1');
    feed(line + "\r");
    TEST_ASSERT_EQUAL_STRING("ACK Ping 7\r\n", stream->output.c_str());
    TEST_ASSERT_TRUE(guarded->intact());
}

void test_a_line_one_too_long_is_refused()
{
    std::string line = "Ping " + std::string(PROTOCOL_MAX_MSG_SIZE - 5, '1');
    feed(line + "\r");
    TEST_ASSERT_EQUAL_STRING("NAK Ping\r\n", stream->output.c_str());
    TEST_ASSERT_TRUE(guarded->intact());
}

void test_an_over_long_line_does_not_write_past_the_buffer()
{
    feed("Ping " + std::string(200, '1') + "\r");
    TEST_ASSERT_TRUE(guarded->intact());
    TEST_ASSERT_EQUAL_STRING("NAK Ping\r\n", stream->output.c_str());
}

void test_noise_without_line_end_does_not_write_past_the_buffer()
{
    feed(std::string(500, 'x'));
    TEST_ASSERT_TRUE(guarded->intact());
    TEST_ASSERT_EQUAL_STRING("", stream->output.c_str());
}

void test_the_line_after_an_over_long_line_is_processed()
{
    feed(std::string(500, 'x') + "\rPing\r");
    TEST_ASSERT_TRUE(guarded->intact());
    std::string expected = "NAK " + std::string(PROTOCOL_MAX_MSG_SIZE - 1, 'x') + "\r\nACK Ping 7\r\n";
    TEST_ASSERT_EQUAL_STRING(expected.c_str(), stream->output.c_str());
}

void test_an_over_long_line_split_across_updates_is_refused_once()
{
    feed("Ping " + std::string(100, '1'));
    feed(std::string(100, '1'));
    TEST_ASSERT_EQUAL_STRING("", stream->output.c_str());
    feed("1\rPing\r");
    TEST_ASSERT_EQUAL_STRING("NAK Ping\r\nACK Ping 7\r\n", stream->output.c_str());
    TEST_ASSERT_TRUE(guarded->intact());
}

void test_backspace_does_not_shorten_an_over_long_line()
{
    // the line was cut off, so taking characters back can't make it valid
    feed("Ping " + std::string(PROTOCOL_MAX_MSG_SIZE, '1') + std::string(PROTOCOL_MAX_MSG_SIZE, '\b') + "\r");
    TEST_ASSERT_EQUAL_STRING("NAK Ping\r\n", stream->output.c_str());
}

void test_an_over_long_line_is_ignored_while_commands_are_not_accepted()
{
    guarded->protocol.setAcceptsCommand(false);
    feed("Ping " + std::string(200, '1') + "\r");
    TEST_ASSERT_EQUAL_STRING("", stream->output.c_str());
    TEST_ASSERT_TRUE(guarded->intact());
}

int main(int, char **)
{
    UNITY_BEGIN();
    RUN_TEST(test_a_normal_line_is_processed);
    RUN_TEST(test_the_longest_line_that_fits_is_processed);
    RUN_TEST(test_a_line_one_too_long_is_refused);
    RUN_TEST(test_an_over_long_line_does_not_write_past_the_buffer);
    RUN_TEST(test_noise_without_line_end_does_not_write_past_the_buffer);
    RUN_TEST(test_the_line_after_an_over_long_line_is_processed);
    RUN_TEST(test_an_over_long_line_split_across_updates_is_refused_once);
    RUN_TEST(test_backspace_does_not_shorten_an_over_long_line);
    RUN_TEST(test_an_over_long_line_is_ignored_while_commands_are_not_accepted);
    return UNITY_END();
}

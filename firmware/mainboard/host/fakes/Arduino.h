// Minimal Arduino API for native (host) builds of mainboard code.
// Only what Protocol.cpp, ProtocolCommands.cpp, the shared headers and
// WireProtocol use. Time is a fake clock that the test advances.
#ifndef FAKE_ARDUINO_H
#define FAKE_ARDUINO_H

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <utility>

typedef uint8_t byte;

#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT 0
#define HEX 16
#define DEC 10

unsigned long millis();
void delay(unsigned long ms);
void yield();
void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t value);
int digitalRead(uint8_t pin);

// ESP32 LEDC (PWM)
double ledcSetup(uint8_t channel, double freq, uint8_t resolution_bits);
void ledcAttachPin(uint8_t pin, uint8_t channel);
void ledcWrite(uint8_t channel, uint32_t duty);

#define bitWrite(value, bit, bitvalue) ((bitvalue) ? ((value) |= (1UL << (bit))) : ((value) &= ~(1UL << (bit))))

// fake clock control for tests
void fakeAdvanceMillis(unsigned long ms);
// fake pins for tests: what digitalRead() returns, the last LEDC duty
void fakeSetPinInput(uint8_t pin, int value);
uint32_t fakeLedcDuty(uint8_t channel);

template <class T> inline T min(T a, T b) { return b < a ? b : a; }
template <class T> inline T max(T a, T b) { return a < b ? b : a; }

class String
{
public:
    String() {}
    String(const char *s) : s_(s ? s : "") {}
    String(const std::string &s) : s_(s) {}
    bool startsWith(const String &prefix) const { return s_.compare(0, prefix.s_.size(), prefix.s_) == 0; }
    int indexOf(char c) const
    {
        size_t i = s_.find(c);
        return i == std::string::npos ? -1 : (int)i;
    }
    String substring(unsigned int from) const { return from >= s_.size() ? String() : String(s_.substr(from)); }
    String substring(unsigned int from, unsigned int to) const
    {
        if (from > to) std::swap(from, to);
        if (from >= s_.size()) return String();
        return String(s_.substr(from, to - from));
    }
    long toInt() const { return atol(s_.c_str()); }
    void toCharArray(char *buf, unsigned int size) const
    {
        if (size == 0) return;
        strncpy(buf, s_.c_str(), size - 1);
        buf[size - 1] = '\0';
    }
    const char *c_str() const { return s_.c_str(); }

private:
    std::string s_;
};

class Print
{
public:
    virtual ~Print() {}
    virtual size_t write(uint8_t c) = 0;
    size_t write(const char *s)
    {
        size_t n = 0;
        while (*s) n += write((uint8_t)*s++);
        return n;
    }
    size_t print(const char *s) { return write(s); }
    size_t print(const String &s) { return write(s.c_str()); }
    size_t print(char c) { return write((uint8_t)c); }
    size_t print(int v, int base = DEC) { return print((long)v, base); }
    size_t print(unsigned int v, int base = DEC) { return print((unsigned long)v, base); }
    // long is 32 bits on the ESP32: only decimal has a sign, other bases
    // print the value as an unsigned 32-bit number
    size_t print(long v, int base = DEC)
    {
        if (base != DEC) return printUnsigned((uint32_t)v, base);
        char buf[16];
        snprintf(buf, sizeof(buf), "%ld", (long)(int32_t)v);
        return write(buf);
    }
    size_t print(unsigned long v, int base = DEC) { return printUnsigned((uint32_t)v, base); }
    // Print::printFloat of the Arduino core: 2 decimals by default, rounds
    // by adding half of the last digit
    size_t print(double number, int digits = 2)
    {
        if (std::isnan(number)) return print("nan");
        if (std::isinf(number)) return print("inf");
        if (number > 4294967040.0 || number < -4294967040.0) return print("ovf");
        size_t n = 0;
        if (number < 0.0)
        {
            n += print('-');
            number = -number;
        }
        double rounding = 0.5;
        for (int i = 0; i < digits; ++i) rounding /= 10.0;
        number += rounding;
        unsigned long int_part = (unsigned long)number;
        double remainder = number - (double)int_part;
        n += print(int_part);
        if (digits > 0) n += print(".");
        while (digits-- > 0)
        {
            remainder *= 10.0;
            int to_print = int(remainder);
            n += print(to_print);
            remainder -= to_print;
        }
        return n;
    }
    size_t println() { return write("\r\n"); }
    template <class T> size_t println(T v) { size_t n = print(v); return n + println(); }
    template <class T> size_t println(T v, int base) { size_t n = print(v, base); return n + println(); }

private:
    size_t printUnsigned(uint32_t v, int base)
    {
        char buf[16];
        snprintf(buf, sizeof(buf), base == HEX ? "%X" : "%u", (unsigned int)v);
        return write(buf);
    }
};

class Stream : public Print
{
public:
    virtual int available() = 0;
    virtual int read() = 0;
    size_t readBytes(uint8_t *buffer, size_t length)
    {
        size_t n = 0;
        while (n < length && available()) buffer[n++] = (uint8_t)read();
        return n;
    }
};

// Serial is the debug output; native builds discard it
class HardwareSerial : public Stream
{
public:
    void begin(unsigned long) {}
    size_t write(uint8_t) override { return 1; }
    int available() override { return 0; }
    int read() override { return -1; }
};
extern HardwareSerial Serial;

#endif

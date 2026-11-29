// Minimal Arduino API for native (host) builds of mainboard code.
// Only what Protocol.cpp, ProtocolCommands.cpp, the shared headers and
// WireProtocol use. Time is a fake clock that the test advances.
#ifndef FAKE_ARDUINO_H
#define FAKE_ARDUINO_H

#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>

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

// fake clock control for tests
void fakeAdvanceMillis(unsigned long ms);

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
    size_t print(long v, int base = DEC) { return printNumber(v, base); }
    size_t print(unsigned long v, int base = DEC) { return printNumber((long long)v, base); }
    size_t print(double v) { return write(std::to_string(v).c_str()); }
    size_t println() { return write("\r\n"); }
    template <class T> size_t println(T v) { size_t n = print(v); return n + println(); }
    template <class T> size_t println(T v, int base) { size_t n = print(v, base); return n + println(); }

private:
    size_t printNumber(long long v, int base)
    {
        char buf[72];
        if (base == HEX) snprintf(buf, sizeof(buf), "%llX", (unsigned long long)v);
        else snprintf(buf, sizeof(buf), "%lld", v);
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

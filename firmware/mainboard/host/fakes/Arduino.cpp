#include "Arduino.h"
#include "Wire.h"

static unsigned long fake_millis = 0;

unsigned long millis() { return fake_millis; }
void fakeAdvanceMillis(unsigned long ms) { fake_millis += ms; }
void delay(unsigned long ms) { fake_millis += ms; }
void yield() {}
void pinMode(uint8_t, uint8_t) {}
void digitalWrite(uint8_t, uint8_t) {}

HardwareSerial Serial;
TwoWire Wire;

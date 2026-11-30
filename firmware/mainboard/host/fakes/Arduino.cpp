#include "Arduino.h"
#include "Wire.h"

static unsigned long fake_millis = 0;

unsigned long millis() { return fake_millis; }
void fakeAdvanceMillis(unsigned long ms) { fake_millis += ms; }
void delay(unsigned long ms) { fake_millis += ms; }
void yield() {}
void pinMode(uint8_t, uint8_t) {}
void digitalWrite(uint8_t, uint8_t) {}

static int fake_pin_inputs[256];
static uint32_t fake_ledc_duty[16];
int digitalRead(uint8_t pin) { return fake_pin_inputs[pin]; }
void fakeSetPinInput(uint8_t pin, int value) { fake_pin_inputs[pin] = value; }
double ledcSetup(uint8_t, double freq, uint8_t) { return freq; }
void ledcAttachPin(uint8_t, uint8_t) {}
void ledcWrite(uint8_t channel, uint32_t duty) { fake_ledc_duty[channel % 16] = duty; }
uint32_t fakeLedcDuty(uint8_t channel) { return fake_ledc_duty[channel % 16]; }

HardwareSerial Serial;
TwoWire Wire;

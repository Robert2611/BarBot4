#ifndef LED_CONTROLLER_H
#define LED_CONTROLLER_H

#include "Configuration.h"
#include "Shared.h"
#include "NeoPixelBus.h"

// the modes (enum LEDType) come from the protocol spec, via Shared.h

#define BREATHING_PERIOD_MS 4000
#define BREATHING_HUE_PERIOD_MS 60000
#define RAINBOW_SLOW_PERIOD_MS 15000
// a dark pixel lights up with a chance of 1 in this, every frame
#define TWINKLE_CHANCE 120
// COLOR_PULSE and ERROR_PULSE: one pulse takes this long
#define COLOR_PULSE_PERIOD_MS 1500
#define ERROR_PULSE_PERIOD_MS 800
// PROGRESS: the pixel at the end of the bar pulses with this period
#define PROGRESS_PULSE_PERIOD_MS 1000

class LEDController
{
public:
    LEDController();
    void begin();
    void update(bool force = false);
    void setType(int type);
    void setCurrentPosition(float position_in_mm);
    void setTargetPosition(float position_in_mm);
    // the colour of COLOR_DRAFT, PROGRESS and COLOR_PULSE (B-056)
    void setColor(byte red, byte green, byte blue);
    // percent of the drink done, shown by PROGRESS
    void setProgress(int percent);

private:
    NeoPixelBus<NeoGrbFeature, Neo800KbpsMethod> *stripe;
    int platform_position;
    int draft_position;
    int data_pin;
    int type;
    RgbColor color;
    int progress;
    // the colour, at brightness 0..1
    RgbColor dimmed(float brightness);
    // 0..1 and back, once per period, smooth at both ends
    float pulse(unsigned long now, unsigned long period_ms);
    // pixels near the target position pulse in a colour, the rest shows background
    void showPulseAtTarget(RgbColor pulse_color, RgbColor background, unsigned long now, unsigned long period_ms);
    unsigned long last_change;
    int frame;
    unsigned long frame_start_millis;
    byte twinkle_level[LED_STRIPE_PIXELS];
    byte twinkle_hue[LED_STRIPE_PIXELS];
};

#endif
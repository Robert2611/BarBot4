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

class LEDController
{
public:
    LEDController();
    void begin();
    void update(bool force = false);
    void setType(int type);
    void setCurrentPosition(float position_in_mm);
    void setTargetPosition(float position_in_mm);

private:
    NeoPixelBus<NeoGrbFeature, Neo800KbpsMethod> *stripe;
    int platform_position;
    int draft_position;
    int data_pin;
    int type;
    unsigned long last_change;
    int frame;
    unsigned long frame_start_millis;
    byte twinkle_level[LED_STRIPE_PIXELS];
    byte twinkle_hue[LED_STRIPE_PIXELS];
};

#endif
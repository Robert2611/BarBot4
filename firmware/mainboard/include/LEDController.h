#ifndef LED_CONTROLLER_H
#define LED_CONTROLLER_H

#include "Configuration.h"
#include "Shared.h"
#include "NeoPixelBus.h"

// the modes (enum LEDType) come from the protocol spec, via Shared.h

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
};

#endif
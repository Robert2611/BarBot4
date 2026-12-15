#ifndef FAKE_NEO_PIXEL_BUS_H
#define FAKE_NEO_PIXEL_BUS_H
#include <stdint.h>
class NeoGrbFeature;
class Neo800KbpsMethod;
template <class T_COLOR_FEATURE, class T_METHOD> class NeoPixelBus;
// LEDController keeps a colour as a member
struct RgbColor
{
    RgbColor() : R(0), G(0), B(0) {}
    RgbColor(uint8_t r, uint8_t g, uint8_t b) : R(r), G(g), B(b) {}
    uint8_t R, G, B;
};
#endif

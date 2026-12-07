#ifndef BAR_BOT_SHARED_H
#define BAR_BOT_SHARED_H
#include "Arduino.h"
#include "Wire.h"
#include "Version.h"

// addresses, I2C command bytes, LED modes and the version encoding come from
// the protocol spec (protocol/protocol.yaml)
#include "ProtocolSpec.h"

// fastled also declares a RGB type
typedef struct
{
    uint8_t r;
    uint8_t g;
    uint8_t b;
} RGB_t;

inline RGB_t HEXStringToRGB(String HEXString)
{
    String str = "";
    if (HEXString.startsWith("#"))
        str = HEXString.substring(1);
    else
        str = HEXString;
    char charString[6 + 1];
    str.toCharArray(charString, sizeof(charString));
    unsigned long rgb = strtol(charString, NULL, 16);
    return {(byte)(rgb >> 16), (byte)(rgb >> 8 & 0xFF), (byte)(rgb & 0xFF)};
}

inline void printColor(RGB_t color)
{
    Serial.print("color: r");
    Serial.print(color.r, HEX);
    Serial.print(" g");
    Serial.print(color.g, HEX);
    Serial.print(" b");
    Serial.println(color.b, HEX);
}

//Expected format: 'v[major].[minor].[patch]'
inline long firmwareVersionToLong(String versionString)
{
    // it must start with a 'v'
    if(!versionString.startsWith("v"))
        return 0;
    int indexFirstDot = versionString.indexOf('.');
    if(1 >= indexFirstDot)
        return 0;
    //skip the v
    int major = versionString.substring(1, indexFirstDot).toInt();
    versionString = versionString.substring(indexFirstDot + 1);
    int indexSecondDot = versionString.indexOf('.');
    if(0 >= indexSecondDot)
        return 0;
    int minor = versionString.substring(0, indexSecondDot).toInt();
    int patch = versionString.substring(indexSecondDot + 1).toInt();

    return (long)major * FIRMWARE_VERSION_MAJOR_FACTOR + minor * FIRMWARE_VERSION_MINOR_FACTOR + patch;
}

#endif
// Fake TwoWire for native builds: records every byte written and returns
// scripted answers to requestFrom(), so WireProtocol can be tested.
#ifndef FAKE_WIRE_H
#define FAKE_WIRE_H

#include "Arduino.h"
#include <functional>
#include <vector>

class TwoWire : public Stream
{
public:
    void begin() {}
    void beginTransmission(uint8_t address)
    {
        transmission_address = address;
        transmissions++;
        transmission_start = written.size();
    }
    using Print::write;
    size_t write(uint8_t c) override
    {
        written.push_back(c);
        return 1;
    }
    size_t write(const uint8_t *data, size_t length)
    {
        for (size_t i = 0; i < length; i++) write(data[i]);
        return length;
    }
    uint8_t endTransmission()
    {
        std::vector<uint8_t> bytes(written.begin() + transmission_start, written.end());
        if (on_transmission)
            return on_transmission(transmission_address, bytes);
        return end_transmission_result;
    }
    uint8_t requestFrom(int address, int quantity)
    {
        requested_address = (uint8_t)address;
        if (on_request)
            answer = on_request((uint8_t)address);
        size_t n = (size_t)quantity < answer.size() ? (size_t)quantity : answer.size();
        rx.assign(answer.begin(), answer.begin() + n);
        return (uint8_t)n;
    }
    int available() override { return (int)rx.size(); }
    int read() override
    {
        if (rx.empty()) return -1;
        uint8_t c = rx.front();
        rx.erase(rx.begin());
        return c;
    }

    // test hooks
    void reset()
    {
        written.clear();
        answer.clear();
        rx.clear();
        end_transmission_result = 0;
        transmission_address = requested_address = 0;
        transmissions = 0;
        transmission_start = 0;
        on_transmission = nullptr;
        on_request = nullptr;
    }
    std::vector<uint8_t> written;   // bytes written since reset()
    std::vector<uint8_t> answer;    // bytes the next requestFrom() can return
    uint8_t end_transmission_result = 0;
    uint8_t transmission_address = 0;
    uint8_t requested_address = 0;
    int transmissions = 0;
    // optional simulated boards: on_transmission gets each finished
    // transmission and returns the endTransmission() result, on_request
    // gives the answer to a requestFrom()
    std::function<uint8_t(uint8_t address, const std::vector<uint8_t> &bytes)> on_transmission;
    std::function<std::vector<uint8_t>(uint8_t address)> on_request;

private:
    std::vector<uint8_t> rx;
    size_t transmission_start = 0;
};
extern TwoWire Wire;

#endif

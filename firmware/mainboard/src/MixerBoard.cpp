#include "MixerBoard.h"

MixerBoard::MixerBoard()
{
}

bool MixerBoard::IsMixing(bool *is_mixing)
{
    bool last_result = false;
    bool has_last_result = false;
    for (int i = 0; i < MIXER_SEND_RETRIES; i++)
    {
        bool result;
        if (WireProtocol::getBool(MIXER_BOARD_ADDRESS, MIXER_CMD_GET_IS_MIXING, &result))
        {
            // wait for two equal results in a row to be sure
            if (has_last_result && last_result == result)
            {
                *is_mixing = result;
                return true;
            }
            last_result = result;
            has_last_result = true;
        }
    }
    return false;
}

bool MixerBoard::StartMixing(byte seconds)
{
    for (int i = 0; i < MIXER_SEND_RETRIES; i++)
    {
        // was it transmitted successfuly?
        if (WireProtocol::sendCommand(MIXER_BOARD_ADDRESS, MIXER_CMD_START_MIXING, seconds) == 0)
            return true;
    }
    return false;
}

bool MixerBoard::Wassuccessful(bool *successful)
{
    for (int i = 0; i < MIXER_SEND_RETRIES; i++)
    {
        if (WireProtocol::getBool(MIXER_BOARD_ADDRESS, MIXER_CMD_GET_SUCCESSFUL, successful))
            return true;
    }
    return false;
}
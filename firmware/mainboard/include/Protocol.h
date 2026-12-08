#include "Arduino.h"
#include "ProtocolSpec.h"

#define PROTOCOL_MAX_MSG_SIZE 60
#define PROTOCOL_LINK_TIME 300
#define PROTOCOL_PARAMETER_BUFFER_SIZE 32

enum class CommandType_t
{
    Set,
    Do,
    Get,
};

enum class CommandStatus_t
{
    Running,
    Done,
    Error
};

typedef bool (*CommandStart_t)(int param_c, char **param_v, long *result);
// takes raw bytes the Pi sends for a running command (UpdateFirmware)
typedef void (*RawReceive_t)(const uint8_t *data, size_t length);
typedef CommandStatus_t (*CommandUpdate_t)(int *error_code, long *parameter);
struct Command_t
{
    const char *name;
    CommandStart_t command_start;
    CommandUpdate_t command_update;
    CommandType_t type;
    Command_t *next;
};

class Protocol
{
public:
    Protocol(Stream *str);
    void update();
    void addCommand(Command_t *command);
    void addSetCommand(const char *name, CommandStart_t command_start);
    void addGetCommand(const char *name, CommandStart_t command_start);
    void addDoCommand(const char *name, CommandStart_t command_start, CommandUpdate_t command_update);
    bool acceptsCommands();
    void setAcceptsCommand(bool accept);
    bool abortRequested();
    // Raw data mode (UpdateFirmware, B-038): every byte that arrives goes to
    // receiver instead of being read as a line; a \n right after the line
    // that started it is dropped. endRawData() goes back to lines, after
    // dropping whatever still arrives until discard_ms pass without a byte.
    void startRawData(RawReceive_t receiver);
    void endRawData(unsigned long discard_ms);
    // ACK <command> <value> while the command runs, e.g. the bytes received
    void sendProgress(const char *command, long value);
    // whether a command line was handled since startup
    bool commandReceived();

private:
    Stream *stream;
    uint8_t msg[PROTOCOL_MAX_MSG_SIZE];
    uint8_t *msg_ptr;
    bool msg_overflow = false;
    Command_t *first_command;
    bool abort;
    void process();
    void refuseOverlongLine();
    void sendNAK(const char *command);
    void sendACK(const char *command);
    void sendDone(const char *command);
    void sendResult(const char *command, long value);
    void sendError(const char *command, int error_code, long parameter);
    void sendLink();
    void receiveRawData();
    RawReceive_t raw_receiver = nullptr;
    bool drop_newline = false;
    bool discarding = false;
    unsigned long discard_ms = 0;
    unsigned long last_discarded_millis = 0;
    bool command_received = false;
    void onCommand(const char *command, int param_c, char **param_v);
    Command_t *running_command;
    unsigned long last_send_millis;
    bool accepts_commands = false;
};

#include "Protocol.h"

Protocol::Protocol(Stream *str)
{
    stream = str;
    abort = false;
    // init the msg ptr
    msg_ptr = msg;
    last_send_millis = millis();
    sendLink();
}

void Protocol::update()
{
    // raw data for the running command, taken before its status is checked
    receiveRawData();
    //a long running command is being executed
    if (running_command != 0)
    {
        int error_code = 0;
        long parameter = 0;
        //check if command is done or has an error. If so, notify master and stop the command
        switch (running_command->command_update(&error_code, &parameter))
        {
        case CommandStatus_t::Done:
            sendDone(running_command->name);
            running_command = 0;
            break;
        case CommandStatus_t::Error:
            sendError(running_command->name, error_code, parameter);
            running_command = 0;
            break;
        case CommandStatus_t::Running:
            //nothing to do here
            break;
        }
    }
    if (running_command == 0)
    {
        // reset the abort flag
        abort = false;
    }
    //handle incomming characters (none while raw data goes to a receiver)
    while (raw_receiver == nullptr && !discarding && stream->available())
    {
        char c = stream->read();
        switch (c)
        {
        case '.':
        case '\r':
            // terminate the msg and reset the msg ptr. then send
            // it to the handler for processing.
            *msg_ptr = '\0';
            if (msg_overflow)
                refuseOverlongLine();
            else
                process();
            msg_ptr = msg;
            msg_overflow = false;
            break;

        case '\n':
            // ignore newline characters. they usually come in pairs
            // with the \r characters we use for newline detection.
            break;

        case '\b':
            // backspace (an over-long line stays refused, it was cut off)
            if (msg_ptr > msg && !msg_overflow)
            {
                msg_ptr--;
            }
            break;

        default:
            // normal character entered. add it to the buffer, keeping
            // room for the terminating '\0'. The rest of an over-long
            // line is dropped and the line refused at its end.
            if (msg_ptr < msg + PROTOCOL_MAX_MSG_SIZE - 1)
                *msg_ptr++ = c;
            else
                msg_overflow = true;
            break;
        }
    }

    if (millis() > last_send_millis + PROTOCOL_LINK_TIME)
        sendLink();
}

void Protocol::process()
{
    char *input = (char *)msg;
    uint8_t param_c = 0;
    char *param_v[PROTOCOL_PARAMETER_BUFFER_SIZE];
    char *command;

    //fflush(stdout);

    command = strtok(input, " ");
    if (command == NULL)
        return;
    bool stop = false;
    do
    {
        param_v[param_c] = strtok(NULL, " ");
        if (param_v[param_c] != NULL)
        {
            param_c++;
        }
        else
        {
            stop = true;
        }
    } while ((param_c < PROTOCOL_PARAMETER_BUFFER_SIZE) && !stop);
    //only process the actual command if flag is set...
    if (accepts_commands)
    {
        //.. and no command is running
        if (running_command == 0)
        {
            onCommand(command, param_c, param_v);
        }
        // some command is running and abort was requested
        else if (strcmp(command, PROTOCOL_CMD_ABORT) == 0)
        {
            abort = true;
        }
    }
}

void Protocol::refuseOverlongLine()
{
    // answer like a command that failed to start, with what fitted of its
    // name, so the Pi isn't left waiting. Ignored where process() would
    // ignore it: before startup and while a command runs.
    if (!accepts_commands || running_command != 0)
        return;
    char *command = strtok((char *)msg, " ");
    if (command != NULL)
        sendNAK(command);
}

void Protocol::onCommand(const char *command, int param_c, char **param_v)
{
    command_received = true;
    Command_t *cmd = first_command;
    //find command with the right name
    while (cmd != 0)
    {
        if (!strcmp(command, cmd->name))
        {
            long result;
            //start command using the passed function
            bool success = true;
            if(cmd->command_start != nullptr)
                success = cmd->command_start(param_c, param_v, &result);
            //start command ran sucessfully
            if (success)
            {
                switch (cmd->type)
                {
                case CommandType_t::Get:
                    sendResult(cmd->name, result);
                    return;
                case CommandType_t::Set:
                    sendACK(command);
                    return;
                case CommandType_t::Do:
                    sendACK(command);
                    //tell main loop that it has to look for stop condition
                    if (cmd->command_update != 0)
                        running_command = cmd;
                    return;
                default:
                    return;
                }
            }
            //some problem in the command start
            else
            {
                sendNAK(command);
                return;
            }
        }
        cmd = cmd->next;
    }
    //not a valid command
    sendNAK(command);
}

void Protocol::addCommand(Command_t *command)
{
    if (first_command == 0)
    {
        first_command = command;
    }
    else
    {
        Command_t *cmd = first_command;
        while (cmd->next != 0)
        {
            cmd = cmd->next;
        }
        cmd->next = command;
    }
}

void Protocol::addSetCommand(const char *_name, CommandStart_t _command_start)
{
    Command_t *cmd = new Command_t();
    cmd->name = _name;
    cmd->command_start = _command_start;
    cmd->type = CommandType_t::Set;
    addCommand(cmd);
}

void Protocol::addGetCommand(const char *_name, CommandStart_t _command_start)
{
    Command_t *cmd = new Command_t();
    cmd->name = _name;
    cmd->command_start = _command_start;
    cmd->type = CommandType_t::Get;
    addCommand(cmd);
}

void Protocol::addDoCommand(const char *_name, CommandStart_t _command_start, CommandUpdate_t _command_update)
{
    Command_t *cmd = new Command_t();
    cmd->name = _name;
    cmd->command_start = _command_start;
    cmd->command_update = _command_update;
    cmd->type = CommandType_t::Do;
    addCommand(cmd);
}

//Communication

void Protocol::sendNAK(const char *command)
{
    stream->print("NAK ");
    stream->println(command);
    last_send_millis = millis();
}

void Protocol::sendACK(const char *command)
{
    stream->print("ACK ");
    stream->println(command);
    last_send_millis = millis();
    last_send_millis = millis();
}

void Protocol::sendDone(const char *command)
{
    stream->print("DONE ");
    stream->println(command);
    last_send_millis = millis();
}

void Protocol::sendResult(const char *command, long value)
{
    stream->print("ACK ");
    stream->print(command);
    stream->print(" ");
    stream->println(value);
    last_send_millis = millis();
}

void Protocol::sendError(const char *command, int error_code, long parameter = 0)
{
    stream->print("ERROR ");
    stream->print(command);
    stream->print(" ");
    stream->print(error_code);
    stream->print(" ");
    stream->println(parameter);
    last_send_millis = millis();
}

void Protocol::sendLink()
{
    stream->print("STATUS ");
    if (running_command != 0)
        stream->println(running_command->name);
    else
        stream->println("IDLE");
    last_send_millis = millis();
}

void Protocol::receiveRawData()
{
    if (discarding)
    {
        while (stream->available())
        {
            stream->read();
            last_discarded_millis = millis();
        }
        if (millis() - last_discarded_millis > discard_ms)
            discarding = false;
        return;
    }
    uint8_t buffer[64];
    while (raw_receiver != nullptr && stream->available())
    {
        size_t length = 0;
        while (length < sizeof(buffer) && stream->available())
        {
            int c = stream->read();
            if (c < 0)
                break;
            if (drop_newline)
            {
                drop_newline = false;
                if (c == '\n')
                    continue;
            }
            buffer[length++] = (uint8_t)c;
        }
        if (length > 0)
            raw_receiver(buffer, length);
    }
}

void Protocol::startRawData(RawReceive_t receiver)
{
    raw_receiver = receiver;
    // the line that started it ended with \r, a \n may follow
    drop_newline = true;
    discarding = false;
}

void Protocol::endRawData(unsigned long _discard_ms)
{
    raw_receiver = nullptr;
    drop_newline = false;
    discard_ms = _discard_ms;
    discarding = _discard_ms > 0;
    last_discarded_millis = millis();
}

void Protocol::sendProgress(const char *command, long value)
{
    sendResult(command, value);
}

bool Protocol::commandReceived()
{
    return command_received;
}

void Protocol::setAcceptsCommand(bool accept)
{
    accepts_commands = accept;
}

bool Protocol::acceptsCommands()
{
    return accepts_commands;
}

bool Protocol::abortRequested()
{
    return abort;
}
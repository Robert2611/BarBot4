#ifndef PROTOCOL_COMMANDS_H
#define PROTOCOL_COMMANDS_H

// Register every Pi command with the protocol (see addCommands() in ProtocolCommands.cpp)
void addCommands();
// One protocol step of the Bluetooth task: accept commands once started,
// handle incoming lines and forward ABORT to the state machine
void updateProtocol();

#endif

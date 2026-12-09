# Protocol transcripts (Pi ↔ mainboard)

These files pin the wire protocol between the Raspberry Pi and the mainboard
exactly as the firmware at tag **v4.6.0** speaks it. Both sides are tested
against them:

- **Python** (`raspberry/barbot/test/protocol/`): the recorded mainboard lines
  are fed to the real `Mainboard` class (line level) and to
  `MainboardConnectionBluetooth` with a fake socket (byte level). The tests
  check the exact lines the Pi sends and the `CommunicationResult` it returns.
- **Firmware** (`firmware/mainboard/host/replay/`): the same requests are fed
  to `Protocol.cpp` and the command table (`ProtocolCommands.cpp`), built
  natively with stubbed hardware. The firmware must answer with exactly the
  recorded lines.

- **Real board** (`raspberry/barbot/test/hardware/`, run by hand): the Pi
  lines are sent to a connected mainboard, which must answer as recorded,
  apart from heartbeat counts and machine dependent numbers. Cases that need
  liquid or a hardware fault are left out.

If both sides pass, a new Pi app still works with a mainboard running v4.6.0,
and new mainboard firmware still works with the current Pi app.

**Rule:** only change a transcript when the protocol is changed on purpose, never
to make a refactor pass. A refactor that needs a transcript change is a protocol
change.

## Format

Each file is a list of cases:

```yaml
- name: draft_success              # unique across all files
  description: Why this case exists
  firmware:                        # how the firmware replay's stubs behave
    started: true                  # false: homing not finished, commands are ignored
    outcome: done                  # Do commands: done, or {error: <code>, param: <n>}
    value: 123                     # Get commands: the value returned
    legacy: true                   # the board runs older firmware, not v4.6.0
    update_begin_fails: true       # UpdateFirmware: the board can't start writing an image
  exchange:                        # every line on the wire, in order
    - pi: Draft 0 50               # sent by the Pi, followed by "\r\n"
    - board: ACK Draft             # sent by the mainboard, followed by "\r\n"
    - board: STATUS Draft          # heartbeat, at most every 300 ms of silence
    - board: DONE Draft
  python:                          # optional: what the Python side does (B-015)
    call: [do, Draft, 0, 50]       # Mainboard method and arguments (do, set, get, connect, update_firmware)
    abort_at: 3                    # optional: index of the `pi: ABORT` step sent by send_abort()
    result: {error: NONE, return_parameters: []}
    firmware_version: v99.99.99    # connect only: Mainboard.firmware_version afterwards
```

- `boundaries.yaml` is generated from `protocol/protocol.yaml` by
  `protocol/generate.py`: for every parameter limit one case just inside
  (`boundary: accepted`) and one just outside (`boundary: rejected`, the Pi
  tries three times), and for every command one parameter too many and one too
  few: refused (`boundary: rejected`) where the firmware checks the count;
  Home, which doesn't, ignores an extra one. Don't edit it; change the spec and
  regenerate.
- `pi_raw` instead of `pi` gives the exact bytes sent, including the line
  ending. It is used for firmware parsing cases the Pi never produces itself.
  Cases without `python` are firmware-only. Cases with `legacy: true` describe
  older firmware and are only replayed on the Pi side.
- `pi_data` is raw data the Pi sends without a line ending: the firmware image
  after `UpdateFirmware <size>` was acknowledged (`firmware_update.yaml`,
  B-038). The board acknowledges every `chunk_size` bytes and the last byte
  with `ACK UpdateFirmware <bytes received>`. For `update_firmware` the
  `call` gives the image as text. An `ERROR UpdateFirmware 43` (timeout) case
  is firmware-only, because the Pi always sends the whole image. These cases
  newer than v4.6.0 are not run on the real board, which would write its
  other firmware slot.
- Command names and error codes (33 and up) are the ones in
  `protocol/protocol.yaml`, which v4.6.0 used
  in `main.cpp` and `StateMachine.h`.

## Notes on v4.6.0 behaviour

- Release v4.6.0 reports `GetFirmwareVersion` as `999999` (`v99.99.99`),
  because the release build did not stamp `Version.h` (fixed for later releases
  in B-002).
- `.` ends a line just like `\r`, so a number such as `200.5` is split.
- Non-numeric parameters are parsed with `atoi`, so `abc` counts as `0`.
- While a Do command runs, every line except `ABORT` is ignored without an
  answer. Before homing has finished, every line is ignored. The heartbeat
  (`STATUS IDLE` or `STATUS <running command>`) is sent in both cases.
- `ABORT` while no command runs is answered with `NAK ABORT`.
- Lines of 60 characters or more overflow the v4.6.0 firmware buffer, so they
  are not part of the transcripts. Since B-010, the firmware answers such a
  line with `NAK <first word>` (or ignores it where it ignores every line) and
  keeps working. `firmware/mainboard/test/test_protocol` covers this.

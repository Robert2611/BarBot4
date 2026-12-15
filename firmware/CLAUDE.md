# Firmware

C++ with the Arduino framework, built with PlatformIO. Each board is a separate
PlatformIO project with its own `platformio.ini`. They all pull in
`firmware/shared/` via `build_flags = -I../shared/` and `lib_extra_dirs = ../shared/`.

| Folder | MCU | I2C address | Role |
|---|---|---|---|
| `mainboard/` | ESP32 (`esp32dev`) | I2C master | Bluetooth link to the Pi, platform stepper (AccelStepper), 12 pumps via MCP23S17, LED strip |
| `balance/` | ATmega328p | `0x01` | HX711 load cell with a Butterworth filter, platform LEDs. Required. |
| `mixer/` | ATmega328p | `0x02` | Stirrer |
| `straw/` | ATmega328p | `0x03` | Straw dispenser (servo) |
| `crusher/` | ATmega328p | `0x04` | Ice crusher |
| `sugar/` | ATmega328p | `0x05` | Sugar dispenser (servo). Still in development, not released to users yet. |

## Build

Run commands from inside the board's folder:

```bash
cd firmware/mainboard && pio run                      # ESP32, single env
cd firmware/balance   && pio run -e atmega_usbasp     # AVR boards: CI builds this env
```

- **CI env:** for the AVR boards, CI always builds `atmega_usbasp` (bare ATmega328p, 16 MHz, fuses L=0xFF H=0xDE E=0xFD). Always check that env compiles. `default_envs` is not the same for every board.
- **Build everything (what CI checks):**
  ```bash
  cd firmware && (cd mainboard && pio run) && for b in balance mixer crusher sugar straw; do (cd $b && pio run -e atmega_usbasp) || break; done
  ```
  The first build downloads the toolchains (several minutes for the ESP32). `pio run` in `mainboard/` builds only `esp32dev` (`default_envs`), and the release workflow relies on that.
- **ESP32 platform pin:** the mainboard pins `espressif32@^6.12.0` (Arduino-ESP32 core 2.x). Core 3.x (platform 7+) removed `ledcSetup`/`ledcAttachPin`, which `StateMachine.cpp` uses. Don't unpin it unless you also port the LEDC calls.
- **Size check:** the `board = usbasp` definition has ATmega8 limits, so each `atmega_usbasp` env overrides them with `board_upload.maximum_size = 32768` and `board_upload.maximum_ram_size = 2048` (ATmega328p, no bootloader). Keep these when adding a board.
- **Dev envs:** the `arduinonano` envs are for developing on a Nano. Their `upload_port`/`monitor_port` are hard-coded Windows COM ports, so leave them alone unless asked.
- **Version:** `shared/Version.h` holds a placeholder `FIRMWARE_VERSION` (`v99.99.99`) unless the build defines one (`-DFIRMWARE_VERSION=...`). The release workflow sets the tag with that flag (`PLATFORMIO_BUILD_FLAGS`) and never edits the file, because a changed tracked file would change the version setuptools-scm gives the Pi package. Format: `v<major>.<minor>.<patch>`. `FIRMWARE_COMMIT` (also in `Version.h`, empty by default) is the full commit hash; the release workflow sets it for every build, and `GetFirmwareCommit` reports its first 7 hex digits as a number (`firmwareCommitToLong()`, 0 without one, B-042).

## Flash files (mainboard)

`flash.bat` writes four files to the mainboard in one esptool call, at the offsets PlatformIO's own upload uses: `mainboard_bootloader.bin` at `0x1000`, `mainboard_partitions.bin` at `0x8000`, `mainboard_boot_app0.bin` (otadata) at `0xe000` and `mainboard.bin` (the firmware) at `0x10000`. So every USB flash sets up the bootloader with rollback and the default partition table with two OTA slots, and boots `app0`, whatever was on the board before (B-038).

- **NVS stays:** the files leave the `nvs` partition (`0x9000`–`0xdfff`) alone. The Bluetooth stack keeps the Pi's pairing there. That's why the files aren't merged into one image at `0x0`: `esptool merge_bin` fills the gaps with `0xff` and would wipe the pairing.
- **`release_images.py`:** a post-build script of `esp32dev`. It copies the files to `.pio/build/esp32dev/release/` for the release workflow and fails the build when `flash.bat` writes other files or offsets than PlatformIO, when the partition table has no two OTA slots, or when a file overlaps `nvs`. A change to `flash.bat` rebuilds the image, so the check runs again.
- **Slot size:** PlatformIO's size check is against one OTA slot (1.25 MB), the limit for updates over Bluetooth.
- **For the Pi:** the firmware alone (`firmware.bin`) goes into the Pi package's wheel as `barbot/firmware/mainboard_ota.bin` (see "Releases" in the root `CLAUDE.md`).

## Native tests (mainboard, no hardware)

The `native` env in `mainboard/platformio.ini` builds the protocol code for the host. `host/fakes/` replaces Arduino, `Wire` and the ESP32 libraries.

```bash
cd firmware/mainboard
python -m pytest host/replay     # replays protocol/transcripts/ against Protocol.cpp + ProtocolCommands.cpp
pio test -e native               # Unity tests in test/ (line handling, the state machine, WireProtocol encoding, the fakes)
```

- **Transcript replay:** `host/replay/replay.cpp` links the real `Protocol.cpp` and `ProtocolCommands.cpp` with stubbed `StateMachine`, `BalanceBoard` and `LEDController` methods. `test_firmware_replay.py` builds it and drives it over stdin/stdout. Each case's `firmware` field sets how the stubs behave. The firmware must answer with exactly the recorded lines (rules in the test's docstring). Needs `pytest` and `pyyaml`.
  - **Raw data:** a `pi_data` step sends its bytes without a line ending. The firmware setting `update_begin_fails` makes `FirmwareUpdate::begin` fail; an `outcome` of error 44 makes `end()` fail, and one of error 43 advances the fake clock past the timeout. The ops `written` (the bytes `FirmwareUpdate` got, as hex) and `restarting` let `test_firmware_replay.py` check several chunks and the restart, which the transcripts don't show.
- **Two builds:** `native` reports the placeholder version and no commit, `native_stamped` reports v4.7.0 and the commit `1a2b3c4…`. `GetFirmwareVersion` and `GetFirmwareCommit` cases run against the build that reports their value, so `firmwareVersionToLong()` and `firmwareCommitToLong()` are checked for both.
  - **Left-out cases:** only the cases in `LEFT_OUT` (legacy firmware, including v4.6.0's connect) are left out, and a test checks that list. Add a new legacy case there.
  - **Timeout:** each harness instruction must finish within 10 s. An endless loop in the firmware fails the case instead of hanging CI.
- **Fakes:** `host/fakes/` formats numbers like the Arduino core on the 32-bit ESP32 (`println` ends with `\r\n`, `long` is 32 bits, floats use Arduino's rounding). `test/test_fakes` pins this, so extend it when the firmware starts printing a new kind of value.
- **Stubs:** when `ProtocolCommands.cpp` calls a new `StateMachine`/`BalanceBoard`/`LEDController` method, add a stub to `replay.cpp`, or the native build fails to link. Give stub variables a `stub_` prefix: inside the stubbed methods, a plain name like `ping_result` means the real class's private member.
- **State machine tests:** `test/test_state_machine` runs the real `StateMachine` and board classes against simulated extension boards (`Wire.on_transmission`/`Wire.on_request` in the fake `Wire`), a fake MCP23X17 and a stepper without timing (`host/fakes/AccelStepper.h`, one step per `run()`). Let the idle loop read the balance before starting a command, as on the machine, or the target weight is wrong.
- **What it doesn't cover:** the timing of real hardware (acceleration, I2C and HX711 timing). The hardware replay in `raspberry/barbot/test/hardware/` runs the same transcripts against a real board (see `raspberry/CLAUDE.md`).
- **Folder name:** don't name a folder in `mainboard/` `native`. PlatformIO then takes it for the `native` platform and fails with "Unknown development platform".

## Mainboard architecture

- **Two tasks:** `main.cpp` starts a FreeRTOS task on core 0 that handles the Bluetooth protocol and the LEDs (`updateProtocol()` in `ProtocolCommands.cpp`, then the LED update). `loop()` on core 1 runs `StateMachine::update()`.
- **Command table:** `src/ProtocolCommands.cpp` holds `addCommands()` (every Pi command with its parameter checks) and `updateProtocol()`. They are kept out of `main.cpp` so the native replay can build them.
- **Non-blocking:** `StateMachine` (`BarBotState_t`) is a non-blocking state machine. The `start_*()` methods set the state, and `update()` advances it. Don't add blocking waits to `update()`.
- **Board classes:** each extension board has a wrapper class (`BalanceBoard`, `MixerBoard`, …) built on `WireProtocol`.
- **Config:** pins, positions (mm from home), weight limits and timeouts are in `include/Configuration.h`.
- **LED tool:** `LEDSimulator.py` is a desktop tool for previewing LED animations (all strip modes except the random TWINKLE and the plain ones). It is not part of the build; keep it in step with `LEDController.cpp`.
- **LED modes:** the strip (`mainboard/src/LEDController.cpp`) and the platform ring (`balance/src/LEDController.cpp`) draw the modes of `led_modes` and `platform_led_modes` in the spec. A mode at or above the generated `LED_TYPE_COUNT`/`BALANCE_LED_TYPE_COUNT` turns the LEDs off. A new mode gets a `since` in the spec, so the Pi only offers it on new enough firmware; `SetLED` accepts 0..13 and `PlatformLED` 0..9, so a further mode also changes the range (and the boundary transcripts). COLOR_DRAFT, PROGRESS and COLOR_PULSE draw in the colour of `SetLEDColor`, PROGRESS fills up to `SetLEDProgress` (B-056); COLOR_PULSE and ERROR_PULSE pulse at the platform's target position. On the balance board `setType()` runs in the I2C interrupt and only notes the mode; `update()` in `loop()` draws it.

## Pi ↔ mainboard protocol (`mainboard/src/Protocol.cpp`)

The protocol is plain text over Bluetooth serial. The device name is `"Bar Bot 4.0"`, and the Pi finds it by searching for "Bar Bot".

- **Request:** `<Command> [p1] [p2]…`, ending with `\r` or `.`.
- **Responses:**
  - `ACK <cmd> [value]`
  - `NAK <cmd>`
  - `DONE <cmd>`
  - `ERROR <cmd> <code> <param>`
- **Heartbeat:** `STATUS IDLE|<running cmd>` is sent every 300 ms when nothing else was sent.
- **Command types:**
  - **Set:** ACK or NAK.
  - **Get:** `ACK <cmd> <value>`.
  - **Do:** `ACK`, then later `DONE` or `ERROR`. Only one Do runs at a time. While it runs, the only command accepted is `ABORT`.
- **Startup:** commands are ignored until homing has finished (`state_m.is_started()`).
- **Raw data (B-038):** `UpdateFirmware <size>` switches `Protocol` to raw mode (`startRawData()`): the next `<size>` bytes go to a callback instead of the line parser, and `sendProgress()` answers `ACK UpdateFirmware <bytes received>` every `PROTOCOL_FIRMWARE_UPDATE_CHUNK_SIZE` bytes and on the last one. A leading `\n` (left over from the Pi's `\r\n`) is dropped. The chunk must stay below `receive_buffer` in the spec: `BluetoothSerial` queues only 512 received bytes and silently drops the rest, there is no flow control, and the Pi sends nothing more until a chunk is acknowledged. `ABORT` isn't possible while raw data arrives: the Pi stops sending instead, and after `PROTOCOL_FIRMWARE_UPDATE_TIMEOUT_MS` without data the command ends with `ERROR UpdateFirmware 43`. After an error, `endRawData(discard_ms)` drops whatever still arrives until the line is quiet.
- **Firmware update:** `FirmwareUpdate` (`src/FirmwareUpdate.cpp`) writes the image to the other OTA slot with the `Update` library, which checks it at the end (`DONE`, or `ERROR UpdateFirmware 44 <Update error>`). After `DONE` the board restarts into it. The new image stays on trial (`verifyRollbackLater()` returns `true`) until the first command the board accepts after homing; without one within `CONFIRM_TIMEOUT_MS` (180 s), or on a reset before that, the board goes back to the old firmware. The Pi asks for the version right after reconnecting, which confirms it.
- **Error codes:** they are the error states of `BarBotState_t` above `Error = 32`, generated from `errors` in `protocol/protocol.yaml`.
- **Spec:** names, parameter counts, ranges and codes live in `protocol/protocol.yaml`, generated into `shared/ProtocolSpec.h`.

To add a command:
1. Add it to `protocol/protocol.yaml` (name, type, parameters with `min`/`max` and an `example`, `since` the first firmware version that has it) and run `python protocol/generate.py`. That generates the `PROTOCOL_CMD_*`, `PROTOCOL_*_PARAM_COUNT` and `PROTOCOL_*_MIN/_MAX` macros in `shared/ProtocolSpec.h`, the Python names and its boundary transcript cases.
2. Register it in `addCommands()` in `src/ProtocolCommands.cpp` with those macros. A Do command reports its end with `updateDoCommand` (or `updateWeighingDoCommand`, whose `ERROR` carries the missing weight); a Set or Get command that waits for the state machine uses `waitWhileBusy()` (`host/replay/test_spec_in_firmware.py` checks that every spec command is registered and every range macro is used). Add a success and a failure case to `protocol/transcripts/` (both sides replay them), and stubs to `host/replay/replay.cpp` for any new hardware calls.
3. Use it on the Python side (see "Changes that touch both sides" in the root `CLAUDE.md`).
4. A new error goes into `errors` in the spec with the next free code. Codes are explicit and never renumbered or reused; `BarBotState_t` takes the error states from `PROTOCOL_ERROR_STATES`.

## I2C protocol (`shared/WireProtocol`, `shared/Shared.h`)

- **Commands:** the mainboard sends a command byte plus optional data. Getters then `requestFrom` a bool, byte or float. Floats are sent as their 4 raw bytes.
- **Defines:** addresses and per-board `*_CMD_*` / `*_ERROR_*` values, the platform LED modes and the ping command come from `i2c` in `protocol/protocol.yaml`, generated into `shared/ProtocolSpec.h` (included by `Shared.h`). Don't edit the header by hand.
- **Ping:** `WIREPROTOCOL_CMD_PING` (254) is reserved. Every board answers it with its own address.
- **Changes:** a change to `Shared.h`, the spec or `WireProtocol` affects all six builds, so make sure every project still compiles.

## AVR constraints

- **Memory:** the ATmega328p has 2 KB RAM and 32 KB flash. Avoid `String`, dynamic allocation and large buffers in the extension boards.
- **ISR rule:** I2C callbacks (`onReceive`/`onRequest`) run in interrupt context, so keep them short. Store the command and do the work in `loop()`.

# BarBot4

Automated cocktail machine. A Raspberry Pi runs a PyQt5 touch GUI and the drink
logic, and sends commands over Bluetooth to an ESP32 mainboard. The mainboard
drives the platform stepper and pumps and talks to AVR extension boards over I2C.

```
Raspberry Pi (raspberry/, Python)
   │  Bluetooth serial, text protocol
   ▼
Mainboard (firmware/mainboard, ESP32)
   │  I2C, WireProtocol (firmware/shared)
   ▼
Balance (required) · Mixer · Straw · Crusher · Sugar   (firmware/<board>, ATmega328p)
```

## Layout

- `raspberry/`: Python package `barbot` (GUI, state machine, recipes). See `raspberry/CLAUDE.md`.
- `firmware/`: one PlatformIO project per board plus `firmware/shared/`. See `firmware/CLAUDE.md`.
- `CAD/`: Solid Edge parts (`.par`, `.asm`) and STL exports. Binary files, don't edit them.
- `elektronik/`: PCB designs and schematics. Binary files, don't edit them.
- `info/`: datasheets and reference notes. `info/Protocol Chart.png` shows the Pi ↔ mainboard message flow.

## Changes that touch both sides

The Pi and the mainboard share several values by convention only. Nothing checks
them at build time, so when you change one side, update the other side in the
same change:

| What | Firmware | Python |
|---|---|---|
| Command names, parameter counts, value ranges | `firmware/mainboard/src/ProtocolCommands.cpp` (`addCommands()`) | `raspberry/barbot/logic/communication/connection/mockup.py` (`commands`) and the callers in `logic/core/states.py` |
| Error codes (≥ 33) | `BarBotState_t` in `firmware/mainboard/include/StateMachine.h` (`Error = 32`, then one code per error in order) | `ErrorType` in `raspberry/barbot/logic/communication/common.py` |
| Board I2C addresses | `*_BOARD_ADDRESS` in `firmware/shared/Shared.h` | `BoardType` in `common.py` |
| Platform LED modes | `BALANCE_LED_TYPE_*` in `Shared.h` | `PlatformLEDMode` in `common.py` |
| Mainboard LED modes | `firmware/mainboard/include/LEDController.h` | `LEDMode` in `common.py` |
| Firmware version encoding | `firmwareVersionToLong()` in `Shared.h` (`major*10000 + minor*100 + patch`) | `decode_firmware_version()` / `FirmwareVersion` in `common.py` |

When a Python feature needs a new firmware command, gate it on
`Mainboard.firmware_version`. See `supports_is_idle_command` for an example.
Users may still run older mainboard firmware.

**Protocol transcripts:** `protocol/transcripts/*.yaml` pin the Pi ↔ mainboard
wire protocol as firmware v4.6.0 speaks it (format in its `README.md`). Both
sides are replayed against them: the Pi side in `raspberry/barbot/test/protocol/`,
the firmware natively in `firmware/mainboard/host/replay/`. Only change
a transcript when the protocol is changed on purpose, never to make a refactor
pass. A new firmware command needs a success case and a failure case there (a
test enforces this).

## CI

`.github/workflows/ci.yml` runs on every pull request and every push to `master`:
- the Python suite headless on Python 3.11 and 3.13 (the versions on Raspberry Pi OS Bookworm and Trixie)
- each of the six firmware builds, with the same environments as the release workflow
- the firmware native tests: the transcript replay and the Unity tests (see `firmware/CLAUDE.md`)

A PR should be green before it is merged. When you add a new kind of check, add it as a job there.

## Releases

Pushing a tag runs `.github/workflows/raspberry_archive.yml`. The workflow:
- writes the tag into `raspberry/pyproject.toml` `version`
- builds all six firmware projects with PlatformIO and zips them into `firmware.zip`, together with `flash.bat`, avrdude and esptool
- publishes `firmware.zip` and `raspberry/install.sh` as a GitHub release

`install.sh` installs the Python package from the latest release tag.

## Backlog

- `BACKLOG.md` holds only open items. Read it when picking up work.
- `BACKLOG_DONE.md` is the archive of closed items. Don't read it unless you need the history of an item.
- When you finish an item, move it from `BACKLOG.md` to the top of `BACKLOG_DONE.md` and add `**Closed:** <date> in <PR or commit>`.
- Add new findings to `BACKLOG.md` with the next free ID (`B-xxx`), an area, a priority and a "Done when" line. IDs are never reused.

## Conventions

- Commit messages use Conventional Commits in English (`feat:`, `fix:`, `refactor:`, `docs:`, `chore:`).
- Code and comments are in English. User-facing GUI text, ingredient names, recipe files and `flash.bat` prompts are in German.
- `master` is the main branch. Never push directly to `master`: push a feature branch and open a pull request against `master`.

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
the firmware natively in `firmware/mainboard/host/replay/`, and the real board
with `raspberry/barbot/test/hardware/` (manual, needs the machine). Only change
a transcript when the protocol is changed on purpose, never to make a refactor
pass. A new firmware command needs a success case and a failure case there (a
test enforces this).

## CI

`.github/workflows/ci.yml` runs on every pull request and every push to `master`:
- the Python suite headless on Python 3.11 and 3.13 (the versions on Raspberry Pi OS Bookworm and Trixie)
- branch coverage of the Python app, in the 3.13 job: on a PR it also measures the base commit and fails when coverage dropped (`raspberry/ci/compare_coverage.py`, table in the job summary)
- each of the six firmware builds, with the same environments as the release workflow
- the firmware native tests: the transcript replay and the Unity tests (see `firmware/CLAUDE.md`)

A PR should be green before it is merged. When you add a new kind of check, add it as a job there.

## Automatic review and merge

Pull requests from `claude/*` branches merge without a human review:

1. **Review:** `.github/workflows/claude-review.yml` runs an independent Claude
   on every push to a PR from a branch of this repository (never forks). It
   follows `.github/REVIEW.md`, posts inline comments (**Blocking:** or **Nit:**)
   and a summary comment. The "Claude review" check fails if anything blocks.
2. **Fixing:** the agent that opened the PR subscribes to its activity and
   handles every review comment:
   - fix it and push, or reply why not
   - resolve the thread once it's handled, including nits
   - never skip or weaken a test to get green
   Each push starts the next review round.
3. **Merging:** `.github/workflows/auto-merge.yml` turns on GitHub auto-merge for
   `claude/*` PRs. GitHub merges once every required check is green and every
   conversation is resolved. Agents never merge or approve.
4. **Round limit:** after 3 rounds without passing, the review check stays red
   and the PR gets the label `needs-human`. A human then reviews and merges by
   hand.
5. **Changes to the reviewer:** the review action only runs when
   `claude-review.yml` is identical to the version on `master`. A PR that
   changes it gets a red check and `needs-human`, so a PR can never change its
   own reviewer.

PRs from other branches get the review too, but are merged by hand. Merging is
not releasing: releases still need a tag pushed by a human (see Releases).

**One-time setup (repository settings, done by the owner):**
- Secret `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`).
- Settings → General → Pull Requests: "Allow auto-merge".
- A ruleset (or branch protection) for `master`:
  - require status checks: all CI jobs ("Python tests (3.11)", "Python tests (3.13)", the six "Firmware build (…)", "Firmware native tests") and "Claude review"
  - require conversation resolution before merging
  - no required approvals: agents never approve, and the owner can't approve PRs opened under their own account

  The auto-merge workflow refuses to run while `master` doesn't require these checks.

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

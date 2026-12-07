# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-040 (B-037 is taken by PR #29).

## Test strategy (agreed 2026-11-28)

Goal: catch the bug classes seen in the past (dialogs that don't come up,
recipe files read or written wrong, protocol problems) and as much more as
possible. Decisions:

- **Protocol first gets characterization tests** that pin today's wire format.
  They must pass on the current code before anything is replaced, and still
  pass afterwards. Both the Python side and the firmware side test against the
  same transcripts, so a new Pi app keeps working with the firmware already on
  the board, and the other way round.
- **One shared protocol spec** (`protocol/protocol.yaml`, custom YAML) with a
  generator for the C++ header, the Python module and docs. Generated files
  are **committed**; CI fails if they are out of date. Nothing is generated
  during `pio run` or `pip install`.
- **`BarBotState_t` stays one enum** with states and errors together. Error
  codes keep their current numbers (33 and up), are written with **explicit**
  codes in the spec, and are never renumbered.

Work order (changed 2026-11-30, so the tests don't wait for the spec):
B-032 → B-023. B-017 (the spec) is done.
B-028 needs the real machine and is done whenever it is available (before
flashing a release with B-010, B-026 or B-030).

---

## B-023: Occasional mutation testing
**Area:** raspberry tests · **Priority:** low

Run a mutation testing tool (for example `mutmut`) on `logic/` from time to time
to find code where tests pass even when it's changed, i.e. weak assertions.

**Done when:** there's a documented command to run it, and one run's surviving mutants have been reviewed and turned into tests or backlog items.

## B-028: Replay the transcripts against the real mainboard
**Area:** raspberry tests, protocol · **Priority:** high · **Needs:** the real machine

A pytest marker (for example `-m hardware`, skipped by default and in CI) that
runs on the Pi and replays only harmless transcript cases (`Get*`, `IsIdle`,
`Delay`, LED commands, NAK cases) against the connected mainboard, to confirm the
transcripts (B-015) match the firmware actually on the board (v4.6.0). Split out
of B-016 so that work doesn't wait for the machine.

Before a release with firmware changes made without the machine (B-010, B-026),
also flash it once and check by hand: abort while crushing ice stops the
crusher, and a normal drink still mixes.

**Done when:** the hardware run is documented in `raspberry/CLAUDE.md`, has passed once on the user's machine against v4.6.0, and the manual check above has been done for the first release with B-010/B-026.

**Status (2026-11-29):** the replay exists (`raspberry/barbot/test/hardware/`, documented in `raspberry/CLAUDE.md`) and passed on the user's machine against v4.6.0, over Bluetooth from WSL (COM port relay). With and without a glass, every case that can run on a dry machine matched, except `mix_success`, which found B-030. On 2026-11-30 `crush_cover_open` passed as well (cover opened by hand, `BARBOT_HARDWARE_SETUP=crusher_cover_open`). `straw_empty` can't happen on the machine: the straw board has no empty detection. `commands_ignored_during_startup` has an opt-in test but hasn't passed yet: Windows took about 15 s to reconnect after a power cycle, and homing from the far end lasts about 10 s; the first ignored `Draft` was seen just before homing ended. On 2026-12-05 it passed against firmware built from `master` at 306f56d (with B-010, B-026 and B-030), once with a glass and once without; `mix_success` passed as well, which closed B-030. Open: the manual check for the first release with B-010/B-026/B-030, and one run on the Pi to try the RFCOMM transport.

## B-032: Fake mainboard built from the protocol spec
**Area:** raspberry tests, protocol · **Priority:** medium · **After:** B-017, B-018

The spec-driven part split off from B-018. Build the fake mainboard's command
table (commands, parameter counts and ranges, error codes) from the spec, and
generate per-command cases from it: valid, boundary and invalid values, wrong
parameter counts.

**Done when:** every command and every error code from the spec has at least one test through the state machine, and `mockup.py`'s hand-written `commands` table is gone.

**Status (2026-12-01):** B-017 already builds `mockup.py`'s `commands` table
from the generated `COMMANDS`, and generates the boundary cases
(`protocol/transcripts/boundaries.yaml`) that both replays run. Open: cases
through the state machine for every command and error code, and wrong
parameter counts (the spec's `checks_parameter_count` says where the firmware
ignores them).

## B-033: GitHub Actions still target Node.js 20
**Area:** CI · **Priority:** low

Every workflow run warns that `actions/checkout@v4` and `actions/setup-python@v5`
target Node.js 20, which GitHub has deprecated; the runner forces them onto
Node.js 24 for now. Check the other actions in `.github/workflows/` too
(`actions/cache@v4`, the Claude review action).

**Done when:** all workflows use action versions that run on a supported Node.js and the deprecation warning is gone from the CI logs.

**Status (2026-12-01):** `ci.yml` and `raspberry_archive.yml` use
`actions/checkout@v5`, `actions/setup-python@v6` and `actions/cache@v5`
(Node.js 24) since PR #27. Open: `claude-review.yml` still uses
`actions/checkout@v4`; a PR that changes the reviewer gets `needs-human`, so
the owner bumps it by hand. Also check whether `ncipollo/release-action@v1`
warns in the next release run.

## B-036: Settings screen allows values the mainboard refuses
**Area:** raspberry · **Priority:** medium

Found in B-017 while comparing the settings screen
(`raspberry/barbot/gui/view/admin/settings.py`) with the ranges in
`protocol/protocol.yaml`:
- "Dauer Reinigung [ms]" allows 1..20000, but `Clean` accepts 101..10000 ms,
  so cleaning with a value outside that gets a NAK and does nothing.
- "Dauer Rühren [ms]" allows 1..10000, but the Pi sends
  `Mix stirring_time / 1000` and `Mix` needs at least 1 s, so any value below
  1000 ms sends `Mix 0` and stirring is refused.

`max_speed`/`max_accel` (1..1000) are inside `SetSpeed`/`SetAccel`'s 1..4999.

**Done when:** the settings screen and `BarBotConfig.load()` take these limits from `COMMANDS` (as for `PUMP_POWER_MIN`/`MAX`), the stirring time is sent as a whole number of seconds that is at least 1, and tests cover both.

## B-038: Update the mainboard firmware over Bluetooth (OTA)
**Area:** firmware, raspberry · **Priority:** medium

Today the mainboard is flashed over USB with `firmware/flash.bat`. Findings from
an investigation on 2026-12-07 (no code changed):
- The `esp32dev` default partition table already has two OTA slots of 1.25 MB
  (`app0`/`app1` + `otadata`). The firmware uses 1,145,805 bytes (87.4% of a
  slot); Arduino's `Update` library adds about 10 KB.
- The Arduino core 2.x bootloader has rollback enabled. Overriding
  `verifyRollbackLater()` to return `true` keeps a new image on trial until it
  calls `esp_ota_mark_app_valid_cancel_rollback()`; a reset before that boots
  the old image again.
- Wi-Fi OTA was ruled out: Wi-Fi plus Bluetooth Classic doesn't fit a 1.25 MB
  slot, so every machine would need a new partition table by USB, plus Wi-Fi
  credentials and TLS certificates.

Release files (no special steps for whoever flashes by hand):
- `mainboard.bin` in `firmware.zip`: a complete image merged with
  `esptool.py merge_bin` (bootloader at `0x1000`, partition table at `0x8000`,
  `boot_app0.bin` at `0xe000`, firmware at `0x10000`). `flash.bat` writes it at
  `0x0` instead of `0x10000`; using it stays the same (run it, type `M`). Every
  USB flash then sets up the OTA partition table and the rollback bootloader,
  whatever was on the board before, and resets `otadata` to `app0`, so a USB
  flash always takes effect, even after OTA updates. The firmware stores
  nothing on the board (no `Preferences`/NVS), so overwriting everything is
  safe. This part can ship before the OTA commands: the next release then
  prepares every machine for OTA.
- `mainboard_ota.bin`, its own release asset next to `firmware.zip` and
  `install.sh`: only the firmware (`firmware.bin`), for the Pi. Both files come
  from the same build in the release workflow.

OTA: new commands in `protocol/protocol.yaml` (with `since`), e.g.
`OtaBegin <size>`, after which the board reads exactly `<size>` raw bytes and
acknowledges every few KB (the text protocol's 60-character lines would take
about 15 minutes), then `OtaEnd`. Only accepted while idle. The board restarts,
homes, and marks the image valid once the Pi has reconnected. The Pi downloads
`mainboard_ota.bin` of its own release and offers "Firmware aktualisieren" in
the admin System screen when the board's version is older, gated by the
generated `supports_ota_command`.

Pitfalls:
- Every machine needs one USB flash with the new `flash.bat` and merged image
  to get the first OTA-capable firmware.
- Rollback only happens on a reset: a hanging image needs the task watchdog.
- The board homes after the restart, so the platform moves; the GUI must say so.
- The extension boards (AVR, no bootloader) are out of scope.

**Done when:** the release ships the merged `mainboard.bin` (written by `flash.bat` at `0x0`) and `mainboard_ota.bin`, the Pi can update the mainboard over Bluetooth from the admin screen, a broken or interrupted image leaves the old firmware running, `flash.bat` still works after an OTA update, the new commands have success and failure transcript cases and mockup support, and an update has been run once on the real machine.

## B-039: Firmware updates for the extension boards over I2C
**Area:** firmware · **Priority:** low

Decided on 2026-12-07 not to build this for now; this item records why, so it
isn't investigated again from scratch. The AVR boards' code hasn't changed
since the repository was imported (February 2026), apart from B-017, which
moved their I2C values into the generated header without changing them. Board
bugs can often be worked around on the mainboard, as B-030 was for the mixer.

What it would take:
- An I2C bootloader (e.g. twiboot, about 1 KB) on every board. Today the boards
  have none, and the fuses and the 32 KB limit in `platformio.ini` assume
  that. Installing it needs one USBasp session per board.
- The mainboard relaying the image from the Pi over I2C: new commands in the
  spec and in both firmwares.
- A failed update leaves a board dead until a USBasp is connected, and without
  the balance board the machine doesn't work. A simple AVR bootloader has no
  rollback.

Look at it again when the sugar board is finished and will keep changing, when
a board bug can't be worked around on the mainboard, or when there are enough
machines that flashing each by USBasp gets expensive. Then add the bootloader
the next time the boards are flashed anyway.

**Done when:** one of those cases has happened and the extension boards can be updated from the Pi, or it has been decided that they never need it and this item is closed.

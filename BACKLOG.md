# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-064 (B-037 is taken by PR #29).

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
B-032 → B-023. B-017 (the spec), B-032 and B-023 are done.
B-028 needs the real machine and is done whenever it is available (before
flashing a release with B-010, B-026 or B-030).

---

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
- `firmware.zip` holds four mainboard files, and `flash.bat` writes them in one
  esptool call at PlatformIO's offsets: bootloader at `0x1000`, partition table
  at `0x8000`, `boot_app0.bin` (otadata) at `0xe000`, firmware at `0x10000`.
  Using it stays the same (run it, type `M`). Every USB flash then sets up the
  OTA partition table and the rollback bootloader, whatever was on the board
  before, and resets `otadata` to `app0`, so a USB flash always takes effect,
  even after OTA updates. Not one image merged at `0x0`, as first planned:
  `merge_bin` fills the gap over `nvs` (`0x9000`) with `0xff`, and the
  Bluetooth stack keeps the Pi's pairing there.
- For the Pi, the firmware alone (`firmware.bin`) goes into the release wheel
  as `barbot/firmware/mainboard_ota.bin` with its version and commit (B-040),
  instead of a release asset of its own as first planned. Both come from the
  same build in the release workflow.

OTA: new commands in `protocol/protocol.yaml` (with `since`), e.g.
`OtaBegin <size>`, after which the board reads exactly `<size>` raw bytes and
acknowledges every few KB (the text protocol's 60-character lines would take
about 15 minutes), then `OtaEnd`. Only accepted while idle. The board restarts,
homes, and marks the image valid once the Pi has reconnected. The Pi takes the
firmware that came with its own package (`barbot.firmware.bundled_firmware()`,
B-040) and offers "Firmware aktualisieren" in the admin System screen when the
board's version differs from it (not only when it is older: a dev build reports
`v99.99.99`, and going back must be possible), showing both versions, gated by
the generated `supports_ota_command`. A dev firmware's version alone doesn't
tell which build it is, so the firmware should also report its commit.

Pitfalls:
- Every machine needs one USB flash with the new `flash.bat` and merged image
  to get the first OTA-capable firmware.
- Rollback only happens on a reset: a hanging image needs the task watchdog.
- The board homes after the restart, so the platform moves; the GUI must say so.
- The extension boards (AVR, no bootloader) are out of scope.

**Done when:** the release ships the four mainboard flash files (written by `flash.bat`) and the wheel with the firmware (B-040), the Pi can update the mainboard over Bluetooth from the admin screen, a broken or interrupted image leaves the old firmware running, `flash.bat` still works after an OTA update, the new commands have success and failure transcript cases and mockup support, and an update has been run once on the real machine.

**Status (2026-12-08):** the release files are done (part 1): `firmware/mainboard/release_images.py` collects them and fails the build when `flash.bat`'s offsets differ from PlatformIO's or would overwrite `nvs`; the release workflow zips them. The firmware for the Pi is in the wheel (B-040). Part 2 is implemented: one Do command `UpdateFirmware <size>` (since v4.7.0) instead of `OtaBegin`/`OtaEnd`, with the image as raw bytes after the `ACK` and an `ACK UpdateFirmware <bytes>` every 4096 bytes; errors 43 (no data for 3 s) and 44 (image rejected). The board restarts after `DONE` and keeps the new image only once it accepted a command after homing, otherwise it goes back after 180 s. The Pi side (`Mainboard.update_firmware`, `FirmwareUpdateState`, the System screen) and the transcripts (`firmware_update.yaml`) are done. Not yet run: `flash.bat` with the new files on Windows, and an update on the real machine (both need the machine). The first try on the machine (2026-12-08) ended with `ERROR UpdateFirmware 43 558`: chunks of 4096 bytes overflowed the 512-byte Bluetooth receive queue, which drops what doesn't fit. Chunks are now 448 bytes (`receive_buffer` in the spec), and the fake mainboard drops bytes the same way. The firmware commit is split off into B-042.

**Status (2026-12-15):** the user updated the mainboard over Bluetooth on the machine, and it worked. After the last byte the screen kept the full bar for several seconds while the board checked the image, restarted and homed, and then waited for an OK nobody needed. Now the screen says "Mainboard startet neu" in that time, success is a short note instead of a message to confirm, and the Updates screen shows the new version afterwards. Still open for "Done when": `flash.bat` with the new files on Windows.

## B-040: Install and update the Pi with the matching firmware
**Area:** raspberry, CI · **Priority:** medium · **For:** B-038

Agreed on 2026-12-08. Three ways to run the Pi software, each with the
mainboard firmware built from the same commit:
- **Release** (users): `install.sh` installs the wheel of the latest release.
- **Dev build** (the developer, most of the time): "Run workflow" of the
  release workflow on `master` replaces the prerelease `dev`;
  `install.sh --dev` installs its wheel. `master` is the only development branch.
- **Editable** (rare): `install.sh` in a git checkout, `pip install -e .`; the
  firmware is a `firmware.bin` copied to `barbot/firmware/mainboard_ota.bin`
  or named by `BARBOT_FIRMWARE`.

The version comes from git with setuptools-scm (`4.8.0` at a tag, `4.8.1.dev3`
after it; no `+g<commit>`, which GitHub would mangle in an asset name). Before,
`pyproject.toml` said `4.4.3` in every release (the workflow changed it only
in its own checkout) and the admin screen showed "Version: None" (it read a
`version.txt` nothing created). The wheel built from source also lacked the GUI
assets (`barbot/gui/asset/`), which setuptools-scm now includes.

**Done when:** the release workflow publishes the wheel with the firmware, the dev prerelease can be built from `master` by hand, `install.sh` installs a release, a dev build and an editable checkout, the admin screen shows the real version, and a release and a dev build have been installed once on the Pi.

**Status (2026-12-08):** implemented: setuptools-scm, `barbot/firmware/` (`bundled_firmware()`), `ci/build_wheel.py` (also run by CI on every PR), the workflow's dev prerelease, `install.sh --dev` with a fallback to the source install for releases without a wheel. Checked here: the workflow's own steps for a release (simulated tag `v4.8.0`) and a dev build, installing and switching wheels with pip, and `install.sh`'s release parsing against the GitHub API. On 2026-12-08 the first dev build ran in GitHub Actions (`4.6.1.dev111`), and the user installed it on the Pi with `install.sh --dev`. Open: installing a release on the Pi. No release has a wheel yet (v4.6.0 predates B-040), so this waits for the next release tag.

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

## B-056: More LED effects: data, positions and the platform ring
**Area:** firmware, raspberry, protocol · **Priority:** low · **Status:** in progress

Done in the PR from `claude/project-thread-nkngco` (2026-12-15), chosen by Robert:
- `SetLEDColor <r> <g> <b>` and `SetLEDProgress <percent>` (since v4.7.0) and
  the strip modes COLOR_DRAFT (pouring in the ingredient's colour), PROGRESS
  (a bar of the whole drink), COLOR_PULSE (a pulse at the station) and
  ERROR_PULSE (red where it went wrong).
- Settings for crushing, stirring, sugar and errors under Admin → Beleuchtung.
  Mixing now defaults to COLOR_DRAFT; older firmware keeps DRAFT_POSITION.

Still open:
- **Check on the machine:** the strip modes of v4.7.0 (BREATHING, RAINBOW_SLOW,
  DRINK_READY, TWINKLE and the four above) and the preview, whether brightness
  and speed need tuning, and whether the ingredient colours look right (dark
  colours are made as bright as possible).
- **A colour per bottle at rest:** not chosen this time.
- **New platform ring modes:** the Pi doesn't know the balance board's
  firmware version, so it can't tell whether a new `platform_led_modes` entry
  is shown. Needs a version query over I2C first (see B-039).

**Done when:** the effects were checked on the machine.

## B-058: Try the Release channel of the touchscreen update on the Pi
**Area:** raspberry · **Priority:** low · **After:** B-046

B-046 was tested on the Pi with the `dev` channel and "Vorherige Version
wiederherstellen" only: the latest release, v4.6.0, has no wheel, so the
Release channel shows "kein Paket gefunden". It uses the same install code as
the `dev` channel, only the GitHub URL differs.

**Done when:** after the first release tag with a wheel, Admin → Updates on
the Pi installs that release over a dev build (a downgrade by version number)
and restarts into it.

## B-059: "Nur verfügbare" knows which top-ups are on hand
**Area:** raspberry · **Priority:** low · **After:** B-050

Since B-050 a recipe names its top-up (Cola, Sprite, …), but the "Nur
verfügbare" filter of the recipe list only looks at the pumps. A recipe whose
top-up isn't on hand still shows as available. Wanted: the admin ticks which
top-ups are on hand (on the Flaschen page or with the recipe set, whose
`by_hand` list could then be derived from its recipes), and the filter hides
recipes whose top-up is missing.

**Done when:** the filter hides recipes whose top-up is not ticked as on hand,
and the choice is kept across restarts.

## B-063: Allow PyQt5 5.15.12 again once it works
**Area:** raspberry, CI · **Priority:** low

PyQt5 5.15.12 (released December 2026) crashes as soon as the `QApplication` is
created (segfault, with PyQt5-Qt5 5.15.19). CI installs the newest PyQt5, so every
"Python tests" job failed before any test ran. `raspberry/pyproject.toml` excludes
that version (`!=5.15.12`). The Pi isn't affected: it uses the PyQt5 of
Raspberry Pi OS (`--system-site-packages`).

**Done when:** a PyQt5 release after 5.15.12 creates a `QApplication` offscreen
again, or 5.15.12 works with a newer PyQt5-Qt5, and the exclusion is removed or
kept for 5.15.12 only.

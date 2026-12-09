# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-048 (B-037 is taken by PR #29).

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

## B-037: Check the release action's Node.js runtime at the next release
**Area:** CI · **Priority:** low

Split off from B-033. `.github/workflows/raspberry_archive.yml` uses
`ncipollo/release-action@v1`. It only runs on a tag, so it hasn't been seen
since the Node.js 20 deprecation, and it isn't clear whether its current v1
release runs on Node.js 24.

**Done when:** the next release run shows no Node.js 20 warning for it, or the action is moved to a version that runs on Node.js 24.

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

## B-042: The mainboard reports the commit it was built from
**Area:** firmware, raspberry · **Priority:** low

A dev build of the mainboard firmware always reports `v99.99.99`, so the Pi
can't tell whether the board already runs the dev firmware that came with it
and offers the update every time (B-038). A Get command (e.g.
`GetFirmwareCommit`, with `since`) could report the commit the release
workflow builds it from (`mainboard_ota.json` already has it on the Pi side).
The text protocol only carries numbers, so it would send e.g. the first 7 hex
digits as a number.

**Done when:** the firmware reports its commit, the System screen shows it, and
`BarBot.firmware_update_offer()` doesn't offer the same dev build again.

## B-043: Firmware version is read as v0.0.0 when the Pi connects during homing
**Area:** raspberry · **Priority:** medium

`Mainboard.connect()` asks for `GetFirmwareVersion` right after the Bluetooth
connection is up. When the board was just switched on, it is still homing and
ignores every command (transcript `commands_ignored_during_startup`), so after
three tries the Pi takes the board for legacy firmware (`v0.0.0`): every
`supports_*_command` gate is then off (no `IsIdle`, no firmware update offered)
until the next reconnect. `FirmwareUpdateState` already asks again until the
board answers (`read_firmware_version()`); the normal startup doesn't.

**Done when:** `StartupState` (or `connect()`) reads the version once the board
has finished homing, with a test where the first `GetFirmwareVersion` is ignored.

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

**Status (2026-12-08):** implemented: setuptools-scm, `barbot/firmware/` (`bundled_firmware()`), `ci/build_wheel.py` (also run by CI on every PR), the workflow's dev prerelease, `install.sh --dev` with a fallback to the source install for releases without a wheel. Checked here: the workflow's own steps for a release (simulated tag `v4.8.0`) and a dev build, installing and switching wheels with pip, and `install.sh`'s release parsing against the GitHub API. Open: the first dev build in GitHub Actions, and installing a release and a dev build on the Pi.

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

## B-045: The wheel installs the ci/ scripts as a top-level package
**Area:** raspberry packaging · **Priority:** low

`[tool.setuptools.packages.find]` in `raspberry/pyproject.toml` has no filter,
so `ci/` (`build_wheel.py`, `compare_coverage.py`) is found as a namespace
package and ends up in the wheel as a top-level `ci` folder in site-packages.
Found in B-044, which excludes its new `tools/` folder the same way.

**Done when:** the wheel holds only `barbot` and the recipe collections (check
it in `ci/build_wheel.py`), and `barbot-setup` still finds the recipes.

## B-046: Update the Pi software from the admin screen
**Area:** raspberry · **Priority:** medium · **After:** B-040

Today the Pi software is only updated with `install.sh` over SSH or with a
keyboard. Since B-040 every release and the `dev` prerelease ship a wheel, so
the app can update itself. Findings from an investigation on 2026-12-09 (pip
behavior tried with test wheels in a `--system-site-packages` venv):
- A newer wheel's new Python dependencies are installed by pip from PyPI or
  piwheels; ones the system Python already has (PyQt5 from apt) are used as
  they are. Going back to an older wheel works; a removed dependency stays
  installed (harmless); the same version again is skipped. Limits: it needs
  internet, and only pure Python dependencies or ones with ARM wheels work.
  Anything that needs apt stays in `install.sh`. Check once on the Pi that
  `pip show PyQt5` finds the apt copy, so an update never builds PyQt5.
- `install.sh` stays for the first installation and for anything else (apt
  packages, the venv, editable installs). The update only replaces the wheel.
- `barbot-setup` copies new standard recipes into the user's folder, and only
  `install.sh` runs it today: the update has to run it too.

Plan:
1. Move "find the release and install its wheel" into a Python module with a
   `barbot-update` command. (`install.sh` keeps its own lookup: it runs before
   barbot is installed, so it can't call the module.)
2. Run `barbot-setup` after every update. Moving the autostart and rotation
   setup there too, so changes to them reach existing machines, is left open:
   it would rewrite desktop config files on every update.
3. The admin System screen shows the installed version and lets the user
   choose **Release** (latest release) or **Entwicklungsversion** (the `dev`
   prerelease), each with its available version, in either direction (a
   release after a dev build is a lower version, so it is a downgrade). It
   installs that wheel, runs `barbot-setup` and restarts the app
   (`os.execv`, the autostart doesn't restart it). The new bundled firmware is
   then offered by "Firmware aktualisieren" (B-038). Disabled for an editable
   install.
4. Later: keep the previous wheel to go back, or install into a second venv and
   switch only after a start check, so a version that doesn't start can't
   lock the user out of the GUI.

**Done when:** the System screen installs the latest release or the dev build
from GitHub and restarts into it, new dependencies and standard recipes arrive
with it, it is tested without network access to GitHub (mocked), and an update
in both directions has been run once on the Pi.

**Status (2026-12-09):** steps 1 to 3 are implemented: `barbot/update.py`
(`barbot-update [--dev] [--check]`) and the "Software-Update" part of the
System screen, which checks both channels and installs the chosen one in the
background, runs `barbot-setup` and restarts. Tested with `test_update.py` and
`test_software_update.py`. Open: an update in both directions on the Pi, and
step 4. While writing the GUI tests, the full suite started to segfault: the
admin Overview's weight timer was connected to a lambda holding the screen, so
a closed Overview was left to the garbage collector, which crashed Qt when it
collected it. That is fixed; the other lambdas like it are B-047.

## B-047: Signal lambdas that hold their own widget
**Area:** raspberry GUI · **Priority:** low

Found in B-046: a signal connected to a lambda that calls `self.…` makes a
reference cycle between the widget and its connection. After the screen is
closed, the garbage collector deletes it whenever it runs, possibly on the bot
thread, and PyQt can segfault there. The admin Overview's timer did this and is
fixed; about 30 button connections in `gui/view/` and `gui/controls/` still
follow the pattern (`grep -rn "connect(lambda" raspberry/barbot/gui`). None
of them has crashed so far, perhaps because buttons don't fire on their own
the way a running timer does.

**Done when:** the views and controls connect signals to bound methods (or
otherwise hold no cycle), and a test shows a closed screen is freed without
the garbage collector (e.g. a weak reference is dead right after closing and
processing the deferred deletes).

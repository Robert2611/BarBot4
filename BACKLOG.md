# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-056 (B-037 is taken by PR #29).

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
2. Run `barbot-setup` after every update. The autostart and rotation setup
   stay in `install.sh` (decided 2026-12-09): they rarely change, a new
   Raspberry Pi OS with another compositor needs a fresh install anyway, and
   rewriting the desktop config on every update could undo changes made by hand.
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
`test_software_update.py`. Since B-047 an unexpected error in the check or
the install shows "Unerwarteter Fehler" instead of leaving the screen waiting
(the review's nit in PR #44). Open: an update in both directions on the Pi,
and step 4. While writing the GUI tests, the full suite started to segfault: the
admin Overview's weight timer was connected to a lambda holding the screen, so
a closed Overview was left to the garbage collector, which crashed Qt when it
collected it. The real cause was the tests, see B-047.

**Status (2026-12-09, step 4):** implemented, so a version that doesn't start
can't lock the user out of the touchscreen. Each update downloads its wheel
into `~/.config/barbot/wheels/` (`install.sh` keeps its wheel there too), and
the wheel of the version before stays. After `pip install` and `barbot-setup`
the old, still running app starts the new version with `barbot --check-start`
(offscreen, mockup mainboard, ends after 5 s, exit code 1 on any uncaught
exception). If setup or the check fails, the kept wheel is installed again and
the app doesn't restart. The System screen offers "Vorherige Version <x>
wiederherstellen", the CLI `barbot-update --previous`. Tested with
`test_update.py`, `test_software_update.py` and `test_start_check.py`. Still
open for "Done when": an update in both directions on the Pi.

## B-050: Top-ups as a structured recipe field
**Area:** raspberry · **Priority:** low · **Status:** open

Ingredients added by hand (Cola, Sprite, Sprudelwasser, Bitter Lemon …) are
free text today ("Mit Cola auffüllen" in `post_instruction`), so the app
can't tell what a recipe needs besides the pumps. Wanted: in the recipe
editor the top-up is chosen from a dropdown of hand ingredients, stored as
its own field in the recipe YAML, and shown to the user after mixing as
today. Then a set's `by_hand` list (B-049) can be checked or derived from its
recipes, and the "only available" filter can respect which hand ingredients
are on hand. Existing `post_instruction` texts like "Mit Cola auffüllen"
need a migration.

**Done when:** top-ups are a structured field chosen from a list in the
editor, shipped and user recipes use it (old texts migrated), and the
mixing flow shows it as before.

## B-054: LED animation fixes (strip and platform ring)
**Area:** firmware · **Priority:** low · **Status:** open

Review of the LED animations (2026-12-13, read from the code, not checked
on the machine). They mostly do what they should; found:

1. **Blink starts dark** (both boards): `setType()` sets `frame = 0` and the
   forced update draws the off phase, so the "place glass"/"remove glass"
   blink shows nothing for the first second. Start with the on phase.
2. **Balance board null pointer at startup:** `initWire()` runs before
   `LEDC.begin()` in `firmware/balance/src/main.cpp`, so a `SET_LED_TYPE`
   during `blinkAddress()` (~0.8 s) calls `update(true)` on a null `stripe`
   (on AVR that writes CPU/IO registers). Begin the LEDs first, or create the
   strip in the constructor. Also, `setType()` draws inside the I2C receive
   interrupt; better only store the mode there and draw in `loop()`.
3. **Colours:** both BLINK modes say "blink green" but are yellow
   (`{255,255,0}`) and yellow-green (`{100,255,0}`); platform CONTINOUS is
   red, the strip's CONTINOUS green. Decide the intended colours.
4. **Rainbow seam:** hue `pos / (N-1)` makes the last pixel red again, two
   neighbouring pixels the same red. Divide by `N`.
5. **`LEDSimulator.py`** draws the solid draft spot 5 px wide (`<= 2`), the
   firmware 3 px (`< 2`). Make them agree.
6. **Spec range:** `SetLED` and `PlatformLED` accept 0–9 in
   `protocol/protocol.yaml`, but only 0–5 exist; 6–9 are ACKed and do
   nothing. Narrowing the range changes the protocol: regenerate the spec
   files and `boundaries.yaml`.

To confirm on the machine: the waterfall/draft waves run *toward* the
platform/target (intended?), and the position mapping (pixel 0 at the first
pump, 60 px over `LED_STRIPE_LENGTH_MM` = 1000 mm) matches the real strip.

**Done when:** points 1–6 are fixed or decided against with a reason, and
the animations have been checked once on the machine.

## B-055: Choose the LED animations per situation on the admin screen
**Area:** raspberry, firmware, protocol · **Priority:** low · **Status:** open

Today `states.py` hard-codes which strip and platform animation runs when
(idle: RAINBOW / OFF, waiting for a glass: BLINK, pouring: DRAFT_POSITION /
CHASE, done: POSITION_WATERFALL / BLINK). Wanted: the admin can pick the
animation for each situation from a dropdown, and add new, nicer animations.

**Situations (one setting each, strip and platform ring separately):**
idle, waiting for a glass, pouring, crushing/stirring/sugar, drink ready,
error. Possibly a "dim after N minutes idle" option.

**Pi side:**
- `BarBotConfig` gets one field per situation (e.g. `led_idle`,
  `led_pouring`, `platform_led_idle`, ...) holding the mode *name*, not the
  number, so the YAML stays readable and survives renumbering. Default = what
  `states.py` does today, so nothing changes until someone picks something.
- The admin Einstellungen page gets a section "Beleuchtung" with a
  `QComboBox` per setting (the page has only spin boxes and checkboxes so
  far; add a `"type": "choice"` entry). German display names per mode
  ("Regenbogen", "Wasserfall", ...). Modes the connected firmware doesn't
  support (`since`) are hidden or greyed out. Ideally a "Vorschau" button
  sends the chosen mode right away.
- `states.py` reads the configured mode instead of the hard-coded one; an
  unknown or unsupported value falls back to the default.

**Firmware side (new modes, each with a `since` in `protocol.yaml`):**
ideas from the 2026-12-13 discussion: breathing, slow rainbow, platform
spot that follows the platform, outward "drink ready" waves, error marked at
its position, crusher/stirrer/sugar effects at their positions, fire,
twinkle, scanner (connection lost/startup). Animations that need data
(pouring progress in the ingredient's colour, overall progress bar, a
colour per bottle) need new commands such as `SetLEDColor`/`SetLEDProgress`;
do those as a second step. Each new command needs transcript success and
failure cases. Smoother frames (20–30 ms) while at it.

Do B-054 first (the fixes and the spec range of `SetLED`/`PlatformLED`).

**Done when:** the admin page has a dropdown per situation for strip and
platform, the choice is saved in the config and used by the state machine,
older firmware only offers the modes it knows, at least a few new modes
exist, tests cover the config, the page and the states, and the result was
checked once on the machine.

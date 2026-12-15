# Raspberry Pi app (`barbot` package)

Python ≥ 3.10, with PyQt5 for the GUI. The app targets Raspberry Pi OS Bookworm
or Trixie with a rotated DSI touchscreen. The package is defined in
`raspberry/pyproject.toml`, so run the commands below from `raspberry/`.

## Commands

```bash
pip install -e ".[dev]"                          # editable install + pytest, pytest-qt
QT_QPA_PLATFORM=offscreen python -m pytest -q    # all tests (headless)
python -m pytest -q barbot/test/logic            # logic-only tests, fast, no Qt display needed
QT_QPA_PLATFORM=offscreen python -m pytest -q --cov --cov-report=term   # with branch coverage, as CI measures it
barbot-demo                                      # run the GUI against the mockup mainboard
```

- **Version:** `barbot.logic.version` is the installed package's version (`importlib.metadata`), which setuptools-scm computes from git when the package is built. An editable install keeps the version it had when it was installed. Install modes and dev builds: "Releases" in the root `CLAUDE.md`.
- **Bundled firmware:** `barbot.firmware.bundled_firmware()` finds the mainboard firmware that came with the package (`barbot/firmware/mainboard_ota.bin` and `.json`, put into the release wheel by `ci/build_wheel.py`, not in git) or `BARBOT_FIRMWARE`. Without a `.json` its version is unknown (a development build).
- **Wheel contents:** only `barbot` and `recipe-collections` (the `include` in `[tool.setuptools.packages.find]`); `ci/build_wheel.py` fails when anything else is at the wheel's top level, since it would land in site-packages (B-045). A new folder in `raspberry/` stays out of the wheel unless it is added there.
- **Entry points:** `barbot` and `barbot-demo` both start `barbot.__main__:main`. The script name picks the demo mode (`--demo` works too). `barbot-tools` is a CLI helper, `barbot-setup` (`barbot/setup.py`) creates the data folders and migrates old data (B-049: moves `fixed_recipes/` into `recipes/` and the unchanged copies of the old standard recipes to `old_recipes/`), and `barbot-update` (`barbot/update.py`) installs the latest release or the dev build from GitHub.

## Architecture

- **Threads:** `__main__.run()` starts `BarBot.run()` (the state machine) in a background thread, and the Qt GUI runs on the main thread.
  - The GUI calls methods on `BarBot`.
  - `BarBot` reports back through callbacks (`on_state_changed`, …). `MainWindow` connects these callbacks to `pyqtSignal.emit`, so the updates reach the GUI thread through queued signals.
  - Never touch Qt widgets from the bot thread. Callbacks that `BarBot` runs in its idle loop (e.g. `get_weight`) run on the bot thread: views use `View.get_weight()`, which hands the result to the GUI thread through a queued signal.
- **`logic/core/`:**
  - `barbot.py`: `BarBot` owns the current state and its transitions.
  - `states.py`: one class per state, with `on_enter`/`update`/`on_exit`. `update()` returns the next state class or `None`. `StartupState` asks for the firmware version until the board answers before it sends the settings: the board sends heartbeats while homing but ignores commands (B-043). Loops that wait for the user or a glass read through `_read_or_pause()`, which pauses `NOTHING_READ_PAUSE_SEC` when nothing could be read (connection lost) instead of spinning.
  - `barbot_context.py`: shared flags (abort, user input).
  - `idle_task.py`: work queued for the idle state.
  - `lighting.py` (B-055): the LED modes per situation (`LightSituation`: idle, waiting for a glass, mixing, done). The admin chooses them on Admin → Licht & Bildschirm; `BarBotConfig` keeps them by name (`led_*` for the strip, `platform_led_*` for the ring; `load()` replaces unknown names with the default, which is what the machine always did). `show_lights()` sends a situation's modes; a mode the board doesn't show falls back to the default. `Mainboard.supports_led_mode()` reads the spec's `since` per mode (generated `LED_MODE_SINCE`); a dev build (`v99.99.99`) counts only if it answered `GetFirmwareCommit`, because v4.6.0 reports `v99.99.99` too and ACKs modes it doesn't know. Choosing a mode on the page previews it: `BarBot.preview_strip_mode()` queues it and sets `light_preview_sec`, and `IdleState` shows the idle modes again after `LIGHT_PREVIEW_SEC` (or at once after `end_light_preview()`, when saving). The balance board's firmware version is unknown to the Pi, so new platform modes can't be gated yet.
- **`logic/communication/`:**
  - `mainboard.py`: `Mainboard` implements `do`/`set`/`get` with retries (`MAX_RETRIES = 3`) on top of a `MainboardConnection`. Retries only happen before the board acknowledged a command: once a Do command got its `ACK`, the Pi never sends it again and only waits for `DONE` or `ERROR`, skipping its heartbeats and up to `MAX_UNEXPECTED_LINES` other lines in a row (noise, stale answers). `ERROR` codes are read as numbers (`ErrorType` 33 and up). Unparseable lines are `ResponseTypes.INVALID` (→ `WRONG_ANSWER`); only a missing line or lost connection is `COMM_ERROR`. Parameters must be whole numbers (`int`, integer text, or a whole `float`): the firmware ends a line at `.`, so `send_command()` refuses anything else and logs an error (`format_parameter()`).
  - `update_firmware(image, on_progress)` (B-038): sends `UpdateFirmware <size>` once, never again (a repeated line would end up in the image), then the image in chunks of `FIRMWARE_UPDATE_CHUNK_SIZE` with `send_data()`, each after the board acknowledged the bytes so far, then waits for `DONE`. The board then restarts. `read_firmware_version()` asks for the version again (also used by `connect()`). `firmware_version_answered` says whether the board answered it (with its version, or NAK from legacy firmware). A board that reports the development version `v99.99.99` is also asked `GetFirmwareCommit` (B-042): `firmware_commit` is its first 7 hex digits, or None (a release, a local build without a commit, or v4.6.0, which reports `v99.99.99` too but answers `NAK`).
  - `connection/bluetooth.py`: the real connection. It uses native RFCOMM sockets and finds the mainboard with `bluetoothctl`. It keeps a receive buffer: `read_line()` returns every line once and in order, however the bytes arrive. Only a `STATUS` heartbeat followed by a newer complete line is dropped, so heartbeats that pile up while idle don't queue up (`test_bluetooth_connection.py`).
  - `connection/mockup.py`: the demo/test connection. Its `commands` table (built from the spec's `COMMANDS`) lists every firmware command with its type, and `command_history` records what was sent. Like the firmware, it answers `NAK` to a wrong parameter count (where the spec checks it) and to a value outside the spec's range, and records the line in `refused_lines` (B-032); `test_fake_mainboard.py` plays every generated boundary case against it, and the GUI `Machine` fails a test whose app sent such a line. A scripted answer wins over the refusal. It waits in real time by default (`barbot-demo`); tests pass `clock=InstantClock()` so commands take their duration in simulated time without waiting. `script(command, *answers)` makes the next send of a command answer with exactly the given lines (NAK, ERROR with any code, garbage, heartbeats, `NO_ANSWER`, `DISCONNECT`, and `HOLD`, which keeps a command running until the Pi sends its next line, e.g. `ABORT`); `sent_lines` records what the Pi sent and `on_read_line` runs before each read. It emulates `UpdateFirmware` too: `sent_data` holds the raw bytes, `updated_image` the image of the last update, and after `DONE` the next read breaks the connection like the restart; `firmware_version_after_update` is what `GetFirmwareVersion` reports after that. `test_scripted_mainboard.py`, `test_state_protocol_errors.py` and `test_commands_in_states.py` use it. `test_commands_in_states.py` has a row for every spec command (the state that sends it, or why the app never does) and for every mainboard error (the command and state that handle it), and fails when the spec gets one without a row. Wait for the bot in GUI tests with `qtbot.waitUntil`, not `time.sleep`.
  - `common.py`: the response types, `FirmwareVersion` and `CommunicationResult`. It re-exports the generated `protocol_spec.py` (from `protocol/protocol.yaml`, never edit it): `ErrorType`, `BoardType`, `LEDMode`, `PlatformLEDMode`, the command names (`Command.DRAFT`, …) and `COMMANDS` with each command's type, parameters and ranges. `Mainboard` gets its `supports_<command>_command` gates from the generated `VersionGates`.
- **Firmware update (B-038):** the admin Updates screen shows the board's and the bundled firmware version and offers "Firmware aktualisieren" when `BarBot.firmware_update_offer()` returns one: the board supports `UpdateFirmware` and the versions differ, or both are dev builds (`v99.99.99`, or a firmware without `.json`) that aren't known to come from the same commit (the board's `firmware_commit` against the start of the `.json`'s `commit`, B-042). The screen shows a dev build's commit after its version. `FirmwareUpdateState` sends it (progress in `mixing_progress`, in percent), waits `FIRMWARE_RESTART_WAIT_SEC`, connects again and asks for the version until the board has homed (at most `FIRMWARE_RECONNECT_TIMEOUT_SEC`, below the board's 180 s rollback), then goes through `StartupState`. The busy screen shows the bar while the image is sent and, once it is all there, "Mainboard startet neu" while the board checks it, restarts and homes. Success needs no answer: `BarBotContext.notify(UserNoticeType.FIRMWARE_UPDATE_DONE)` reaches `MainWindow.on_notice`, which shows the note "Firmware vX installiert" as a splash; only `FIRMWARE_UPDATE_FAILED` waits for OK. The Updates screen builds its firmware part again each time it is shown, so after the update it shows the new version. `test_firmware_update.py` (GUI) and `test_update_firmware.py` (logic) cover it.
- **Software update (B-046):** `barbot/update.py` asks the GitHub API for the wheel of the latest release (`Channel.RELEASE`) or of the `dev` prerelease (`Channel.DEV`), installs it with `sys.executable -m pip` (pip installs new dependencies too, and does a downgrade when given an older wheel) and runs `barbot.setup` for its migrations. It refuses an editable install. The admin Updates screen (B-052; it was part of System before) checks both channels and installs the chosen one in a background thread, then calls `restart_barbot()`. **Going back (step 4):** the wheel is downloaded into `wheels/` in the data folder (`install.sh` keeps its wheel there too), and `install_wheel()` keeps only the installed wheel and the one of the version before. After pip it runs `barbot.setup` and the start check `python -m barbot --check-start` (`run(check_start=True)`: offscreen, mockup mainboard, quits after `START_CHECK_SEC`, exit code 1 when `sys.excepthook` or `threading.excepthook` saw an exception). If either fails, it installs the wheel of the version before again, removes the failed wheel and raises `UpdateError`, so the app shows the error and keeps running. `previous_wheel()` is offered under "Vorherige Version" as "<x> wiederherstellen" (`barbot-update --previous`). The thread only fills a queue that the screen's timer reads, and the screen keeps no callables holding `self` (see "Qt and reference cycles"). `test_update.py` (logic, no network: `urlopen` and `subprocess.run` are replaced, `FakePip` plays pip, setup and the start check), `test_software_update.py` (GUI) and `test_start_check.py` (`run()` in the test's QApplication) cover it.
- **Display brightness (B-057):** `barbot/backlight.py` sets the backlight of the official touchscreen (`/sys/class/backlight/10-0045/brightness`, 0..`max_brightness`) in percent, `BRIGHTNESS_MIN` (10) to 100, never 0. `BarBotConfig.screen_brightness` (default 40, about 100 of 255) is set at start (`apply_brightness()`, not in demo mode or the start check) and by the slider under "Bildschirm" on Admin → Licht & Bildschirm and the busy screen's system view (`gui/controls/brightness.py`), which sets it while it moves and saves the config `SAVE_DELAY_MS` after. The files belong to root: `install.sh` adds a udev rule that lets the `video` group write `brightness`; without it the slider says to run `install.sh` (a touchscreen update can't add the rule). `BARBOT_BACKLIGHT_DIR` replaces `/sys/class/backlight`; `conftest.py` points it at an empty folder so tests never touch a real screen. `test_backlight.py` and `test_brightness.py` cover it.
- **Qt and reference cycles (B-047):** a closed screen must be freed at once, not by the garbage collector, which may run at any time and on any thread, and PyQt can crash there. Signal lambdas are fine (PyQt drops a connection when its sender is deleted). What keeps a screen alive is a Python object of a child widget that holds the screen: a function handed to a child (like a selector's item function; let it hold the bot, not `self`) or a replaced event handler (`widget.mousePressEvent = self.…`; use `installEventFilter(self)` and `eventFilter()` instead). `test_widgets_freed.py` checks every screen and control; add a new one there. Never emit a widget's signal from a background thread that may outlive the widget (see the software update's queue).
- **`logic/config/`:**
  - `BarBotConfig`: machine settings. Settings sent to the mainboard are limited to what it accepts, with the limits taken from the protocol spec: `pump_power` and `pump_power_sirup` are percentages 1..100 (`PUMP_POWER_MIN`/`MAX`, `SetPumpPower`), `cleaning_time` is 101..10000 ms (`CLEANING_TIME_MIN`/`MAX`, `Clean`), and `stirring_time` is at least 1000 ms (`STIRRING_TIME_MIN`, `Mix`). `load()` limits stored values with a warning, and the admin pages use the same constants (Maschine, Reinigen and Module, B-060). The stirring time is stored in ms, but `Mix` takes whole seconds: send it with `stirring_seconds()`.
  - `PortConfiguration`: which ingredient is on which of the 12 pumps.
  - `ingredients.py`: the fixed ingredient list. Identifiers are lowercase German (`'rum weiss'`, `'saft zitrone'`, `'ruehren'`) and recipe YAML uses them.
- **`logic/recipes/`:** `Recipe`/`RecipeItem`, `RecipeCollection` (loads YAML), `Order`, `PartyCollection`.
- **`gui/`:**
  - `main_window.py`: holds the main window.
  - `view/{user,admin,general}/`: one `View` subclass per screen. Screens switch through `switch_view_trigger`.
  - `controls/`: custom touch widgets (keyboard, numpad, list selector, …).
  - `asset/`: holds the icons, the bundled Inter font (`fonts/`, loaded by `common.load_fonts()`) and the `main.qss` stylesheet.
  - **Look (B-044):** the machine's front: brushed steel with black 3D printed parts. Controls are dark, slightly see-through plastic, with no color accent; the main action of a page is the same plastic, darker and bold (class `PrimaryButton`). The header is a lighter steel plate with the logo and the navigation engraved into it (`common.engrave()`). Views style widgets through their `class` property (`NavButton`, `RecipeCard`, `PrimaryButton`, …), not inline styles.
  - **Navigation:** `UserView` marks the button of the page shown (`active` property, underlined), `_set_current_navigation_item()` changes it (editing a recipe marks none). Pages in the navigation don't repeat their name as a title; pages outside it (ordering, editing) keep theirs. Admin pages replace the navigation with the admin bar (B-051): "Admin" on the overview, "‹ Admin / <Seite>" on the pages below it (`AdminView._show_admin_page()`; "‹ Admin" goes back to the overview), and "Beenden ✕", which leaves the admin area for the recipe list. `test_look.py` covers this and checks that every image and font exists, and that no admin page is wider than the screen (with `WIDTH_RESERVE_PX` to spare: the Pi draws text a little wider). A page's fixed part above the scrolled content (`_fixed_content`: the list's filters, the title of a page outside the navigation) is shown, with an edge below it, only while it holds a widget that isn't hidden; an empty one is hidden, so the content starts right below the navigation (B-053, `_FixedAreaWatcher`). Parts of a page get a `section_title()` (class `SectionTitle`), buttons that belong together a `button_row()`; keep version numbers out of long button texts.
  - **Admin home (B-060):** sorted by the party evening, not one list. A status strip of the boards (`admin/boards.py`: ready, missing = turned on but not found, unused), which opens Module; "Party-Abend" with the steps in order (1 Rezeptset, 2 Flaschen, 3 Pumpen füllen, 4 Reinigen) and "Herunterfahren" (asks first); "Einrichten" (Module, Licht & Bildschirm, Maschine) for hardware changes; "Wartung" (Rezepte, Updates, System) for the rare and the debug things. Every entry is an `overview_tiles.tile()`: its name is the button's text, a label inside says what is behind it. A setting lives on the page of what it controls (no "Einstellungen" page): the boards' switches and values and the balance calibration on Module, speed and pump power on Maschine, the cleaning time on Reinigen. AdminView has the field helpers (`_setting_row()`, `_store_settings()`). Rezeptset and Flaschen end with "Weiter" to the next step; Flaschen shows "Speichern" only after a change. Pumpen füllen (`PrimingState`) draws `PRIMING_ML` from each port into a glass; a port where the board answers `INGREDIENT_EMPTY` is marked "nichts angekommen" and the next one follows. `test_admin_menu.py` covers it.
  - **Images:** `Background.png`, the checkboxes and the light icons are made by `tools/make_gui_assets.py` (needs Pillow). Run it again after changing it, and commit the images.

## Data and recipes

- **Runtime data:** stored under `~/.config/barbot/` (`recipes/`, `old_recipes/`, `orders/`, `log/`). `logic/config/directories.py` creates these folders as soon as it is imported. The `BARBOT_DATA_DIR` environment variable overrides the location. It is read once at import time, and `barbot-setup` honours it too.
- **Test isolation:** `raspberry/conftest.py` sets `BARBOT_DATA_DIR` to a fresh temp folder before anything imports `barbot`, so the tests never touch the real `~/.config/barbot`. All tests in a run share that folder. Don't write tests that depend on files in the user's config, and don't move `conftest.py` into the package (it has to load first). `test_isolation.py` guards this.
- **Recipe sets (B-049):** every folder in `recipe-collections/` is a recipe set: a `set.yaml` (`name`, `description`, `by_hand`: German text naming what is added by hand, e.g. "Cola, Sprite", and `pumps`: at most 12 ingredient identifiers) and the set's recipes. Each recipe file has `created`, an optional `post_instruction` (German), an optional `top_up`, and `items` as a list of `{amount, ingredient}`. The amount unit is cl, and `ruehren` (stir) is a pseudo-ingredient whose amount is ignored (the machine stirs for `stirring_time`). `test_every_recipe_set_fits_the_pumps` checks every folder: a valid `set.yaml`, and every recipe uses only its pumps (plus stirring and sugar), and its top-up is named in `by_hand`. `logic/recipes/recipe_set.py` loads them (`get_recipe_sets()`, never raises). `BarBotConfig.recipe_set` names the active set (default `standard-set`, which is also the fallback for an unknown one, `active_recipe_set()`). `RecipeCollection(set_directory)` loads the user's own recipes from `recipes/` and the active set's recipes read-only (`is_fixed`) straight from the package; a user recipe with the same file name hides the set recipe. The list marks set recipes with a small book icon (`book.png`) next to the name; the user's own have no mark, so names don't wrap. Admin → 1 Rezeptset switches the set: `plan_ports()` keeps ingredients the new set shares on their ports and puts the others on the freed ones, the screen lists every port as it will be (changed ones say what they replace, "(statt Gin)", or "(neu)"; the whole list is what you need to set the machine up from the shelf) and the `by_hand` text, and "Wechseln" saves ports and config and reloads the recipes.
- **Top-ups (B-050):** drinks poured by hand after mixing (Cola, Sprite, …) are `TopUp`s (`get_all_top_ups()` in `logic/config/ingredients.py`, with a colour), stored as `top_up: <identifier>` in the recipe and chosen with "Auffüllen:" in the editor. An unknown top-up makes the recipe invalid. When a recipe has no `top_up` and its `post_instruction` is an old text like "Mit Cola auffüllen" (also "Soda" = Sprudelwasser), loading turns it into the field and empties the text; the file changes on the next save. The list shows "+ Cola auffüllen" (class `RecipeTopUp`) and fills the glass to `TOP_UP_FILL_LEVEL` in the top-up's colour; the mixing-done screen shows `Recipe.instructions_after_mixing`. `test_top_ups.py` covers it.
- **Recipe validation:** `load_recipe_from_yaml`/`load_recipe_from_file` return `None` and log a warning for anything invalid, and `RecipeCollection.load()` skips those files. Invalid means: unreadable or not UTF-8, broken YAML, missing `created` or `items`, a `created` that isn't a date, an unknown ingredient or top-up, or an amount that isn't a positive number. Loading must never raise, because it runs before the GUI starts.
- **Recipe names:** a recipe's file is `recipe_file_name(name)`: letters, digits and ` ._-`, spaces collapsed (`clean_recipe_name`). `RecipeCollection.add()` stores the cleaned name and refuses an empty one or one whose file another recipe (user or set) already uses (`name_is_taken`), so "Hey!" and "Hey?" can't overwrite each other. A loaded recipe remembers its file (`Recipe.filename`), and `remove()` moves exactly that file to `old_recipes/` as `<name>_001.yaml`, `_002`, … `replace(original, edited)` (the edit screen) saves the edited recipe first, archives a copy of the original, swaps the new file in and only then removes the original's file, so no failing step loses a version. Set recipes (`is_fixed`) are never saved or removed; `replace()` with a set recipe as the original saves the edited one as the user's own, which then hides the set recipe.
- **Config, ports and orders:** `BarBotConfig.load()`, `PortConfiguration.load()` and the party statistics never raise on a broken file. Broken YAML, a wrong top-level type, values of the wrong kind, unknown ports or ingredients, and broken order entries are logged as warnings and fall back to the default or are skipped. A broken `config.yaml` or `ports.yaml` is not overwritten at startup; only a missing one is written with defaults. `test_config_files.py`, `test_party_files.py` and `test_recipe_names.py` cover this.
- **Hypothesis:** the round-trip tests use Hypothesis. `conftest.py` loads a derandomized profile, so every run checks the same examples and the coverage gate stays deterministic.
- **Recipe dates:** `created` is normally a YAML timestamp with a four-digit year, and the app always saves it that way. Text dates are accepted too: ISO text, and hand-written two-digit years (`24-05-17 10:59:49` = 2024-05-17). `RecipeCollection.load()` rewrites such a `created:` line in the user's own recipe files to the four-digit form (`fix_date_format=True`). It never rewrites set recipes or any other folder, so tests reading `recipe-collections/` don't change the repo. `test_recipe_files.py` covers this, including every shipped recipe.
- **Logs:** always written to `~/.config/barbot/log/` (`barbot/logging_setup.py`). When stdout is a terminal they also go there, colored by level (`NO_COLOR` turns the color off); the autostart has no terminal, so it only writes the file. `--log` logs to stdout even when it is a pipe. Uncaught exceptions also go to a `#Exception …txt` file in the log folder.

## Hardware replay (real mainboard)

`barbot/test/hardware/` replays the protocol transcripts against a connected
mainboard. It is marked `hardware` and skipped unless `BARBOT_HARDWARE` is set,
so normal runs and CI skip it.

```bash
BARBOT_HARDWARE=COM4 python -m pytest -rs barbot/test/hardware               # PC: WSL or Windows, board paired over Bluetooth
BARBOT_HARDWARE=30:AE:A4:9C:9E:7A python -m pytest -rs barbot/test/hardware  # Pi: native RFCOMM socket
```

- **Link:** `board_link.py`. A COM port goes through `serial_relay.ps1` (run with `powershell.exe`), because WSL can't open Windows COM ports. A MAC address uses an RFCOMM socket. On Windows, pick the *outgoing* Bluetooth COM port: its device ID contains the board's MAC, the incoming one's is all zeros. Pairing again can swap the numbers.
- **One connection at a time:** the ESP32 accepts a single Bluetooth connection. Stop the BarBot app on the Pi first, or the PC can't connect (Windows then fails after about 60 s).
- **It moves and pumps:** the platform travels and the pumps run. Run it without liquids connected. It sends the default speed, accel, pump power and balance calibration from `BarBotConfig` first. These live in the mainboard's RAM only, and the Pi sends its own values again on its next connect.
- **Boundary cases:** the generated ones (`boundaries.yaml`) run when the value is refused (NAK only). Accepted values only run for `Delay` (`BOUNDARY_ACCEPTED_ON_HARDWARE`); the others would move, pump or change settings.
- **Physical setup:** cases that need a glass, no glass, or an extension board skip when it isn't there (`NEEDS`). Run it once with an empty glass on the platform and once without, to cover all of them. Cases that need liquid or a fault are never run (`NOT_ON_HARDWARE`). Known firmware bugs are strict xfails (`KNOWN_FIRMWARE_BUGS`).
- **Setups by hand:** situations the board can't report are declared with `BARBOT_HARDWARE_SETUP` (`SETUPS`):
  - `crusher_cover_open`: glass on the platform, crusher cover open. Runs `crush_cover_open`.
  - `board_starting`: `test_commands_ignored_during_startup_on_hardware`. Move the platform to the far end (`Move 800`), start the test, switch the board off once it has connected and on again right away. Homing from the far end takes about 10 s. Windows needs about 15 s to reconnect when the board was off for 5 s, so a long power-off misses the window. The failure message prints a timeline.
- **What it relaxes:** heartbeat counts, and numbers that depend on the machine (weights, connected boards, the weight left in an `ERROR`). Everything else must match the transcript exactly.

## GUI tests with the real bot

`barbot/test/gui/machine.py` builds the real `BarBot` and `MainWindow` on the
scriptable fake mainboard (`Machine`), with every data folder in a temp
directory (`use_temporary_data`), and acts as the user: `tap()` a button by its
text, `tap_next_to()` a recipe's icon button, `type_text()` on the on-screen
keyboard, `choose()` in a list selector, `enter_number()` on the numpad,
`open_admin()`. It records the busy-view screens and every splash note (`MainWindow.splash_shown`), the bot's notices included.
`stop()` processes the deletes of closed screens, as the app's event loop
does: left pending, they were freed later in pieces and crashed unrelated tests.
`type_text()` gives the press to the screen's event filter (a press sent to the
hidden test window never arrives), `enter_number()` sends an Enter event.

- `test_flows.py`: the user flows end to end (order with ice and straw,
  create/edit/delete a recipe, single ingredient, admin login, tare and
  calibration, cleaning, ports, settings), checking the commands sent and the
  files written.
- `test_dialogs.py`: the dialog table, see below.

## Dialog table (GUI)

`barbot/test/gui/test_dialogs.py` has one row per dialog: the mainboard
situation, the `UserMessageType` shown, its text and buttons, the button the
user presses and what follows (commands sent, orders saved, back to idle). Every
row runs the real `BarBot` and `MainWindow` on the scriptable fake mainboard; a
test checks that every `UserMessageType` has a row, so a new message needs one.
It also aborts every running step (draft, stirring, ice, straw, cleaning). The
state machine's own waits run on a fake `time` (`FastTime`), and the screen is
recorded on every message, so short-lived messages are checked too.

## Coverage (CI)

The "Python tests (3.13)" job measures branch coverage of `barbot` (settings in
`[tool.coverage]` in `pyproject.toml`, tests excluded). On a pull request it
measures the base commit the same way and fails if the total (statements plus
branches) is lower; `ci/compare_coverage.py` does the comparison and writes the
table to the job summary. Coverage is deterministic here, so even one uncovered
new line fails: add a test for it rather than lowering the bar.

## Mutation testing (by hand, B-023)

`mutmut` changes `barbot/logic/` one small edit at a time (a `<` becomes `<=`, a
constant changes, a call is dropped) and runs the whole test suite on each
mutant (the GUI tests too: they are the ones that run the real `BarBot`). A
mutant that survives is code whose change no test notices. Run it now and
then, not in CI (about 75 minutes on 4 cores):

```bash
pip install mutmut
QT_QPA_PLATFORM=offscreen mutmut run --max-children $(nproc)
mutmut results                  # the surviving mutants
mutmut show <mutant name>       # its diff
mutmut run <name> <name> ...    # run only these mutants again, after adding tests
```

- **Config:** `[tool.mutmut]` in `pyproject.toml`. `protocol_spec.py` (generated) and the mockup connection (a test tool) are not mutated. mutmut works in a copy in `raspberry/mutants/` (ignored by git), so the rest of the package and the tests are listed in `also_copy`.
- **Tests under mutmut:** it runs several test sessions in one process and imports `conftest.py` again in its forked children. `conftest.py` copes: a child keeps its parent's test data folder, and each session creates the folders again. Tests find the repository root by searching for `protocol/protocol.yaml` (`REPO_ROOT` in `test/protocol/transcripts.py`), not by counting parent folders.
- **Reading the result:** a survivor is either a missing assertion (add a test), a change that does nothing (equivalent: ignore it), or behaviour nobody needs (remove the code). Most survivors are equivalent: log message text and arguments, `encoding="utf-8"` (the default on the Pi), start values that are always overwritten. `mutmut results` lists them all; skip the ones in a `logging.` call first. The first run's review is in `BACKLOG_DONE.md` (B-023 and B-048, which lists the equivalent ones).
- **Running mutants again after new tests:** `mutmut run <name> ...` uses the tests in `mutants/`, which were copied at the first run: copy the changed test files there first (`cp barbot/test/logic/test_x.py mutants/barbot/test/logic/`). Changing a mutated source file regenerates and renumbers its mutants.

## Conventions

- Add type hints and a short docstring to every public method. This matches the existing code.
- Use `logging` (module level), never `print`, except in the CLI tools.
- Keep new logic testable without hardware. Use `MainboardConnectionMockup` and add tests under `barbot/test/logic` or `barbot/test/gui` (`qtbot` fixture).
- Call firmware commands by their generated name (`self._mainboard.do(Command.DRAFT, port, weight)`), and take limits from `COMMANDS` rather than writing the numbers again (see `PUMP_POWER_MIN`/`PUMP_POWER_MAX`).

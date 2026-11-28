# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused.

## B-001: Firmware release zip is missing `sugar.hex`
**Area:** CI · **Priority:** high

`.github/workflows/raspberry_archive.yml` runs `zip Firmware.zip sugar.hex`
(capital F), while every other step writes to `firmware.zip`. On Linux these
are different files, so the published `firmware.zip` doesn't contain the sugar
board firmware, but `flash.bat` offers it (`Z - Zucker`). Confirmed in release
v4.6.0: its `firmware.zip` contains balance, mixer, straw, crusher and mainboard only.

**Done when:** the step writes to `firmware.zip` and a release archive contains `sugar.hex`.

## B-002: Released firmware always reports version v99.99.99
**Area:** CI, firmware · **Priority:** high

`firmware/shared/Version.h` holds the placeholder `FIRMWARE_VERSION "v99.99.99"`,
and the release workflow only writes the tag into `raspberry/pyproject.toml`,
never into `Version.h`. Every released mainboard therefore reports 99.99.99, so
Python version gates (`Mainboard.supports_is_idle_command`, see the root
`CLAUDE.md`) always treat it as the newest firmware. Confirmed in release v4.6.0: `mainboard.bin`
contains the string `v99.99.99`.

**Done when:** the workflow writes the tag (`v<major>.<minor>.<patch>`) into `Version.h` before building, and `GetFirmwareVersion` returns the tag on a released build.

## B-003: Shipped recipes are probably missing from a normal pip install
**Area:** raspberry · **Priority:** high

`raspberry/barbot/setup.py` copies recipes from
`Path(__file__).parent.parent / "recipe-collections" / "standard"`, which is
outside the `barbot` package. `MANIFEST.in` only affects the sdist, so a
non-editable install (`install.sh` in release mode: `pip install git+…`)
likely doesn't install `recipe-collections/`, and `barbot-setup` prints
"No recipes found". This came with the commit that moved the recipe collections
to `raspberry/recipe-collections`. Not yet confirmed with a real wheel install.

**Done when:** a non-editable install (`pip install .` into a fresh venv) followed by `barbot-setup` copies the standard recipes.

## B-004: Three Python tests fail on master
**Area:** raspberry tests · **Priority:** medium

`QT_QPA_PLATFORM=offscreen python -m pytest -q` in `raspberry/` gives
113 passed, 3 failed:
- `barbot/test/test_setup.py::test_setup_main`: `shutil.copy2` is never called. The mocks probably don't match the new recipe path (see B-003).
- `barbot/test/gui/test_gui.py::TestGui::test_single_ingredient`: `'Draft' in command_history` fails because the history is empty.
- `barbot/test/gui/test_gui.py::TestGui::test_order_recipe`: `IndexError` at line 90.

**Done when:** the full suite passes headless.

## B-005: AVR size check uses ATmega8 limits
**Area:** firmware · **Priority:** medium

The `atmega_usbasp` env (what CI builds) uses `board = usbasp`, whose board
definition has ATmega8 limits (1 KB RAM, 8 KB flash). `board_build.mcu =
atmega328p` doesn't change them. Balance is already at 85% of that 8 KB, so it
can fail the size check although it fits the real chip (2 KB / 32 KB).

**Done when:** the `atmega_usbasp` env in all five AVR `platformio.ini` files sets `board_upload.maximum_size = 32768` and `board_upload.maximum_ram_size = 2048`, and the builds report against those limits.

## B-006: pytest `testpaths` points to a folder that doesn't exist
**Area:** raspberry · **Priority:** low

`raspberry/pyproject.toml` has `testpaths = ["test"]`, but the tests are in
`barbot/test/`. pytest finds them only through its recursive fallback.

**Done when:** `testpaths = ["barbot/test"]` and the `testpaths` note in `raspberry/CLAUDE.md` is removed.

## B-007: Error code comments point to the wrong firmware file
**Area:** raspberry · **Priority:** low

`ErrorType` in `raspberry/barbot/logic/communication/common.py` says the
mainboard codes "must match shared.h". They actually come from `BarBotState_t`
in `firmware/mainboard/include/StateMachine.h`.

**Done when:** the comment names `StateMachine.h` and the note about it in the root `CLAUDE.md` is removed.

## B-008: Release workflow uses outdated actions
**Area:** CI · **Priority:** low

`raspberry_archive.yml` uses `actions/checkout@master` and
`actions/setup-python@v1` with no Python version. Both are unpinned or long
deprecated, and the PlatformIO install changes with every run.

**Done when:** current major versions are used (`actions/checkout@v4`, `actions/setup-python@v5` with an explicit `python-version`), and a tag build still produces the release.

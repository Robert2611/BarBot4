# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-024.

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

Work order: B-012 → B-013 → B-009 → B-011 → B-015 → B-016 → B-010 → B-017 →
B-014 → B-018 → B-019 → B-020 → B-021 → B-022 → B-023.

---

## B-009: One malformed recipe file stops the app from starting
**Area:** raspberry · **Priority:** high

`load_recipe_from_file()` in `raspberry/barbot/logic/recipes/recipe.py` lets
exceptions through: a file without `created` raises `KeyError`, broken YAML
raises `ParserError` (both confirmed). `RecipeCollection.load()` runs in
`__main__.run()` before the GUI opens, so a single bad file prevents the app
from starting. The comment "all errors are handled by the try catch" refers to
a try/except that doesn't exist.

**Done when:** malformed recipe files are skipped with a logged warning, the other recipes still load, and tests cover missing keys, broken YAML, an empty file and an unknown ingredient.

## B-010: Mainboard protocol buffer has no length check
**Area:** firmware · **Priority:** high

`Protocol::update()` in `firmware/mainboard/src/Protocol.cpp` copies every
incoming character into `msg[PROTOCOL_MAX_MSG_SIZE]` (60 bytes) with
`*msg_ptr++ = c` and never checks the length. A line longer than 60 characters,
or Bluetooth noise without `\r`/`.`, overwrites memory on the ESP32.

**Done when:** over-long input is discarded (or answered with NAK) without writing past the buffer, covered by a firmware native test (B-016). Do this after B-016 so the fix is tested and the characterization tests show nothing else changed.

## B-011: `barbottools` finds no error codes
**Area:** raspberry · **Priority:** low

`get_errors()` in `raspberry/barbot/barbottools.py` looks for
`enum BarBotStatus_t`, but the enum in `StateMachine.h` is `BarBotState_t`, so
it returns `{}` (confirmed). Also fix the invalid escape sequences in its regexes
(`SyntaxWarning` at lines 14, 43, 203).

**Done when:** `get_errors()` returns the codes 33–42 from the current `StateMachine.h`, a test checks that, and no `SyntaxWarning` is emitted.

## B-012: Tests read and write the real `~/.config/barbot`
**Area:** raspberry tests · **Priority:** high (foundation)

`logic/config/directories.py` fixes the data folder to `~/.config/barbot` at
import time and creates it. Running the tests creates or overwrites
`config.yaml` and `ports.yaml` there, and test results depend on what is stored
(the cause of the failures fixed in B-004). On the Pi, a test run can change
the real machine's settings.

**Done when:** the data folder is configurable (for example a `BARBOT_DATA_DIR` environment variable read by `directories.py`, defaulting to `~/.config/barbot`), a session-wide fixture points it at a temp folder, and running the full suite leaves `~/.config/barbot` untouched.

## B-013: CI doesn't run on pull requests
**Area:** CI · **Priority:** high (foundation)

The only workflow (`raspberry_archive.yml`) runs on tags. Nothing checks a PR.

**Done when:** a workflow runs on every PR and push to `master`: the Python suite headless (`QT_QPA_PLATFORM=offscreen`), all six firmware builds, and (once they exist) the firmware native tests and the generated-files check (B-017).

## B-014: Fake mainboard waits in real time
**Area:** raspberry tests · **Priority:** medium

`MainboardConnectionMockup` uses `time.sleep` for DO/GET/SET durations, so
scenario tests are slow and timing-dependent.

**Done when:** tests can run the fake mainboard without real waiting (injectable clock or zero durations), and the existing suite gets faster without losing tests. `barbot-demo` keeps its realistic delays.

## B-015: Protocol characterization tests, Python side
**Area:** raspberry tests, protocol · **Priority:** high · **Before:** B-017

Pin today's wire format as transcripts, for example
`raspberry/barbot/test/protocol/transcripts/*.yaml`: request line → exact
response lines. Cover every command in `firmware/mainboard/src/main.cpp`
(`addCommands()`), valid and invalid parameters (NAK), each error code
(`ERROR <cmd> <code> <param>`), `ABORT` during a DO command, `STATUS` heartbeat
lines in between, and the startup phase where commands are ignored. Source of
truth: the firmware at the version on the user's board, checked against real
Pi logs (they record every `->`/`<-` line) where possible.

A replay connection feeds the recorded responses to `Mainboard` and asserts the
exact lines sent and the `CommunicationResult` returned (including retries).

**Done when:** the transcripts exist, the replay tests pass on the current code, and `CLAUDE.md` says transcripts may only change on purpose (a protocol change), never to make a refactor pass.

## B-016: Protocol characterization tests, firmware side
**Area:** firmware tests, protocol · **Priority:** high · **Before:** B-017

Run `Protocol.cpp` and the command table natively (PlatformIO `native`
environment + Unity, fake `Stream`, stubbed `StateMachine`/`millis`) and replay
the B-015 transcripts against it: each request must produce exactly the recorded
response lines. Only behaviour-neutral restructuring is allowed to make the code
testable (for example moving `addCommands()` out of `main.cpp`). Add native tests
for `WireProtocol` encoding as well.

Optional hardware check: a pytest marker (for example `-m hardware`) that runs
on the Pi and replays only harmless commands (`Get*`, `IsIdle`, `Delay`, LED
commands) against the real mainboard, to confirm the transcripts match the
firmware actually on the board.

**Done when:** `pio test -e native` passes against the same transcripts as B-015 on the current firmware, runs in CI (B-013), and the hardware run has been done once on the user's machine.

## B-017: Shared protocol spec with generated code
**Area:** protocol · **Priority:** high · **After:** B-015, B-016

`protocol/protocol.yaml` plus a generator (`protocol/generate.py`) that writes
committed files: a C++ header for the mainboard and AVR boards, a Python module,
and a Markdown protocol page. The spec holds: commands (type, parameters with
min/max, `since` firmware version), error codes with explicit numbers, board I2C
addresses and their command bytes, LED modes, the firmware version encoding.

Hand-written code keeps the behaviour (what each command does) and uses the
generated names, ranges and codes. `BarBotState_t` stays one enum; its error
entries take their values from the generated header. Python version gates
(`supports_*`) are generated from `since`.

**Done when:** both sides use the generated files, the "Changes that touch both sides" table in `CLAUDE.md` is replaced by a pointer to the spec, CI fails when generated files are out of date, and **B-015 and B-016 pass unchanged**.

## B-018: Scriptable fake mainboard and protocol error scenarios
**Area:** raspberry tests, protocol · **Priority:** high · **After:** B-017

Build the fake mainboard from the spec (commands, parameter counts and ranges,
error codes) and let each test script its answers: NAK, ERROR with each code,
garbage lines, lines split across reads, interleaved STATUS, disconnect
mid-command, no answer. Test `Mainboard.do`/`set`/`get` retries and how each
state in `logic/core/states.py` reacts. Generate per-command cases from the spec
(valid, boundary and invalid values, wrong parameter counts).

**Done when:** every command and every error code from the spec has at least one test through the state machine, and `mockup.py`'s hand-written `commands` table is gone.

## B-019: Recipe and config file tests
**Area:** raspberry tests · **Priority:** high

- Save/reload round trips with generated data (Hypothesis) for `Recipe`,
  `PortConfiguration`, `BarBotConfig` and party orders.
- A corpus of broken files (missing keys, broken YAML, empty, unknown
  ingredient, BOM, umlauts): skip and log, never crash (see B-009).
- Recipe names: `/`, `!`, umlauts, two names that map to the same file name,
  renaming (old file must not stay behind), deleting (moves to `old_recipes`),
  fixed recipes that can't be changed.
- Every file in `recipe-collections/` loads and uses only known ingredients.

**Done when:** these tests exist and pass, and every bug they find is fixed or added here as a new item.

## B-020: Dialog table tests
**Area:** raspberry tests, GUI · **Priority:** high · **After:** B-018

One table, one test per row: mainboard situation → `UserMessageType` shown →
text and buttons in the busy view → what each button does next (commands sent,
state reached). Cover all 19 `UserMessageType` values, abort at every step,
glass removed while drafting, and each board missing. Use `qtbot.waitUntil`
instead of fixed sleeps.

**Done when:** every `UserMessageType` has a row, and each row drives the real `BarBot` and `MainWindow` with the scriptable fake mainboard.

## B-021: GUI user flow tests
**Area:** raspberry tests, GUI · **Priority:** medium · **After:** B-018

End-to-end flows through the GUI: order a recipe, create/edit/delete a recipe,
single ingredient, admin login, balance calibration, cleaning, port setup,
settings. Assert the commands sent and the files written.

**Done when:** each flow has a test that clicks through the real views and checks the result.

## B-022: Branch coverage in CI
**Area:** CI · **Priority:** medium

Report branch coverage (`pytest-cov`) in CI and fail a PR when coverage drops.
Add `.coverage` and `htmlcov/` to `raspberry/.gitignore`.

**Done when:** PRs show branch coverage and a drop fails the check.

## B-023: Occasional mutation testing
**Area:** raspberry tests · **Priority:** low

Run a mutation testing tool (for example `mutmut`) on `logic/` from time to time
to find code where tests pass even when it's changed, i.e. weak assertions.

**Done when:** there's a documented command to run it, and one run's surviving mutants have been reviewed and turned into tests or backlog items.

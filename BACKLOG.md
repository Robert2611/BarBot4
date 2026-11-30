# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-031.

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

Work order: B-010 → B-026 → B-030 → B-027 → B-017 →
B-014 → B-018 → B-019 → B-020 → B-021 → B-022 → B-023. B-028 needs the real
machine and is done whenever it is available (before flashing a release with
B-010, B-026 or B-030).

---

## B-010: Mainboard protocol buffer has no length check
**Area:** firmware · **Priority:** high

`Protocol::update()` in `firmware/mainboard/src/Protocol.cpp` copies every
incoming character into `msg[PROTOCOL_MAX_MSG_SIZE]` (60 bytes) with
`*msg_ptr++ = c` and never checks the length. A line longer than 60 characters,
or Bluetooth noise without `\r`/`.`, overwrites memory on the ESP32.

**Done when:** over-long input is discarded (or answered with NAK) without writing past the buffer, covered by a firmware native test (B-016). Do this after B-016 so the fix is tested and the characterization tests show nothing else changed.

## B-014: Fake mainboard waits in real time
**Area:** raspberry tests · **Priority:** medium

`MainboardConnectionMockup` uses `time.sleep` for DO/GET/SET durations, so
scenario tests are slow and timing-dependent.

**Done when:** tests can run the fake mainboard without real waiting (injectable clock or zero durations), and the existing suite gets faster without losing tests. `barbot-demo` keeps its realistic delays.

## B-026: Aborting while crushing ice starts the crusher
**Area:** firmware · **Priority:** high

In `StateMachine::update()` (`firmware/mainboard/src/StateMachine.cpp`), the abort
branch shared by Drafting, CrushingIce and DispensingSugar calls
`crusher->StartCrushing()` for CrushingIce, where it should stop it
(`StopCrushing()`). The wire protocol is unaffected (it still answers
`ERROR Crush 41 …`).

**Done when:** abort stops the crusher, covered by a firmware native test once B-016 exists, and the transcripts still pass.

## B-030: The mainboard reports a good mix as failed
**Area:** firmware · **Priority:** high

Found by the hardware replay (B-028). The mixer board answers
`MIXER_CMD_GET_SUCCESSFUL` with `!error` (`firmware/mixer/src/main.cpp`), but
`StateMachine::update()` (`firmware/mainboard/src/StateMachine.cpp`, `Mixing`)
sets `ErrorMixingFailed` when the flag is true and `Idle` when it is false. A
mix that worked ends with `ERROR Mix 38 0`, a mixer that timed out with
`DONE Mix`. The Pi ignores the result of `Mix` (`logic/core/states.py`), which
is why nobody noticed; once it doesn't, every stir would show an error.

While there: `MixerBoard::IsMixing()` returns after the first attempt, so its
retries and the "two similar results" check never happen.

**Done when:** a good mix ends with `DONE Mix` and a timed-out one with `ERROR Mix 38`, the transcripts still pass, and `mix_success` is removed from `KNOWN_FIRMWARE_BUGS` in `raspberry/barbot/test/hardware/` after a hardware run passes on the flashed board.

## B-027: The Pi could send decimal numbers the firmware splits
**Area:** raspberry, protocol · **Priority:** medium

The firmware ends a line at `.` as well as `\r` (transcript `dot_ends_a_line`):
`SetSpeed 200.5` runs `SetSpeed 200` and then answers `NAK 5`, which arrives as
the answer to the next command. `Mainboard.send_command()` formats parameters with
`str()`, so a float from the config or a calculation would be sent as is. Today
every call site passes integers.

**Done when:** `Mainboard.send_command()` refuses (or rounds and logs) non-integer parameters, with a test. B-017 can then take over parameter types and ranges from the spec.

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

The transcripts don't pin parameter limits yet: in B-016, making `Draft` accept
0 g still passed every test. Generate boundary transcript cases from the spec's
min/max (just inside and just outside each limit), so both replays check them.

**Done when:** both sides use the generated files, the "Changes that touch both sides" table in `CLAUDE.md` is replaced by a pointer to the spec, CI fails when generated files are out of date, boundary cases for every parameter exist, and **B-015 and B-016 pass unchanged**.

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

**Status (2026-11-29):** the replay exists (`raspberry/barbot/test/hardware/`, documented in `raspberry/CLAUDE.md`) and passed on the user's machine against v4.6.0, over Bluetooth from WSL (COM port relay). With and without a glass, every case that can run on a dry machine matched, except `mix_success`, which found B-030. On 2026-11-30 `crush_cover_open` passed as well (cover opened by hand, `BARBOT_HARDWARE_SETUP=crusher_cover_open`). `straw_empty` can't happen on the machine: the straw board has no empty detection. `commands_ignored_during_startup` has an opt-in test but hasn't passed yet: Windows took about 15 s to reconnect after a power cycle, and homing from the far end lasts about 10 s; the first ignored `Draft` was seen just before homing ended. Open: the manual check for the first release with B-010/B-026/B-030, and one run on the Pi to try the RFCOMM transport.

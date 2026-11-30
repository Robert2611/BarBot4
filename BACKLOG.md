# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-033.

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
B-022 → B-019 → B-018 → B-020 → B-021 → B-017 → B-032 → B-023.
B-030 still needs its hardware run. B-028 needs the real
machine and is done whenever it is available (before flashing a release with
B-010, B-026 or B-030).

---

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

**Status (2026-11-30):** fixed in the firmware (PR #19): `StateMachine` treats
the mixer's flag as "successful", and `MixerBoard::IsMixing()` retries and waits
for two equal answers. Covered by `firmware/mainboard/test/test_state_machine`.
Open: flash the board, run the hardware replay (the strict xfail on
`mix_success` then fails because the case passes), and remove `mix_success`
from `KNOWN_FIRMWARE_BUGS`.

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
**Area:** raspberry tests, protocol · **Priority:** high

Split on 2026-11-30: this item is the part that doesn't need the spec. The
spec-driven part is B-032.

Let each test script the fake mainboard's answers: NAK, ERROR with each code,
garbage lines, lines split across reads, interleaved STATUS, disconnect
mid-command, no answer. Keep the hand-written `commands` table in `mockup.py`
for now. Test `Mainboard.do`/`set`/`get` retries and how each state in
`logic/core/states.py` reacts. Use `InstantClock` (B-014) so nothing waits.

**Done when:** a test can script every kind of answer above, and every error code in `ErrorType` and every `Mainboard` retry path has at least one test through the state machine.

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
**Area:** raspberry tests, GUI · **Priority:** high · **After:** B-018 (not B-032)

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

## B-031: Sugar dispensing asks the crusher board for errors
**Area:** firmware · **Priority:** low

In `StateMachine::update()` (`firmware/mainboard/src/StateMachine.cpp`), the
`DispensingSugar` error check calls `crusher->GetError(&sugar_error)` instead of
`sugar_board->GetError(...)`. A sugar dispenser timeout is never reported, and
without a crusher board the check fails with `ErrorI2C`. The sugar board isn't
released to users yet, so nobody has hit it.

**Done when:** the check asks the sugar board, covered by a test in `firmware/mainboard/test/test_state_machine`.

## B-032: Fake mainboard built from the protocol spec
**Area:** raspberry tests, protocol · **Priority:** medium · **After:** B-017, B-018

The spec-driven part split off from B-018. Build the fake mainboard's command
table (commands, parameter counts and ranges, error codes) from the spec, and
generate per-command cases from it: valid, boundary and invalid values, wrong
parameter counts.

**Done when:** every command and every error code from the spec has at least one test through the state machine, and `mockup.py`'s hand-written `commands` table is gone.

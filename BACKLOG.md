# Backlog (open)

Only open items live here. When an item is done, move it to `BACKLOG_DONE.md`
with the date and the PR or commit that closed it. New items get the next
free ID; IDs are never reused. The next free ID is B-037.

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

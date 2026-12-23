# BarBot4

Automated cocktail machine. A Raspberry Pi runs a PyQt5 touch GUI and the drink
logic, and sends commands over Bluetooth to an ESP32 mainboard. The mainboard
drives the platform stepper and pumps and talks to AVR extension boards over I2C.

```
Raspberry Pi (raspberry/, Python)
   │  Bluetooth serial, text protocol
   ▼
Mainboard (firmware/mainboard, ESP32)
   │  I2C, WireProtocol (firmware/shared)
   ▼
Balance (required) · Mixer · Straw · Crusher · Sugar   (firmware/<board>, ATmega328p)
```

## Layout

- `raspberry/`: Python package `barbot` (GUI, state machine, recipes). See `raspberry/CLAUDE.md`.
- `firmware/`: one PlatformIO project per board plus `firmware/shared/`. See `firmware/CLAUDE.md`.
- `CAD/`: Solid Edge parts (`.par`, `.asm`) and STL exports. Binary files, don't edit them.
- `elektronik/`: PCB designs and schematics. Binary files, don't edit them.
- `info/`: datasheets and reference notes. `info/Protocol Chart.png` shows the Pi ↔ mainboard message flow.

## Changes that touch both sides

`protocol/protocol.yaml` is the one place for every value the Pi, the mainboard
and the extension boards share: command names, parameter counts and ranges, the
`since` firmware version of newer commands, error codes, board I2C addresses and
command bytes, LED modes and the firmware version encoding. After changing it, run

```bash
python protocol/generate.py
```

and commit the generated files: `firmware/shared/ProtocolSpec.h`,
`raspberry/barbot/logic/communication/protocol_spec.py` and
`protocol/transcripts/boundaries.yaml`. CI
fails when they are out of date. Never edit them by hand. What each command
does stays hand-written (`ProtocolCommands.cpp`, `logic/core/states.py`) and
uses the generated names and ranges.

When a Python feature needs a new firmware command, give it a `since` in the
spec and check the generated `Mainboard.supports_<command>_command` (see
`supports_is_idle_command`). Users may still run older mainboard firmware.

**Protocol transcripts:** `protocol/transcripts/*.yaml` pin the Pi ↔ mainboard
wire protocol as firmware v4.6.0 speaks it (format in its `README.md`). Both
sides are replayed against them: the Pi side in `raspberry/barbot/test/protocol/`,
the firmware natively in `firmware/mainboard/host/replay/`, and the real board
with `raspberry/barbot/test/hardware/` (manual, needs the machine). Only change
a transcript when the protocol is changed on purpose, never to make a refactor
pass. A new firmware command needs a success case and a failure case there (a
test enforces this). `boundaries.yaml` is generated from the spec: just inside
and just outside every parameter limit, and one parameter too many and too few
for every command.

## CI

`.github/workflows/ci.yml` runs on every pull request and every push to `master`:
- the Python suite headless on Python 3.11 and 3.13 (the versions on Raspberry Pi OS Bookworm and Trixie)
- branch coverage of the Python app, in the 3.13 job: on a PR it also measures the base commit and fails when coverage dropped (`raspberry/ci/compare_coverage.py`, table in the job summary)
- each of the six firmware builds, with the same environments as the release workflow
- the firmware native tests: the transcript replay and the Unity tests (see `firmware/CLAUDE.md`)
- the protocol spec: the generated files must match `protocol/protocol.yaml`

A PR should be green before it is merged. When you add a new kind of check, add it as a job there.

## Automatic review and merge

Pull requests from `claude/*` branches merge without a human review:

0. **Branch:** agents push their work to a `claude/<topic>` branch and open
   the pull request from there, even when the session names another branch
   (cloud sessions get one like `ccr-…`). This rule is the permission to push
   there. A PR from any other branch misses the automatic merge.

1. **Review:** `.github/workflows/claude-review.yml` runs an independent Claude
   on every push to a PR from a branch of this repository (never forks). It
   follows `.github/REVIEW.md`, posts inline comments (**Blocking:** or **Nit:**)
   and a summary comment. The "Claude review" check fails if anything blocks.
2. **Fixing:** the agent that opened the PR subscribes to its activity and
   handles every review comment:
   - fix it and push, or reply why not
   - resolve the thread once it's handled, including nits
   - never skip or weaken a test to get green
   Each push starts the next review round.
3. **Merging:** `.github/workflows/auto-merge.yml` turns on GitHub auto-merge for
   `claude/*` PRs. GitHub merges once every required check is green and every
   conversation is resolved. Agents never merge or approve.
4. **Round limit:** after 3 rounds without passing, the review check stays red
   and the PR gets the label `needs-human`. A human then reviews and merges by
   hand.
5. **Changes to the reviewer:** the review action only runs when
   `claude-review.yml` is identical to the version on `master`. A PR that
   changes it gets a red check and `needs-human`, so a PR can never change its
   own reviewer.

PRs from other branches get the review too, but are merged by hand. Merging is
not releasing: releases still need a tag pushed by a human (see Releases).

**One-time setup (repository settings, done by the owner):**
- Secret `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`).
- Settings → General → Pull Requests: "Allow auto-merge".
- A ruleset (or branch protection) for `master`:
  - require status checks: all CI jobs ("Python tests (3.11)", "Python tests (3.13)", the six "Firmware build (…)", "Firmware native tests", "Protocol spec") and "Claude review"
  - require conversation resolution before merging
  - no required approvals: agents never approve, and the owner can't approve PRs opened under their own account

  The auto-merge workflow refuses to run while `master` doesn't require these checks.

## Releases

Pushing a tag `v<x.y.z>` runs `.github/workflows/raspberry_archive.yml`. The workflow:
- takes the Pi package's version from git with setuptools-scm (`4.8.0` at `v4.8.0`) and fails if it doesn't match the tag. `pyproject.toml` has no version of its own, and the workflow changes no tracked file before the wheel is built, because that would change the version
- builds the mainboard firmware with the tag as `FIRMWARE_VERSION`, and the Pi package as a wheel with that firmware inside (`raspberry/ci/build_wheel.py`, `barbot/firmware/`)
- builds all six firmware projects with PlatformIO and zips them into `firmware.zip`, together with `flash.bat`, avrdude and esptool. For the mainboard that is four files: bootloader, partition table, otadata and firmware (see "Flash files" in `firmware/CLAUDE.md`)
- publishes the wheel, `firmware.zip` and `raspberry/install.sh` as a GitHub release. A release made by hand on GitHub ("Draft a new release" with a new tag) also creates the tag and starts the workflow, which then adds the files to that release and keeps its name and notes. Until it is done (a few minutes) the release has no wheel

**Dev builds:** started by hand ("Run workflow", only on `master`), the same workflow builds `master` and replaces the prerelease `dev` (it moves the `dev` tag). Its version counts commits since the last tag (`4.8.1.dev3`) and its firmware reports the placeholder `v99.99.99`. Every build passes the commit to the firmware (`-DFIRMWARE_COMMIT`), which reports it with `GetFirmwareCommit`, so the Pi can tell dev builds apart (B-042).

**On the Pi** `install.sh` has three modes (B-040):
- release: installs the wheel of the latest release (`releases/latest` skips prereleases). For releases from before the wheel it builds the tagged source, as before.
- `install.sh --dev`: installs the wheel of the `dev` prerelease
- run inside a git checkout: an editable install (`pip install -e .`). Its firmware is whatever you copy to `barbot/firmware/mainboard_ota.bin` (or point `BARBOT_FIRMWARE` at)

Running it again updates in the same mode. It also adds the udev rule that lets the app set the display's brightness (B-057).

**From the touchscreen** (B-046): Admin → Updates → "Nach Updates suchen" lists the latest release and the `dev` build and installs the chosen wheel with the running venv's pip, runs `barbot-setup`, starts the new version once with `barbot --check-start` and only then restarts the app; if that fails it installs the wheel of the version before again, which it keeps in `~/.config/barbot/wheels/` ("Vorherige Version", "<x> wiederherstellen" goes back to it). `barbot-update [--dev] [--check] [--previous]` is the same on the command line. Not for an editable install, and nothing that needs apt or sudo: that stays with `install.sh`.

## Backlog

- `BACKLOG.md` holds only open items. Read it when picking up work.
- `BACKLOG_DONE.md` is the archive of closed items. Don't read it unless you need the history of an item.
- When you finish an item, move it from `BACKLOG.md` to the top of `BACKLOG_DONE.md` and add `**Closed:** <date> in <PR or commit>`.
- Add new findings to `BACKLOG.md` with the next free ID (`B-xxx`), an area, a priority and a "Done when" line. IDs are never reused.
- **GitHub issues:** when you work on a GitHub issue, give it a backlog item too, with the next free ID and the issue number in its title (`## B-xxx: <title> (issue #<n>)`), so the history stays in the repository. Sum up the issue, add a "Done when" line, and when it's done record what was changed in a **Resolution:** paragraph and close it like any other item. The commit or PR that resolves it says `Closes #<n>`.

## Conventions

- Commit messages use Conventional Commits in English (`feat:`, `fix:`, `refactor:`, `docs:`, `chore:`).
- Code and comments are in English. User-facing GUI text, ingredient names, recipe files and `flash.bat` prompts are in German.
- `master` is the main branch. Never push directly to `master`: push a feature branch and open a pull request against `master`.

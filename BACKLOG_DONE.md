# Backlog (closed)

Archive of finished items, moved here from `BACKLOG.md`. You don't need to read
this file when working on open items. Newest first.

## B-062: The touch keyboard and the messages on the Pi
**Area:** raspberry, GUI · **Priority:** high
**Closed:** 2026-12-21 in PR #74

Found on the machine with v4.7.0:
- Creating or editing a recipe, the keyboard opened in the middle of the screen.
  After tapping the next field ("Vorher") it was gone, but taps still typed
  into a field; only after tapping around it came back.
- Messages like "Zutat wird hinzugefügt" came several times.

**Resolution:** the keyboard, the numpad, the list selector and the splash
messages were windows of their own. On the Pi (Wayland: labwc, Wayfire) a window
can't place itself, so the compositor put the keyboard where it liked, and a tap
on the main window raised that over the keyboard. They are now children of the
main window: the keyboard and numpad at its bottom, the selector over all of it,
the splash in its middle, each raised above the screen. A change of screen closes
an open keyboard. The repeated messages had another cause: `set_view()` connected
a screen's signals every time it was shown, and the Nachschlag screen is shown
again after every action, so each message came once more each time. The window
now disconnects a screen when it leaves. `test_input_overlays.py` covers both.
The tests missed it because they run offscreen, without a window manager, and
drive the keyboard directly; and each flow showed the Nachschlag screen only
once. A follow-up PR added `WindowCheck` to the GUI test `Machine`, which fails
any GUI flow that shows a second window or connects a screen twice; run against
the code before PR #74 it fails 76 tests.

**Done when:** the keyboard sits at the bottom of the screen and types into the
field last tapped, and every message shows once.

## B-061: Only drinks that fill the big glass in the recipe sets
**Area:** raspberry · **Priority:** medium
**Closed:** 2026-12-15 in PR #73

The machine has one glass size (about 300 ml), but the recipe sets shipped short
drinks of 8 to 14 cl without a top-up, so the glass looked nearly empty and nobody
ordered them (Bacardi Cocktail, Blue Margarita, Kamikaze).

**Done when:** no new set recipe without a top-up has less than about 16 cl.

**Resolution:** Kamikaze, White Lady, Gimlet, Gin Sour, Blue Margarita and Margarita
are dropped. Bacardi Cocktail became a Rum Punch (not in Allrounder, which has
Planters Punch, Bahama Mama and Zombie), Daiquiri a Rum Collins and Lemon Drop a
Vodka Collins (both topped up with Sprudelwasser). New long gin drinks: Orange
Blossom (Standard, Klassiker) and Gin Buck with Ginger Ale (Standard). Caipiroska is
topped up with Sprite (Sprudelwasser in Standard), Cosmopolitan has more cranberry
(20 cl) and Virgin Margarita is scaled by 1.5 (21 cl). Robert's older Frozen
Margarita (14 cl, Standard) stays as it was.

## B-060: Admin menu sorted by the party evening
**Area:** raspberry · **Priority:** medium
**Closed:** 2026-12-15 in PR #72

The admin overview had grown to nine equal buttons in the order they were added, an
"Einstellungen" page with 13 unrelated settings, and a board table that took a third of
the screen. Robert's evening: switch on, choose the recipe set, connect the bottles, prime
each pump into a glass, mix, flush the pumps with water (half the machine or one pump at a
time, a glass catches it), shut down. Concept and mock-ups agreed on 2026-12-15.

**Done when:** the admin home follows that evening, every entry says what is behind it,
settings sit next to what they control, and the boards take one row.

**Resolution:** the home has a status strip (mainboard firmware, weight, and each board as
ready, missing or unused; tapping it opens Module), "Party-Abend" (1 Rezeptset, 2 Flaschen,
3 Pumpen füllen, 4 Reinigen, and Herunterfahren with a confirmation), "Einrichten" (Module,
Licht & Bildschirm, Maschine) and "Wartung" (Rezepte, Updates, System). Einstellungen is
gone: board switches, stirring time, ice amount, sugar and the balance calibration are on
Module, speed, acceleration, pump power and cocktail size on Maschine, the cleaning time on
Reinigen, the brightness on Licht & Bildschirm; System keeps the reboot and a
"Fehlersuche" part (restart or close the app, reset the MAC address). Rezeptset and
Flaschen lead on with "Weiter"; Flaschen reads as a list and shows "Speichern" only after a
change. New: Pumpen füllen (`PrimingState`) draws 20 ml (`PRIMING_ML`) from each used port
and marks the ports where nothing arrived. Robert may change the amount after trying it.

## B-050: Top-ups as a structured recipe field
**Area:** raspberry · **Priority:** low · **Status:** done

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

**Resolution:** `TopUp` in `logic/config/ingredients.py` lists the drinks
poured by hand (Cola, Sprite, Sprudelwasser, Ginger Ale, Tonic Water, Bitter
Lemon) with a colour. A recipe has an optional `top_up` (YAML `top_up: cola`);
an unknown one makes the recipe invalid like an unknown ingredient. Old texts
like "Mit Cola auffüllen" (also "Soda", "auffuellen") become the field when a
recipe is loaded, so user recipes migrate on their next save; the 30 shipped
set recipes were rewritten. The editor has an "Auffüllen:" selector, the
mixing-done screen shows the top-up before the free text, and the recipe list
shows "+ Cola auffüllen" under the ingredients and the rest of the glass in
the top-up's colour. A test checks that every set's `by_hand` names the
top-ups its recipes use. In the same change the list's "Standard"/"Eigenes"
label next to the name, which made names wrap, became a small book icon on
set recipes only. The "Nur verfügbare" filter for hand ingredients is B-059.

**Closed:** 2026-12-15 in PR #71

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

**Resolution:** tested on the Pi on 2026-12-15 from the touchscreen. Going
back from 4.6.1.dev185 to the kept 4.6.1.dev180 and updating from the `dev`
channel to 4.6.1.dev185 both installed the wheel, ran `barbot-setup` and the
start check, and restarted the app into the new version, which connected to
the mainboard. pip took PyQt5, pyyaml, psutil and platformdirs from apt
(`/usr/lib/python3/dist-packages`), so an update never builds PyQt5. The
Release channel couldn't be tried because v4.6.0 has no wheel: B-058.

**Closed:** 2026-12-15 in PR #69


## B-057: The display's brightness can be set

**Area:** GUI, install · **Priority:** medium

With the steel look (B-044) the touchscreen was too bright, and on the portrait
display the brightness changes with the viewing angle. Dimming only the GUI was
tried with screenshots on the machine; dimming the backlight looked better (100
of 255).

**Done when:** a slider sets the backlight, the setting is kept and set again at
start, and `install.sh` lets the app write the brightness.

**Resolution:** `barbot/backlight.py` finds the first backlight in
`/sys/class/backlight` and sets it in percent (10..100, never off).
`BarBotConfig.screen_brightness` (default 40) is set at start and by a slider
under "Bildschirm" on the admin System screen and in the busy screen's system
view, which saves it half a second after it stops. `install.sh` adds
`/etc/udev/rules.d/99-barbot-backlight.rules`, which lets the `video` group write
`brightness`; without it the slider says to run `install.sh`.

**Closed:** 2026-12-13 in PR #67

## B-055: Choose the LED animations per situation on the admin screen
**Area:** raspberry, firmware, protocol · **Priority:** low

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

**Resolution:** Admin → Beleuchtung (`gui/view/admin/lighting.py`) has a
selector per situation: strip for Bereit, Mischen and Fertig; platform ring
for Bereit, Glas abstellen, Mischen and Fertig (the strip keeps its mode while
waiting for a glass). Choosing a mode previews it for `LIGHT_PREVIEW_SEC`;
"Speichern" keeps the choice in `config.yaml` by name. Defaults are the old
behaviour (the 1 s ROTATE at the start of mixing stays). `logic/core/lighting.py`
picks the mode for a situation and falls back to the default for an unknown
name or a mode the board doesn't show. Four new strip modes since v4.7.0:
BREATHING, RAINBOW_SLOW, DRINK_READY (green waves outward from the platform)
and TWINKLE; they fit the existing 0..9 range, so the wire protocol and the
transcripts are unchanged. The spec has a `since` per LED mode, generated as
`LED_MODE_SINCE`/`PLATFORM_LED_MODE_SINCE`; `Mainboard.supports_led_mode()`
uses it and treats a dev build as new only if it answered
`GetFirmwareCommit` (v4.6.0 reports v99.99.99 too). Left for B-056: effects
that need data (colours, progress), crush/stir/sugar/error situations, new
platform modes (balance board version unknown), and checking on the machine.

**Closed:** 2026-12-13 in PR #66

## B-054: LED animation fixes (strip and platform ring)
**Area:** firmware · **Priority:** low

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

**Resolution:** 1. Blink starts with the on phase on both boards. 2. The
balance board starts the LEDs before I2C; `setType()` (called in the I2C
interrupt) only notes the mode and `update()` in `loop()` applies and draws
it. 3. Kept the blink colours people see (strip yellow, platform
yellow-green) and fixed the comments; platform CONTINOUS is green like the
strip's. 4. The rainbow hue divides by the pixel count. 5.
`LEDSimulator.py` matches the firmware. 6. Decided against narrowing the
range: v4.6.0 boards ACK 6..9, so the boundary transcripts and the hardware
test against boards in the field would break, and B-055 needs room for new
modes. Instead an unknown mode turns the LEDs off; `generate.py` emits
`LED_TYPE_COUNT`/`BALANCE_LED_TYPE_COUNT` and requires mode values without
gaps. Still to check on the machine: the look of the animations, the wave
direction and the strip mapping.

**Closed:** 2026-12-13 in PR #65

## B-053: No empty gap and line below the navigation

**Area:** GUI · **Priority:** low

Every page has a fixed part above its scrolled content, and the scrolled content
had a line at its top. Only a few pages put something in the fixed part (the
list's filters, the titles of ordering, editing and the admin login); on all
others it was empty but still took about 25 px, so an empty gap and a line
separating nothing sat below the navigation.

**Done when:** the fixed part and the line show only when the fixed part holds
something.

**Resolution:** `_FixedAreaWatcher` in `gui/view/user/base.py` watches the fixed
part (widgets added, removed, shown or hidden), hides it while no widget in it
is shown and sets the scroller's `fixedAbove` property, which `main.qss` uses to
drop the line. `UserView.has_fixed_area()` tells which it is; `test_look.py`
checks every user and admin page and a fixed part that changes.
The admin login no longer repeats "Admin Login" below the admin bar, which
says "Admin" already (PR #64).

**Closed:** 2026-12-12 in PR #63 and #64

## B-052: The admin System page is split, and fits the screen

**Area:** GUI · **Priority:** medium

The System page held the firmware, the software update, restarting the app and
the Pi, all as one column of plain labels and buttons. "Vorherige Version …
wiederherstellen" was wider than the screen on the Pi, so the page scrolled
sideways.

**Done when:** software and firmware updates have their own page, the pages
have section titles, and no admin page is wider than the screen.

**Resolution:** a new admin page "Updates" (`admin/updates.py`, formerly
`system.py`) has a "Software" part (installed version, "Nach Updates suchen",
then each offer as a name with a button "<version> installieren" or "<version>
wiederherstellen" below it) and a "Firmware" part. "System" keeps
"BarBot-Software" (Neu starten, Schließen side by side), "Mainboard-Verbindung"
(MAC-Adresse zurücksetzen) and "Raspberry Pi" (Herunterfahren, Neu starten);
the busy screen's system view uses the same layout. `test_look.py` checks that
every admin page leaves `WIDTH_RESERVE_PX` of the screen width free, and
`test_software_update.py` the same with long development versions offered.

**Closed:** 2026-12-12 in PR #62

## B-051: Admin pages show where they are
**Area:** raspberry · **Priority:** low · **Closed:** 2026-12-12 in PR #60 and #61

The admin pages had a small grey title and a wide "Übersicht" button below
it. The button didn't look like a way back, and nothing showed that the page
belonged to the admin area: the navigation marks no page there. Also the
navigation sat close below the engraved logo.

**Resolution:** in the admin area the header shows the admin bar instead of
the user navigation (`AdminView`): "Admin" on the overview and the login,
"‹ Admin / <Seite>" on the pages below it (`_show_admin_page()`), where
"‹ Admin" goes back to the overview, and "Beenden ✕", which goes to the
recipe list. Their own titles and the "Übersicht" button are gone. The
header plate is 12 px taller (`HEADER_HEIGHT` 124 in
`tools/make_gui_assets.py`, `.BarBotHeader` min-height 77 px), which moves the
navigation further from the logo. `test_look.py` covers the bar on every admin
page.

## B-049: Switch between recipe sets on the machine
**Area:** raspberry · **Priority:** low · **Closed:** 2026-12-12 in PR #58

`recipe-collections/` holds several ingredient sets (`standard-set`,
`party-set`, `allrounder-set`, `ausgewogen-set`, `klassiker-set`,
`familien-set`), each with at most 12 pump ingredients. Today only `standard`
is installed (`barbot-setup` copies it into the user's recipes), and the sets
are just files in the package. Wanted: the admin chooses a set on the
machine, which puts its ingredients on the ports and shows its recipes, and
can switch to another set later.

Decisions:
- **`set.yaml` per set:** each set folder has a `set.yaml` with `name`,
  `description`, `pumps` (at most 12 ingredient identifiers) and `by_hand`:
  a German text saying what else is needed besides the pumps (e.g. "Cola,
  Sprite, Sprudelwasser"). It replaces the set READMEs, which are removed.
  Structured top-ups are B-050.
- **Static check:** a test requires a `set.yaml` in every folder of
  `recipe-collections/`, at most 12 known pump ingredients without
  duplicates, and that every recipe in the folder uses only those (plus
  stirring and sugar). It replaces the README-based
  `test_ingredient_set_fits_the_pumps`.
- **`standard-set` replaces `standard`** as the default set; `standard` is
  removed. Its Planters Punch and Virgin Colada, which fit no set as
  written, are replaced by the versions in the other sets.
- **Set recipes are read from the package, read-only.** Nothing is copied,
  so an update brings fixed set recipes. "Save as my own recipe" copies one
  into `recipes/` to change it. The UI marks whether a recipe is a set
  recipe (default) or the user's own (custom).
- **User recipes belong to no set:** they stay in `recipes/`, are always
  loaded and are never touched by switching.
- **Recipe list:** the active set's recipes plus the user's own. A user
  recipe with the same name as a set recipe hides the set recipe.
- **`fixed_recipes/` is removed:** set recipes take over its read-only role.
  Files already in a machine's `fixed_recipes/` move into `recipes/` once.
- **Switching keeps bottles in place:** ingredients in both sets stay on
  their ports, the new ones go on the freed ports. A screen lists the swaps
  ("Port 3: Gin → Tequila") and the admin confirms once the bottles are
  changed. The set's `by_hand` text is shown there too.
- **Only the admin can switch sets.**
- **Migration:** `barbot-setup` copied the `standard` recipes into
  `recipes/`. Copies identical to the shipped file move to `old_recipes/`;
  edited ones stay as user recipes.

**Done when:** every set has a `set.yaml` and the test above checks it, the
admin can switch sets on the machine with the swap list, set recipes are
read-only and marked in the UI, and no user recipe is lost by switching or
by the migration.

## B-048: Mutation survivors left after the first run (B-023)
**Area:** raspberry tests · **Priority:** low · **Closed:** 2026-12-09 in PR #53

The first mutmut run with the whole suite (B-023, 2026-12-09) left these survivors without a test. Each one is a change in `barbot/logic/` that no test notices (`mutmut show <name>` after a run):

- **Firmware update state:** `FirmwareUpdateState._install` (the progress formula, `sent * 100 // total`), `_reconnect` (the deadline compare, connecting with the configured MAC address, `return False` at the timeout), and `update` resetting `firmware_to_install` and `mixing_progress`.
- **Startup and the run loop:** `StartupState._parse_connected_boards` (no answer means no boards), `_update_connected_boards_list`, `BarBot.run` clearing `_should_reconnect`, `BarBot.get_weight` with an answer without a value, and `_transition_to_state` (`break` → `return`).
- **Waiting for the user:** `_wait_for_user_input` and `_ask_for_straw_retry` returning `False` on abort, `_wait_for_glass` blinking the platform LED, `_get_remaining_ice_amount` without a value, and `CrushingState.__init__`.
- **Recipe files:** `RecipeCollection.replace` (the name check `or` → `and`, the staging folder inside the recipes folder, removing the archive and the staging folder after a failure), `add` passing `ignore=recipe`, `load` skipping files (`continue` → `break`), `_fix_date_format_in_file` (`count=1`), `Recipe.equal_to` and `Recipe.is_available`.
- **Mixing:** the abort checks inside the ice and straw loops of `MixingState.update` (`break` → `return` skips `Move 0`), the straw retry answer, and the delays in `update` and `_finish_mixing` (1 s and 4 s).
- **Recipe list:** `get_filtered` with `only_available` skipping the rest of the list (`continue` → `break`).
- **Parties:** the boundaries in `PartyCollection.__init__` and `_get_parties` (`PARTY_MAX_DURATION`, `PARTY_MIN_ORDER_COUNT`, `STATISTICS_MAX_DISTANCE`, `<` against `<=`), skipping an empty or unreadable orders file (`continue` → `break`), and `get_order_from_json` (`or` → `and`).

Not worth a test (equivalent, or behaviour nobody uses):
- log message text and arguments, `encoding="utf-8"` and `"utf-8-sig"` (Python's default on the Pi, and PyYAML drops a BOM by itself), `default_flow_style` for flat mappings, start values that are always overwritten.
- `Ingredient.density`: every density is `DENSITY_WATER` (1), so `amount * density` and `amount / density` are the same. Real densities would make the drafted weights right for sirups; until then the code does nothing.
- `Mainboard.get(command, *parameters)`: no caller passes parameters. `_read_firmware_commit`'s `or` → `and` and `read_firmware_version`'s `> 0` → `>= 0`: `get()` never returns success without a value.
- `IdleState.update`'s check of the `IsIdle` answer only logs a warning.
- `BarBotConfig._limit_to_firmware_ranges`' check for a value that isn't a number: `load()` already replaced it with the default. `get_ingredient_list`'s `continue` → `break`: stirring and sugar come last in the ingredient list.
- `get_filtered` without a filter uses `self.filter`, so its `recipe_filter is not None` checks never see `None`.

**Done when:** each survivor above has a test that kills it, or is listed here as equivalent with the reason.

**Resolution:** a full mutmut run, then the survivors above run again with the new tests. Every listed survivor is now killed or equivalent:
- **Tests:** `test_state_details.py` (new): the firmware update's progress in percent, taking the firmware from the context once, reconnecting to the configured MAC address, the reconnect timeout (tries up to just before it ends) and a dev build failing when the board doesn't come back; the connected boards at startup; waiting for the user and asking for a straw returning `False` on abort, the straw retry answer, the blinking platform LED; an ice error without a remaining amount; aborting while adding ice or a straw, ice tried again with what is left, the 1 s and 4 s delays; a reconnect done once in `BarBot.run`; `get_weight` without a value. `test_recipe_names.py`: `replace` with a name taken by a fixed recipe or by a file that isn't loaded, a name without usable characters, the staging folder inside the recipes folder and gone afterwards, no copy left after a failed swap (also without an original file), the new `filename`, an original without `filename`; `add` when saving fails; `load` going on after skipped files; `only_available` in any order; `is_available` and `equal_to`. `test_party_files.py`: each limit at its boundary, a skipped orders file of each kind not ending the search, `get_order_from_json` with items that aren't a list.
- **Removed:** `add()` passed `ignore=recipe` to `name_is_taken`, but a recipe being added is never in the list yet.
- **Equivalent, added to the list above:** `_transition_to_state`'s `break` → `return` (the loop is the last statement); `CrushingState.__init__` (the start value is overwritten by `on_enter`, and the state doesn't use `ports`); `_fix_date_format_in_file`'s `count=1` (only differs for a file with two top-level `created:` keys); `MixingState`'s `stopped = None` and `requires_user_confirmation = None` (falsy like `False`); `replace`'s `archive = ""`, the staging folder's prefix and `ignore_errors` (removing a folder that exists); the text of `ValueError` messages. Three `StartupState.update` mutants time out (the test waits for a board message that never comes), which counts as detected.

## B-037: Check the release action's Node.js runtime at the next release
**Area:** CI · **Priority:** low · **Closed:** 2026-12-09 in PR #53

Split off from B-033. `.github/workflows/raspberry_archive.yml` uses
`ncipollo/release-action@v1`. It only runs on a tag, so it hasn't been seen
since the Node.js 20 deprecation, and it isn't clear whether its current v1
release runs on Node.js 24.

**Done when:** the next release run shows no Node.js 20 warning for it, or the action is moved to a version that runs on Node.js 24.

**Resolution:** no change needed. `@v1` is a moving tag: since v1.21.0 (2026-03-14) it points to a release whose `action.yml` says `using: 'node24'` (v1.20.0 and older used `node20`). Both steps that use it (the release and the `dev` prerelease) get Node.js 24 without a new version in the workflow. The first dev build (2026-12-08) already ran on it.

## B-023: Occasional mutation testing
**Area:** raspberry tests · **Priority:** low · **Closed:** 2026-12-09 in PR #52

Run a mutation testing tool (for example `mutmut`) on `logic/` from time to time
to find code where tests pass even when it's changed, i.e. weak assertions.

**Done when:** there's a documented command to run it, and one run's surviving mutants have been reviewed and turned into tests or backlog items.

**Resolution:** `mutmut` is set up in `[tool.mutmut]` (`raspberry/pyproject.toml`) and documented in `raspberry/CLAUDE.md` ("Mutation testing"). It mutates `barbot/logic/` and runs the whole suite. `conftest.py` and the tests that look for the repository root were made to work in mutmut's copy and in its forked children, and the busy view's abort button got its own slot (a Qt signal passed `checked` to the wrapped `abort_mixing`). The first full run made 2827 mutants: 1613 killed, 791 survived, 230 not reached by any test, 176 suspicious, 17 timeouts or crashes. About half the survivors were log text. New tests now kill 111 of them:
- the mainboard's limits for unexpected lines and unknown answers, the logging of idle heartbeats, `FirmwareVersion` with equal versions, and a commit of 1
- the Bluetooth connection: losing the connection, `disconnect()`, a heartbeat before an incomplete line, bytes that aren't UTF-8, a line of exactly `MAX_LINE_LENGTH`
- config limits field by field, `save()` that can't write, the ports file, and `get_ingredient_list`'s filters
- the commands of a whole drink in order (`test_mixing_sequence.py`: LEDs, pump power for sirup, `Move 0`, progress), an abort between ingredients, and the pacing of the idle state and of delays
- party statistics, the newest recipe first, `Recipe.copy()` and `save()`

The ones left without a test are B-048, with the ones that are equivalent and why. The review also removed a duplicated line in `Recipe.copy()`.

## B-042: The mainboard reports the commit it was built from
**Area:** firmware, raspberry · **Priority:** low · **Closed:** 2026-12-09 in PR #50

A dev build of the mainboard firmware always reports `v99.99.99`, so the Pi
can't tell whether the board already runs the dev firmware that came with it
and offers the update every time (B-038). A Get command (e.g.
`GetFirmwareCommit`, with `since`) could report the commit the release
workflow builds it from (`mainboard_ota.json` already has it on the Pi side).
The text protocol only carries numbers, so it would send e.g. the first 7 hex
digits as a number.

**Done when:** the firmware reports its commit, the System screen shows it, and
`BarBot.firmware_update_offer()` doesn't offer the same dev build again.

**Resolution:** a new Get command `GetFirmwareCommit` (since v4.7.0) reports
the first 7 hex digits of `FIRMWARE_COMMIT` as a number (`firmware_commit` in
the spec, 0 for a build without one). The release workflow sets
`-DFIRMWARE_COMMIT=$GITHUB_SHA` for releases and dev builds and checks that
the hash is in `firmware.bin`. The Pi asks for it only when the board reports
the development version `v99.99.99` (a release is told apart by its version).
v4.6.0 reports `v99.99.99` too and answers `NAK`: its commit is unknown, so the
update stays offered. `firmware_update_offer()` doesn't offer a dev build the
board already runs (its commit is the start of the bundled `.json`'s
`commit`), and the System screen and the confirmation show a dev build's
commit next to its version. Transcripts: `get_firmware_commit`,
`get_firmware_commit_unknown`, `connect_development_build`, and
`connect_release_v4_6_0` is now a legacy case (Pi side only) with the `NAK`s.
The `native_stamped` replay build has a commit. Not tried on the machine yet:
a dev build from the workflow should show its commit in the System screen.

## B-032: Fake mainboard built from the protocol spec
**Area:** raspberry tests, protocol · **Priority:** medium · **After:** B-017, B-018 · **Closed:** 2026-12-09 in PR #49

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

**Resolution:** the generator adds one parameter too many and one too few
for every command to `boundaries.yaml` (refused where the firmware checks the
count, accepted for `Home`, which doesn't); the firmware replay and the Pi
replay pass them. The fake mainboard now refuses like the firmware: a wrong
count where the spec checks it, or a value outside the spec's range, gets
`NAK` (atoi semantics for text), and the line is kept in `refused_lines`
instead of failing an assert. `test_fake_mainboard.py` plays every generated
boundary case against it, and the GUI `Machine` fails a test whose app sent a
line the board would refuse. `test_commands_in_states.py` has a row for every
spec command: the real state that sends it sends only accepted lines, and a
`NAK` (three times, once for `UpdateFirmware`) doesn't stop or hang it;
`Delay` is the only command the app never sends. It also has a row for every
mainboard error: the command that reports it, run through its state, and
what the user is shown. A new command or error in the spec fails the test
until it gets a row.

## B-045: The wheel installs the ci/ scripts as a top-level package
**Area:** raspberry packaging · **Priority:** low · **Closed:** 2026-12-09 in PR #48

`[tool.setuptools.packages.find]` in `raspberry/pyproject.toml` has no filter,
so `ci/` (`build_wheel.py`, `compare_coverage.py`) is found as a namespace
package and ends up in the wheel as a top-level `ci` folder in site-packages.
Found in B-044, which excludes its new `tools/` folder the same way.

**Done when:** the wheel holds only `barbot` and the recipe collections (check
it in `ci/build_wheel.py`), and `barbot-setup` still finds the recipes.

**Resolution:** `[tool.setuptools.packages.find]` now lists what goes in:
`include = ["barbot", "barbot.*", "recipe-collections", "recipe-collections.*"]`
(the `tools` exclude is no longer needed). It was worse than `ci/`: pip builds
in place and leaves a `build/` folder in `raspberry/`, so the next local build
put all of `build/lib/barbot/` into the wheel as a top-level `build` package
too. `ci/build_wheel.py` fails when the wheel has anything at the top level
other than `barbot`, `recipe-collections` and its `.dist-info`
(`test_build_wheel.py`). Checked by hand: the wheel installs only those into a
venv, `barbot-setup` from that venv copies the 19 standard recipes from
site-packages, and an editable install still works.

## B-043: Firmware version is read as v0.0.0 when the Pi connects during homing
**Area:** raspberry · **Priority:** medium · **Closed:** 2026-12-09 in PR #47

`Mainboard.connect()` asks for `GetFirmwareVersion` right after the Bluetooth
connection is up. When the board was just switched on, it is still homing and
ignores every command (transcript `commands_ignored_during_startup`), so after
three tries the Pi takes the board for legacy firmware (`v0.0.0`): every
`supports_*_command` gate is then off (no `IsIdle`, no firmware update offered)
until the next reconnect. `FirmwareUpdateState` already asks again until the
board answers (`read_firmware_version()`); the normal startup doesn't.

**Done when:** `StartupState` (or `connect()`) reads the version once the board
has finished homing, with a test where the first `GetFirmwareVersion` is ignored.

**Resolution:** the problem was larger than the version: the board sends
`STATUS IDLE` heartbeats while homing, and `StartupState` only waited for a
heartbeat, so the settings it sends (`SetSpeed`, `SetAccel`, `SetPumpPower`,
the balance calibration and offset, the LED mode) were ignored as well when the
Pi connected during homing. `Mainboard.firmware_version_answered` now says
whether the board answered `GetFirmwareVersion` (with its version, or `NAK`
from legacy firmware), and `StartupState` asks again, once a second, until it
has, before it reads the boards and sends the settings. A connect after homing
sends nothing extra; `connect()` logs "still homing" instead of "probably
legacy" when nothing answered. Tests: `test_startup_while_homing.py`.

## B-036: Settings screen allows values the mainboard refuses
**Area:** raspberry · **Priority:** medium · **Closed:** 2026-12-09 in PR #46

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

**Resolution:** `barbot_config.py` takes the ranges from `COMMANDS`:
`CLEANING_TIME_MIN`/`MAX` from `Clean`'s duration (101..10000 ms) and
`STIRRING_TIME_MIN` from `Mix`'s minimum (1 s = 1000 ms; `Mix` has no
maximum). `load()` limits `cleaning_time` and `stirring_time` like the pump
power, with a warning (`_limit_to_firmware_ranges`). The stirring time is
still stored in ms; `stirring_seconds()` sends it rounded half up and never
below 1 s, so `Mix 0` can't happen. The settings screen uses the same limits;
the stirring field steps by 1000 ms and keeps its own maximum of 10 s. Tests:
`test_firmware_ranges.py` and `test_settings_view.py`.

## B-047: Signal lambdas that hold their own widget
**Area:** raspberry GUI · **Priority:** low · **Closed:** 2026-12-09 in PR #45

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

**Resolution:** the premise was only partly right. Signal lambdas are not the
problem: PyQt drops a connection when its sender is deleted, so they never
kept a closed screen alive. Two things did:
- **The tests:** a test that ended right after switching screens left the old
  screen's `deleteLater` unprocessed, and the garbage collector later freed it
  in pieces, which segfaulted the suite in unrelated tests (seen in B-046).
  `Machine.stop()` now processes those deletes, as the app's event loop does
  right away, and stops recording screens first.
- **Real cycles in the app:** the selectors' item function
  (`View.combobox_ingredients`) held the screen and was kept by its child
  selector (Ports, RecipeNewOrEdit, SingleIngredient), and replaced event
  handlers held it too (`mousePressEvent` in RecipeNewOrEdit, `enterEvent` in
  Settings). The item function now holds the bot, and the handlers are Qt
  event filters. `test_widgets_freed.py` builds every screen and control,
  closes it and checks with the garbage collector off that it is gone.
The test helpers `type_text()` and `enter_number()` called the replaced
handlers directly; they now give the press to the screen's event filter and
send a real Enter event.

## B-044: Show the current page in the navigation (issue #38)
**Area:** raspberry GUI · **Priority:** medium · **Closed:** 2026-12-08 in PR #43

From GitHub issue #38: the navigation buttons don't show which page is shown,
and the page repeats its name in its first line.

**Done when:** the navigation marks the page shown, pages in the navigation no
longer repeat their name as a title, and a GUI test covers both.

**Resolution:** done together with a new look for the GUI, worked out from
rendered concepts with the owner: the brushed steel front with dark,
slightly see-through plastic controls and no color accent, and a lighter steel
header plate with the logo and the navigation engraved into it. `UserView`
marks the button of the page shown (underlined groove, `active` property);
editing a recipe marks none. The titles "Neues Rezept", "Nachschlag" and
"Statistik" are gone; pages outside the navigation (ordering, editing, admin)
keep theirs. Also: recipes are cards with a "Mixen" button instead of the
"LOS" glass icon, the main action of a page is a darker `PrimaryButton`, input
fields are dark, the Inter font is bundled (`barbot/gui/asset/fonts`, OFL), and
`tools/make_gui_assets.py` makes the background, checkboxes and light icons.
Tests: `barbot/test/gui/test_look.py`.

## B-041: Log to the terminal only when one is connected (issue #37)
**Area:** raspberry · **Priority:** low · **Closed:** 2026-12-08 in d5bbe79 (branch `claude/ecstatic-tesla-uoyk1c`)

From GitHub issue #37: detect whether a terminal is connected and, if so, log
to it, maybe in color. Always log to the file. There should be no separate
`barbot-with-log` binary.

**Done when:** the app always writes the log file, also logs to stdout when it
is a terminal (in color), and `barbot-with-log` is gone.

**Resolution:** `barbot/logging_setup.py` always logs to the file in
`~/.config/barbot/log/` and adds a console handler when stdout is a terminal,
colored by level (warning yellow, error red, debug dim); `NO_COLOR` turns the
color off. The autostart has no terminal, so it only writes the file. `--log`
still forces plain console output, e.g. into a pipe. The `barbot-with-log`
entry point is removed; `barbot-demo` no longer forces console output and
behaves like `barbot`. Tests: `barbot/test/logic/test_logging_setup.py`.

## B-033: GitHub Actions still target Node.js 20
**Area:** CI · **Closed:** 2026-12-07 in PR #29

Every workflow run warns that `actions/checkout@v4` and `actions/setup-python@v5`
target Node.js 20, which GitHub has deprecated; the runner forces them onto
Node.js 24 for now. Check the other actions in `.github/workflows/` too
(`actions/cache@v4`, the Claude review action).

**Done when:** all workflows use action versions that run on a supported Node.js and the deprecation warning is gone from the CI logs.

**Resolution:** `ci.yml` and `raspberry_archive.yml` moved to
`actions/checkout@v5`, `actions/setup-python@v6` and `actions/cache@v5` in
PR #27; the CI runs since show no Node.js 20 warning. `claude-review.yml` moved
to `actions/checkout@v5` in PR #29, merged by hand by the owner because a PR
that changes the reviewer can't review itself. The release action only runs on
a tag; checking it is B-037.

## B-030: The mainboard reports a good mix as failed
**Area:** firmware · **Closed:** 2026-12-05 in PR #33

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

**Resolution:** fixed in PR #19. On 2026-12-05 the board was flashed with
firmware built from `master` at 306f56d and the hardware replay ran over
Bluetooth from WSL (COM4), once with a glass and once without: `mix_success`
passed (strict XPASS) and every other case that can run on a dry machine
matched. `mix_success` was removed from `KNOWN_FIRMWARE_BUGS`.

## B-017: Shared protocol spec with generated code
**Area:** protocol · **Closed:** 2026-12-01 in PR #30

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

**Resolution:** `protocol/protocol.yaml` holds the commands (type, parameters
with min/max and an example, `checks_parameter_count`, `since`), the error
codes with explicit numbers (plus the Pi's own codes), LED modes, the I2C
boards with their addresses, command bytes and error values, and the version
encoding. `protocol/generate.py` checks it and writes
`firmware/shared/ProtocolSpec.h`, `raspberry/barbot/logic/communication/protocol_spec.py`,
`protocol/PROTOCOL.md` and `protocol/transcripts/boundaries.yaml` (57 cases:
just inside and just outside every limit, replayed by the Pi side and the
firmware). `ProtocolCommands.cpp` uses the generated names, counts and ranges,
`BarBotState_t` takes its error states from `PROTOCOL_ERROR_STATES`, and
`Shared.h`/`LEDController.h`/`WireProtocol.h` no longer define the shared
values themselves. The Python enums, command names, `PUMP_POWER_MIN/MAX`, the
mockup's command table and `supports_is_idle_command` (generated
`VersionGates`) come from the spec. `barbottools` reads the spec instead of
parsing the firmware source. CI job "Protocol spec" and
`test_spec.py` fail when generated files are out of date;
`host/replay/test_spec_in_firmware.py` checks that `addCommands()` registers
exactly the spec's commands and uses every range. `test_transcripts.py` and
`test_firmware_replay.py` pass unchanged.

The generated Markdown page (`protocol/PROTOCOL.md`) was dropped afterwards:
the commented spec reads well enough on its own, and its header now sums up
the wire format.

## B-035: Waiting for the user spins while the connection is lost
**Area:** raspberry · **Closed:** 2026-12-01 in PR #27

Found while writing B-018. `_wait_for_user_input()` and `_wait_for_glass()` in
`raspberry/barbot/logic/core/states.py` call `mainboard.read_message()` in a
loop. While the Bluetooth connection is lost, `read_message()` returns at once,
so the bot thread spins at full speed until the user taps the screen.

**Done when:** these loops pause briefly (e.g. 0.1 s) when nothing was read, with a test.

**Resolution:** `_wait_for_user_input()` and `_wait_for_glass()` read through
`_read_or_pause()`, which pauses `NOTHING_READ_PAUSE_SEC` (0.1 s) when nothing
could be read. Test in `test_state_protocol_errors.py` with the connection lost.

## B-034: Editing a recipe moves the old file before the new one is saved
**Area:** raspberry · **Closed:** 2026-12-01 in PR #27

Found in the review of PR #23. `RecipeNewOrEdit._save()`
(`raspberry/barbot/gui/view/user/recipe_new_or_edit.py`) calls
`recipes.remove(original)` before `recipes.add(edited)`. If saving then fails
(a write error), the screen says "Rezept konnte nicht gespeichert werden", but
the recipe is gone from the list; it is only in `old_recipes/`.

**Done when:** the edited recipe is saved first and the old file moved only after that worked (or put back on failure), with a test that makes the save fail.

**Resolution:** `RecipeCollection.replace(original, edited)` saves the edited
recipe into a staging folder first, copies the original to `old_recipes/`,
swaps the new file in, and removes the original's file only after that worked;
on a refused name, a failed save or a failed swap the original stays in the
folder and the list (the swap case came from the review of PR #27). The edit screen uses it. Tests in
`test_recipe_names.py` (same name, rename, taken name, failed save) and
`gui/test_recipe_edit_view.py`.

## B-031: Sugar dispensing asks the crusher board for errors
**Area:** firmware · **Closed:** 2026-12-01 in PR #27

In `StateMachine::update()` (`firmware/mainboard/src/StateMachine.cpp`), the
`DispensingSugar` error check calls `crusher->GetError(&sugar_error)` instead of
`sugar_board->GetError(...)`. A sugar dispenser timeout is never reported, and
without a crusher board the check fails with `ErrorI2C`. The sugar board isn't
released to users yet, so nobody has hit it.

**Done when:** the check asks the sugar board, covered by a test in `firmware/mainboard/test/test_state_machine`.

**Resolution:** the `DispensingSugar` check asks `sugar_board->GetError()`.
New cases in `firmware/mainboard/test/test_state_machine` (simulated sugar board,
crusher that can be absent): a sugar timeout ends in `ErrorSugarDispenserTimeout`,
and sugar works without a crusher board (it ended in `ErrorI2C` before).

## B-021: GUI user flow tests
**Area:** raspberry tests, GUI · **Closed:** 2026-12-01 in PR #26

End-to-end flows through the GUI: order a recipe, create/edit/delete a recipe,
single ingredient, admin login, balance calibration, cleaning, port setup,
settings. Assert the commands sent and the files written.

**Done when:** each flow has a test that clicks through the real views and checks the result.

**Resolution:** `raspberry/barbot/test/gui/test_flows.py` taps through the real
views on the real `BarBot` (shared helper `test/gui/machine.py`, also used by
the dialog table): order with ice and straw, cancel an order, create a recipe
(on-screen keyboard and selectors) and one without a name, edit, delete with
cancel, single ingredient, admin login with a wrong and the right password,
tare, calibration (also twice in a row), cleaning half and one port, ports with
the duplicate check, a setting that is sent after the reconnect. It checks the
commands sent and the files written. Bugs found and fixed:
- the balance views (`BalanceCalibration`, `Overview`) got the weight through
  `BarBot.get_weight`, whose callback runs on the bot thread, and changed
  their widgets from there. `View.get_weight()` now delivers the weight to
  the GUI thread through a queued signal.
- a second calibration showed the weight entered the time before
  (`self.update()` instead of `self._update_weight()`).

## B-020: Dialog table tests
**Area:** raspberry tests, GUI · **Closed:** 2026-11-30 in PR #25

One table, one test per row: mainboard situation → `UserMessageType` shown →
text and buttons in the busy view → what each button does next (commands sent,
state reached). Cover all 19 `UserMessageType` values, abort at every step,
glass removed while drafting, and each board missing. Use `qtbot.waitUntil`
instead of fixed sleeps.

**Done when:** every `UserMessageType` has a row, and each row drives the real `BarBot` and `MainWindow` with the scriptable fake mainboard.

**Resolution:** `raspberry/barbot/test/gui/test_dialogs.py`: 25 rows over all
17 message types (each board missing, glass removed while drafting, both
buttons where there are two), plus an abort test for every running step
(draft, stirring, ice, straw, cleaning). Each row drives the real `BarBot` and
`MainWindow` on the scriptable fake mainboard, which got `HOLD` for commands
that run until the Pi aborts them. Bugs found and fixed:
- a cocktail stopped at an ingredient (empty and "Cocktail abbrechen", glass
  removed, an unknown error) still added ice and a straw, said "Der Cocktail
  ist fertig gemischt" and was saved as an order in the statistics. It now
  stops there, moves home and isn't counted.
- "Egal" on "Strohhalm konnte nicht hinzugefügt werden" tried again anyway,
  like "Erneut versuchen"; only "Erneut versuchen" retries now.
- `ASK_FOR_STRAW` and `ASK_FOR_ICE` were never shown (the order screen asks
  with check boxes), so they and their busy-view texts were removed; 17 message
  types are left.

## B-018: Scriptable fake mainboard and protocol error scenarios
**Area:** raspberry tests, protocol · **Closed:** 2026-11-30 in PR #24

Split on 2026-11-30: this item is the part that doesn't need the spec. The
spec-driven part is B-032.

Let each test script the fake mainboard's answers: NAK, ERROR with each code,
garbage lines, lines split across reads, interleaved STATUS, disconnect
mid-command, no answer. Keep the hand-written `commands` table in `mockup.py`
for now. Test `Mainboard.do`/`set`/`get` retries and how each state in
`logic/core/states.py` reacts. Use `InstantClock` (B-014) so nothing waits.

**Done when:** a test can script every kind of answer above, and every error code in `ErrorType` and every `Mainboard` retry path has at least one test through the state machine.

**Resolution:** `MainboardConnectionMockup.script()` answers a command with
exactly the given lines (`NO_ANSWER`, `DISCONNECT` besides text); `sent_lines`
and `on_read_line` let tests check and react. Lines split across reads are a
byte-level matter, covered by `test_bluetooth_connection.py`.
`test_scripted_mainboard.py` covers every `Mainboard` retry path and every
kind of answer; `test_state_protocol_errors.py` runs every `ErrorType` through
`MixingState` (draft, ice, straw, sugar, stirring) with a simulated user.
Bugs found and fixed in `Mainboard`:
- an `ERROR` line as the first answer was looked up by name
  (`ErrorType["33"]`), so it always became `WRONG_ANSWER`; it is read by
  number now. A unit test that expected the name was changed to the number
  the firmware sends.
- a garbled line, a stale answer or a moment without data while a Do command
  ran made the Pi send the command again (a second `Draft` while the first
  was still pumping). After the `ACK` the Pi now only waits for `DONE` or
  `ERROR`, skipping up to `MAX_UNEXPECTED_LINES` other lines in a row.
- a lost connection was reported as `ANSWER_FOR_WRONG_COMMAND`, because the
  command name was checked before the message type; it is `COMM_ERROR` now.
  Unparseable lines get their own `ResponseTypes.INVALID` (→ `WRONG_ANSWER`),
  and only the five types the board sends are parsed.
- an unknown error number (`ERROR Draft 99 0`) is `WRONG_ANSWER` without a
  retry.
The rule "skip one heartbeat before an answer" is unchanged (transcript
`commands_ignored_during_startup`). Found but left for later: B-034, B-035.

## B-019: Recipe and config file tests
**Area:** raspberry tests · **Closed:** 2026-11-30 in PR #23

- Save/reload round trips with generated data (Hypothesis) for `Recipe`,
  `PortConfiguration`, `BarBotConfig` and party orders.
- A corpus of broken files (missing keys, broken YAML, empty, unknown
  ingredient, BOM, umlauts): skip and log, never crash (see B-009).
- Recipe names: `/`, `!`, umlauts, two names that map to the same file name,
  renaming (old file must not stay behind), deleting (moves to `old_recipes`),
  fixed recipes that can't be changed.
- Every file in `recipe-collections/` loads and uses only known ingredients.

**Done when:** these tests exist and pass, and every bug they find is fixed or added here as a new item.

**Resolution:** new tests in `test_recipe_names.py`, `test_config_files.py`,
`test_party_files.py` and `gui/test_recipe_edit_view.py`: Hypothesis round
trips for recipes, config, ports and party orders, a corpus of broken files
for each, and the recipe-name cases. Every shipped recipe was already loaded
with only known ingredients by `test_shipped_recipes_load`. Bugs found and
fixed here:
- `remove()` looked for `<name>.yaml` although `save()` drops characters such
  as `!` or `/`: deleting or renaming "Hey!" left `Hey.yaml` behind. Recipes
  now remember their file, and `remove()` moves that file.
- "Hey!" and "Hey?" both saved to `Hey.yaml`, the second overwriting the
  first, and after a reload the recipe was called "Hey". Names are now cleaned
  before saving, and a name whose file is taken is refused (also in the edit
  screen, which reports a failed save).
- Broken YAML, a list instead of a mapping, or undecodable bytes in
  `config.yaml`, `ports.yaml` or an orders file raised at startup, like B-009
  did for recipes. A broken `config.yaml`/`ports.yaml` was then overwritten
  with defaults (losing e.g. the mac address). Now they warn, keep defaults,
  and leave the file alone.
- Config values of the wrong kind (`max_speed: schnell`, `max_speed: true`)
  were taken as they were; they now keep their default with a warning.
- `ports.yaml` accepted ports outside 0..11 and silently emptied a port with
  an unknown ingredient; both now warn. Two old tests in `test_ports.py` put
  15 ingredients on ports 0..14 and now check that only the 12 real ports load.
- An unknown ingredient in an order crashed the statistics screen; it is now
  skipped with a warning. An orders file whose name has no valid date crashed
  startup; it is now skipped.
- `Party(start=datetime.now())` took its default when the module was
  imported; it is now taken when the party is created.

## B-022: Branch coverage in CI
**Area:** CI · **Closed:** 2026-11-30 in PR #22

Report branch coverage (`pytest-cov`) in CI and fail a PR when coverage drops.
Add `.coverage` and `htmlcov/` to `raspberry/.gitignore`.

**Done when:** PRs show branch coverage and a drop fails the check.

**Resolution:** `pytest-cov` is a dev dependency and `[tool.coverage]` in
`raspberry/pyproject.toml` turns on branch coverage of `barbot` (tests
excluded). The "Python tests (3.13)" job, already a required check, measures
the PR, then the PR's base commit with the same settings, and
`raspberry/ci/compare_coverage.py` fails the job when the total dropped. The
table (total, statements, branches; PR, base, change) is in the job summary.
Coverage was identical over repeated runs (73.64 %), so the tolerance only
absorbs float rounding. `.coverage`, `htmlcov/` and `coverage.json` are ignored.

## B-014: Fake mainboard waits in real time
**Area:** raspberry tests · **Closed:** 2026-11-30 in PR #21

`MainboardConnectionMockup` uses `time.sleep` for DO/GET/SET durations, so
scenario tests are slow and timing-dependent.

**Done when:** tests can run the fake mainboard without real waiting (injectable clock or zero durations), and the existing suite gets faster without losing tests. `barbot-demo` keeps its realistic delays.

**Resolution:** `MainboardConnectionMockup` takes a clock. `InstantClock`
advances a simulated time in `sleep()` without waiting, so commands still
"take" their durations but a test runs through them at once. The default
`RealClock` keeps `barbot-demo` realistic. The GUI tests use `InstantClock` and
`qtbot.waitUntil` instead of fixed sleeps; the suite went from about 19.5 s to
5.5 s with no test removed. The state machine's own waits (for example
`_delay_and_keep_communicating`) are unchanged.

## B-027: The Pi could send decimal numbers the firmware splits
**Area:** raspberry, protocol · **Closed:** 2026-11-30 in PR #20

The firmware ends a line at `.` as well as `\r` (transcript `dot_ends_a_line`):
`SetSpeed 200.5` runs `SetSpeed 200` and then answers `NAK 5`, which arrives as
the answer to the next command. `Mainboard.send_command()` formats parameters with
`str()`, so a float from the config or a calculation would be sent as is. Today
every call site passes integers.

**Done when:** `Mainboard.send_command()` refuses (or rounds and logs) non-integer parameters, with a test. B-017 can then take over parameter types and ranges from the spec.

**Resolution:** `Mainboard.send_command()` formats every parameter with
`format_parameter()`: ints and integer text as they are, whole floats
(`200.0`) as ints. Anything else (`200.5`, `nan`, text, `True`, `None`) is
refused: nothing is sent, an error is logged, and the command fails with
`SEND_FAILED`. Covered in `barbot/test/logic/test_communication.py`.

## B-026: Aborting while crushing ice starts the crusher
**Area:** firmware · **Closed:** 2026-11-30 in PR #18

In `StateMachine::update()` (`firmware/mainboard/src/StateMachine.cpp`), the abort
branch shared by Drafting, CrushingIce and DispensingSugar calls
`crusher->StartCrushing()` for CrushingIce, where it should stop it
(`StopCrushing()`). The wire protocol is unaffected (it still answers
`ERROR Crush 41 …`).

**Done when:** abort stops the crusher, covered by a firmware native test once B-016 exists, and the transcripts still pass.

**Resolution:** the abort branch calls `crusher->StopCrushing()`. New native
tests in `firmware/mainboard/test/test_state_machine` run the real
`StateMachine` against simulated boards (the fake `Wire` got hooks for that,
the fake `AccelStepper` became a stepper without timing). They cover abort
while crushing and while drafting, and crushing up to the target weight. The
transcripts pass unchanged. B-028 still asks for a check on the machine before
the first release with this fix.

## B-010: Mainboard protocol buffer has no length check
**Area:** firmware · **Closed:** 2026-11-30 in PR #17

`Protocol::update()` in `firmware/mainboard/src/Protocol.cpp` copies every
incoming character into `msg[PROTOCOL_MAX_MSG_SIZE]` (60 bytes) with
`*msg_ptr++ = c` and never checks the length. A line longer than 60 characters,
or Bluetooth noise without `\r`/`.`, overwrites memory on the ESP32.

**Done when:** over-long input is discarded (or answered with NAK) without writing past the buffer, covered by a firmware native test (B-016). Do this after B-016 so the fix is tested and the characterization tests show nothing else changed.

**Resolution:** `Protocol::update()` keeps one byte free for the terminating
`\0` and drops the rest of a line that doesn't fit. At the line end it answers
`NAK <first word>` (ignored before startup and while a command runs, like any
other line) and backspace can't shorten a cut-off line. Covered by the Unity
tests in `firmware/mainboard/test/test_protocol`, with guard bytes around the
`Protocol` object. The transcripts pass unchanged.

## B-029: Automatic review and merge of agent PRs
**Area:** CI · **Closed:** 2026-11-29 in PR #15

Requested by the owner: every PR gets an independent review that comments, the
authoring agent acts on the comments, and agent PRs merge by themselves once
everything is green, with no human review needed.

**Resolution:** `claude-review.yml` runs `anthropics/claude-code-action@v1` on
every push to a same-repository PR, using the rules in `.github/REVIEW.md`. It
posts inline comments and a summary, and the "Claude review" check fails on
blocking findings, decided by a JSON verdict. After 3 rounds the check stays red
and the PR is labelled `needs-human`. `auto-merge.yml` turns on GitHub
auto-merge for `claude/*` PRs, but only when `master` requires the CI checks
and the review. The root `CLAUDE.md` describes the flow and the one-time setup.

## B-016: Protocol characterization tests, firmware side
**Area:** firmware tests, protocol · **Closed:** 2026-11-29 in PR #14

Run `Protocol.cpp` and the command table natively (PlatformIO `native`
environment, fake `Stream`, stubbed `StateMachine`/`millis`) and replay the
transcripts in `protocol/transcripts/` against it: each request must produce
exactly the recorded response lines. The `firmware` field of each case says how
the stub behaves (`started`, `outcome`, `value`), `pi_raw` steps are fed byte by
byte, `board: STATUS …` lines between answers mean 300 ms passed, and
`legacy: true` cases are skipped. One way to share the YAML loader with the
Python side: build a small native executable that reads stdin and writes stdout,
and drive it from pytest with the same transcripts. Only behaviour-neutral restructuring is allowed to make the code
testable (for example moving `addCommands()` out of `main.cpp`). Add native tests
for `WireProtocol` encoding as well.

The check against the real board is split out into B-028, so this item
doesn't need the machine.

**Resolution:**
- `firmware/mainboard/host/replay/` builds the real `Protocol.cpp` and command
  table natively (`pio run -e native`), with stubbed `StateMachine`,
  `BalanceBoard` and `LEDController` methods and fakes for Arduino, `Wire` and
  the ESP32 libraries (`host/fakes/`).
- `test_firmware_replay.py` drives it over stdin/stdout with the same
  transcripts as B-015. All 70 non-legacy cases pass. A second build stamped
  v4.7.0 (`native_stamped`, `Version.h` now honours `-DFIRMWARE_VERSION`) covers
  `connect_stamped_version`. A firmware loop that never ends fails the case
  after 10 s instead of hanging CI.
- Behaviour-neutral restructuring: `addCommands()` and the protocol step of the
  Bluetooth task moved unchanged from `main.cpp` to `src/ProtocolCommands.cpp`.
  The mainboard sources were identical to tag v4.6.0 before the move.
  `barbottools` and the pump power test now read the new file.
- Unity tests (`pio test -e native`): 15 for the `WireProtocol` encoding, and
  7 checking that the fakes format numbers like the Arduino core on the ESP32.
- The CI job "Firmware native tests" runs both.
- Breaking the firmware on purpose made the replay fail in 7 of 8 cases. The
  breaks: `.` no longer ending a line, ABORT not forwarded, another abort
  keyword, error lines without a parameter, a 600 ms heartbeat, commands
  accepted during startup, pump power up to 255. Not caught: `Draft` accepting
  0 g, because the transcripts don't pin the limits (now part of B-017).
- The hardware check moved to B-028 (PR #13).
- Review on PR #14 found four weak spots in the harness, all fixed in the PR:
  - no read timeout
  - a test for left-out cases that couldn't fail
  - the stamped-version case always skipped
  - the fake `Print` formatting floats and negative hex unlike Arduino


## B-024: Bluetooth connection drops lines that arrive together
**Area:** raspberry, protocol · **Closed:** 2026-11-29 in PR #13

`MainboardConnectionBluetooth._read_line_unsave()` in
`raspberry/barbot/logic/communication/connection/bluetooth.py` reads one chunk
and returns only its **last** line. When the board's `ACK` and the next line
(`STATUS`, `DONE`) arrive in the same chunk, the `ACK` is lost. `Mainboard` then
sees the wrong answer, retries and sends the command again, for example a second
`Draft`. `test_bluetooth_keeps_every_line_of_a_chunk` in
`raspberry/barbot/test/protocol/test_transcripts.py` shows it (strict xfail).

**Resolution:** the connection keeps a receive buffer and `read_line()` returns
every line once and in order, also when lines arrive together or one line is
split across chunks. The old "last line only" also threw away heartbeats that
pile up while the Pi isn't reading (one every 300 ms); without that, `get` would
fall behind and answer with stale lines. So a `STATUS` line that is followed by
a newer complete line is still dropped, but never an `ACK`, `NAK`, `DONE` or
`ERROR`. Empty lines are skipped, more than 4096 bytes without a line end are
discarded, and the buffer is cleared on connect and disconnect.
`test_bluetooth_connection.py` covers chunking, heartbeats, timeouts and idle
polling. Against the old code 11 of these tests fail; without the heartbeat rule
3 fail. The transcripts are unchanged and pass.


## B-025: Default sirup pump power is rejected by the firmware
**Area:** raspberry · **Closed:** 2026-11-28 in PR #12

`BarBotConfig.pump_power_sirup` defaults to 255
(`raspberry/barbot/logic/config/barbot_config.py`), but the firmware only
accepts `SetPumpPower` 1..100 (percent). With the default, drafting any sirup
gets `NAK` three times, and `MixingState` shows `UNKNOWN_ERROR`. Transcript
`set_pump_power_sirup_default` records the NAK. A `config.yaml` saved on a device
may hold a different value.

**History:** the firmware's `SetPumpPower` has taken a percentage 1..100 since
at least 2020 and never changed. The Pi side added `pump_power_sirup = 255` and
the "[0..255]" settings labels in November 2023 ("Setting for pump power sirup
added"), apparently assuming a raw PWM value. The user's setup drafts sirups,
so its stored value must be within 1..100.

**Resolution:** default `pump_power_sirup` is 100. `BarBotConfig.load()` limits
both pump powers to 1..100 (`PUMP_POWER_MIN`/`PUMP_POWER_MAX`) and uses the
default for non-numbers, with a warning. The settings screen shows "[%]" and
only allows 1..100. A test reads the range from `SetPumpPower` in `main.cpp`, so
the two sides can't drift apart again. The transcript case was renamed to
`set_pump_power_above_100` (wording only, the exchange is unchanged).

## B-015: Protocol characterization tests, Python side
**Area:** raspberry tests, protocol · **Closed:** 2026-11-28 in PR #11

Pin today's wire format as transcripts, for example
`raspberry/barbot/test/protocol/transcripts/*.yaml`: request line → exact
response lines. Cover every command in `firmware/mainboard/src/main.cpp`
(`addCommands()`), valid and invalid parameters (NAK), each error code
(`ERROR <cmd> <code> <param>`), `ABORT` during a DO command, `STATUS` heartbeat
lines in between, and the startup phase where commands are ignored. Source of
truth: the firmware source at tag `v4.6.0`, which is what the user's board runs.
No Pi logs are available, so the transcripts come from the source and are
confirmed on the real board by the B-016 hardware run.

A replay connection feeds the recorded responses to `Mainboard` and asserts the
exact lines sent and the `CommunicationResult` returned (including retries).

**Resolution:** `protocol/transcripts/*.yaml` (71 cases, at the repo root so
B-016 can use them too) pin the v4.6.0 protocol: every command's success and
failure, all error codes 33–42, ABORT, heartbeats, startup, connecting and the
firmware's line parsing. `raspberry/barbot/test/protocol/test_transcripts.py`
replays every Pi-side case at line level (`Mainboard`) and byte level
(`MainboardConnectionBluetooth` with a fake socket), and checks the transcripts
are complete against `main.cpp` and `StateMachine.h`. Breaking the Python side on
purpose (2 retries instead of 3, `\n` instead of `\r\n`, swapped error codes) made
17, 53 and 21 tests fail. Found while writing them: B-024, B-025, B-026, B-027.

## B-011: `barbottools` finds no error codes
**Area:** raspberry · **Closed:** 2026-11-28 in PR #10

`get_errors()` in `raspberry/barbot/barbottools.py` looks for
`enum BarBotStatus_t`, but the enum in `StateMachine.h` is `BarBotState_t`, so
it returns `{}` (confirmed). Also fix the invalid escape sequences in its regexes
(`SyntaxWarning` at lines 14, 43, 203).

**Resolution:** `get_errors()` matches `enum BarBotState_t` and returns codes
33–42 from the real `StateMachine.h`. The regexes are raw strings (no
`SyntaxWarning`). Also fixed: unknown codes were shown as the literal text
"Unkown error %i" (`%i` with `.format`), now "Unknown error <code>". The
existing test passed only because its fake header used the same wrong enum name;
new tests read the real `StateMachine.h` and `main.cpp`.

## B-009: One malformed recipe file stops the app from starting
**Area:** raspberry · **Closed:** 2026-11-28 in PR #9

`load_recipe_from_file()` in `raspberry/barbot/logic/recipes/recipe.py` lets
exceptions through: a file without `created` raises `KeyError`, broken YAML
raises `ParserError` (both confirmed). `RecipeCollection.load()` runs in
`__main__.run()` before the GUI opens, so a single bad file prevents the app
from starting. The comment "all errors are handled by the try catch" refers to
a try/except that doesn't exist.

**Resolution:** the loader validates the content (top level is a mapping,
`created` is a date or ISO text, `items` is a list of `{ingredient, amount}`
with known ingredients and positive amounts) and returns `None` with a warning
naming the file. It catches YAML errors, unreadable and non-UTF-8 files.
`test_recipe_files.py` covers 14 kinds of broken files, a good file next to
broken ones, and every shipped recipe.

The shipped-recipe test found a data bug: `party-set/Virgin Mai Tai.yaml` had
`created: 24-05-17 …`, which YAML reads as text. The old loader kept it, and
listing it together with other recipes crashed with `TypeError` when sorting.
Fixed to `2024-05-17`. Because such files may also exist on devices, two-digit
years (`YY-MM-DD` = 20YY) and ISO text are accepted as well, and
`RecipeCollection.load()` rewrites the `created:` line of the user's own
recipes to the four-digit form (fixed recipes are only read).
`test_recipes.py` built its date with a literal
`"YYYY-MM-DD HH:mm:ss"` format string, also fixed.

## B-013: CI doesn't run on pull requests
**Area:** CI · **Closed:** 2026-11-28 in PR #9

The only workflow (`raspberry_archive.yml`) runs on tags. Nothing checks a PR.

**Resolution:** `.github/workflows/ci.yml` runs on every PR and push to
`master`: the Python suite headless on Python 3.11 and 3.13 (Pi OS Bookworm and
Trixie), and the six firmware builds with the release environments
(PlatformIO cached per board). All 8 checks passed on PR #9. The firmware native
tests (B-016) and the generated-files check (B-017) get added as jobs when they
exist.

## B-012: Tests read and write the real `~/.config/barbot`
**Area:** raspberry tests · **Closed:** 2026-11-28 in PR #9

`logic/config/directories.py` fixes the data folder to `~/.config/barbot` at
import time and creates it. Running the tests creates or overwrites
`config.yaml` and `ports.yaml` there, and test results depend on what is stored
(the cause of the failures fixed in B-004). On the Pi, a test run can change
the real machine's settings.

**Resolution:** `directories.py` and `barbot-setup` read `BARBOT_DATA_DIR`
(default unchanged: `~/.config/barbot`). `raspberry/conftest.py` sets it to a
temp folder before `barbot` is imported and deletes it after the run.
`test_isolation.py` checks the override. Verified by running the full suite with
`HOME` pointed at an empty folder: no `.config/barbot` was created.

## B-008: Release workflow uses outdated actions
**Area:** CI · **Closed:** 2026-11-28 in PR #8

`raspberry_archive.yml` now uses `actions/checkout@v4`, `actions/setup-python@v5`
with Python 3.12, and pins `platformio==6.2.0`. The new action versions are
confirmed only once a tag build runs on GitHub.

## B-007: Error code comments point to the wrong firmware file
**Area:** raspberry · **Closed:** 2026-11-28 in PR #8

The `ErrorType` comment in `raspberry/barbot/logic/communication/common.py`
now names `BarBotState_t` in `firmware/mainboard/include/StateMachine.h`. The
workaround note in the root `CLAUDE.md` is removed.

## B-006: pytest `testpaths` points to a folder that doesn't exist
**Area:** raspberry · **Closed:** 2026-11-28 in PR #8

`testpaths = ["barbot/test"]` in `raspberry/pyproject.toml`. The note in
`raspberry/CLAUDE.md` is removed.

## B-005: AVR size check uses ATmega8 limits
**Area:** firmware · **Closed:** 2026-11-28 in PR #8

All five `atmega_usbasp` envs set `board_upload.maximum_size = 32768` and
`board_upload.maximum_ram_size = 2048`. Builds now report against the
ATmega328p limits.

## B-004: Three Python tests fail on master
**Area:** raspberry tests · **Closed:** 2026-11-28 in PR #8

- `test_setup.py` used a mock chain that broke when `setup.py` moved to
  `Path(__file__).parent.parent`. It now runs `setup.main()` against a temp
  folder and checks the real shipped recipes get copied, and that existing
  ones are kept.
- `test_single_ingredient` and `test_order_recipe` depended on the local
  `~/.config/barbot` (connected ports, saved recipes) and failed on a clean
  machine. The fixture now builds its own `PortConfiguration` and loads the
  shipped standard recipes.

Full suite: 117 passed.

## B-003: Shipped recipes are probably missing from a normal pip install
**Area:** raspberry · **Closed:** 2026-11-28 in PR #8 (not a bug)

Not reproducible: `pip install .` into a fresh venv installs
`recipe-collections/` into site-packages next to `barbot/`, and
`barbot-setup` copies the standard recipes from there.

## B-002: Released firmware always reports version v99.99.99
**Area:** CI, firmware · **Closed:** 2026-11-28 in PR #8

The release workflow now writes `#define FIRMWARE_VERSION "v<tag>"` into
`firmware/shared/Version.h` before building. A local run of the workflow steps
with tag `v4.7.0` produced a `mainboard.bin` containing `v4.7.0`.

## B-001: Firmware release zip is missing `sugar.hex`
**Area:** CI · **Closed:** 2026-11-28 in PR #8

The archive step wrote `sugar.hex` to `Firmware.zip` (capital F). It now writes
to `firmware.zip`, and a local run of the workflow steps produced a zip that
contains `sugar.hex`. Releases up to v4.6.0 are missing it, which affected no
one because the sugar dispenser hasn't been released to users yet.

## B-000: Mainboard firmware doesn't build with current PlatformIO
**Area:** firmware · **Closed:** 2026-11-28 in PR #7

Without a version pin, PlatformIO resolved `espressif32` 8.x (Arduino-ESP32
core 3.x), which removed `ledcSetup`/`ledcAttachPin` used in
`firmware/mainboard/src/StateMachine.cpp`. Fixed by pinning
`platform = espressif32@^6.12.0` in `firmware/mainboard/platformio.ini`.

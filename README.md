# BarBot4

![BarBot4](barbot.jpg)

BarBot4 is a high-end, automated cocktail-mixing machine designed for precision and ease of use. It combines a Raspberry Pi-powered touch interface with modular microcontroller-based hardware to deliver perfectly mixed drinks every time.

## ✨ Features

- **Automated Mixing**: Precise control over ingredient dispensing and sequence.
- **Modular Design**: Support for peripheral modules like mixers, crushers, and straw dispensers.
- **Smart Scale Integration**: Real-time weight tracking for accurate pours.
- **Touchscreen GUI**: Modern, user-friendly interface built with PyQt5.
- **Customizable Recipes**: Easily create and manage your own cocktail database.
- **Wireless Communication**: Bluetooth-based control between the Pi and hardware sub-modules.

## 🛠️ Hardware Requirements

To build a BarBot4, you will need:
- **Main Controller**: Raspberry Pi (Bookworm or Trixie recommended) with a touchscreen.
- **Mainboard**: ESP32-based controller for motor and pump management.
- **Balance Board (Mandatory)**: An Atmega328p-based module for accurate weight sensing.
    - **Sensor**: HX711 Load Cell amplifier for weight measurement.
- **Optional Sub-modules**: AVR (Arduino) based modules for specific functions (e.g., Ice Crusher, Mixer, Straw Dispenser).
- **Firmware**: Pre-compiled binaries for all modules are available in the [GitHub Releases](https://github.com/Robert2611/BarBot4/releases).

## 🚀 Quick Start

### 1. Firmware Installation
For ease of setup, pre-compiled firmware binaries are automatically generated and attached to each [GitHub Release](https://github.com/Robert2611/BarBot4/releases).

1. Download the `firmware.zip` from the latest release.
2. Extract the archive on a Windows PC.
3. Run `flash.bat` and follow the on-screen instructions to flash your Mainboard (ESP32) or sub-modules (Atmega328p).
   - *Note: there is no script for Linux/macOS. `flash.bat` shows the `esptool` and `avrdude` commands to run there.*

### 2. Pi Software Installation
The easiest way to set up the BarBot software on a fresh Raspberry Pi OS is to use the automated install script:

```bash
cd ~
curl -sSL https://raw.githubusercontent.com/Robert2611/BarBot4/master/raspberry/install.sh | bash
```

This script handles dependencies, virtual environment setup, and system configuration. **It also configures the application to start automatically on boot**, so there is no need to run it manually after the initial setup. Run it again to update to the latest release; the release includes the matching mainboard firmware.

#### Installation modes
`install.sh` knows three modes. All of them install into the same virtual environment, `~/barbot-venv`, which the autostart uses. **The last installation wins**, and you can switch between the modes at any time by running the script again. Recipes, settings and orders in `~/.config/barbot/` are kept.

| Mode | For | Command |
|---|---|---|
| Release | everyone | `curl -sSL https://raw.githubusercontent.com/Robert2611/BarBot4/master/raspberry/install.sh \| bash` |
| Development build | testing the current `master` | `curl -sSL https://raw.githubusercontent.com/Robert2611/BarBot4/master/raspberry/install.sh \| bash -s -- --dev` |
| Editable | changing the code on the Pi | `cd ~/BarBot4/raspberry && ./install.sh` (in a git checkout) |

- **Release:** the latest [release](https://github.com/Robert2611/BarBot4/releases), with the mainboard firmware built from the same commit.
- **Development build:** the prerelease `dev`, a build of `master`. It only exists after someone started it in GitHub Actions ("Raspberry Archive" → "Run workflow" on `master`); run it again there to get a newer one. Its version counts the commits since the last release, e.g. `4.8.1.dev3`.
- **Editable:** runs the code of your checkout, so changes take effect on the next start. The script picks this mode whenever it is run inside `raspberry/` of a git checkout, so run the other two from another folder, e.g. your home folder. There is no bundled mainboard firmware: copy a `firmware.bin` you built with PlatformIO (`firmware/mainboard/.pio/build/esp32dev/firmware.bin`) to `raspberry/barbot/firmware/mainboard_ota.bin`, or point the environment variable `BARBOT_FIRMWARE` at it. The version is computed from git when you install; if it shows `0.0.0`, run `git fetch --tags` and install again.

**Updating from the touchscreen:** once a release or a dev build is installed, the admin screen updates it without SSH or a keyboard: Admin → System → "Nach Updates suchen" shows the latest release and the dev build. Tap the one you want (going back from a dev build to the release works too); the Pi downloads it, installs new Python dependencies and new standard recipes, and restarts BarBot. It needs internet. Before restarting, it starts the new version once in the background; if that fails, it puts the version before back and tells you. The screen also offers "Vorherige Version … wiederherstellen" to go back to the version installed before. On the command line, `~/barbot-venv/bin/barbot-update` does the same (`--dev` for the dev build, `--check` to only show the versions, `--previous` to go back). Use `install.sh` for everything else: the first installation, system packages, the editable mode.

**Which one is active?** The admin screen shows the version, or run:

```bash
~/barbot-venv/bin/pip show barbot
```

An editable installation lists an "Editable project location"; otherwise "Version" names the release or development build.

## 🛠️ Development

### Running BarBot Manually
The commands are installed into `~/barbot-venv/bin/`, which is not on your `PATH`. Call them with their full path, or activate the environment first (`source ~/barbot-venv/bin/activate`):
- `~/barbot-venv/bin/barbot`: Start the standard interface. Started from a terminal, it also logs there in color; the log file in `~/.config/barbot/log/` is always written.
- `~/barbot-venv/bin/barbot-demo`: Start in demo mode (uses mockup hardware for testing).

The mainboard accepts only one Bluetooth connection: close the app the autostart started before you start a second one.

### Development on a PC
To work on the code without the Pi, install the package in editable mode with the test tools, in a virtual environment of your choice:
```bash
cd raspberry
pip install -e ".[dev]"
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

## 📂 Project Structure

The project is organized to separate physical design, electronics, and software:
- `/CAD`: 3D models for the chassis and components.
- `/elektronik`: PCB designs and schematics.
- `/firmware`: Microcontroller source code (C++/PlatformIO).
- `/raspberry`: Main Python application logic and GUI.

For a detailed breakdown of all directories, please refer to [README_STRUCTURE.md](./README_STRUCTURE.md).

## 🤝 Contributing

Contributions are welcome! Whether it's a new recipe, a bug fix, or a feature request, feel free to open an issue or submit a pull request.

## 📜 License
[MIT](https://choosealicense.com/licenses/mit/)

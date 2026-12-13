#!/bin/bash
set -e

# --- Configuration ---
GIT_REPO="Robert2611/BarBot4"
PYTHON_PACKAGE_DIR="raspberry"
VENV_PATH="$HOME/barbot-venv"
VERBOSE=false
# which GitHub release to install (B-040): the latest release, or with --dev
# the "dev" prerelease, a build of master started by hand in GitHub Actions
RELEASE="latest"

# --- Argument Parsing ---
for arg in "$@"; do
    case $arg in
        -v|--verbose)
        VERBOSE=true
        ;;
        --dev)
        RELEASE="tags/dev"
        ;;
    esac
done

if [ "$VERBOSE" = true ]; then
    REDIRECT="/dev/stdout"
else
    REDIRECT="/dev/null"
fi

# --- Helper Functions ---
log() {
    echo "$1"
}

error() {
    echo "❌ $1" >&2
    exit 1
}

# --- Installation Steps ---

check_requirements() {
    # 1. Root check
    if [[ $EUID -eq 0 ]]; then
        error "Do NOT run this script as root or with sudo. Please run it as a normal user."
    fi

    # 2. OS check
    if [ ! -f /etc/os-release ]; then
        error "Could not detect OS. This script only supports modern Raspberry Pi OS."
    fi
    
    OS_CODENAME=$(grep "VERSION_CODENAME=" /etc/os-release | cut -d= -f2)
    if [[ "$OS_CODENAME" != "bookworm" && "$OS_CODENAME" != "trixie" ]]; then
        error "This script only supports modern Raspberry Pi OS (Bookworm or Trixie). Detected: $OS_CODENAME"
    fi
    
    log "  - Modern Raspberry Pi OS detected ($OS_CODENAME)."
}

install_dependencies() {
    sudo apt-get update > "$REDIRECT" 2>&1
    sudo apt-get -y -q install \
        bluetooth bluez \
        python3-pyqt5 python3-pip python3-venv \
        pi-bluetooth wlr-randr > "$REDIRECT" 2>&1
    
    log "  - Enabling Bluetooth services..."
    sudo systemctl start hciuart > "$REDIRECT" 2>&1 || log "  ⚠️  Failed to start hciuart, continuing..."
}

setup_python() {
    python3 -m venv --system-site-packages "$VENV_PATH"
}

install_barbot() {
    # Detect if we are in the BarBot repository
    if [ -f "pyproject.toml" ] && grep -q 'name = "barbot"' pyproject.toml && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        log "  - Development mode detected: Installing from local source..."
        "$VENV_PATH/bin/pip" install -e . > "$REDIRECT" 2>&1
        log "  - Mainboard firmware: copy your build to barbot/firmware/mainboard_ota.bin"
        return
    fi

    # The release's wheel holds the Pi software and the mainboard firmware
    # built from the same commit, with the version written in.
    local release_json wheel_url tag
    if ! release_json=$(curl -fsSL "https://api.github.com/repos/$GIT_REPO/releases/$RELEASE"); then
        if [ "$RELEASE" = "tags/dev" ]; then
            error "There is no dev build yet: run the 'Raspberry Archive' workflow on master in GitHub Actions."
        fi
        error "Could not read the release '$RELEASE' from GitHub."
    fi
    tag=$(echo "$release_json" | grep -Po '"tag_name": "\K.*?(?=")' | head -n 1)
    wheel_url=$(echo "$release_json" | grep -Po '"browser_download_url": "\K[^"]*\.whl(?=")' | head -n 1)

    if [ -n "$wheel_url" ]; then
        # kept, so the touchscreen update can go back to this version (B-046)
        local wheel_dir="${BARBOT_DATA_DIR:-$HOME/.config/barbot}/wheels"
        local wheel_file
        wheel_file="$wheel_dir/$(basename "$wheel_url")"
        mkdir -p "$wheel_dir"
        log "  - Downloading $(basename "$wheel_url") from release $tag..."
        if ! curl -fsSL -o "$wheel_file.part" "$wheel_url"; then
            rm -f "$wheel_file.part"
            error "Could not download $wheel_url"
        fi
        mv "$wheel_file.part" "$wheel_file"
        log "  - Installing $(basename "$wheel_url")..."
        "$VENV_PATH/bin/pip" install "$wheel_file" > "$REDIRECT" 2>&1
    elif [ "$RELEASE" = "latest" ] && [ -n "$tag" ]; then
        # releases before B-040 have no wheel: build it from the tagged source
        log "  - Installing version $tag from source (this release has no wheel)..."
        "$VENV_PATH/bin/pip" install --upgrade "git+https://github.com/$GIT_REPO.git@$tag#subdirectory=$PYTHON_PACKAGE_DIR" > "$REDIRECT" 2>&1
    else
        error "The release '$RELEASE' has no barbot wheel."
    fi
    log "  - Installed barbot $("$VENV_PATH/bin/python3" -c 'from importlib.metadata import version; print(version("barbot"))')"
}

configure_system() {
    # 1. Labwc (Wayland - Trixie)
    if [ "$OS_CODENAME" = "trixie" ]; then
        log "  - Configuring Labwc autostart..."
        LABWC_AUTOSTART_DIR="$HOME/.config/labwc"
        mkdir -p "$LABWC_AUTOSTART_DIR"
        {
            echo "wlr-randr --output DSI-1 --transform 90"
            echo "$VENV_PATH/bin/barbot &"
        } > "$LABWC_AUTOSTART_DIR/autostart"
        chmod +x "$LABWC_AUTOSTART_DIR/autostart"
    fi

    # 2. Wayfire (Wayland - Bookworm)
    if [ "$OS_CODENAME" = "bookworm" ]; then
        WAYFIRE_CONFIG="$HOME/.config/wayfire.ini"
        if [ -f "$WAYFIRE_CONFIG" ]; then
            log "  - Configuring Wayfire rotation..."
            # Add to [output:DSI-1] section
            if ! grep -q "\[output:DSI-1\]" "$WAYFIRE_CONFIG"; then
                cat >> "$WAYFIRE_CONFIG" << EOL

[output:DSI-1]
transform = 90
EOL
            fi
            # Add to [autostart] section
            if ! grep -q "barbot=" "$WAYFIRE_CONFIG"; then
                sed -i '/\[autostart\]/a barbot = '"$VENV_PATH"'/bin/barbot' "$WAYFIRE_CONFIG"
            fi
        else
            log "  ⚠️  Wayfire config not found at $WAYFIRE_CONFIG, skipping rotation config."
        fi
    fi
}

configure_backlight() {
    # The app sets the display's brightness (B-057). The backlight's files belong to root:
    # this rule lets the video group write the brightness, now and after every boot.
    local rule="/etc/udev/rules.d/99-barbot-backlight.rules"
    sudo tee "$rule" > /dev/null << 'EOL'
SUBSYSTEM=="backlight", ACTION=="add", RUN+="/bin/chgrp video /sys%p/brightness", RUN+="/bin/chmod g+w /sys%p/brightness"
EOL
    sudo udevadm control --reload-rules > "$REDIRECT" 2>&1
    sudo udevadm trigger --subsystem-match=backlight --action=add > "$REDIRECT" 2>&1
    if ! id -nG "$USER" | grep -qw video; then
        sudo usermod -aG video "$USER"
        log "  - Added $USER to the video group: log in again (or reboot) before the brightness can be set."
    fi
}

run_setup() {
    "$VENV_PATH/bin/python3" -m barbot.setup
}

# --- Main Execution ---
main() {
    log "🔍 Checking system requirements..."
    check_requirements
    
    log "📦 Installing system dependencies (apt)..."
    install_dependencies
    
    log "🐍 Setting up Python virtual environment..."
    setup_python
    
    log "🛠️  Installing BarBot package..."
    install_barbot
    
    log "🖥️  Configuring system (rotation & autostart)..."
    configure_system

    log "💡 Allowing the app to set the display's brightness..."
    configure_backlight
    
    log "⚙️  Running initial setup..."
    run_setup
    
    log "✅ BarBot installation/update complete!"
}

# Run the script
main "$@"
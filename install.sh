#!/bin/sh
# Install or update the AirPods top-bar button for the current user. No sudo needed.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
BIN="$HOME/.local/bin"; SHARE="$HOME/.local/share/airpods-toggle"; UNITS="$HOME/.config/systemd/user"
AUTOSTART="$HOME/.config/autostart"
EXT_UUID="airpods-toggle@khalilovv.github.io"; EXT="$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"

/usr/bin/python3 -c 'from gi.repository import Gio, GLib' 2>/dev/null || {
  if command -v apt >/dev/null 2>&1; then hint="sudo apt install python3-gi"
  elif command -v dnf >/dev/null 2>&1; then hint="sudo dnf install python3-gobject"
  elif command -v pacman >/dev/null 2>&1; then hint="sudo pacman -S python-gobject"
  elif command -v zypper >/dev/null 2>&1; then hint="sudo zypper install python3-gobject"
  else hint="install python3-gi (or python3-gobject) with your package manager"; fi
  echo "Needs Python's GObject bindings first:  $hint"; exit 1; }
command -v bluetoothctl >/dev/null 2>&1 || echo "Warning: BlueZ (bluetoothctl) not found - Bluetooth may not be set up."
command -v wpctl >/dev/null 2>&1 || echo "Note: PipeWire's wpctl not found - sound won't switch to the AirPods automatically."

mkdir -p "$BIN" "$SHARE" "$AUTOSTART"
install -m 755 "$HERE/airpods-toggle" "$BIN/airpods-toggle"
install -m 644 "$HERE"/icons/airpods-*.svg "$SHARE/"

# Desktops without graphical-session.target (Xfce, MATE, i3, sway...) start the button from this entry.
# Where systemd starts the service, "--autostart" sees that and does nothing.
cat > "$AUTOSTART/airpods-toggle.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AirPods Toggle
Comment=AirPods button in the top bar
Exec="$BIN/airpods-toggle" --autostart
Icon=$SHARE/airpods-on.svg
NoDisplay=true
EOF

# The button runs as a systemd user service where there is one: it then restarts if it ever crashes.
if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$UNITS"
  install -m 644 "$HERE/airpods-toggle.service" "$UNITS/airpods-toggle.service"
  systemctl --user daemon-reload
  systemctl --user enable airpods-toggle.service >/dev/null 2>&1
fi
if systemctl --user --quiet is-active graphical-session.target 2>/dev/null; then
  systemctl --user restart airpods-toggle.service
else
  # Start it now; the autostart entry does it at the next login. A new copy replaces a running one.
  nohup "$BIN/airpods-toggle" >/dev/null 2>&1 &
fi

# GNOME: the Quick Settings tile, which toggles with a single click.
ext=none
if command -v gnome-shell >/dev/null 2>&1; then
  mkdir -p "$EXT/icons"
  install -m 644 "$HERE/gnome-extension/$EXT_UUID/metadata.json" "$HERE/gnome-extension/$EXT_UUID/extension.js" "$EXT/"
  install -m 644 "$HERE/gnome-extension/$EXT_UUID/icons/airpods-symbolic.svg" "$EXT/icons/"
  if gnome-extensions enable "$EXT_UUID" >/dev/null 2>&1; then
    ext=on
  else
    # GNOME Shell only finds new extensions at login: mark it as enabled for the next one.
    if /usr/bin/python3 - "$EXT_UUID" <<'PY'
import sys
from gi.repository import Gio
if not Gio.SettingsSchemaSource.get_default().lookup("org.gnome.shell", True):
    sys.exit(1)
settings = Gio.Settings.new("org.gnome.shell")
enabled = settings.get_strv("enabled-extensions")
if sys.argv[1] not in enabled:
    settings.set_strv("enabled-extensions", enabled + [sys.argv[1]])
Gio.Settings.sync()
PY
    then ext=next-login; else ext=manual; fi
  fi
fi

case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "Note: $BIN isn't on your PATH, so use the full path for commands: $BIN/airpods-toggle --toggle" ;;
esac

tray=$(gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
       --method org.freedesktop.DBus.NameHasOwner org.kde.StatusNotifierWatcher 2>/dev/null || true)
case "$ext" in
  on) echo "Installed. The AirPods tile is in Quick Settings (the top-right menu)." ;;
  next-login) echo "Installed. Log out and back in to get the AirPods tile in Quick Settings (the top-right menu)." ;;
  *)
    if [ "$ext" = manual ]; then
      echo "Turn on 'AirPods Toggle' in the Extensions app to get a one-click tile in Quick Settings."
    fi
    case "$tray" in
      *true*) echo "Installed. The AirPods button is in the top bar." ;;
      *) echo "Installed, but no tray was found to show the button."
         echo "On GNOME, install the extension 'AppIndicator and KStatusNotifierItem Support'." ;;
    esac ;;
esac

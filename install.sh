#!/bin/sh
# Install or update the AirPods top-bar button for the current user. No sudo needed.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
BIN="$HOME/.local/bin"; SHARE="$HOME/.local/share/airpods-toggle"; UNITS="$HOME/.config/systemd/user"

python3 -c 'from gi.repository import Gio, GLib' 2>/dev/null || {
  echo "Needs Python's GObject bindings first:  sudo apt install python3-gi"; exit 1; }
command -v bluetoothctl >/dev/null 2>&1 || echo "Warning: BlueZ (bluetoothctl) not found - Bluetooth may not be set up."
command -v wpctl >/dev/null 2>&1 || echo "Note: PipeWire's wpctl not found - sound won't switch to the AirPods automatically."

mkdir -p "$BIN" "$SHARE" "$UNITS"
install -m 755 "$HERE/airpods-toggle" "$BIN/airpods-toggle"
install -m 644 "$HERE"/icons/airpods-*.svg "$SHARE/"
install -m 644 "$HERE/airpods-toggle.service" "$UNITS/airpods-toggle.service"
systemctl --user daemon-reload
systemctl --user enable airpods-toggle.service >/dev/null 2>&1
systemctl --user restart airpods-toggle.service

tray=$(gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
       --method org.freedesktop.DBus.NameHasOwner org.kde.StatusNotifierWatcher 2>/dev/null || true)
case "$tray" in
  *true*) echo "Installed. The AirPods button is in the top bar." ;;
  *) echo "Installed, but no tray was found to show the button."
     echo "On GNOME, install the extension 'AppIndicator and KStatusNotifierItem Support'." ;;
esac

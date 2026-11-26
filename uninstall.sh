#!/bin/sh
# Remove the AirPods top-bar button and let the AirPods connect to this PC normally again.
set -u
BIN="$HOME/.local/bin/airpods-toggle"
EXT_UUID="airpods-toggle@khalilovv.github.io"
[ -x "$BIN" ] && "$BIN" --unblock
systemctl --user disable --now airpods-toggle.service >/dev/null 2>&1 || true
pkill -f "$BIN" 2>/dev/null || true             # a copy started by the autostart entry
gnome-extensions disable "$EXT_UUID" >/dev/null 2>&1 || true
rm -f "$BIN" "$HOME/.config/systemd/user/airpods-toggle.service" "$HOME/.config/autostart/airpods-toggle.desktop"
rm -rf "$HOME/.local/share/airpods-toggle" "$HOME/.config/airpods-toggle" \
       "$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"
systemctl --user daemon-reload 2>/dev/null || true
echo "AirPods button removed."

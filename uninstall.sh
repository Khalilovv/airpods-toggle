#!/bin/sh
# Remove the AirPods top-bar button and let the AirPods connect to this PC normally again.
set -u
BIN="$HOME/.local/bin/airpods-toggle"
[ -x "$BIN" ] && "$BIN" --unblock
systemctl --user disable --now airpods-toggle.service >/dev/null 2>&1 || true
rm -f "$BIN" "$HOME/.config/systemd/user/airpods-toggle.service"
rm -rf "$HOME/.local/share/airpods-toggle" "$HOME/.config/airpods-toggle"
systemctl --user daemon-reload
echo "AirPods button removed."

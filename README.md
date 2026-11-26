# AirPods Toggle 1.2

A one-click AirPods button for the Linux top bar, like a "handoff" button on Windows.

| Icon | Meaning | Left click |
|---|---|---|
| Blue | AirPods connected to this PC | Disconnect and hand them back to your iPhone/Mac |
| Grey | Not connected (or with your iPhone/Mac) | Connect them to this PC and move the sound to them |
| Faded blue | Working on it | — |

**Right click** opens a menu with:

- the status and **battery level**
- Connect/Disconnect
- the **sound mode** (high quality, or headset mode with the microphone) and a button to switch it
- which AirPods to use, when **several are paired**
- a **"Hand back to iPhone/Mac when disconnected"** switch
- Bluetooth Settings

Hovering shows what a click will do.

- If Bluetooth is off, a click turns it on first.
- If the AirPods can't be reached (asleep in a closed case), a notification says so. Open the lid and click again.
- The icon also follows changes made elsewhere, e.g. your Mac taking the AirPods.
- New AirPods show up as soon as you pair them; no restart needed.

## GNOME: one-click tile in Quick Settings

On GNOME (45 or newer), `install.sh` also installs a small extension that puts an **AirPods tile in Quick
Settings** (the top-right menu), next to Wi-Fi and Bluetooth:

- **One click on the tile** connects or hands back. The arrow next to it opens the same menu as the tray icon.
- The tile shows the battery level, and a small AirPods icon appears in the top bar while they're connected.
- While the tile is on, the tray icon hides itself, so you don't need the AppIndicator extension.

After the first install, log out and back in once so GNOME Shell picks up the extension.

## How "hand back" works

When you disconnect with the button, the PC marks the AirPods as *blocked* in BlueZ: it refuses their own
attempts to reconnect here, so they stay with your Apple devices (which pick them up automatically when they
play sound, or with one tap in Control Center). The pairing is kept, and the next click unblocks them.

While the icon is grey, GNOME's own Bluetooth menu can't connect the AirPods; use the button. To turn this
behaviour off, untick the switch in the right-click menu.

## Sound quality

Bluetooth headphones have two modes. **High quality** (A2DP) is stereo, for music and video, but has no
microphone. **Headset mode** (HFP) has the microphone, but the sound is mono and low quality. When the
AirPods connect, the button makes sure they're in high-quality mode (`high_quality = true`). If you need the
microphone, for a call, choose *Switch to headset mode* in the menu.

## Install

```sh
git clone https://github.com/Khalilovv/airpods-toggle.git
cd airpods-toggle
./install.sh
```

No sudo is needed. It installs for your user only and starts automatically at every login:

- `~/.local/bin/airpods-toggle`: the app
- `~/.local/share/airpods-toggle/`: the icons
- `~/.config/systemd/user/airpods-toggle.service`: the user service
- `~/.config/autostart/airpods-toggle.desktop`: starts it on desktops where systemd doesn't
  (Xfce, MATE, i3, sway…). Where the service runs, this entry does nothing.
- `~/.local/share/gnome-shell/extensions/airpods-toggle@khalilovv.github.io/`: the GNOME tile (GNOME only)

To update, run `git pull` and then `./install.sh` again.

**Requirements:**

- Linux with BlueZ and Python 3 with `python3-gi` (Ubuntu/Debian: `sudo apt install python3-gi`;
  Fedora: `python3-gobject`; Arch: `python-gobject`). Tested on Ubuntu 24.04, Debian 12 and the newest
  Fedora.
- PipeWire is optional; it switches the sound to the AirPods and handles the sound mode.
- A tray that supports StatusNotifierItem: KDE, COSMIC, Xfce (status tray plugin), waybar and others have
  one. On GNOME, use the Quick Settings tile above, or the extension
  **AppIndicator and KStatusNotifierItem Support**.

With the AppIndicator extension, a left click opens the menu and a double-click (or middle click) toggles.
The Quick Settings tile always toggles with a single click.

## Keyboard shortcut and commands

```sh
airpods-toggle --toggle       # same as clicking (bind this to a key in Settings → Keyboard → Custom Shortcuts)
airpods-toggle --connect
airpods-toggle --disconnect
airpods-toggle --status       # connected / disconnected / handed-back / bluetooth-off / busy / not-paired
airpods-toggle --unblock      # let the AirPods connect normally again
```

The commands wait until the AirPods have connected or disconnected, print the new state, and exit with
status 1 (and a message) if it didn't work. That makes them usable in scripts:

```sh
airpods-toggle --connect && mpv music.mp3
```

## Settings

`~/.config/airpods-toggle/config.ini` is created on first run and read again on every click.

```ini
[airpods-toggle]
release_to_apple = true   # grey icon = hand the AirPods back to your iPhone/Mac
switch_sound = true       # move sound to the AirPods when they connect
high_quality = true       # make sure they use high-quality sound (not headset mode) when they connect
tray_icon = auto          # auto = hide the tray icon while the GNOME tile is on; show / hide = always / never
device =                  # a Bluetooth address to pick specific AirPods; empty = automatic
```

## Uninstall

```sh
./uninstall.sh
```

This unblocks the AirPods and removes everything listed above.

## Development

Run `./airpods-toggle` straight from the source folder: it uses the icons next to it, and it takes over
from the installed copy while it runs.

```sh
python3 -m unittest discover -s tests -v
```

The unit tests run anywhere. On Linux with PyGObject and `dbus-daemon`, the integration tests also run the
real button against a fake BlueZ, tray and PipeWire (`tests/fake_services.py`, `tests/bin/`). GitHub Actions
runs them on Ubuntu 24.04, Debian 12 and the newest Fedora.

## Notes

- The battery level comes from BlueZ. Not every setup reports it for AirPods; if it doesn't show, an
  extension such as *Bluetooth Battery Meter* reads it over Apple's own protocol.
- The PC can't command your Mac or iPhone. After hand-back, Apple's automatic switching takes over.

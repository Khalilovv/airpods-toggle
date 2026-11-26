# AirPods Toggle 1.1

A one-click AirPods button for the Linux top bar, like a "handoff" button on Windows.

| Icon | Meaning | Left click |
|---|---|---|
| Blue | AirPods connected to this PC | Disconnect and hand them back to your iPhone/Mac |
| Grey | Not connected (or with your iPhone/Mac) | Connect them to this PC and move the sound to them |
| Faded blue | Working on it | — |

**Right click** opens a menu with the status, Connect/Disconnect, a **"Hand back to iPhone/Mac when disconnected"**
switch, and Bluetooth Settings. Hovering shows what a click will do.

- If Bluetooth is off, a click turns it on first.
- If the AirPods can't be reached (asleep in a closed case), a notification says so. Open the lid and click again.
- The icon also follows changes made elsewhere, e.g. your Mac taking the AirPods.

## How "hand back" works

When you disconnect with the button, the PC marks the AirPods as *blocked* in BlueZ: it refuses their own
attempts to reconnect here, so they stay with your Apple devices (which pick them up automatically when they
play sound, or with one tap in Control Center). The pairing is kept, and the next click unblocks them.

While the icon is grey, GNOME's own Bluetooth menu can't connect the AirPods; use the button. To turn this
behaviour off, untick the switch in the right-click menu.

## Install

```sh
unzip airpods-toggle-1.1.zip
cd airpods-toggle
./install.sh
```

No sudo is needed. It installs for your user only and starts automatically at every login:

- `~/.local/bin/airpods-toggle`: the app
- `~/.local/share/airpods-toggle/`: the icons
- `~/.config/systemd/user/airpods-toggle.service`: the user service

**Requirements:**

- Linux with BlueZ, systemd and Python 3 with `python3-gi`.
- PipeWire is optional; it switches the sound to the AirPods.
- A system tray that supports StatusNotifierItem. On GNOME, that is the extension
  **AppIndicator and KStatusNotifierItem Support**. KDE and COSMIC have one built in.

On a stock AppIndicator extension, a left click opens the menu and a double-click toggles. A single
left click toggles only where the extension is set up to activate on single click.

## Keyboard shortcut and commands

```sh
airpods-toggle --toggle       # same as clicking (bind this to a key in Settings → Keyboard → Custom Shortcuts)
airpods-toggle --connect
airpods-toggle --disconnect
airpods-toggle --status       # connected / disconnected / handed-back / bluetooth-off / busy / not-paired
airpods-toggle --unblock      # let the AirPods connect normally again
```

## Settings

`~/.config/airpods-toggle/config.ini` is created on first run and read again on every click.

```ini
[airpods-toggle]
release_to_apple = true   # grey icon = hand the AirPods back to your iPhone/Mac
switch_sound = true       # move sound to the AirPods when they connect
device =                  # a Bluetooth address to pick specific AirPods; empty = automatic
```

## Uninstall

```sh
./uninstall.sh
```

This unblocks the AirPods and removes everything listed above.

## Notes

- The battery level isn't shown here. Use an extension such as *Bluetooth Battery Meter*, which reads it
  over Apple's own protocol.
- The PC can't command your Mac or iPhone. After hand-back, Apple's automatic switching takes over.

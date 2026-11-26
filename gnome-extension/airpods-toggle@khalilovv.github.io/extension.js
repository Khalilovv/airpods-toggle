// AirPods tile for GNOME Quick Settings (GNOME 45 and newer).
//
// Clicking the tile connects the AirPods or hands them back, with a single click; the arrow opens the same
// menu as the tray icon. All the work is done by the airpods-toggle service: this only shows its state,
// so the tile is hidden while the service isn't running. While this extension is on, it owns TILE_NAME,
// which tells the service to hide its tray icon (tray_icon = auto).
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {QuickMenuToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

const NAME = 'io.github.Khalilovv.AirPodsToggle';
const PATH = '/io/github/Khalilovv/AirPodsToggle';
const TILE_NAME = `${NAME}.Tile`;
const STATUS_ITEM = 1; // the menu's status line; the menu header shows it instead

const STATUS = {
    'busy': 'One moment…',
    'not-paired': 'Not paired',
    'connected': 'Connected',
    'bluetooth-off': 'Bluetooth is off',
    'handed-back': 'With your iPhone/Mac',
    'disconnected': 'Not connected',
};

function call(method, params = null) {
    // The service answers when it's done (up to a minute) and shows its own notification if it failed.
    Gio.DBus.session.call(NAME, PATH, NAME, method, params, null, Gio.DBusCallFlags.NO_AUTO_START,
        120000, null, (conn, res) => {
            try {
                conn.call_finish(res);
            } catch (e) {
                // already reported by the service
            }
        });
}

const AirPodsTile = GObject.registerClass(
class AirPodsTile extends QuickMenuToggle {
    constructor(icon) {
        super({title: 'AirPods', gicon: icon, toggleMode: false});
        this._gicon = icon;
        this.menu.setHeader(icon, 'AirPods');
        this._items = new PopupMenu.PopupMenuSection();
        this.menu.addMenuItem(this._items);
        this.connect('clicked', () => call('Toggle'));
        this.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                call('Refresh'); // re-reads the settings and the sound mode
        });
    }

    update(info) {
        const state = info.state ?? 'disconnected';
        const battery = info.battery ?? -1;
        let status = STATUS[state] ?? '';
        if (state === 'connected' && battery >= 0)
            status += ` · ${battery}%`;
        this.title = info.name || 'AirPods';
        this.subtitle = status;
        this.checked = state === 'connected';
        this.menu.setHeader(this._gicon, this.title, info.tip ?? '');

        this._items.removeAll();
        for (const [id, kind, label, enabled, toggled] of info.menu ?? []) {
            if (id === STATUS_ITEM)
                continue;
            if (kind === 'separator') {
                this._items.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
                continue;
            }
            let item;
            if (kind === 'check') {
                item = new PopupMenu.PopupSwitchMenuItem(label, toggled === 1);
            } else {
                item = new PopupMenu.PopupMenuItem(label);
                if (kind === 'radio') {
                    item.setOrnament(toggled === 1 ? PopupMenu.Ornament.DOT
                        : PopupMenu.Ornament.NO_DOT ?? PopupMenu.Ornament.NONE);
                }
            }
            if (kind === 'title' || !enabled)
                item.sensitive = false;
            else
                item.connect('activate', () => call('MenuClicked', new GLib.Variant('(i)', [id])));
            this._items.addMenuItem(item);
        }
    }
});

const AirPodsIndicator = GObject.registerClass(
class AirPodsIndicator extends SystemIndicator {
    constructor(icon) {
        super();
        // A small AirPods icon in the top bar while they're connected, like the Bluetooth one.
        this._icon = this._addIndicator();
        this._icon.gicon = icon;
        this._icon.visible = false;
        this._tile = new AirPodsTile(icon);
        this._tile.visible = false;
        this.quickSettingsItems.push(this._tile);
    }

    // info = the service's GetInfo / Changed dictionary, or null when the service isn't running.
    update(info) {
        this._tile.visible = info !== null;
        this._icon.visible = info?.state === 'connected';
        if (info)
            this._tile.update(info);
    }
});

export default class AirPodsToggleExtension extends Extension {
    enable() {
        const icon = Gio.icon_new_for_string(`${this.path}/icons/airpods-symbolic.svg`);
        this._indicator = new AirPodsIndicator(icon);
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);

        this._signal = Gio.DBus.session.signal_subscribe(NAME, NAME, 'Changed', PATH, null,
            Gio.DBusSignalFlags.NONE,
            (_conn, _sender, _path, _iface, _signal, params) => this._indicator?.update(params.recursiveUnpack()[0]));
        this._watch = Gio.bus_watch_name(Gio.BusType.SESSION, NAME, Gio.BusNameWatcherFlags.NONE,
            () => this._fetch(), () => this._indicator?.update(null));
        this._own = Gio.bus_own_name(Gio.BusType.SESSION, TILE_NAME, Gio.BusNameOwnerFlags.NONE,
            null, null, null);
    }

    _fetch() {
        Gio.DBus.session.call(NAME, PATH, NAME, 'GetInfo', null, null, Gio.DBusCallFlags.NO_AUTO_START,
            5000, null, (conn, res) => {
                try {
                    this._indicator?.update(conn.call_finish(res).recursiveUnpack()[0]);
                } catch (e) {
                    this._indicator?.update(null);
                }
            });
    }

    disable() {
        Gio.DBus.session.signal_unsubscribe(this._signal);
        Gio.bus_unwatch_name(this._watch);
        Gio.bus_unown_name(this._own);
        this._indicator.quickSettingsItems.forEach(item => item.destroy());
        this._indicator.destroy();
        this._indicator = null;
    }
}

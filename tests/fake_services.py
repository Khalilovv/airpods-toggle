#!/usr/bin/python3
"""A fake BlueZ, tray (StatusNotifierWatcher) and notification daemon on one D-Bus bus, for the tests.

    fake_services.py LOGFILE SCENARIO

Every call that matters is appended to LOGFILE, one line each. Prints "ready" once it owns its names.
Scenarios: normal, unpaired (the AirPods are known from a scan but not paired yet), two (two AirPods),
fail (handed back, and Connect always fails). The test.Fake interface at /test changes things from a test.
"""
import sys

from gi.repository import Gio, GLib

V = GLib.Variant
DEV_IF, ADAPTER_IF, BATTERY_IF = "org.bluez.Device1", "org.bluez.Adapter1", "org.bluez.Battery1"
PROPS_IF, OM_IF = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
ADAPTER = "/org/bluez/hci0"
LOG, SCENARIO = sys.argv[1], sys.argv[2]

XML = """<node>
<interface name="org.freedesktop.DBus.ObjectManager">
  <method name="GetManagedObjects"><arg type="a{oa{sa{sv}}}" direction="out"/></method>
  <signal name="InterfacesAdded"><arg type="o"/><arg type="a{sa{sv}}"/></signal>
  <signal name="InterfacesRemoved"><arg type="o"/><arg type="as"/></signal>
</interface>
<interface name="org.bluez.Adapter1">
  <property name="Powered" type="b" access="readwrite"/><property name="Address" type="s" access="read"/>
</interface>
<interface name="org.bluez.Device1">
  <method name="Connect"/><method name="Disconnect"/>
  <property name="Address" type="s" access="read"/><property name="Name" type="s" access="read"/>
  <property name="Alias" type="s" access="readwrite"/><property name="Paired" type="b" access="read"/>
  <property name="Connected" type="b" access="read"/><property name="Blocked" type="b" access="readwrite"/>
  <property name="Modalias" type="s" access="read"/><property name="Icon" type="s" access="read"/>
  <property name="Adapter" type="o" access="read"/>
</interface>
<interface name="org.kde.StatusNotifierWatcher">
  <method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
</interface>
<interface name="org.freedesktop.Notifications">
  <method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
    <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
    <arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
</interface>
<interface name="test.Fake">
  <method name="Pair"><arg type="s" direction="in"/></method>
  <method name="SetConnected"><arg type="s" direction="in"/><arg type="b" direction="in"/></method>
</interface>
</node>"""
INFO = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}


def log(*words):
    with open(LOG, "a") as fh:
        fh.write(" ".join(str(w) for w in words) + "\n")


def device(addr, name, paired=True, blocked=False, apple=True):
    return {"Address": addr, "Name": name, "Alias": name, "Paired": paired, "Connected": False,
            "Blocked": blocked, "Modalias": "bluetooth:v004Cp2014d0100" if apple else "usb:v046Dp4069d0001",
            "Icon": "audio-headset" if apple else "input-mouse", "Adapter": ADAPTER}


def path_of(addr):
    return f"{ADAPTER}/dev_{addr.replace(':', '_')}"


TYPES = {"Address": "s", "Name": "s", "Alias": "s", "Paired": "b", "Connected": "b", "Blocked": "b",
         "Modalias": "s", "Icon": "s", "Adapter": "o", "Powered": "b", "Percentage": "y"}
devices = {path_of("11:22:33:44:55:66"): device("11:22:33:44:55:66", "Mouse", apple=False)}
pods = device("AA:BB:CC:DD:EE:01", "Test AirPods Pro", paired=SCENARIO != "unpaired",
              blocked=SCENARIO == "fail")
devices[path_of("AA:BB:CC:DD:EE:01")] = pods
if SCENARIO == "two":
    devices[path_of("AA:BB:CC:DD:EE:02")] = device("AA:BB:CC:DD:EE:02", "Test AirPods Max")
adapter = {"Powered": True, "Address": "00:00:00:00:00:01"}
batteries = {}                              # path -> {"Percentage": n} while connected
bus = None


def variants(props):
    return {k: V(TYPES[k], v) for k, v in props.items()}


def managed_objects():
    objects = {ADAPTER: {ADAPTER_IF: variants(adapter)}}
    for path, d in devices.items():
        objects[path] = {DEV_IF: variants(d)}
        if path in batteries:
            objects[path][BATTERY_IF] = variants(batteries[path])
    return objects


def changed(path, iface, **props):
    bus.emit_signal(None, path, PROPS_IF, "PropertiesChanged", V("(sa{sv}as)", (iface, variants(props), [])))


def set_connected(path, on):
    d = devices[path]
    if d["Connected"] == on:
        return
    d["Connected"] = on
    changed(path, DEV_IF, Connected=on)
    if on:
        batteries[path] = {"Percentage": 75}
        bus.emit_signal(None, "/", OM_IF, "InterfacesAdded",
                        V("(oa{sa{sv}})", (path, {BATTERY_IF: variants(batteries[path])})))
    elif batteries.pop(path, None) is not None:
        bus.emit_signal(None, "/", OM_IF, "InterfacesRemoved", V("(oas)", (path, [BATTERY_IF])))


def on_call(conn, sender, path, iface, method, params, inv):
    args = params.unpack()
    if iface == OM_IF:
        return inv.return_value(V("(a{oa{sa{sv}}})", (managed_objects(),)))
    if iface == PROPS_IF:
        target = adapter if path == ADAPTER else devices.get(path)
        if method == "Get":
            return inv.return_value(V("(v)", (V(TYPES[args[1]], target[args[1]]),)))
        if method == "GetAll":
            return inv.return_value(V("(a{sv})", (variants(target),)))
        name, value = args[1], args[2]
        log("Set", path.rsplit("/", 1)[-1], name, value)
        target[name] = value
        changed(path, args[0], **{name: value})
        if name == "Blocked" and value:
            set_connected(path, False)
        return inv.return_value(None)
    if iface == DEV_IF:
        log(method, path.rsplit("/", 1)[-1])
        if method == "Disconnect":
            set_connected(path, False)
            return inv.return_value(None)
        if SCENARIO == "fail" or devices[path]["Blocked"]:
            return GLib.timeout_add(100, lambda: inv.return_dbus_error("org.bluez.Error.Failed", "Page Timeout"))

        def connected():
            set_connected(path, True)
            inv.return_value(None)
        return GLib.timeout_add(300, connected)
    if iface == "org.kde.StatusNotifierWatcher":
        log("register", sender, args[0])
    elif iface == "org.freedesktop.Notifications":
        log("notify", args[3])
        return inv.return_value(V("(u)", (7,)))
    elif method == "Pair":
        p = path_of(args[0])
        devices[p]["Paired"] = True
        changed(p, DEV_IF, Paired=True)
    elif method == "SetConnected":
        set_connected(path_of(args[0]), args[1])
    inv.return_value(None)


def main():
    global bus
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    register = getattr(bus, "register_object_with_closures2", None) or bus.register_object
    register("/", INFO[OM_IF], on_call, None, None)
    register(ADAPTER, INFO[ADAPTER_IF], on_call, None, None)
    for path in devices:
        register(path, INFO[DEV_IF], on_call, None, None)
    register("/StatusNotifierWatcher", INFO["org.kde.StatusNotifierWatcher"], on_call, None, None)
    register("/org/freedesktop/Notifications", INFO["org.freedesktop.Notifications"], on_call, None, None)
    register("/test", INFO["test.Fake"], on_call, None, None)
    names = ["org.bluez", "org.kde.StatusNotifierWatcher", "org.freedesktop.Notifications"]
    owned = []

    def acquired(conn, name):
        owned.append(name)
        if len(owned) == len(names):
            print("ready", flush=True)
    for name in names:
        Gio.bus_own_name_on_connection(bus, name, Gio.BusNameOwnerFlags.NONE, acquired, None)
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()

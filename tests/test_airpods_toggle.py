"""Tests for airpods-toggle:  python3 -m unittest discover -s tests -v

The unit tests run anywhere with Python 3. The integration tests need Linux with PyGObject and dbus-daemon:
they run the real button on a private D-Bus bus against tests/fake_services.py (BlueZ, a tray and a
notification daemon) and the fake pw-dump/wpctl in tests/bin, and drive it like a user would.
"""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "airpods-toggle")
TESTS = os.path.join(ROOT, "tests")

try:
    from gi.repository import Gio, GLib
    HAVE_GI = True
except ImportError:                 # just enough of gi for the app's plain functions
    HAVE_GI = False
    _repo = types.ModuleType("gi.repository")
    _repo.GLib = types.SimpleNamespace(Variant=lambda *a: a, get_user_config_dir=tempfile.gettempdir)
    _repo.Gio = types.SimpleNamespace()
    _gi = types.ModuleType("gi")
    _gi.repository = _repo
    sys.modules.update({"gi": _gi, "gi.repository": _repo})


def load_app():
    loader = importlib.machinery.SourceFileLoader("airpods_toggle", APP)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


app = load_app()
DEV = app.DEV_IF


def pods(addr="AA:BB:CC:DD:EE:01", name="AirPods Pro", **props):
    d = {"Address": addr, "Alias": name, "Paired": True, "Connected": False,
         "Modalias": "bluetooth:v004Cp2014d0100", "Icon": "audio-headset"}
    d.update(props)
    return d


class FindAirPods(unittest.TestCase):
    def test_finds_airpods_by_name_or_as_apple_headphones(self):
        objects = {
            "/speaker": {DEV: pods("00:00:00:00:00:01", "Kitchen speaker", Modalias="usb:v1234", Icon="audio-card")},
            "/beats": {DEV: pods("00:00:00:00:00:02", "My Beats", Icon="audio-headphones")},
            "/pods": {DEV: pods("00:00:00:00:00:03", "AirPods", Modalias="")},
            "/unpaired": {DEV: pods("00:00:00:00:00:04", "AirPods Max", Paired=False)},
            "/mouse": {DEV: pods("00:00:00:00:00:05", "Magic Mouse", Icon="input-mouse")},
            "/adapter": {app.ADAPTER_IF: {"Powered": True}},
        }
        self.assertEqual([f[0] for f in app.list_airpods(objects)], ["/pods", "/beats"])

    def test_configured_address_can_be_any_headphones(self):
        objects = {"/sony": {DEV: pods("11:22:33:44:55:66", "WH-1000XM5", Modalias="", Icon="audio-headphones")},
                   "/pods": {DEV: pods()}}
        found = app.list_airpods(objects, "11:22:33:44:55:66")
        self.assertEqual(app.pick_airpods(found, "11:22:33:44:55:66")[0], "/sony")

    def test_prefers_connected_then_first(self):
        objects = {"/a": {DEV: pods("00:00:00:00:00:01", "AirPods A")},
                   "/b": {DEV: pods("00:00:00:00:00:02", "AirPods B", Connected=True)}}
        self.assertEqual(app.pick_airpods(app.list_airpods(objects))[0], "/b")
        objects["/b"][DEV]["Connected"] = False
        self.assertEqual(app.pick_airpods(app.list_airpods(objects))[0], "/a")

    def test_configured_airpods_gone_falls_back_to_automatic(self):
        found = app.list_airpods({"/a": {DEV: pods()}}, "99:99:99:99:99:99")
        self.assertEqual(app.pick_airpods(found, "99:99:99:99:99:99")[0], "/a")
        self.assertIsNone(app.pick_airpods([]))

    def test_battery(self):
        objects = {"/a": {DEV: pods(), app.BATTERY_IF: {"Percentage": 80}}, "/b": {DEV: pods("00:00:00:00:00:09")}}
        self.assertEqual({f[0]: f[2] for f in app.list_airpods(objects)}, {"/a": 80, "/b": None})


MAC = "AA:BB:CC:DD:EE:01"


def pw_device(profiles, current, addr=MAC):
    return {"id": 50, "type": "PipeWire:Interface:Device",
            "info": {"props": {"device.api": "bluez5", "api.bluez5.address": addr,
                               "device.name": "bluez_card." + addr.replace(":", "_")},
                     "params": {"EnumProfile": profiles, "Profile": [{"name": current}]}}}


def pw_sink(node_id, name, **props):
    return {"id": node_id, "type": "PipeWire:Interface:Node",
            "info": {"props": dict({"media.class": "Audio/Sink", "node.name": name}, **props)}}


class PipeWire(unittest.TestCase):
    PROFILES = [{"index": 0, "name": "off", "priority": 0, "available": "yes"},
                {"index": 1, "name": "a2dp-sink", "priority": 16, "available": "yes"},
                {"index": 2, "name": "headset-head-unit", "priority": 1, "available": "yes"}]

    def test_new_pipewire_loopback_sink(self):
        dump = [pw_sink(30, "alsa_output.analog-stereo"), pw_device(self.PROFILES, "a2dp-sink"),
                pw_sink(60, "bluez_output.AA_BB_CC_DD_EE_01")]
        self.assertEqual(app.parse_pipewire(dump, MAC),
                         {"sink": 60, "device": 50, "profile": "a2dp-sink", "a2dp": 1, "headset": 2})

    def test_old_pipewire_sink_with_address(self):
        dump = [pw_sink(61, "bluez_output.AA_BB_CC_DD_EE_01.1", **{"api.bluez5.address": MAC})]
        self.assertEqual(app.parse_pipewire(dump, MAC.lower())["sink"], 61)

    def test_best_codec_profile_and_unavailable_ones(self):
        profiles = [{"index": 1, "name": "a2dp-sink-sbc", "priority": 17, "available": "yes"},
                    {"index": 2, "name": "a2dp-sink-aac", "priority": 18, "available": "yes"},
                    {"index": 3, "name": "a2dp-sink-ldac", "priority": 19, "available": "no"},
                    {"index": 4, "name": "headset-head-unit-cvsd", "priority": 1, "available": "yes"},
                    {"index": 5, "name": "headset-head-unit-msbc", "priority": 2, "available": "unknown"}]
        audio = app.parse_pipewire([pw_device(profiles, "headset-head-unit-msbc")], MAC)
        self.assertEqual((audio["a2dp"], audio["headset"]), (2, 5))
        self.assertEqual(app.sound_mode(audio["profile"]), "headset")
        self.assertIsNone(audio["sink"])

    def test_other_devices_and_junk_are_ignored(self):
        dump = [pw_device(self.PROFILES, "a2dp-sink", addr="00:11:22:33:44:55"),
                pw_sink(70, "bluez_output.00_11_22_33_44_55"), None, 3, {"type": "PipeWire:Interface:Node"}]
        self.assertEqual(app.parse_pipewire(dump, MAC),
                         {"sink": None, "device": None, "profile": "", "a2dp": None, "headset": None})
        self.assertIsNone(app.parse_pipewire({"not": "a list"}, MAC)["sink"])
        self.assertIsNone(app.parse_pipewire(dump, "")["sink"])

    def test_sound_mode(self):
        self.assertEqual([app.sound_mode(p) for p in ("a2dp-sink-aac", "headset-head-unit", "off", "")],
                         ["high-quality", "headset", "", ""])


class Config(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.old, app.CONFIG = app.CONFIG, os.path.join(self.tmp, "airpods-toggle", "config.ini")
        self.addCleanup(setattr, app, "CONFIG", self.old)

    def write(self, text):
        os.makedirs(os.path.dirname(app.CONFIG), exist_ok=True)
        with open(app.CONFIG, "w") as fh:
            fh.write(text)

    def test_first_run_writes_defaults_that_read_back(self):
        cfg = app.load_config()
        self.assertEqual(cfg, app.DEFAULTS)
        self.assertTrue(os.path.exists(app.CONFIG))
        cfg.update(release_to_apple=False, tray_icon="hide", device="AA:BB:CC:DD:EE:01")
        app.save_config(cfg)
        self.assertEqual(app.load_config(), cfg)

    def test_inline_comments_as_in_the_readme(self):
        self.write("[airpods-toggle]\nrelease_to_apple = false   # grey icon = hand back\n"
                   "switch_sound = true       # move sound\n"
                   "device =                  # a Bluetooth address; empty = automatic\n")
        cfg = app.load_config()
        self.assertEqual((cfg["release_to_apple"], cfg["switch_sound"], cfg["device"]), (False, True, ""))

    def test_bad_values_and_bad_files_give_defaults(self):
        self.write("[airpods-toggle]\nrelease_to_apple = maybe\ntray_icon = sideways\nhigh_quality = 100%\n")
        self.assertEqual(app.load_config(), app.DEFAULTS)
        self.write("this is not an ini file\n")
        self.assertEqual(app.load_config(), app.DEFAULTS)

    def test_version_1_1_config_still_works(self):
        self.write("[airpods-toggle]\nrelease_to_apple = false\nswitch_sound = true\ndevice = aa:bb:cc:dd:ee:01\n")
        cfg = app.load_config()
        self.assertEqual((cfg["release_to_apple"], cfg["high_quality"], cfg["tray_icon"], cfg["device"]),
                         (False, True, "auto", "AA:BB:CC:DD:EE:01"))


# ---------- integration: the real button against fake BlueZ, tray and PipeWire ----------
POD = "dev_AA_BB_CC_DD_EE_01"
CAN_RUN = HAVE_GI and shutil.which("dbus-daemon") and sys.platform.startswith("linux")


@unittest.skipUnless(CAN_RUN, "needs Linux with PyGObject and dbus-daemon")
class BusTest(unittest.TestCase):
    scenario = "normal"
    config = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="airpods-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log_path = os.path.join(self.tmp, "calls.log")
        self.button_log = os.path.join(self.tmp, "button.log")
        open(self.log_path, "w").close()
        self.env = None
        daemon = self.start(["dbus-daemon", "--session", "--nofork", "--print-address=1",
                             f"--address=unix:path={self.tmp}/bus"], stdout=subprocess.PIPE)
        address = daemon.stdout.readline().decode().strip()
        self.env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=address, DBUS_SYSTEM_BUS_ADDRESS=address,
                        HOME=self.tmp, XDG_CONFIG_HOME=os.path.join(self.tmp, "config"),
                        PATH=os.path.join(TESTS, "bin") + os.pathsep + os.environ.get("PATH", ""),
                        FAKE_LOG=self.log_path, FAKE_PW_STATE=os.path.join(self.tmp, "pw-profile"))
        if self.config:
            path = os.path.join(self.tmp, "config", "airpods-toggle", "config.ini")
            os.makedirs(os.path.dirname(path))
            with open(path, "w") as fh:
                fh.write(self.config)
        fake = self.start([sys.executable, os.path.join(TESTS, "fake_services.py"), self.log_path, self.scenario],
                          stdout=subprocess.PIPE)
        self.assertEqual(fake.stdout.readline().decode().strip(), "ready")
        self.bus = Gio.DBusConnection.new_for_address_sync(
            address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
            None, None)
        self.addCleanup(self.bus.close_sync, None)
        self.button = self.start_button()

    def start(self, argv, **kw):
        proc = subprocess.Popen(argv, env=self.env, **kw)
        self.addCleanup(self.stop, proc)
        return proc

    def start_button(self):
        out = open(self.button_log, "a")
        self.addCleanup(out.close)
        proc = self.start([sys.executable, APP], stdout=out, stderr=subprocess.STDOUT)
        self.wait(lambda: self.cli("--status").returncode == 0, "the button to start")
        return proc

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        if proc.stdout:
            proc.stdout.close()

    def cli(self, *args):
        return subprocess.run([sys.executable, APP, *args], env=self.env, capture_output=True, text=True,
                              timeout=60)

    def calls(self):
        with open(self.log_path) as fh:
            return fh.read().splitlines()

    def wait(self, condition, what, timeout=15):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if condition():
                return
            time.sleep(0.1)
        with open(self.button_log) as fh:
            button = fh.read()
        self.fail(f"timed out waiting for {what}\n--- calls\n" + "\n".join(self.calls()) + f"\n--- button\n{button}")

    def status(self):
        return self.cli("--status").stdout.strip()

    def call(self, method, args=None, dest=app.CONTROL_NAME, path=app.CONTROL_PATH, iface=app.CONTROL_IF):
        return self.bus.call_sync(dest, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 10000,
                                  None).unpack()

    def info(self):
        return self.call("GetInfo")[0]

    def tray_name(self):
        """The bus name the button registered with the (fake) tray."""
        self.wait(lambda: any(line.startswith("register ") for line in self.calls()), "the tray registration")
        return [line.split()[2] for line in self.calls() if line.startswith("register ")][-1]

    def tray(self, prop):
        return self.call("Get", GLib.Variant("(ss)", (app.SNI_IF, prop)), dest=self.tray_name(),
                         path="/StatusNotifierItem", iface=app.PROPS_IF)[0]

    def menu(self):
        """The tray menu as {id: label}."""
        _rev, (_root, _props, children) = self.call("GetLayout", GLib.Variant("(iias)", (0, -1, [])),
                                                    dest=self.tray_name(), path="/MenuBar", iface=app.MENU_IF)
        return {i: props.get("label", "---") for i, props, _kids in children}

    def bluez_calls(self):
        return [line for line in self.calls() if not line.startswith(("wpctl", "register", "notify"))]

    def config_text(self):
        with open(os.path.join(self.tmp, "config", "airpods-toggle", "config.ini")) as fh:
            return fh.read()


class Normal(BusTest):
    # A config written from the README, with comments at the ends of the lines.
    config = ("[airpods-toggle]\nrelease_to_apple = true   # grey icon = hand the AirPods back\n"
              "switch_sound = true       # move sound to the AirPods\n"
              "device =                  # a Bluetooth address; empty = automatic\n")

    def connect(self):
        r = self.cli("--connect")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "connected"), r.stderr)
        self.wait(lambda: self.info()["sound"] == "high-quality", "high-quality sound")

    def test_tray_icon(self):
        self.assertEqual(self.tray("IconName"), os.path.join(ROOT, "icons", "airpods-off.svg"))
        self.assertEqual(self.tray("Status"), "Active")
        self.assertEqual(self.tray("ToolTip")[2:], ("Test AirPods Pro: not connected",
                                                    "Click to connect them to this PC"))

    def test_connect_switches_to_high_quality_and_moves_the_sound(self):
        self.assertEqual(self.status(), "disconnected")
        self.connect()
        calls = self.calls()
        self.assertIn(f"Connect {POD}", calls)
        self.wait(lambda: "wpctl set-default 60" in self.calls(), "the sound to move")
        calls = self.calls()
        self.assertLess(calls.index("wpctl set-profile 50 1"), calls.index("wpctl set-default 60"))
        self.wait(lambda: self.info()["battery"] == 75, "the battery level")
        info = self.info()
        self.assertEqual((info["state"], info["name"]), ("connected", "Test AirPods Pro"))
        menu = self.menu()
        self.assertEqual(menu[app.ITEM_STATUS], "Test AirPods Pro: connected to this PC, battery 75%")
        self.assertEqual(menu[app.ITEM_SOUND], "Sound: high quality")
        self.assertEqual(menu[app.ITEM_SWITCH_SOUND], "Switch to headset mode (use the microphone)")
        self.assertTrue(self.tray("IconName").endswith("airpods-on.svg"))

    def test_disconnect_hands_back_and_connect_takes_them_again(self):
        self.connect()
        r = self.cli("--disconnect")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "handed-back"), r.stderr)
        self.assertIn(f"Set {POD} Blocked True", self.calls())
        self.assertEqual(self.info()["battery"], -1)
        r = self.cli("--toggle")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "connected"), r.stderr)
        self.assertEqual(self.bluez_calls()[-2:], [f"Set {POD} Blocked False", f"Connect {POD}"])
        r = self.cli("--connect")              # already connected: nothing to do
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "connected"))

    def test_menu_switches_the_sound_mode(self):
        self.connect()
        self.call("MenuClicked", GLib.Variant("(i)", (app.ITEM_SWITCH_SOUND,)))
        self.wait(lambda: self.info()["sound"] == "headset", "headset mode")
        self.assertIn("wpctl set-profile 50 2", self.calls())
        self.assertEqual(self.menu()[app.ITEM_SWITCH_SOUND], "Switch to high-quality sound")
        self.call("MenuClicked", GLib.Variant("(i)", (app.ITEM_SWITCH_SOUND,)))
        self.wait(lambda: self.info()["sound"] == "high-quality", "high-quality sound again")

    def test_hand_back_switch_in_the_menu(self):
        self.call("MenuClicked", GLib.Variant("(i)", (app.ITEM_RELEASE,)))
        self.wait(lambda: "release_to_apple = false" in self.config_text(), "the setting")
        self.connect()
        r = self.cli("--disconnect")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "disconnected"))
        self.assertNotIn(f"Set {POD} Blocked True", self.calls())

    def test_connected_from_elsewhere(self):
        self.call("SetConnected", GLib.Variant("(sb)", ("AA:BB:CC:DD:EE:01", True)), dest="org.bluez",
                  path="/test", iface="test.Fake")
        self.wait(lambda: self.info()["battery"] == 75, "the battery level")
        self.assertEqual(self.status(), "connected")
        self.wait(lambda: self.info()["sound"] == "headset", "the sound mode")   # read, but left alone

    def test_tray_icon_hides_while_the_gnome_tile_is_on(self):
        self.assertEqual(self.tray("Status"), "Active")
        dbus =("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus")
        self.call("RequestName", GLib.Variant("(su)", (app.TILE_NAME, 4)), *dbus)
        self.wait(lambda: self.tray("Status") == "Passive", "the tray icon to hide")
        self.call("ReleaseName", GLib.Variant("(s)", (app.TILE_NAME,)), *dbus)
        self.wait(lambda: self.tray("Status") == "Active", "the tray icon to come back")

    def test_a_new_copy_takes_over(self):
        old = self.button
        self.start_button()
        old.wait(10)
        self.assertEqual(old.returncode, 0)
        self.wait(lambda: self.status() == "disconnected", "the new copy to answer")

    def test_commands_when_the_button_is_not_running(self):
        self.stop(self.button)
        r = self.cli("--status")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't running", r.stderr)


class PairedLater(BusTest):
    scenario = "unpaired"

    def test_airpods_paired_while_running_are_picked_up(self):
        self.assertEqual(self.status(), "not-paired")
        r = self.cli("--disconnect")            # nothing to disconnect: fine
        self.assertEqual(r.returncode, 0)
        self.call("Pair", GLib.Variant("(s)", ("AA:BB:CC:DD:EE:01",)), dest="org.bluez", path="/test",
                  iface="test.Fake")
        self.wait(lambda: self.status() == "disconnected", "the new AirPods")


class ConnectFails(BusTest):
    scenario = "fail"

    def test_failed_connect_reports_and_hands_back_again(self):
        self.assertEqual(self.status(), "handed-back")
        r = self.cli("--connect")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Couldn't reach your AirPods", r.stderr)
        self.wait(lambda: "notify Couldn't reach your AirPods" in self.calls(), "the notification")
        self.wait(lambda: self.status() == "handed-back", "handed back again")
        self.assertEqual(self.bluez_calls(), [f"Set {POD} Blocked False", f"Connect {POD}", f"Connect {POD}",
                                              f"Set {POD} Blocked True"])


class TwoAirPods(BusTest):
    scenario = "two"

    def test_pick_airpods_from_the_menu(self):
        menu = self.menu()
        first, second = app.ITEM_CHOICE, app.ITEM_CHOICE + 1
        self.assertEqual((menu[first], menu[second]), ("Test AirPods Max", "Test AirPods Pro"))
        self.assertEqual(self.info()["name"], "Test AirPods Max")
        self.call("MenuClicked", GLib.Variant("(i)", (second,)))
        self.wait(lambda: self.info()["name"] == "Test AirPods Pro", "the other AirPods")
        self.assertIn("device = AA:BB:CC:DD:EE:01", self.config_text())


if __name__ == "__main__":
    unittest.main()

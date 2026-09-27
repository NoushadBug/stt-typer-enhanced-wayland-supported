"""Unit tests for the stt_tray package (stdlib unittest, no extra deps).

Run from the project root::

    uv run --extra tray python -m unittest discover -s tests -v

The D-Bus protocol layer (SNI + DBusMenu services) is exercised end-to-end
against the real session bus in manual testing (see docs); these tests
cover the pure logic: state protocol, icon rendering, platform detection,
controller state machine and the menu model.
"""

import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stt_tray import state as st
from stt_tray import platform as plat
from stt_tray.controller import TrayController
from stt_tray.icons import IconSet, to_argb32


class StateProtocolTests(unittest.TestCase):
    def setUp(self):
        # Redirect the state file into a temp location for every test.
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="stt_tray_test_")
        self._env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.tmp})
        self._env.start()
        self.path = os.path.join(self.tmp, "stt_typer_state.json")

    def tearDown(self):
        self._env.stop()

    def test_write_read_roundtrip(self):
        self.assertTrue(st.write_state(st.STATE_RECORDING, language="bn", pid=123))
        data = st.read_state()
        self.assertEqual(data["state"], st.STATE_RECORDING)
        self.assertEqual(data["language"], "bn")
        self.assertEqual(data["pid"], 123)
        self.assertIn("updated", data)

    def test_merge_update_keeps_previous_fields(self):
        st.write_state(st.STATE_RECORDING, language="bn", auto_type=True, pid=1)
        st.write_state(st.STATE_PROCESSING, detail="model-x")
        data = st.read_state()
        self.assertEqual(data["state"], st.STATE_PROCESSING)
        self.assertEqual(data["language"], "bn")       # preserved
        self.assertEqual(data["auto_type"], True)      # preserved
        self.assertEqual(data["detail"], "model-x")

    def test_invalid_state_rejected(self):
        self.assertFalse(st.write_state("bogus"))
        self.assertIsNone(st.read_state())

    def test_missing_file_returns_none(self):
        self.assertIsNone(st.read_state())

    def test_corrupt_file_returns_none(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        self.assertIsNone(st.read_state())

    def test_is_pid_alive(self):
        proc = subprocess.Popen(["sleep", "5"])
        try:
            self.assertTrue(st.is_pid_alive(proc.pid))
            self.assertFalse(st.is_pid_alive(999999))   # unlikely pid
            self.assertFalse(st.is_pid_alive(None))
            self.assertFalse(st.is_pid_alive(-3))
        finally:
            proc.kill()
            proc.wait()


class IconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.icons = IconSet()

    def test_all_states_rendered_for_both_languages(self):
        for lang in ("en", "bn"):
            self.assertTrue(_icon_is_valid(self.icons.idle[lang]))
            self.assertTrue(_icon_is_valid(self.icons.recording[lang]))
            self.assertEqual(len(self.icons.processing[lang]), 12)
            self.assertTrue(_icon_is_valid(self.icons.error[lang]))

    def test_spinner_frames_differ(self):
        frames = self.icons.processing["en"]
        hashes = {f.tobytes() for f in frames}
        self.assertEqual(len(hashes), len(frames), "spinner frames must be unique")

    def test_argb32_channel_order(self):
        from PIL import Image
        img = Image.new("RGBA", (1, 1), (10, 20, 30, 40))  # R,G,B,A
        w, h, argb = to_argb32(img)
        self.assertEqual((w, h), (1, 1))
        self.assertEqual(argb, bytes([40, 10, 20, 30]))    # A,R,G,B

    def test_recording_differs_from_idle(self):
        self.assertNotEqual(self.icons.idle["en"].tobytes(),
                            self.icons.recording["en"].tobytes())


def _icon_is_valid(img):
    """Icon has some non-transparent pixels and the expected size."""
    return img.size == (48, 48) and img.getchannel("A").getextrema()[1] > 0


class PlatformTests(unittest.TestCase):
    def test_wayland_gnome_detection(self):
        env = {"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "zorin:GNOME",
               "WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}
        with mock.patch.dict(os.environ, env, clear=True):
            info = plat.detect_environment()
        self.assertTrue(info.is_wayland)
        self.assertEqual(info.desktop, "gnome")
        self.assertEqual(info.compositor, "gnome-shell")

    def test_x11_detection(self):
        env = {"XDG_SESSION_TYPE": "x11", "XDG_CURRENT_DESKTOP": "XFCE",
               "DISPLAY": ":0"}
        with mock.patch.dict(os.environ, env, clear=True):
            info = plat.detect_environment()
        self.assertTrue(info.is_x11)
        self.assertEqual(info.desktop, "xfce")

    def test_hyprland_env_hint(self):
        env = {"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "sway",
               "WAYLAND_DISPLAY": "wayland-1", "SWAYSOCK": "/run/sway/ipc.sock"}
        with mock.patch.dict(os.environ, env, clear=True):
            info = plat.detect_environment()
        self.assertEqual(info.compositor, "Sway")

    def test_fallback_to_display_vars(self):
        with mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"}, clear=True):
            info = plat.detect_environment()
        self.assertEqual(info.session_type, "wayland")


class ControllerTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="stt_tray_ctl_")
        self._env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.tmp})
        self._env.start()
        self.controller = TrayController(IconSet())
        self.dummy = subprocess.Popen(["sleep", "5"])

    def tearDown(self):
        self._env.stop()
        self.dummy.kill()
        self.dummy.wait()

    def set_state(self, state, **fields):
        st.write_state(state, pid=self.dummy.pid, **fields)

    def test_idle_without_state_file(self):
        snap = self.controller.observe()
        self.assertEqual(snap.state, st.STATE_IDLE)
        self.assertFalse(snap.running)

    def test_recording_with_live_pid(self):
        self.set_state(st.STATE_RECORDING, language="bn")
        snap = self.controller.observe()
        self.assertEqual(snap.state, st.STATE_RECORDING)
        self.assertTrue(snap.running)
        self.assertEqual(snap.language, "bn")
        self.assertIn("Recording", self.controller.tooltip_for(snap))

    def test_stale_recording_dead_pid_falls_back_to_idle(self):
        st.write_state(st.STATE_RECORDING, language="bn", pid=999999)
        snap = self.controller.observe()
        self.assertEqual(snap.state, st.STATE_IDLE)
        self.assertFalse(snap.running)

    def test_idle_file_with_live_pid_is_not_running(self):
        # A finished session leaves an idle file behind; until the process
        # fully exits the pid may still be alive - that must not flip the
        # menu back to "Stop Recording".
        self.set_state(st.STATE_IDLE)
        snap = self.controller.observe()
        self.assertEqual(snap.state, st.STATE_IDLE)
        self.assertFalse(snap.running)

    def test_error_state_shown_even_when_process_exited(self):
        st.write_state(st.STATE_ERROR, language="en", pid=999999)
        snap = self.controller.observe()
        self.assertEqual(snap.state, st.STATE_ERROR)

    def test_error_linger_then_idle(self):
        st.write_state(st.STATE_ERROR, pid=self.dummy.pid)
        self.assertEqual(self.controller.observe().state, st.STATE_ERROR)
        # Simulate the linger window passing.
        self.controller._last_error_seen -= 10
        self.set_state(st.STATE_IDLE)
        self.assertEqual(self.controller.observe().state, st.STATE_IDLE)

    def test_tick_returns_animation_cadence_while_processing(self):
        self.set_state(st.STATE_PROCESSING, language="en")
        delay = self.controller.tick()
        self.assertLessEqual(delay, 0.15)
        delay2 = self.controller.tick()
        self.assertLessEqual(delay2, 0.15)

    def test_tick_idle_cadence(self):
        self.controller.tick()
        delay = self.controller.tick()
        self.assertGreaterEqual(delay, 0.25)

    def test_animation_advances_frames(self):
        self.set_state(st.STATE_PROCESSING, language="en")
        p1 = self.controller.pixmap_for(self.controller.snapshot)
        self.controller.tick()
        p2 = self.controller.pixmap_for(self.controller.snapshot)
        self.assertNotEqual(p1[2], p2[2])

    def test_menu_model_reflects_state(self):
        self.set_state(st.STATE_RECORDING, language="bn")
        self.controller.observe()
        menu = self.controller.build_menu()
        labels = [i.get("label", "") for i in menu]
        self.assertIn("Stop Recording", labels)
        lang_item = next(i for i in menu if i.get("label") == "Language")
        bengali = next(c for c in lang_item["children"] if "Bengali" in c["label"])
        english = next(c for c in lang_item["children"] if c["label"] == "English")
        self.assertEqual(bengali["toggle-state"], 1)
        self.assertEqual(english["toggle-state"], 0)

    def test_menu_model_idle_shows_start(self):
        self.controller.observe()
        labels = [i.get("label", "") for i in self.controller.build_menu()]
        self.assertIn("Start Recording", labels)

    def test_view_change_callback_fires_on_transition(self):
        seen = []
        self.controller.on_view_change = seen.append
        self.set_state(st.STATE_RECORDING, language="en")
        self.controller.tick()
        self.assertTrue(seen)
        self.assertEqual(seen[-1].state, st.STATE_RECORDING)


if __name__ == "__main__":
    unittest.main()

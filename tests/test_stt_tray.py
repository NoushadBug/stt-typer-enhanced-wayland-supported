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
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stt_tray import state as st
from stt_tray import platform as plat
from stt_tray import controller as ctl
from stt_tray.controller import TrayController, RESTART_SCRIPT, RETRY_SCRIPT
from stt_tray.icons import SIZES, IconSet, to_argb32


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

    def test_pid_always_stamped_and_never_stale(self):
        # Without an explicit pid the *writer's* pid is stamped - this is
        # what main.py relies on, and a stale pid from an earlier session
        # must never survive into a new state write.
        st.write_state(st.STATE_RECORDING, language="bn")
        self.assertEqual(st.read_state()["pid"], os.getpid())
        st.write_state(st.STATE_PROCESSING, pid=4242)
        self.assertEqual(st.read_state()["pid"], 4242)
        st.write_state(st.STATE_IDLE)
        self.assertEqual(st.read_state()["pid"], os.getpid())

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


def _icon_is_valid(img, size):
    """Icon has some non-transparent pixels and the expected size."""
    return img.size == (size, size) and img.getchannel("A").getextrema()[1] > 0


class IconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.icons = IconSet()

    def test_all_states_rendered_in_every_size(self):
        for lang in ("en", "bn"):
            for size in SIZES:
                self.assertTrue(_icon_is_valid(self.icons.idle[lang][size], size))
                self.assertTrue(_icon_is_valid(self.icons.error[lang][size], size))
            for frames in (self.icons.recording[lang], self.icons.processing[lang]):
                self.assertEqual(len(frames), 12)
                for frame in frames:
                    for size in SIZES:
                        self.assertTrue(_icon_is_valid(frame[size], size))

    def test_spinner_frames_differ(self):
        frames = self.icons.processing["en"]
        for size in SIZES:
            hashes = {f[size].tobytes() for f in frames}
            self.assertEqual(len(hashes), len(frames),
                             f"spinner frames must be unique at {size}px")

    def test_argb32_channel_order(self):
        from PIL import Image
        img = Image.new("RGBA", (1, 1), (10, 20, 30, 40))  # R,G,B,A
        w, h, argb = to_argb32(img)
        self.assertEqual((w, h), (1, 1))
        self.assertEqual(argb, bytes([40, 10, 20, 30]))    # A,R,G,B

    def test_recording_differs_from_idle(self):
        for size in SIZES:
            self.assertNotEqual(self.icons.idle["en"][size].tobytes(),
                                self.icons.recording["en"][0][size].tobytes())

    def test_recording_heartbeat_frames_differ(self):
        from stt_tray.icons import HEARTBEAT_FRAMES
        frames = self.icons.recording["en"]
        self.assertEqual(len(frames), HEARTBEAT_FRAMES)
        for size in SIZES:
            hashes = {f[size].tobytes() for f in frames}
            self.assertGreater(len(hashes), 6,
                               f"heartbeat must visibly animate at {size}px")

    def test_recording_frame_has_white_mic_on_red_disc(self):
        img = self.icons.recording["en"][1][48]   # index 1 = peak of the beat
        # plate-only spot (left of the cradle, inside the red plate)
        r, g, b, a = img.getpixel((5, 25))
        self.assertGreater(r, 150)               # red dominant
        self.assertLess(g, 130)
        # the microphone capsule stroke on top of the plate is white
        wr, wg, wb, wa = img.getpixel((14, 15))
        self.assertGreater(wr, 220)
        self.assertGreater(wg, 220)
        self.assertGreater(wa, 200)

    def test_recording_plate_fills_the_icon(self):
        # The red plate must be unmissable: at the peak of the beat it
        # reaches within a few px of every icon edge (checked mid-edge,
        # clear of the rounded corners).
        img = self.icons.recording["bn"][1][48]
        for x, y in ((3, 24), (24, 3), (44, 24), (24, 44)):
            r, g, b, a = img.getpixel((x, y))
            self.assertGreater(r, 150, f"plate missing near edge ({x},{y})")
            self.assertLess(g, 130)

    def test_pixmap_set_serves_all_native_sizes(self):
        from stt_tray.icons import pixmap_set
        pixmaps = pixmap_set(self.icons.idle["en"])
        self.assertEqual([p[0] for p in pixmaps], list(SIZES))
        for w, h, argb in pixmaps:
            self.assertEqual(w, h)
            self.assertEqual(len(argb), w * h * 4)  # ARGB32

    def test_language_letter_visible_at_every_size(self):
        # The big language letter (E / ব) must render beside the mic at
        # every size: the right half of the icon carries ink, and the two
        # languages are distinguishable (blue E vs green ব).
        for size in SIZES:
            for lang in ("en", "bn"):
                img = self.icons.idle[lang][size]
                right = img.crop((size // 2, 0, size, size))
                self.assertGreater(right.getchannel("A").getextrema()[1], 0,
                                   f"{lang} letter missing at {size}px")
            self.assertNotEqual(self.icons.idle["en"][size].tobytes(),
                                self.icons.idle["bn"][size].tobytes(),
                                f"en/bn icons identical at {size}px")

    def test_letter_stays_inside_icon_bounds(self):
        # The letter (with outline) must not cross the icon edge at any
        # size - the fitted glyph box stays within [0, size].
        from stt_tray import icons as ic
        from stt_tray.icons import _letter_anchor, _fitted_font, _outline
        from PIL import Image, ImageDraw
        for text, cands in (("E", ic._LATIN_FONTS), ("ব", ic._BENGALI_FONTS)):
            for size in SIZES:
                font = _fitted_font(text, cands, size)
                d = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
                sw = _outline(size)
                b = d.textbbox((0, 0), text, font=font, stroke_width=sw)
                cx, _, _ = _letter_anchor(size)
                self.assertGreaterEqual(cx - (b[2] - b[0]) / 2, 0,
                                        f"{text} clips left at {size}px")
                self.assertLessEqual(cx + (b[2] - b[0]) / 2, size,
                                     f"{text} clips right at {size}px")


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
        # keep tests hermetic: never detect real STT processes on this box
        self._no_fallback = mock.patch("stt_tray.state.find_stt_pid",
                                       return_value=None)
        self._no_fallback.start()
        self.dummy = subprocess.Popen(["sleep", "5"])

    def tearDown(self):
        self._no_fallback.stop()
        self._env.stop()
        self.dummy.kill()
        self.dummy.wait()

    def set_state(self, state, **fields):
        st.write_state(state, pid=self.dummy.pid, **fields)

    def test_recording_reported_without_explicit_pid_shows_in_tray(self):
        # Regression: main.py reports states without passing a pid, so the
        # tray must treat the writer's (live) pid as the STT process -
        # previously recording/processing were rejected as stale and the
        # icon never changed during real sessions.
        st.write_state(st.STATE_RECORDING, language="bn")
        snap = self.controller.observe()
        self.assertEqual(snap.state, st.STATE_RECORDING)
        self.assertTrue(snap.running)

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
        self.assertIn("Language - Bangla", labels)
        # flat menu: no item carries a submenu anymore
        self.assertFalse(any(i.get("children") for i in menu))
        # no status row and no separator at the top
        self.assertFalse(any("Idle" in l or "Recording -" in l for l in labels))
        self.assertNotEqual(menu[0].get("type"), "separator")

    def test_menu_labels_flip_with_language_and_auto_type(self):
        from stt_tray.controller import BENGALI_FLAG_FILE
        had_flag = os.path.exists(BENGALI_FLAG_FILE)
        try:
            if os.path.exists(BENGALI_FLAG_FILE):
                os.unlink(BENGALI_FLAG_FILE)      # known state: English

            st.write_state(st.STATE_IDLE, language="en", pid=self.dummy.pid)
            self.controller.observe()
            labels = [i.get("label", "") for i in self.controller.build_menu()]
            self.assertIn("Language - EN", labels)

            self.controller.action_toggle_language()  # idle: flips the flag file
            labels = [i.get("label", "") for i in self.controller.build_menu()]
            self.assertIn("Language - Bangla", labels)

            on_off = next(l for l in labels if l.startswith("Auto Typing"))
            self.assertIn(on_off, ("Auto Typing - On", "Auto Typing - Off"))
        finally:
            # leave the user's real language preference as it was
            if had_flag and not os.path.exists(BENGALI_FLAG_FILE):
                open(BENGALI_FLAG_FILE, "w").close()
            elif not had_flag and os.path.exists(BENGALI_FLAG_FILE):
                os.unlink(BENGALI_FLAG_FILE)

    def test_menu_model_idle_shows_start(self):
        self.controller.observe()
        labels = [i.get("label", "") for i in self.controller.build_menu()]
        self.assertIn("Start Recording", labels)

    def test_toggle_actions_request_restart(self):
        # Control clicks ask the daemon to refresh (quit + start again);
        # scripts are stubbed out so no real STT session starts.
        calls = []
        self.controller.restart_cb = lambda: calls.append(True)
        self.controller._run_script = lambda *a, **k: True
        self.controller.action_toggle_run()
        self.controller.action_toggle_auto_type()
        self.assertEqual(len(calls), 2)

    def test_menu_has_restart_service_item(self):
        labels = [i.get("label", "") for i in self.controller.build_menu()]
        self.assertIn("Restart Service", labels)
        # it sits right before Quit Tray, after the separator
        self.assertLess(labels.index("Restart Service"), labels.index("Quit Tray"))

    def test_restart_service_action_runs_script_and_restarts(self):
        # The restart item must launch restart_service.sh (stubbed: no real
        # STT session starts) and then ask the daemon to re-exec itself.
        calls = []
        scripts = []
        self.controller.restart_cb = lambda: calls.append(True)
        self.controller._run_script = lambda script, *a: scripts.append(script) or True
        self.controller.action_restart_service()
        self.assertEqual(len(calls), 1)
        self.assertEqual(scripts, [RESTART_SCRIPT])

    # ------------------------------------------------------- retry item

    def _with_pending_retry(self):
        """Patch the kept-failed-recording path into the test tmpdir."""
        pending = os.path.join(self.tmp, "pending-retry.wav")
        return mock.patch.object(ctl, "PENDING_RETRY_WAV", pending), pending

    def test_retry_item_appears_only_with_kept_recording(self):
        patch, pending = self._with_pending_retry()
        with patch:
            self.controller.observe()
            labels = [i.get("label", "") for i in self.controller.build_menu()]
            self.assertNotIn("Retry last transcription", labels)

            open(pending, "wb").close()   # main.py kept a failed recording
            self.controller.observe()
            labels = [i.get("label", "") for i in self.controller.build_menu()]
            self.assertIn("Retry last transcription", labels)
            # ...and it sits with the other utilities, before Restart Service
            self.assertLess(labels.index("Retry last transcription"),
                            labels.index("Restart Service"))

    def test_retry_item_disabled_while_session_active(self):
        patch, pending = self._with_pending_retry()
        with patch:
            open(pending, "wb").close()
            self.set_state(st.STATE_RECORDING, language="en")
            self.controller.observe()
            item = next(i for i in self.controller.build_menu()
                        if i.get("label") == "Retry last transcription")
            self.assertFalse(item["enabled"])

    def test_retry_action_runs_script_and_restarts(self):
        calls = []
        scripts = []
        self.controller.restart_cb = lambda: calls.append(True)
        self.controller._run_script = lambda script, *a: scripts.append(script) or True
        self.controller.action_retry_transcription()
        self.assertEqual(len(calls), 1)
        self.assertEqual(scripts, [RETRY_SCRIPT])

    def test_retry_action_ignored_while_session_active(self):
        self.set_state(st.STATE_RECORDING, language="en")
        self.controller.observe()
        scripts = []
        self.controller._run_script = lambda script, *a: scripts.append(script) or True
        self.controller.action_retry_transcription()
        self.assertEqual(scripts, [])

    def test_kept_recording_appearing_refreshes_menu(self):
        # The watch loop must push a menu update when main.py writes (or
        # clears) the kept recording - not only on state changes.
        patch, pending = self._with_pending_retry()
        with patch:
            self.controller.tick()
            refreshes = []
            self.controller.on_menu_change = lambda: refreshes.append(True)
            open(pending, "wb").close()
            self.controller.tick()
            self.assertEqual(refreshes, [True])

    def test_run_script_double_fork_leaves_no_zombie(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False) as f:
            f.write("#!/bin/bash\nsleep 0.2\n")
            script = f.name
        try:
            self.assertTrue(self.controller._run_script(script))
            time.sleep(0.5)  # let the grandchild finish
            # Nothing may be reaped: either there is no child at all
            # (ChildProcessError) or only live children (pid == 0).  A
            # reaped pid would be a zombie left by the double fork.
            try:
                pid, _status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                pass
            else:
                self.assertEqual(pid, 0, "a zombie child was reaped")
        finally:
            os.unlink(script)

    def test_view_change_callback_fires_on_transition(self):
        seen = []
        self.controller.on_view_change = seen.append
        self.set_state(st.STATE_RECORDING, language="en")
        self.controller.tick()
        self.assertTrue(seen)
        self.assertEqual(seen[-1].state, st.STATE_RECORDING)


class DBusMenuServiceTests(unittest.TestCase):
    def _service_with_items(self):
        from stt_tray.dbusmenu import DBusMenuService
        svc = DBusMenuService()
        items = [
            {"id": 1, "label": "Start Recording", "on_activate": None},
            {"id": 2, "type": "separator"},
            {"id": 3, "label": "Language", "children": [
                {"id": 4, "label": "English", "toggle-type": "radio",
                 "toggle-state": 1, "on_activate": None},
            ]},
        ]
        return svc, items

    def test_update_menu_is_silent_when_model_unchanged(self):
        # Submenus break if AboutToShow -> LayoutUpdated churn rebuilds the
        # menu mid-open, so identical models must not bump the revision.
        svc, items = self._service_with_items()
        self.assertTrue(svc.update_menu(items))
        rev = svc._revision
        self.assertFalse(svc.update_menu(self._service_with_items()[1]))
        self.assertEqual(svc._revision, rev)
        # A visible change (label flip) must notify again.
        changed = [dict(item) for item in items]
        changed[0] = dict(changed[0], label="Stop Recording")
        self.assertTrue(svc.update_menu(changed))
        self.assertEqual(svc._revision, rev + 1)

    def test_layout_includes_submenu_children(self):
        svc, items = self._service_with_items()
        svc.update_menu(items)
        node = svc._layout_node(svc._find(3), -1, None)
        self.assertEqual(node[0], 3)
        self.assertEqual(len(node[2]), 1)          # submenu child present
        self.assertEqual(node[2][0].value[0], 4)   # child id


if __name__ == "__main__":
    unittest.main()

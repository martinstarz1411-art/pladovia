"""Frame scheduling and deadline regressions; no game files needed."""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

_data = tempfile.TemporaryDirectory(prefix="emutest-")
os.environ["EMU_DATA_DIR"] = _data.name
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import common  # noqa: F401
from emu.timing import FastForwardClock
from emu.app import App


class TimingTests(unittest.TestCase):
    def test_exact_speed_at_different_display_rates(self):
        for hz in (60, 120, 144, 240):
            for speed in (2, 3, 4, 10, 20):
                with self.subTest(hz=hz, speed=speed):
                    clock = FastForwardClock()
                    counts = [clock.frames_due(i / hz, 60, speed, 1 / hz) for i in range(hz)]
                    self.assertEqual(sum(counts), 60 * speed)
                    if 60 * speed >= hz:
                        self.assertTrue(all(n > 0 for n in counts))
                    self.assertLessEqual(max(counts) - min(counts), 1)

    def test_no_large_catchup_after_stall(self):
        clock = FastForwardClock()
        clock.frames_due(0, 60, 10, 1 / 144)
        due = clock.frames_due(10, 60, 10, 1 / 144)
        self.assertLessEqual(due, 9)
        clock.complete(due, 1)
        self.assertLessEqual(clock.debt, 5)
        for i in range(50):
            due = clock.frames_due(10 + (i + 1) / 144, 60, 10, 1 / 144)
            self.assertLessEqual(due, 10)
            clock.complete(due, 1)

    def test_small_carry_recovers_isolated_expensive_frame(self):
        clock = FastForwardClock()
        due = clock.frames_due(0, 60, 4, 1 / 120)
        self.assertEqual(due, 2)
        clock.complete(due, 1)
        self.assertEqual(clock.frames_due(1 / 120, 60, 4, 1 / 120), 3)
        clock.complete(3, 3)
        self.assertEqual(clock.frames_due(2 / 120, 60, 4, 1 / 120), 2)

    def test_speed_change_and_reset_clear_debt(self):
        clock = FastForwardClock()
        clock.frames_due(0, 60, 20, 1 / 60)
        clock.complete(20, 1)
        self.assertEqual(clock.frames_due(0.01, 60, 2, 1 / 60), 2)
        clock.reset()
        self.assertEqual(clock.frames_due(300, 60, 2, 1 / 60), 2)

    def test_unlimited_has_finite_ceiling_and_no_debt(self):
        clock = FastForwardClock()
        self.assertEqual(clock.frames_due(0, 60, 0, 1 / 144), 120)
        clock.complete(120, 4)
        self.assertEqual(clock.debt, 0)
        self.assertEqual(clock.frames_due(100, 60, 0, 1 / 144), 120)

    def test_frame_deadline_preserves_latest_picture_input_and_rules(self):
        app = App.__new__(App)
        now = [0.0]
        rendered = []
        core = SimpleNamespace(messages=[])
        def run():
            now[0] += 0.003
            rendered.append((core.want_video, core.joypad, core.pointer))
        core.run = run
        session = SimpleNamespace(core=core, after_frame=Mock(), fps_corrected=False,
                                  flush_sram=Mock(return_value=False))
        app.session = session
        app._pad_names = lambda: set()
        app._poll_joypad = lambda _: (256, None)
        app._pointer = lambda: (1, 2, 1)
        app._frame_cost = 0.001
        app.fps_counter = [0, 0, 0]
        app.ext_frames = Mock()
        app.ext_joypad = lambda joy: joy
        with patch("emu.app.time.perf_counter", side_effect=lambda: now[0]):
            done = app._run_frames(20, audio=False, deadline=0.006)
        self.assertEqual(done, 2)
        self.assertEqual(session.after_frame.call_count, done)
        self.assertEqual(app.fps_counter[0], done)
        self.assertEqual(rendered, [(True, 256, (1, 2, 1))] * 2)
        app.ext_frames.assert_called_once()
        self.assertTrue(app._audio_on)


if __name__ == "__main__":
    unittest.main(argv=["test"], verbosity=1)

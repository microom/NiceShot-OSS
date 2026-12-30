from concurrent.futures import ThreadPoolExecutor
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock, patch

from PySide6.QtCore import QPoint, QRect, QSettings, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

if sys.platform == 'win32':
    from niceshot.video import desktop, media, backend
    from niceshot.video.windows import Movie


@unittest.skipUnless(sys.platform == 'win32', 'Windows Media Foundation')
class WindowsVideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, predicate):
        deadline = monotonic() + 10
        while not predicate():
            self.assertNotIn(self.movie.phase(), ('failed', 'exportFailed', 'frameFailed'),
                             self.movie.failure())
            self.assertLess(monotonic(), deadline, self.movie.phase())
            self.app.processEvents()
            sleep(.015)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / '骭ｲ逕ｻ.mp4'
        self.movie = Movie()
        self.addCleanup(self.movie.close)

    def test_pixel_coordinates_and_bounds(self):
        pixels = QRect(0, 0, 1440, 2560)
        monitor = (-1440, -400, 1440, 2560)
        args = desktop.recording_geometry(QRect(1, 7, 1439, 2553), pixels, monitor)
        self.assertEqual(args, ((-1439, -393, 1438, 2552), 1438, 2552))
        for area in (QRect(-1, 0, 250, 250), QRect(3, 3, 8, 20)):
            with self.assertRaises(ValueError):
                desktop.recording_geometry(area, pixels, monitor)
        with self.assertRaises(ValueError):
            desktop.recording_geometry(pixels, pixels, (0, 0, 1920, 1080))

    def test_monitor_match_uses_physical_origin_not_friendly_name(self):
        screen = Mock()
        screen.name.return_value = 'Generic Monitor'
        screen.geometry.return_value = QRect(-3840, -559, 1920, 1080)

        def info(handle, pointer):
            monitor = pointer._obj
            monitor.device = 'DISPLAY2'
            monitor.rect = desktop.w.RECT(-3840, -559, 0, 1601)
            return 1

        with patch.object(desktop, 'monitor_info', info), patch.object(
                desktop, 'enumerate_monitors', lambda a, b, callback, d: callback(1, None, None, None)):
            self.assertEqual(desktop.display_id(screen), (-3840, -559, 3840, 2160))

    def test_missing_media_feature_pack(self):
        with patch.object(media, 'libraries', side_effect=OSError):
            self.assertFalse(backend.available())

    def test_window_snapshot_preserves_odd_client_size_and_only_uses_selected_window(self):
        target = Mock(handle=42, owner=(12, 34))
        target.windows_owner.return_value = target.owner

        def paint(hwnd, dc, flags):
            self.assertEqual((hwnd, flags), (42, 3))
            return desktop.gdi.PatBlt(desktop.P(dc), 0, 0, 321, 181, 0x00FF0062)

        with patch.object(desktop, 'window_bounds', return_value=(0, 0, 321, 181)), \
                patch.object(desktop, 'is_hung', return_value=False), \
                patch.object(desktop, 'print_window', side_effect=paint) as render, \
                patch.object(desktop, 'blit') as screen:
            image = desktop.snapshot(target)
            self.assertEqual(image.size().toTuple(), (321, 181))
            self.assertEqual(image.pixelColor(320, 180).name(), '#ffffff')
            target.windows_owner.return_value = (12, 35)
            with self.assertRaises(RuntimeError):
                desktop.snapshot(target)
            render.side_effect = OSError('closed')
            with self.assertRaises(RuntimeError):
                desktop.snapshot(target)
            screen.assert_not_called()

    def test_window_capture_moves_and_stops_on_resize_without_desktop_pixels(self):
        if not backend.available():
            self.skipTest('Windows Media Feature Pack required')
        target = Mock(handle=42, owner=(12, 34))
        target.windows_owner.return_value = target.owner
        bounds = Mock(return_value=(10, 20, 320, 180))

        def paint(hwnd, dc, flags):
            self.assertEqual(hwnd, 42)
            return desktop.gdi.PatBlt(desktop.P(dc), 0, 0, 320, 180, 0x00FF0062)

        with patch.object(desktop, 'window_bounds', bounds), patch.object(desktop, 'print_window', paint), \
                patch.object(desktop, 'blit') as screen, patch.object(desktop, 'draw_cursor') as cursor:
            self.movie.start_window(str(self.path), target, True)
            self.wait_for(lambda: self.movie.phase() == 'recording')
            bounds.return_value = (-720, 40, 320, 180)
            self.wait_for(lambda: cursor.call_args.args[1:] == (-720, 40))
            QTest.qWait(150)
            bounds.return_value = (-720, 40, 640, 360)
            self.wait_for(lambda: self.movie.phase() == 'ready')
            self.assertGreater(self.movie.duration(), 0)
            screen.assert_not_called()

    def test_window_owner_change_and_failure_never_capture_desktop(self):
        target = Mock(handle=42, owner=(12, 34))
        target.windows_owner.return_value = (12, 35)
        with patch.object(desktop, 'blit') as screen, patch.object(desktop, 'print_window') as render, \
                desktop.capture((0, 0, 320, 180), False, target) as grab:
            self.assertIsNone(grab())
            render.assert_not_called()
            screen.assert_not_called()

    def test_record_dib_and_reopen(self):
        if not backend.available():
            self.skipTest('Windows Media Feature Pack required')
        movie = self.movie

        def white(dc, x, y, width, height, *args):
            # Paint a synthetic white frame into the DIB. Never read the desktop.
            return desktop.gdi.PatBlt(desktop.P(dc), 0, 0, width, height, 0x00FF0062)

        with patch.object(desktop, 'blit', white), patch.object(desktop, 'draw_cursor') as cursor:
            movie.start_display_rect_width_height_cursor_(
                str(self.path), None, (0, 0, 322, 182), 322, 182, True)
            self.wait_for(lambda: movie.phase() == 'recording')
            QTest.qWait(280)
            movie.stop()
            self.wait_for(lambda: movie.phase() == 'ready')
            cursor.assert_called()
        self.assertGreater(movie.duration(), .2)
        self.assertGreater(movie.image.pixelColor(321, 181).red(), 230)
        self.assertFalse(QImage.fromData(movie.poster()).isNull())
        movie.close()
        self.path.unlink()

    def test_record_to_history_extract_restore_and_evict(self):
        if not backend.available():
            self.skipTest('Windows Media Feature Pack required')
        from niceshot.main import NiceShot

        def paint(dc, x, y, width, height, *args):
            return desktop.gdi.PatBlt(desktop.P(dc), 0, 0, width, height, 0x00FF0062)

        settings = QSettings(str(self.path.with_suffix('.ini')), QSettings.IniFormat)
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
                patch('niceshot.main.QSettings', return_value=settings), \
                patch('niceshot.main.QSystemTrayIcon.show'), \
                patch('niceshot.video.session.protect_controls'), \
                patch.object(desktop, 'display_id', return_value=(-1920, 0, 800, 800)), \
                patch.object(desktop, 'blit', paint), patch.object(desktop, 'draw_cursor'), \
                patch('niceshot.main.QApplication.clipboard'), \
                patch('niceshot.video.session.QMessageBox.warning'):
            shot = NiceShot(self.app)
            self.addCleanup(shot.panel.close)
            shot.restore_panel = True
            shot.record_area(self.app.primaryScreen(), QRect(0, 0, 323, 183), QRect(0, 0, 800, 800))
            self.wait_for(lambda: shot.recording and shot.recording.started is not None)
            QTest.qWait(250)
            shot.recording.button.click()
            self.wait_for(lambda: shot.recording is None)
            self.assertTrue(shot.panel.isVisible())
            editor = shot.panel.editor
            self.wait_for(lambda: not editor.loading)
            path = editor.clip.path
            editor.frame.click()
            self.wait_for(lambda: len(shot.history) == 2)
            self.assertEqual(shot.history[0][1].size().toTuple(), (322, 182))
            shot.remove_image(1)
            shot.restore_image()
            self.wait_for(lambda: not shot.panel.editor.loading)
            shot.set_limit(1)
            self.assertFalse(path.exists())

    def test_sixty_fps_trim(self):
        if not backend.available():
            self.skipTest('Windows Media Feature Pack required')
        output = self.path.with_name('sixty.mp4')

        def generate():
            with media.runtime(), media.writer(self.path, (320, 180), 60) as write:
                image = QImage(320, 180, QImage.Format_RGB32)
                for i in range(60):
                    image.fill(0xff000000 + i)
                    start = i * media.TICKS // 60
                    write(image, start, (i + 1) * media.TICKS // 60 - start)

        def check():
            with media.runtime(), media.reader(output) as source:
                frames = list(iter(source.read, None))
                self.assertAlmostEqual(source.duration / media.TICKS, .5, delta=.018)
                self.assertAlmostEqual(len(frames), 30, delta=1)

        with ThreadPoolExecutor(max_workers=1) as worker:
            worker.submit(generate).result()
            movie = Movie(60)
            self.addCleanup(movie.close)
            movie.prepare_thumbnail_(str(self.path), False)
            self.wait_for(lambda: movie.phase() == 'ready')
            movie.export_start_end_(str(output), .25, .75)
            self.wait_for(lambda: movie.phase() == 'saved')
            worker.submit(check).result()

    def test_playhead_stays_at_latest_click_and_drag_while_decoding(self):
        from niceshot.video.editor import VideoEditor

        m = self.movie
        m.length = 13 * media.TICKS // 10
        editor = VideoEditor(m)
        self.addCleanup(editor.close)
        bar = editor.timeline
        bar.resize(674, 44)
        started, release = Event(), Event()
        latest, finish = Event(), Event()

        def delayed_frames(source, target):
            if target:
                entered, resume = (started, release) if not started.is_set() else (latest, finish)
                entered.set()
                if not resume.wait(5):
                    raise TimeoutError()
            frame = target // (media.TICKS // 10)
            yield frame * (media.TICKS // 10), (frame + 1) * (media.TICKS // 10), None

        with patch('niceshot.video.windows.frames', delayed_frames), ThreadPoolExecutor(1) as pool:
            task = pool.submit(m.playback, Mock(duration=m.length), False)
            try:
                self.wait_for(lambda: m.phase() == 'ready')
                QTest.mouseClick(bar, Qt.LeftButton, pos=QPoint(137, 20))
                self.assertTrue(started.wait(2))
                editor.tick()
                self.assertAlmostEqual(bar.position, .25)
                QTest.mousePress(bar, Qt.LeftButton, pos=QPoint(212, 20))
                QTest.mouseMove(bar, QPoint(312, 20))
                QTest.mouseRelease(bar, Qt.LeftButton, pos=QPoint(437, 20))
                editor.tick()
                self.assertAlmostEqual(bar.position, .85)
                release.set()
                self.assertTrue(latest.wait(2))
                editor.tick()
                self.assertAlmostEqual(bar.position, .85)
                finish.set()
                self.wait_for(lambda: m.decoded_seek_id == m.seek_id)
                editor.tick()
                self.assertAlmostEqual(bar.position, .85)
            finally:
                release.set()
                finish.set()
                m.close()
            task.result()

    def test_scrub_step_play_extract_and_trim(self):
        if not backend.available():
            self.skipTest('Windows Media Feature Pack required')

        def generate():
            with media.runtime(), media.writer(self.path, (322, 182)) as write:
                for i in range(90):
                    image = QImage(322, 182, QImage.Format_RGB32)
                    image.fill(0xffff0000 if i < 30 else 0xff0000ff)
                    image.setPixel(0, 0, 0xffffffff)
                    time = i * media.TICKS // 30
                    write(image, time, (i + 1) * media.TICKS // 30 - time)

        with ThreadPoolExecutor(max_workers=1) as worker:
            worker.submit(generate).result()
        m = self.movie
        m.prepare_thumbnail_(str(self.path), False)
        self.wait_for(lambda: m.phase() == 'ready')
        preview = QWidget()
        backend.attach_player(m, preview)
        m.seek_(1.015)
        self.wait_for(lambda: m.decoded_seek_id == m.seek_id)
        self.assertAlmostEqual(m.position(), 1.015)
        m.step_(-1)
        self.wait_for(lambda: m.position() < 1.)
        self.assertGreater(m.image.pixelColor(10, 10).red(), 230)
        m.step_(1)
        self.wait_for(lambda: m.position() == 1.)
        m.play_(1.2)
        self.wait_for(lambda: not m.playing())
        self.assertAlmostEqual(m.position(), 1.2, delta=.04)
        m.extractFrame()
        self.wait_for(lambda: m.phase() == 'extracted')
        image = QImage.fromData(m.frame())
        self.assertEqual(image.size().toTuple(), (322, 182))
        self.assertGreater(image.pixelColor(100, 100).blue(), 230)
        m.resetOperation()
        output = self.path.with_name('trim.mp4')
        m.export_start_end_(str(output), .5, 2.5)
        self.wait_for(lambda: m.phase() == 'saved')

        def verify():
            with media.runtime(), media.reader(output) as source:
                self.assertAlmostEqual(source.duration / media.TICKS, 2, delta=.035)
                self.assertGreater(source.read()[1].pixelColor(100, 100).red(), 230)

        with ThreadPoolExecutor(max_workers=1) as worker:
            worker.submit(verify).result()
        self.assertEqual(m.duration(), 3)
        m.close()
        output.unlink()
        self.path.unlink()

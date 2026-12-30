import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt, QRect, QPoint, QSettings
from PySide6.QtGui import QPixmap, QScreen
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from niceshot.main import NiceShot, VIDEO
from niceshot.video.border import outline
from niceshot.video.backend import VIDEO_SCREEN, VIDEO_WINDOW
from niceshot.ui.panel import Panel
from niceshot.ui.settings import SettingsDialog
from niceshot.video.editor import Timeline, VideoEditor
from niceshot.video.macos import recording_geometry
from niceshot.video.session import Recording

app = QApplication.instance() or QApplication([])


class VideoTests(unittest.TestCase):
    @patch('niceshot.VIDEO_ENABLED', False)
    def test_stills_only(self):
        from PySide6.QtWidgets import QLabel
        with patch('niceshot.video.backend.supported') as probe, tempfile.TemporaryDirectory() as tmp:
            panel = Panel()
            self.addCleanup(panel.close)
            self.assertIsNone(panel.record)
            settings = QSettings(str(Path(tmp) / 'prefs.ini'), QSettings.IniFormat)
            dialog = SettingsDialog(None, settings, Mock(), 10, True, 0, False)
            self.addCleanup(dialog.close)
            self.assertIsNone(dialog.cursor_video)
            self.assertFalse(any('Shift + R' in label.text() for label in dialog.findChildren(QLabel)))
            shot = Mock(panel=panel, pending=False)
            for mode in (VIDEO, VIDEO_SCREEN, VIDEO_WINDOW):
                NiceShot.capture(shot, mode)
            self.assertFalse(shot.pending)
            probe.assert_not_called()

    def test_record_shortcut_uses_video_and_stops_only_active_session(self):
        shot = Mock(recording=None)
        NiceShot.toggle_recording(shot)
        shot.capture.assert_called_once_with(VIDEO)
        shot.recording = Mock(editor=None)
        NiceShot.toggle_recording(shot)
        shot.recording.editor = Mock()
        NiceShot.toggle_recording(shot)
        shot.recording.stop.assert_called_once()
        shot.recording = shot.panel.record = None
        NiceShot.toggle_recording(shot)
        shot.capture.assert_called_once_with(VIDEO)

    def test_outline_offsets_and_edges(self):
        screen = QRect(-800, 10, 400, 300)
        self.assertEqual(outline(QRect(-800, 10, 800, 600), screen, 2, 2), screen)
        self.assertEqual(outline(QRect(-760, 30, 120, 90), screen, 2, 2),
                         QRect(-782, 18, 64, 49))
        self.assertTrue(outline(QRect(0, 10, 100, 100), screen, 2, 2).isEmpty())

    @patch('niceshot.video.session.protect_controls')
    @patch('niceshot.video.session.window_area')
    def test_window_border_tracks_and_fails_closed(self, area, protect):
        session = Recording(app)
        self.addCleanup(session.cleanup)
        session.target = Mock()
        screen = app.primaryScreen()
        area.return_value = QRect(40, 50, 150, 100)
        session.update_borders()
        border = session.borders[screen]
        first = border.geometry()
        area.return_value.translate(40, 20)
        session.update_borders()
        self.assertNotEqual(first, border.geometry())
        protect.assert_called_once_with(border)
        area.side_effect = RuntimeError()
        session.update_borders()
        self.assertFalse(border.isVisible())
        area.side_effect = None
        protect.side_effect = OSError()
        session.update_borders()
        self.assertFalse(session.borders)


    @patch('niceshot.ui.panel.video_available', return_value=True)
    def test_recording_choice_and_delay(self, available):
        panel = Panel()
        self.addCleanup(panel.close)
        capture = Mock()
        panel.capture.connect(capture)
        panel.delay.setCurrentIndex(1)
        delay = panel.delay.currentData()
        self.assertGreater(delay, 0)
        panel.record.click()
        capture.assert_not_called()
        for index, mode in [(1, VIDEO_SCREEN), (0, VIDEO), (2, VIDEO_WINDOW)]:
            panel.mode.setCurrentIndex(index)
            panel.new.click()
            capture.assert_called_once_with(mode, delay)
            capture.reset_mock()
        panel.photo.click()
        panel.new.click()
        capture.assert_called_once_with(2, delay)

    def test_window_pick_then_countdown_or_cancel(self):
        with tempfile.TemporaryDirectory() as tmp, patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
                patch('niceshot.main.QSettings', return_value=QSettings(tmp + '/test.ini', QSettings.IniFormat)), \
                patch('niceshot.ui.panel.video_available', return_value=True), \
                patch('niceshot.main.check_permission'), patch('niceshot.main.QSystemTrayIcon.show'), \
                patch('niceshot.main.WindowPicker') as picker, patch.object(Recording, 'start') as start:
            s = NiceShot(app)
            self.addCleanup(s.panel.close)
            s.show_panel()
            s.panel.mode.setCurrentIndex(2)
            s.panel.delay.setCurrentIndex(1)
            s.panel.record.click()
            for cancel in (True, False):
                s.panel.new.click()
                QTest.qWait(300)
                picker.return_value.start.assert_called_with(recording=True)
                self.assertFalse(s.countdown.isVisible())
                target = picker.return_value.target
                s.record_window_selected(None, '')
                self.assertTrue(s.countdown.isVisible())
                self.assertIn('3', s.countdown.text())
                s.tick()
                self.assertIn('2', s.countdown.text())
                if cancel:
                    s.countdown.click()
                    self.assertFalse(s.pending)
                    self.assertTrue(s.panel.isVisible())
                    start.assert_not_called()
                else:
                    s.tick()
                    s.tick()
                    QTest.qWait(400)
                    start.assert_called_once()
                    self.assertIs(start.call_args.args[-1], target)
                    self.assertFalse(s.countdown.isVisible())
                    s.recording.finish()

    @patch('niceshot.main.check_permission')
    def test_record_whole_screen_uses_physical_pixels_and_stays_hidden(self, permission):
        shot = Mock(picker=None, overlay=None, recording=None)
        screen = Mock()
        frame = QPixmap(1600, 900)
        frame.fill(Qt.green)
        frame.setDevicePixelRatio(2)
        screen.grabWindow.return_value = frame
        shot.record_area.side_effect = lambda *_: setattr(shot, 'recording', Mock())
        with patch.object(QApplication, 'screenAt', return_value=screen):
            NiceShot.take_shot(shot, VIDEO_SCREEN)
        shot.record_area.assert_called_once_with(screen, frame.rect(), frame.rect())
        self.check_geometry(shot.record_area.call_args.args, (0, 0, 1600, 900))
        self.assertIsNone(shot.overlay)
        self.assertFalse(shot.pending)
        shot.finish_capture.assert_not_called()
        shot.captured.assert_not_called()

    def check_geometry(self, args, expected):
        _, area, pixels = args
        rect, w, h = recording_geometry(area, pixels, QRect(-800, 0, 800, 450))
        x, y, width, height = expected
        self.assertEqual(rect, ((x/2, y/2), (width/2, height/2)))
        self.assertEqual((w, h), (width, height))
        if sys.platform == 'win32':
            from niceshot.video.desktop import recording_geometry as windows_geometry
            self.assertEqual(windows_geometry(area, pixels, (-1600, 0, 1600, 900)),
                             ((x-1600, y, width, height), width, height))

    def test_recording_uses_final_display_after_crossing_monitors(self):
        shot = Mock()
        shot.selection.recording = True
        screen = Mock()
        area = QRect(12, 24, 300, 200)
        NiceShot.region_selected(shot, None, area, screen, QRect(0, 0, 1600, 900).size())
        self.assertIs(shot.record_area.call_args.args[0], screen)
        self.check_geometry(shot.record_area.call_args.args, (12, 24, 300, 200))
        shot.captured.assert_not_called()

    def test_retina_geometry(self):
        area = QRect(60, 80, 801, 503)
        pixels = QRect(0, 0, 3200, 2000)
        # Secondary display to the left of the main screen.
        rect, w, h = recording_geometry(area, pixels, QRect(-1600, 100, 1600, 1000))
        self.assertEqual(rect, ((30, 40), (400.5, 251.5)))
        self.assertEqual((w, h), (800, 502))
        with self.assertRaises(ValueError):
            recording_geometry(QRect(2, 2, 5, 8), pixels, pixels)
        large = QRect(0, 0, 5120, 2880)
        self.assertEqual(recording_geometry(large, large, large)[1:], (3840, 2160))

    def test_trim_handles_and_seek(self):
        t = Timeline(10)
        t.resize(524, 44)
        t.show()
        self.addCleanup(t.close)
        for start, end in [(8, 108), (516, 416)]:
            QTest.mousePress(t, Qt.LeftButton, pos=QPoint(start, 20))
            QTest.mouseRelease(t, Qt.LeftButton, pos=QPoint(end, 20))
        self.assertEqual((t.start, t.end), (2, 8))
        seeks = []
        t.seek.connect(seeks.append)
        QTest.mouseClick(t, Qt.LeftButton, pos=QPoint(262, 20))
        self.assertEqual(seeks, [5.])
        self.assertEqual(t.position, 5)
        QTest.mousePress(t, Qt.LeftButton, pos=QPoint(108, 20))
        QTest.mouseRelease(t, Qt.LeftButton, pos=QPoint(510, 20))
        self.assertAlmostEqual(t.end - t.start, .1)

    def test_export_and_retry(self):
        movie = Mock()
        movie.duration.return_value = 3.
        movie.position.return_value = 0.
        editor = VideoEditor(movie)
        editor.timeline.start, editor.timeline.end = 1., 2.
        with tempfile.TemporaryDirectory() as tmp, patch('niceshot.video.editor.QFileDialog') as dialog:
            dest = Path(tmp) / 'test.mp4'
            dest.write_bytes(b'previous')
            dialog.return_value.selectedFiles.return_value = [str(dest)]
            editor.save_clip()
            movie.export_start_end_.assert_called_once_with(str(editor.output), 1., 2.)
            movie.failure.return_value = 'failed'
            with patch.object(QMessageBox, 'warning'):
                editor.complete('exportFailed')
            self.assertEqual(dest.read_bytes(), b'previous')
            editor.save_clip()
            editor.output.write_bytes(b'new')
            with patch.object(QMessageBox, 'warning') as warning:
                editor.complete('saved')
                warning.assert_not_called()
            self.assertEqual(dest.read_bytes(), b'new')
            self.assertFalse(editor.output.exists())

    def test_save_completes_after_switching_rows(self):
        movie = Mock()
        clip = Mock(duration=3., start=.5, end=2.5, position=1.)
        movie.position.return_value = 1.
        movie.phase.return_value = 'ready'
        editor = VideoEditor(movie, clip)
        editor.tick()
        with tempfile.TemporaryDirectory() as tmp, patch('niceshot.video.editor.QFileDialog') as dialog:
            dest = Path(tmp) / 'clip.mp4'
            dialog.return_value.selectedFiles.return_value = [str(dest)]
            editor.save_clip()
            editor.retire()
            movie.close.assert_not_called()
            # A newer editor may have changed the same clip during export.
            clip.start = 1.5
            editor.output.write_bytes(b'saved')
            movie.phase.return_value = 'saved'
            with patch.object(QMessageBox, 'warning') as warning:
                editor.tick()
                warning.assert_not_called()
            self.assertEqual(clip.start, 1.5)
            self.assertEqual(dest.read_bytes(), b'saved')
            movie.close.assert_called_once()

    def test_disabled_history_confirms_discard(self):
        parent = QApplication.instance()
        with patch.object(parent, 'limit', 0, create=True), patch('niceshot.video.editor.attach_player'):
            session = Recording(parent)
            session.tmp = tempfile.TemporaryDirectory()
            folder = Path(session.tmp.name)
            session.movie = Mock()
            session.movie.phase.return_value = 'ready'
            session.movie.duration.return_value = 2.
            session.movie.position.return_value = 0.
            session.tick()
            self.assertIsNone(session.editor.controls.clip)
            self.assertTrue(session.editor.controls.save.isVisible())
            with patch.object(QMessageBox, 'question', side_effect=[QMessageBox.No, QMessageBox.Yes]):
                session.editor.cancel.click()
                self.assertTrue(folder.exists())
                session.editor.cancel.click()
                self.assertFalse(folder.exists())

    def test_record_stop_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp, patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
                patch('niceshot.main.QSettings', return_value=QSettings(tmp + '/test.ini', QSettings.IniFormat)), \
                patch('niceshot.ui.panel.video_available', return_value=True), \
                patch('niceshot.ui.settings.video_available', return_value=True), \
                patch('niceshot.main.check_permission'), patch('niceshot.main.QSystemTrayIcon.show'), \
                patch('niceshot.video.session.region', return_value=(7, (20, 20, 180, 130), 180, 130)), \
                patch('niceshot.video.session.protect_controls'), \
                patch('niceshot.video.editor.create_movie') as player, \
                patch('niceshot.video.session.create_movie') as factory, \
                patch('niceshot.video.editor.attach_player'), patch('niceshot.main.QApplication.clipboard') as clipboard:
            s = NiceShot(app)
            self.addCleanup(s.panel.close)
            dialog = SettingsDialog(None, s.settings, s.keys, 10, True, 0, False)
            self.assertTrue(dialog.cursor_video.isChecked())
            self.assertEqual(dialog.video_fps.currentData(), 30)
            dialog.video_fps.setCurrentIndex(dialog.video_fps.findData(60))
            dialog.cursor_video.setChecked(False)
            dialog.accept()
            movie = factory.return_value
            movie.phase.return_value = 'recording'
            screen = app.primaryScreen()
            pixmap = QPixmap(screen.size())
            pixmap.fill(Qt.green)
            s.restore_panel = True
            with patch.object(QScreen, 'grabWindow', return_value=pixmap):
                s.take_shot(VIDEO)
            QTest.mousePress(s.overlay, Qt.LeftButton, pos=QPoint(20, 20))
            QTest.mouseRelease(s.overlay, Qt.LeftButton, pos=QPoint(200, 150))
            QTest.qWait(350)
            factory.assert_called_once_with(60)
            args = movie.start_display_rect_width_height_cursor_.call_args.args
            self.assertEqual(args[1], 7)
            self.assertFalse(args[-1])
            self.assertFalse(s.panel.isVisible())
            self.assertTrue(s.recording.button.isVisible())
            border = s.recording.borders[screen]
            self.assertTrue(border.isVisible())
            self.assertTrue(border.windowFlags() & Qt.WindowTransparentForInput)
            self.assertTrue(border.windowFlags() & Qt.WindowDoesNotAcceptFocus)
            image = border.grab().toImage()
            self.assertEqual(image.pixelColor(image.rect().center()).alpha(), 0)
            self.assertEqual(image.pixelColor(0, 0).name(), '#ef3340')
            s.recording.button.click()
            self.assertFalse(border.isVisible())
            movie.stop.assert_called_once()
            movie.poster.return_value = None
            movie.duration.return_value = 3.
            movie.position.return_value = 0.
            movie.phase.return_value = 'ready'
            playback = player.return_value
            playback.phase.return_value = 'ready'
            playback.position.return_value = 1.2
            s.recording.tick()
            self.assertIsNone(s.recording)
            self.assertTrue(s.panel.isVisible())
            movie.close.assert_called_once()
            folder = Path(args[0]).parent
            self.assertTrue(folder.exists())
            self.assertIsNotNone(s.panel.video)
            editor = s.panel.editor
            player.assert_called_with(60)
            self.assertEqual(editor.timeline.fps, 60)
            for mode in ('light', 'dark'):
                s.settings.setValue('appearance', mode)
                s.panel.apply_appearance()
                self.assertEqual(editor.timeline.scheme['surface'], editor.palette().window().color().name())
            self.assertTrue(editor.isVisible())
            self.assertFalse(editor.isWindow())
            self.assertIsNone(editor.save)
            self.assertLessEqual(abs(editor.play.geometry().center().x() - editor.rect().center().x()), 1)
            self.assertLess(editor.reset.geometry().right(), editor.previous.x())
            self.assertLess(editor.next.geometry().right(), editor.frame.x())
            self.assertFalse(s.panel.actions[0].isEnabled())
            self.assertEqual(s.ordered(), [])
            playback.prepare_thumbnail_.assert_called_once_with(args[0], False)
            editor.tick()
            editor.timeline.start, editor.timeline.end = .5, 2.
            editor.next.click()
            playback.step_.assert_called_once_with(1)
            editor.frame.click()
            playback.extractFrame.assert_called_once()
            png = Path(tmp) / 'fixture.png'
            pixmap.save(str(png))
            playback.frame.return_value = png.read_bytes()
            playback.phase.return_value = 'extracted'
            editor.tick()
            self.assertEqual(len(s.ordered()), 1)
            self.assertEqual(s.panel.current.size(), pixmap.size())
            self.assertTrue(s.panel.canvas.isVisible())
            self.assertIsNone(s.panel.editor)
            self.assertFalse(s.panel.gif_action.isEnabled())
            playback.phase.return_value = 'ready'
            s.panel.items.setCurrentRow(1)
            s.panel.editor.tick()
            playback.seek_.assert_called_with(1.2)
            timeline = s.panel.editor.timeline
            self.assertEqual((timeline.start, timeline.end), (.5, 2.))
            with patch.object(s.panel.editor, 'save_clip') as save:
                s.panel.actions[1].click()
                save.assert_called_once()
            row = s.panel.items.itemWidget(s.panel.items.item(1))
            row.findChild(QPushButton, 'delete').click()
            self.assertTrue(folder.exists())
            s.restore_image()
            self.assertEqual(s.panel.video.start, .5)
            s.set_limit(2)
            s.add_frame(pixmap.toImage())
            self.assertIsNotNone(s.panel.video)
            self.assertEqual(len(s.history), 2)
            s.set_limit(1)
            self.assertFalse(folder.exists())
            clipboard.setImage.assert_not_called()

import sys
import tempfile
import unittest
from pathlib import Path
from PySide6.QtWidgets import QApplication, QSystemTrayIcon
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import QPoint, Qt, QTimer, QRect
from PySide6.QtTest import QTest
from PIL import Image
from niceshot.export.images import batch, animation
from niceshot.ui.canvas import Canvas
from niceshot.main import NiceShot

app = QApplication.instance() or QApplication([])


def sample(color, w=400, h=200):
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(QColor(color))
    return image


class Tests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32', 'Windows startup visibility')
    def test_history_shortcut_after_hidden_start(self):
        from unittest.mock import patch
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}) as keys, \
                patch.object(QSystemTrayIcon, 'show'):
            service = NiceShot(app)
            self.addCleanup(service.panel.close)
            emit = keys.call_args.args[1]
            with patch('niceshot.main.QApplication.platformName', return_value='windows'), \
                    patch('niceshot.platform.native.c.windll.user32') as user32:
                user32.IsWindowVisible.side_effect = [False, True]
                emit(3)
                app.processEvents()
                self.assertTrue(service.panel.isVisible())
                user32.ShowWindow.assert_called_once()
                hwnd, mode = user32.ShowWindow.call_args.args
                self.assertEqual((hwnd.value, mode), (int(service.panel.winId()), 5))
                emit(3)
                app.processEvents()
                user32.ShowWindow.assert_called_once()

    def test_shortcut_registration(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from niceshot.platform import native
        sent = []
        refs = {0: 'common'}
        def bind(index, key, modifiers):
            refs[index] = (key, modifiers)
            return True
        def unbind(index):
            refs.pop(index, None)
            return True
        fake = SimpleNamespace(refs=refs, bind=bind, unbind=unbind, dispatch=sent.append, carbon=None)
        with patch('niceshot.platform.native.MAC', True), patch('niceshot.platform.native.EXTRA_KEYS', native.MAC_KEYS), \
                patch('niceshot.platform.native.system_shortcuts', return_value={20, 23}) as reserved:
            state = native.Hotkeys.update_extras(fake, [True, True, False])
            self.assertEqual(state, ['登録済み', 'macOS が使用中', 'オフ'])
            self.assertEqual(refs[native.EXTRA_BASE], (21, 0x300))
            reserved.return_value = set()
            native.Hotkeys.update_extras(fake, [True]*3)
            for index in range(native.EXTRA_BASE, native.EXTRA_BASE + 3):
                native.Hotkeys.route(fake, index)
            self.assertEqual(sent, [0, 1, 3])
            native.Hotkeys.update_extras(fake, [False]*3)
            self.assertEqual(refs, {0: 'common'})
        with patch('niceshot.platform.native.MAC', False), patch('niceshot.platform.native.EXTRA_KEYS', native.WINDOWS_KEYS):
            native.Hotkeys.update_extras(fake, [True])
            self.assertEqual(refs[native.EXTRA_BASE], (0x2c, 0))
            native.Hotkeys.route(fake, native.EXTRA_BASE)
            self.assertEqual(sent[-1], 0)
            native.Hotkeys.update_extras(fake, [False])
            fake.bind = lambda *args: False
            self.assertEqual(native.Hotkeys.update_extras(fake, [True]), ['登録できません'])
            self.assertEqual(refs, {0: 'common'})

    def test_shortcut_preferences(self):
        from PySide6.QtCore import QSettings
        from unittest.mock import Mock
        from niceshot.ui.shortcuts import ShortcutPane, preferences
        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(tmp + '/prefs.ini', QSettings.IniFormat)
            keys = Mock()
            keys.update_extras.side_effect = lambda enabled: ['登録済み' if v else 'オフ' for v in enabled]
            dialog = ShortcutPane(None, settings, keys)
            self.assertFalse(any(preferences(settings)))
            dialog.checks[0].click()
            self.assertEqual(dialog.labels[0].text(), '登録済み')
            dialog.close()
            dialog = ShortcutPane(None, settings, keys)
            self.assertTrue(dialog.checks[0].isChecked())
            dialog.checks[0].click()
            self.assertFalse(any(preferences(settings)))
            dialog.close()

    def test_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            images = [sample('red'), sample('blue', 201, 90)]
            (root/'demo_001.png').write_bytes(b'keep')
            batch(images, root/'demo.png')
            batch(images, root/'demo.jpg')
            self.assertEqual((root/'demo_001.png').read_bytes(), b'keep')
            with Image.open(root/'demo_002.png') as f:
                self.assertEqual(f.getpixel((0, 0))[:3], (255, 0, 0))
            with Image.open(root/'demo_002.jpg') as f:
                self.assertEqual(f.format, 'JPEG')
            with (root/'demo.gif').open('wb') as out:
                animation(images, out)
            with Image.open(root/'demo.gif') as f:
                self.assertEqual(f.n_frames, 2)
                self.assertEqual(f.size, (400, 200))

    def test_edit(self):
        original = sample('white')
        canvas = Canvas(original)
        canvas.resize(232, 132)
        def drag():
            origin = canvas.target().topLeft()
            QTest.mousePress(canvas, Qt.LeftButton, pos=origin + QPoint(20, 20))
            QTest.mouseRelease(canvas, Qt.LeftButton, pos=origin + QPoint(100, 70))
        drag()
        self.assertEqual(canvas.image.width(), 161)
        canvas.undo()
        canvas.mode = 'pen'
        canvas.resize(200, 100)
        drag()
        self.assertNotEqual(canvas.image.pixelColor(40, 40), original.pixelColor(40, 40))
        canvas.undo()
        self.assertEqual(canvas.image, original)

    def test_panel_capture(self):
        from unittest.mock import patch
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.QApplication.clipboard') as clipboard, \
                patch('niceshot.main.check_permission'), patch('niceshot.main.WindowPicker.start'), \
                patch('niceshot.main.MAC', False):
            service = NiceShot(app)
            service.limit = 2
            service.notifications = True
            panel = service.panel
            service.activate(QSystemTrayIcon.Trigger)
            service.activate(QSystemTrayIcon.DoubleClick)
            self.assertFalse(service.click_timer.isActive())
            self.assertTrue(panel.isVisible())
            self.assertFalse(panel.actions[1].isEnabled())
            panel.close()
            first = sample('blue')
            with patch.object(QApplication, 'screenAt', return_value=None) as at, \
                    patch.object(service.notice, 'notify', wraps=service.notice.notify) as notify:
                service.captured(first)
                at.assert_not_called()
                notify.assert_called_once_with(app.primaryScreen(), True)
            self.assertTrue(service.notice.isVisible())
            service.notice.click()
            self.assertTrue(panel.isVisible())
            self.assertIs(panel.current, first)
            panel.mode.setCurrentIndex(2)
            panel.new.click()
            self.assertFalse(panel.isVisible())
            QTest.qWait(400)
            self.assertFalse(panel.isVisible())
            self.assertTrue(service.pending)
            service.picker.finished.emit(sample('green'), '')
            self.assertTrue(panel.isVisible())
            self.assertEqual(panel.current.pixelColor(0, 0), QColor('green'))
            self.assertFalse(service.notice.isVisible())
            panel.items.setCurrentRow(1)
            panel.actions[0].click()
            clipboard.return_value.setImage.assert_called_with(first)
            self.assertEqual(len(service.history), 2)
            service.history.clear()
            service.limit = 0
            service.update_panel()
            self.assertIsNone(panel.current)
            panel.close()
            service.tray.hide()

    def test_inline_history(self):
        from unittest.mock import patch
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.QApplication.clipboard') as clipboard:
            service = NiceShot(app)
            service.limit = 3
            first, second = sample('white'), sample('green')
            service.copy(first)
            service.copy(second)
            service.show_panel()
            panel = service.panel
            panel.activateWindow()
            QTest.qWait(60)
            panel.items.setCurrentRow(1)
            panel.modes.buttons()[2].click()
            canvas = panel.canvas
            QTest.mouseClick(canvas, Qt.LeftButton, pos=canvas.rect().center())
            canvas.caption.setText('文字AB')
            QTest.keyClick(canvas.caption, Qt.Key_Backspace)
            self.assertEqual(canvas.caption.text(), '文字A')
            self.assertEqual(len(service.history), 2)
            QTest.keyClick(canvas.caption, Qt.Key_Return)
            edited = canvas.image
            self.assertNotEqual(edited, first)
            self.assertEqual(len(canvas.undo_stack), 1)
            panel.items.setCurrentRow(0)
            panel.items.setCurrentRow(1)
            self.assertEqual(canvas.image, edited)
            panel.back.click()
            self.assertEqual(canvas.image, first)
            panel.forward.click()
            self.assertEqual(canvas.image, edited)
            panel.actions[0].click()
            clipboard.return_value.setImage.assert_called_with(edited)
            self.assertEqual(service.ordered()[0], edited)
            panel.items.setFocus()
            QTest.keyClick(panel.items, Qt.Key_Delete)
            self.assertEqual(len(service.history), 1)
            self.assertIs(panel.current, second)
            self.assertFalse(panel.drafts)
            QTest.keyClick(panel.items, Qt.Key_Backspace)
            self.assertFalse(service.history)
            self.assertTrue(panel.empty.isVisible())
            panel.close()
            service.tray.hide()

    def test_save_button(self):
        from PySide6.QtWidgets import QFileDialog
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
                patch('niceshot.main.QApplication.clipboard'):
            service = NiceShot(app)
            service.limit = 2
            service.copy(sample('red'))
            service.show_panel()
            panel = service.panel

            def choose_file(dialog):
                dialog.setOption(QFileDialog.DontUseNativeDialog)
                dialog.setDirectory(tmp)
                dialog.selectNameFilter(fmt)
                dialog.filterSelected.emit(fmt)
                dialog.selectFile('edited')
                QTimer.singleShot(30, dialog.accept)
                QTimer.singleShot(1500, dialog.reject)
                return original_exec(dialog)

            original_exec = QFileDialog.exec
            for fmt, suffix, expected in [('PNG (*.png)', 'png', 'PNG'), ('JPEG (*.jpg)', 'jpg', 'JPEG')]:
                with patch.object(QFileDialog, 'exec', choose_file):
                    panel.actions[1].click()
                path = Path(tmp) / ('edited.' + suffix)
                with Image.open(path) as image:
                    self.assertEqual(image.format, expected)
                    self.assertEqual(image.size, (400, 200))
                self.assertIn(path.name, panel.saved.text())
            with patch.object(QFileDialog, 'exec', return_value=0):
                panel.actions[1].click()
            self.assertEqual(len(list(Path(tmp).iterdir())), 2)
            panel.close()
            service.tray.hide()

    def test_tool_controls(self):
        from niceshot.ui.panel import Panel
        panel = Panel()
        panel.refresh([('12:00:00', sample('white'))], 10)
        panel.modes.buttons()[1].click()
        panel.slider.setValue(12)
        self.assertEqual(panel.canvas.thickness, 12)
        self.assertEqual(panel.size_box.value(), 12)
        panel.modes.buttons()[2].click()
        panel.size_box.setValue(180)
        self.assertEqual(panel.canvas.text_size, 180)
        self.assertEqual(panel.slider.value(), 180)
        panel.modes.buttons()[1].click()
        self.assertEqual(panel.slider.value(), 12)
        panel.modes.buttons()[0].click()
        self.assertTrue(panel.slider.isHidden())

    def test_timer(self):
        from unittest.mock import patch
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.QApplication.clipboard'), \
                patch('niceshot.main.check_permission'), patch('niceshot.main.WindowPicker.start') as grab:
            service = NiceShot(app)
            service.show_panel()
            panel = service.panel
            panel.delay.setCurrentIndex(1)
            panel.mode.setCurrentIndex(2)
            panel.new.click()
            self.assertEqual(service.remaining, 3)
            self.assertTrue(service.countdown.isVisible())
            service.countdown.click()
            self.assertTrue(panel.isVisible())
            self.assertFalse(service.timer.isActive())
            panel.new.click()
            for _ in range(3):
                grab.assert_not_called()
                service.tick()
            self.assertFalse(service.countdown.isVisible())
            QTest.qWait(300)
            grab.assert_called_once()
            self.assertTrue(service.pending)
            service.picker.finished.emit(None, '')
            self.assertFalse(service.history)
            self.assertTrue(panel.isVisible())
            panel.close()
            service.tray.hide()

    def test_series(self):
        from unittest.mock import patch
        from PySide6.QtGui import QScreen, QPixmap
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.QApplication.clipboard'), \
                patch('niceshot.main.check_permission'), patch.object(QScreen, 'grabWindow') as grab:
            service = NiceShot(app)
            service.notifications = False
            service.limit = 3
            screen = app.primaryScreen()
            frame = sample('red', 400, 200)
            area = QRect(14, 50, 100, 60)
            service.start_series(frame.copy(area), area, screen, frame.size(), 0, 0)
            frame.fill(QColor('blue'))
            frame.setPixelColor(area.topLeft(), QColor('yellow'))
            grab.return_value = QPixmap.fromImage(frame)
            service.next_shot.click()
            QTest.qWait(240)
            result = service.history[0][1]
            self.assertEqual(result.size(), area.size())
            self.assertEqual(result.pixelColor(0, 0), QColor('yellow'))
            self.assertEqual(service.shots, 2)
            service.settle.start()
            service.status.click()
            QTest.qWait(200)
            grab.assert_called_once()
            self.assertIsNone(service.region)
            panel = service.panel
            self.assertTrue(panel.isVisible())
            self.assertEqual(panel.items.currentRow(), 0)
            panel.series.setChecked(True)
            panel.interval.setCurrentIndex(1)
            self.assertEqual(panel.shot_count.maximum(), 3)
            panel.new.click()
            QTest.qWait(380)
            canvas = service.overlay
            self.assertIsNotNone(canvas)
            QTest.mousePress(canvas, Qt.LeftButton, pos=QPoint(40, 60))
            QTest.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(160, 180))
            QTest.qWait(100)
            self.assertFalse(panel.isVisible())
            self.assertEqual(service.shots, 1)
            self.assertTrue(service.period.isActive())
            QTest.qWait(2300)
            self.assertEqual(service.shots, 3)
            self.assertTrue(panel.isVisible())
            self.assertEqual(panel.items.currentRow(), 0)
            panel.close()
            self.assertIsNone(service.region)
            self.assertFalse(service.period.isActive())
            self.assertEqual(len(service.history), 3)
            self.assertTrue(all(im.size() == service.history[0][1].size() for _, im in service.history))
            service.tray.hide()

    def test_independent_series_controls(self):
        from niceshot.platform.native import KEYS
        from niceshot.ui.panel import Panel
        self.assertEqual(len(KEYS), 4)
        panel = Panel()
        panel.refresh([], 10)
        self.assertEqual(panel.mode.count(), 3)
        self.assertEqual(panel.interval.currentData(), 1)
        self.assertEqual([panel.interval.itemData(i) for i in range(panel.interval.count())],
                         [0, 1, 3, 5, 10, 30, 60])
        requests = []
        panel.capture.connect(lambda *args: requests.append(args))
        for mode in range(3):
            panel.mode.setCurrentIndex(mode)
            for enabled, index, seconds in [(False, 1, -1), (True, 0, 0), (True, 1, 1)]:
                panel.series.setChecked(enabled)
                panel.interval.setCurrentIndex(index)
                panel.new.click()
                self.assertEqual(requests[-1], (mode, 0, seconds, 10))
        panel.close()

    def test_series_screen_and_window(self):
        from unittest.mock import Mock, patch
        from PySide6.QtGui import QScreen, QPixmap
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.QApplication.clipboard'), \
                patch('niceshot.main.check_permission'), patch.object(QScreen, 'grabWindow') as grab, \
                patch('niceshot.main.QMessageBox.warning') as warning:
            service = NiceShot(app)
            service.notifications = False
            service.limit = 5
            frame = sample('red')
            grab.return_value = QPixmap.fromImage(frame)
            service.series_options = (1, 2)
            service.take_shot(1)
            self.assertEqual(service.region[-1], frame.rect())
            service.grab_region()
            self.assertEqual(service.shots, 2)
            self.assertIsNone(service.region)
            service.picker = Mock()
            target = service.picker.target
            target.grab.side_effect = [sample('blue'), RuntimeError('closed')]
            service.series_options = (0, 0)
            service.window_finished(frame, '')
            service.next_shot.click()
            self.assertEqual(service.history[0][1].pixelColor(0, 0), QColor('blue'))
            service.next_shot.click()
            warning.assert_called_once()
            self.assertIsNone(service.window_target)
            self.assertIsNone(service.region)
            self.assertTrue(service.next_shot.isHidden())
            self.assertEqual(grab.call_count, 2)
            service.tray.hide()

    def test_window_choice(self):
        from niceshot.capture.picker import WindowLayer
        screen = app.primaryScreen()
        area = screen.geometry()
        layer = WindowLayer(screen, [(24, area), (17, area)])
        chosen = []
        layer.chosen.connect(chosen.append)
        QTest.mouseClick(layer, Qt.LeftButton, pos=QPoint(20, 30))
        QTest.keyClick(layer, Qt.Key_Escape)
        self.assertEqual(chosen, [24, None])
        layer.close()

    @unittest.skipUnless(app.platformName() == 'cocoa', 'Requires native macOS events')
    def test_finder_reopen(self):
        import os
        from unittest.mock import patch
        from AppKit import NSAppleEventDescriptor as Descriptor
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}):
            service = NiceShot(app)
            QTimer.singleShot(0, service.install_reopen)
            QTest.qWait(150)
            self.assertFalse(service.panel.isVisible())
            target = Descriptor.descriptorWithProcessIdentifier_(os.getpid())
            event = Descriptor.appleEventWithEventClass_eventID_targetDescriptor_returnID_transactionID_(
                0x61657674, 0x72617070, target, -1, 0)
            event.sendEventWithOptions_timeout_error_(1, 2, None)
            QTest.qWait(250)
            self.assertTrue(service.panel.isVisible())
            service.panel.close()
            service.tray.hide()

    def test_mac_switcher(self):
        from unittest.mock import patch
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.MAC', True), \
                patch('niceshot.main.set_switcher_visible') as switcher:
            service = NiceShot(app)
            service.requested.emit(3)
            app.processEvents()
            self.assertTrue(service.panel.isVisible())
            self.assertFalse(service.tray.icon().isMask())
            self.assertFalse(service.tray.icon().pixmap(16, 16).isNull())
            self.assertFalse(service.panel.windowIcon().pixmap(64, 64).isNull())
            switcher.assert_called_with(True)
            service.panel.showMinimized()
            app.processEvents()
            service.sync_switcher()
            switcher.assert_called_with(True)
            service.show_panel()
            service.panel.close()
            QTest.qWait(20)
            switcher.assert_called_with(False)
            service.show_panel()
            service.restore_panel = True
            service.panel.hide()
            service.sync_switcher()
            switcher.assert_called_with(True)
            service.finish_capture()
            service.panel.close()
            QTest.qWait(20)
            switcher.assert_called_with(False)
            service.tray.hide()

    def test_menu(self):
        from unittest.mock import patch
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.QApplication.clipboard'):
            service = NiceShot(app)
            service.limit = 2
            for color in ['red', 'blue', 'white']:
                service.copy(sample(color))
            service.populate()
            self.assertFalse(any(a.menu() or '保存' in a.text() or a.text().startswith('履歴   ')
                                 for a in service.menu.actions()))
            self.assertEqual(len(service.history), 2)
            self.assertEqual(service.ordered()[0].pixelColor(0, 0), QColor('blue'))
            service.tray.hide()

    def test_save_all(self):
        from unittest.mock import patch
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), patch('niceshot.main.QApplication.clipboard'):
            service = NiceShot(app)
            service.limit = 2
            service.show_panel()
            panel = service.panel
            self.assertFalse(panel.batch_button.isEnabled())
            service.copy(sample('red'))
            self.assertTrue(panel.batch_button.isEnabled())
            self.assertFalse(panel.gif_action.isEnabled())
            service.copy(sample('blue'))
            with patch.object(service, 'save') as save:
                panel.batch_button.click()
                panel.gif_action.trigger()
                self.assertEqual([c.args[1] for c in save.call_args_list], ['batch', 'gif'])
                for call in save.call_args_list:
                    self.assertEqual([im.pixelColor(0, 0) for im in call.args[0]], [QColor('red'), QColor('blue')])
            panel.close()
            service.tray.hide()


if __name__ == '__main__':
    unittest.main()

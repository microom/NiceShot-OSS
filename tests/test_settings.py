import tempfile
import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSettings, Qt
from PySide6.QtGui import QImage, QPixmap, QScreen
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox

from niceshot import COPYRIGHT, SOURCE_URL, __version__
from niceshot.i18n import set_language
from niceshot.main import NiceShot
from niceshot.platform.native import MAC
from niceshot.ui.settings import SettingsDialog

app = QApplication.instance() or QApplication([])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        # Accepting the settings dialog can switch to the host's language.
        self.addCleanup(set_language, 'ja')
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.settings = QSettings(tmp.name + '/settings.ini', QSettings.IniFormat)
        self.keys = Mock()
        self.keys.update_extras.side_effect = lambda states: ['オフ'] * len(states)
        self.dialog = SettingsDialog(None, self.settings, self.keys, 10, True, 4, False)
        # The capture test parents this dialog to the editor. Dispose it before Qt shutdown.
        self.addCleanup(app.sendPostedEvents, self.dialog, QEvent.DeferredDelete)
        self.addCleanup(self.dialog.deleteLater)
        self.addCleanup(self.dialog.close)

    def test_about_versions(self):
        for package, expected, detail in [
            (None, __version__, None),
            (('0.3.0.7', True), '0.3.0', 'Microsoft Store 版 (0.3.0.7)'),
            (('2.10.3.0', False), '2.10.3', 'MSIX (2.10.3.0)'),
        ]:
            with self.subTest(package=package), patch('niceshot.ui.settings.current_package', return_value=package):
                page = self.dialog.about_page()
                self.assertEqual(page.findChild(QLabel, 'version').text(), f'Version {expected}')
                label = page.findChild(QLabel, 'package')
                self.assertEqual(label.text() if label else None, detail)
                page.deleteLater()

    def test_tabs(self):
        d = self.dialog
        self.assertEqual([d.tabs.tabText(i) for i in range(d.tabs.count())],
                         ['一般', 'ショートカット', 'ライセンス', 'About'])
        links = [label.text() for label in d.tabs.widget(3).findChildren(QLabel)
                 if label.openExternalLinks()]
        self.assertEqual(len(links), 1)
        self.assertIn(f'href="{SOURCE_URL}"', links[0])
        self.assertEqual(SOURCE_URL.split('/')[4], 'NiceShot-OSS')
        self.keys.update_extras.assert_not_called()
        d.tabs.setCurrentIndex(1)
        self.keys.update_extras.assert_called_once()
        d.tabs.setCurrentIndex(2)
        self.assertEqual(d.components.count(), len(d.entries))
        self.assertIn('NiceShot', d.components.currentText())
        self.assertIn('GPL-3.0-only', d.components.currentText())
        self.assertIn(__version__, d.license_info.text())
        self.assertIn(COPYRIGHT, d.license_text.toPlainText())
        self.assertIn('GNU GENERAL PUBLIC LICENSE', d.license_text.toPlainText())
        d.components.setCurrentIndex(1)
        self.assertIn('GNU LESSER GENERAL PUBLIC LICENSE', d.license_text.toPlainText())
        for index in range(d.components.count()):
            d.components.setCurrentIndex(index)
            self.assertGreater(len(d.license_text.toPlainText()), 500)
            self.assertIn('https://', d.source.text())

    def test_notice_list(self):
        d = self.dialog
        self.assertFalse(hasattr(d, 'notice_search'))
        text = '\n'.join(entry[-1] for entry in d.entries)
        for credit in ('University of Cambridge', 'HarfBuzz', 'Independent JPEG Group',
                       'public_suffix_list.dat', 'Stefan Krah', 'pyside-setup-everywhere-src'):
            self.assertIn(credit, text)

    @unittest.skipIf(MAC, 'Windows shortcut controls')
    def test_shortcut_actions_follow_registration(self):
        pane = self.dialog.shortcuts
        pane.packaged = False
        with patch('niceshot.platform.screenclip.registration', return_value=False) as registered, \
                patch('niceshot.platform.screenclip.is_default', return_value=False) as selected:
            self.dialog.tabs.setCurrentWidget(pane)
            self.assertTrue(pane.system.isHidden())
            self.assertTrue(pane.defaults.isHidden())
            self.assertEqual(pane.candidate.text(), '候補に追加')

            self.keys.update_extras.side_effect = lambda _: ['登録できません']
            pane.checks[0].click()
            self.assertFalse(pane.help.isHidden())
            self.assertFalse(pane.system.isHidden())
            self.assertFalse(pane.retry.isHidden())

            registered.return_value = True
            self.keys.update_extras.side_effect = lambda _: ['登録済み']
            pane.retry.click()
            self.assertTrue(pane.help.isHidden())
            self.assertTrue(pane.retry.isHidden())
            self.assertEqual(pane.checks[0].text(), '登録を解除')
            self.assertFalse(pane.defaults.isHidden())
            self.assertEqual(pane.candidate.text(), '登録を解除')

            selected.return_value = True
            pane.refresh()
            self.assertTrue(pane.candidate.isHidden())
            self.assertIn('Snipping Tool', pane.clip_help.text())
            self.assertEqual(pane.defaults.text(), '既定を変更')

    @unittest.skipIf(MAC, 'Windows settings')
    def test_store_settings_links(self):
        pane = self.dialog.shortcuts
        pane.packaged = True
        with patch('niceshot.platform.screenclip.app_id', return_value='Family!App'), \
                patch('niceshot.platform.screenclip.registration', return_value=True), \
                patch('niceshot.platform.screenclip.package_is_default', return_value=True), \
                patch('niceshot.ui.shortcuts.QDesktopServices.openUrl') as launch:
            pane.refresh_clip()
            self.assertTrue(pane.candidate.isHidden())
            self.assertIn('重複', pane.clip_help.text())
            pane.defaults.click()
            self.assertEqual(bytes(launch.call_args.args[0].toEncoded()),
                             b'ms-settings:defaultapps?registeredAUMID=Family%21App')
            self.dialog.open_startup()
            self.assertEqual(launch.call_args.args[0].toString(), 'ms-settings:startupapps')

    def test_appearance_preview_and_persistence(self):
        from niceshot.ui.controls import DARK, LIGHT
        d = self.dialog
        self.assertEqual(d.appearance.currentData(), 'system')
        for mode, colors in [('light', LIGHT), ('dark', DARK)]:
            d.appearance.setCurrentIndex(d.appearance.findData(mode))
            self.assertEqual(d.palette().window().color().name(), colors['surface'])
            self.assertFalse(self.settings.contains('appearance'))
        d.accept()
        self.assertEqual(self.settings.value('appearance'), 'dark')
        other = SettingsDialog(None, self.settings, self.keys, 10, True, 4, False)
        self.addCleanup(other.close)
        self.assertEqual(other.appearance.currentData(), 'dark')
        other.appearance.setCurrentIndex(0)
        other.reject()
        self.assertEqual(self.settings.value('appearance'), 'dark')

    def test_follow_system_preserves_rendered_image(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QImage
        from niceshot.ui.controls import DARK, LIGHT
        from niceshot.ui.panel import Panel
        from niceshot.ui.annotations import Mark
        panel = Panel(self.settings)
        self.addCleanup(panel.close)
        image = QImage(200, 120, QImage.Format_ARGB32)
        image.fill(Qt.white)
        panel.refresh([('test', image)], 10)
        c = panel.canvas
        c.commit(image, (Mark.badge(QPoint(90, 60), 3, 80, c.color),))
        before = panel.output_image().copy()
        with patch('niceshot.ui.controls.QGuiApplication') as gui:
            for scheme, colors in [(Qt.ColorScheme.Dark, DARK), (Qt.ColorScheme.Light, LIGHT)]:
                gui.styleHints.return_value.colorScheme.return_value = scheme
                panel.apply_appearance()
                self.assertEqual(c.background.name(), colors['canvas'])
                self.assertEqual(panel.output_image(), before)
                self.assertEqual(len(c.undo_stack), 1)

    def test_declining_history_reduction(self):
        d = self.dialog
        d.limit.setValue(2)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.No):
            d.accept()
            self.assertFalse(d.result())
        d.limit.setValue(4)
        d.accept()
        self.assertTrue(d.result())

    def capture_service(self):
        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
                patch('niceshot.main.QSettings', return_value=self.settings):
            service = NiceShot(app)
        self.addCleanup(service.tray.hide)
        self.addCleanup(service.panel.close)
        service.notifications = False
        return service

    def test_manual_reopen_with_existing_preferences(self):
        self.settings.setValue('startup/initialized', True)
        service = self.capture_service()
        service.reopen()
        self.assertTrue(service.panel.isVisible())
        service.panel.close()
        service.reopen_requested.emit()
        app.processEvents()
        self.assertTrue(service.panel.isVisible())
        service.panel.showMinimized()
        with patch.object(service.panel, 'refresh') as refresh:
            service.reopen()
            self.assertFalse(service.panel.isMinimized())
            refresh.assert_not_called()

    def test_reopen_keeps_selected_history_item(self):
        service = self.capture_service()
        image = QImage(12, 8, QImage.Format_ARGB32)
        with patch.object(QApplication, 'clipboard'), patch('niceshot.main.play_capture_sound'):
            for color in (Qt.red, Qt.green):
                image.fill(color)
                service.copy(image.copy())
        service.reopen()
        service.panel.items.setCurrentRow(1)
        selected = service.panel.current
        self.assertIsNotNone(selected)
        service.panel.close()
        service.reopen()
        self.assertEqual(len(service.history), 2)
        self.assertEqual(service.panel.items.currentRow(), 1)
        self.assertIs(service.panel.current, selected)

    def test_reopen_preserves_modal_and_capture(self):
        service = self.capture_service()
        with patch.object(QApplication, 'activeModalWidget', return_value=self.dialog), \
                patch.object(service, 'bring_forward') as activate:
            service.reopen()
            activate.assert_called_once_with(self.dialog)
        service.pending = True
        service.reopen()
        self.assertFalse(service.panel.isVisible())
        service.pending = False

    def test_capture_sound_is_independent_of_notifications(self):
        service = self.capture_service()
        image = QImage(8, 8, QImage.Format_ARGB32)
        image.fill(Qt.white)
        with patch('niceshot.main.play_capture_sound') as beep, patch.object(QApplication, 'clipboard'), \
                patch.object(QMessageBox, 'warning'):
            service.copy(QImage())
            service.copy_to_clipboard(image)
            beep.assert_not_called()
            self.assertTrue(self.dialog.sound.isChecked())
            service.copy(image)
            beep.assert_called_once()
            self.dialog.sound.setChecked(False)
            self.dialog.accept()
            self.assertFalse(self.settings.value('captureSound', True, type=bool))
            service.copy(image)
            beep.assert_called_once()
            self.dialog.sound.setChecked(True)
            self.dialog.accept()
            service.copy(image)
            self.assertEqual(beep.call_count, 2)

    def test_show_after_capture(self):
        service = self.capture_service()
        service.notifications = True
        option = self.dialog.show_after_capture
        self.assertFalse(option.isChecked())
        self.dialog.limit.setValue(0)
        self.assertFalse(option.isEnabled())
        self.dialog.limit.setValue(10)
        self.assertTrue(option.isEnabled())
        option.setChecked(True)
        self.dialog.accept()
        self.assertTrue(self.settings.value('showAfterCapture', False, type=bool))
        frame = QImage(50, 30, QImage.Format_ARGB32)
        frame.fill(Qt.blue)
        with patch.object(QApplication, 'clipboard') as clipboard, \
                patch('niceshot.main.play_capture_sound') as sound, \
                patch('niceshot.main.check_permission'), patch('niceshot.main.snapshot', return_value=frame), \
                patch.object(service.notice, 'notify') as notify, patch.object(QMessageBox, 'warning'):
            service.captured(QImage())
            service.finish_capture()
            self.assertFalse(service.panel.isVisible())
            service.pending = True
            service.take_shot(1)
            self.assertTrue(service.panel.isVisible())
            self.assertIs(service.panel.current, frame)
            clipboard.return_value.setImage.assert_called_once_with(frame)
            sound.assert_called_once()
            notify.assert_not_called()
            service.panel.close()
            service.set_limit(0)
            service.take_shot(1)
            self.assertFalse(service.panel.isVisible())
            notify.assert_called_once()

    def test_region_capture_during_comparison(self):
        service = self.capture_service()
        self.settings.setValue('showAfterCapture', True)
        self.settings.setValue('captureSound', False)
        for color in (Qt.red, Qt.green):
            item = QImage(400, 200, QImage.Format_ARGB32)
            item.fill(color)
            service.add_history(item)
        service.show_panel()
        service.panel.compare.click()
        app.processEvents()
        dialog = app.activeModalWidget()
        dialog.swap.click()
        view = dialog.view
        view.zoom = 2.
        view.move_view(QPointF(.1, -.1))
        sources = view.images
        screen = app.primaryScreen()
        with patch('niceshot.main.check_permission'), patch.object(QScreen, 'grabWindow') as grab, \
                patch('niceshot.main.QApplication.clipboard') as clipboard:
            service.dispatch(1)
            service.dispatch(2)
            service.capture(0, seconds=3)
            self.assertFalse(service.pending)
            grab.assert_not_called()
            for button in (dialog.side, dialog.slider):
                button.click()
                view.split = .35
                app.processEvents()
                frame = view.grab().scaled(screen.size())
                frame.setDevicePixelRatio(1)
                grab.return_value = frame
                before = len(service.history)
                service.requested.emit(0)
                QTest.qWait(60)
                self.assertIs(service.overlay.parentWidget(), dialog)
                self.assertTrue(dialog.isVisible())
                self.assertTrue(service.panel.isVisible())
                QTest.keyClick(service.overlay, Qt.Key_Escape)
                QTest.qWait(40)
                self.assertIsNone(service.overlay)
                self.assertEqual(len(service.history), before)
                clipboard.return_value.setImage.assert_not_called()
                service.dispatch(0)
                QTest.qWait(40)
                area = QRect(screen.size().width()//4, screen.size().height()//4,
                             screen.size().width()//2, screen.size().height()//2)
                QTest.mousePress(service.overlay, Qt.LeftButton, pos=area.topLeft())
                QTest.mouseRelease(service.overlay, Qt.LeftButton, pos=area.bottomRight())
                QTest.qWait(40)
                self.assertIsNone(service.overlay)
                self.assertIs(app.activeModalWidget(), dialog)
                self.assertEqual(len(service.history), before + 1)
                expected = frame.toImage().copy(area)
                self.assertEqual(service.history[0][1], expected)
                clipboard.return_value.setImage.assert_called_once_with(expected)
                clipboard.reset_mock()
                self.assertEqual(view.images, sources)
                self.assertEqual(dialog.indices, (1, 0))
                self.assertEqual(view.wipe, button is dialog.slider)
                self.assertEqual((view.split, view.zoom, view.offset), (.35, 2., QPointF(.1, -.1)))
            service.dispatch(0)
            dialog.reject()
            QTest.qWait(50)
            self.assertFalse(service.pending)
            self.assertIsNone(service.overlay)
            self.assertIs(service.panel.current, service.history[0][1])

    def test_capture_while_editing_settings(self):
        service = self.capture_service()
        self.settings.setValue('showAfterCapture', True)
        service.show_panel()
        dialog = self.dialog
        dialog.setParent(service.panel, dialog.windowFlags())
        dialog.setModal(True)
        dialog.show()
        dialog.limit.setValue(14)
        dialog.tabs.setCurrentIndex(1)
        frame = QPixmap(app.primaryScreen().size())
        frame.fill(Qt.blue)
        with patch('niceshot.main.check_permission'), patch.object(QScreen, 'grabWindow', return_value=frame), \
                patch('niceshot.main.QApplication.clipboard') as clipboard:
            service.requested.emit(0)
            QTest.qWait(60)
            overlay = service.overlay
            self.assertIs(overlay.parentWidget(), dialog)
            self.assertTrue(overlay.isWindow())
            self.assertTrue(service.panel.isVisible())
            QTest.keyClick(overlay, Qt.Key_Escape)
            QTest.qWait(40)
            self.assertIsNone(service.overlay)
            clipboard.return_value.setImage.assert_not_called()
            service.dispatch(0)
            QTest.qWait(40)
            QTest.mousePress(service.overlay, Qt.LeftButton, pos=QPoint(24, 24))
            QTest.mouseRelease(service.overlay, Qt.LeftButton, pos=QPoint(180, 140))
            QTest.qWait(40)
            self.assertEqual(len(service.history), 1)
            service.dispatch(1)
            QTest.qWait(40)
            self.assertEqual(clipboard.return_value.setImage.call_count, 2)
            self.assertIs(app.activeModalWidget(), dialog)
            self.assertEqual(dialog.tabs.currentIndex(), 1)
            self.assertEqual(dialog.limit.value(), 14)
            self.assertEqual(service.limit, 10)
            self.assertFalse(self.settings.contains('limit'))

            other = QDialog(dialog)
            other.setModal(True)
            other.show()
            service.dispatch(0)
            self.assertFalse(service.pending)
            other.close()

    @unittest.skipIf(MAC, 'Windows window picker')
    def test_pick_settings_from_tray(self):
        service = self.capture_service()
        self.dialog.setModal(True)
        self.dialog.show()
        handle = int(self.dialog.winId())
        with patch('niceshot.main.check_permission'), \
                patch('niceshot.capture.picker.windows_in_order', return_value=[
                    (handle, app.primaryScreen().geometry())]) as windows:
            service.dispatch(2)
            QTest.qWait(300)
            windows.assert_called_once_with(handle)
            layer = service.picker.layers[0]
            self.assertIs(layer.parentWidget(), self.dialog)
            QTest.keyClick(layer, Qt.Key_Escape)
            self.assertIsNone(service.picker)
            self.assertTrue(self.dialog.isVisible())
            self.assertFalse(service.panel.isVisible())

    def test_gear_and_general_preferences(self):
        def edit(dialog):
            dialog.limit.setValue(14)
            dialog.notify.setChecked(False)
            dialog.accept()
            return dialog.result()

        with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
                patch('niceshot.main.QSettings', return_value=self.settings), \
                patch.object(SettingsDialog, 'exec', edit):
            service = NiceShot(app)
            self.addCleanup(service.tray.hide)
            self.addCleanup(service.panel.close)
            service.panel.settings_button.click()
            self.assertEqual(service.limit, 14)
            self.assertFalse(service.notifications)
            self.assertEqual(self.settings.value('limit', type=int), 14)
            self.assertFalse(self.settings.value('notifications', type=bool))

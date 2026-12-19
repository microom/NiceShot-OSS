import ast
from pathlib import Path
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from niceshot.english import MESSAGES
from niceshot.i18n import resolve_language, set_language, tr
from niceshot.main import NiceShot
from niceshot.ui.settings import SettingsDialog

app = QApplication.instance() or QApplication([])


class LanguageTests(unittest.TestCase):
    def setUp(self):
        set_language('ja')
        self.addCleanup(set_language, 'ja')

    def test_language_selection(self):
        self.assertEqual(resolve_language('system', ['ja-JP', 'en']), 'ja')
        for languages in (['en-GB'], ['fr-FR', 'ja'], []):
            self.assertEqual(resolve_language('system', languages), 'en')
        self.assertEqual(resolve_language('en', ['ja']), 'en')
        self.assertEqual(resolve_language('ja', ['en']), 'ja')
        set_language('en')
        self.assertEqual(tr('保存しました   {name}', name='{1}.png'), 'Saved   {1}.png')

    def test_catalog(self):
        def fields(text):
            return sorted(k for _, k, _, _ in Formatter().parse(text) if k)
        for source, translation in MESSAGES.items():
            self.assertEqual(fields(source), fields(translation), source)
        root = Path(__file__).resolve().parents[1] / 'src/niceshot'
        for path in root.rglob('*.py'):
            for call in ast.walk(ast.parse(path.read_bytes())):
                if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                        and call.func.id == 'tr' and isinstance(call.args[0], ast.Constant)):
                    source = call.args[0].value
                    self.assertIn(source, MESSAGES)
                    self.assertEqual(fields(source), sorted(k.arg for k in call.keywords), source)

    def test_switch_live_and_keep_editor(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = QSettings(tmp.name + '/app.ini', QSettings.IniFormat)
        with patch('niceshot.main.QSettings', return_value=settings), \
                patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
                patch('niceshot.main.QSystemTrayIcon.show'):
            service = NiceShot(app)
        panel = service.panel
        self.addCleanup(panel.close)
        image = QImage(100, 100, QImage.Format_ARGB32)
        image.fill(0xff334455)
        service.history = [('12:00', image), ('11:00', image.copy())]
        panel.refresh(service.history, 10, 1)
        panel.mode.setCurrentIndex(2)
        panel.interval.setCurrentIndex(2)
        panel.series.setChecked(True)
        panel.set_mode('text')
        canvas = panel.canvas
        undo = canvas.undo_stack

        def change(dialog):
            self.assertEqual(dialog.language.currentData(), 'system')
            dialog.language.setCurrentIndex(dialog.language.findData('en'))
            dialog.accept()
            return dialog.result()

        with patch.object(SettingsDialog, 'exec', change):
            service.open_settings()
        self.assertEqual(settings.value('language'), 'en')
        self.assertEqual(panel.mode.currentText(), 'Window')
        self.assertEqual(panel.interval.currentText(), 'Every 3 s')
        self.assertTrue(panel.series.isChecked())
        self.assertEqual(panel.items.currentRow(), 1)
        self.assertIs(panel.current, service.history[1][1])
        self.assertIs(panel.canvas.undo_stack, undo)
        self.assertEqual(canvas.mode, 'text')
        self.assertIn('Click to type', panel.hint.text())
        self.assertIn('Settings…', [item.text() for item in service.menu.actions()])
        dialog = SettingsDialog(None, settings, service.keys, 10, True, 2, False)
        self.assertEqual(dialog.tabs.tabText(0), 'General')
        self.assertEqual(dialog.language.currentData(), 'en')
        dialog.language.setCurrentIndex(dialog.language.findData('ja'))
        dialog.reject()
        self.assertEqual(settings.value('language'), 'en')
        set_language('ja')
        panel.retranslate()
        self.assertEqual(panel.mode.currentText(), 'ウィンドウ選択')
        self.assertEqual(panel.items.currentRow(), 1)

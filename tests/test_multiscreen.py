"""Run a fresh Qt instance so tests never overlay the user's desktop."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class MultiScreenTests(unittest.TestCase):
    def test_region_selection(self):
        screens = [
            dict(name='left', x=-640, y=0, width=640, height=480, logicalDpi=96),
            dict(name='main', x=0, y=0, width=1024, height=768, logicalDpi=192),
            dict(name='top', x=0, y=-960, width=540, height=960, logicalDpi=96),
            dict(name='right', x=1024, y=0, width=800, height=600, logicalDpi=192),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'screens.json').write_text(json.dumps({'screens': screens}))
            env = dict(os.environ, QT_QPA_PLATFORM='offscreen:configfile=screens.json',
                       PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            result = subprocess.run([sys.executable, str(Path(__file__).resolve())],
                                    env=env, cwd=tmp, timeout=25, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))


def exercise():
    from PySide6.QtCore import QEvent, QPoint, QRect, QSettings, Qt
    from PySide6.QtGui import QCursor, QPixmap, QScreen
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from niceshot.main import NiceShot
    from niceshot.ui.canvas import Canvas

    app = QApplication([])
    screens = app.screens()
    assert len(screens) == 4
    first, second, third, fourth = screens
    assert second.devicePixelRatio() == 2
    captures = []

    def grab(screen, *args):
        assert not any(isinstance(widget, Canvas) and widget.isVisible()
                       for widget in app.topLevelWidgets())
        captures.append(screen)
        pixmap = QPixmap(screen.size() * screen.devicePixelRatio())
        pixmap.fill(Qt.green if screen == second else Qt.red)
        return pixmap

    with patch('niceshot.main.Hotkeys', **{'return_value.failed': []}), \
            patch('niceshot.main.QSystemTrayIcon.show'), patch('niceshot.main.check_permission'), \
            patch('niceshot.main.QSettings', return_value=QSettings('prefs.ini', QSettings.IniFormat)), \
            patch.object(QScreen, 'grabWindow', grab), patch.object(QApplication, 'clipboard'):
        shot = NiceShot(app)
        shot.notifications = False
        QCursor.setPos(-220, 60)
        shot.take_shot(0)
        QTest.qWait(20)
        layers = {screen: view for view, screen in shot.selection.layers.items()}
        a, b = layers[first], layers[second]
        assert captures == screens and shot.overlay is a
        for target in (second, third, fourth, first, second):
            view = layers[target]
            QTest.mouseMove(view, QPoint(42, 40))
            assert shot.overlay is view
            assert [s for s, v in layers.items() if v.dimmed] == [target]
        assert a.grab().toImage().pixelColor(10, 10).red() == 255
        assert b.grab().toImage().pixelColor(10, 10).green() < 200
        assert captures == screens
        QTest.mousePress(b, Qt.LeftButton, pos=QPoint(42, 40))
        QApplication.sendEvent(a, QEvent(QEvent.Enter))
        assert shot.overlay is b
        QTest.mouseRelease(b, Qt.LeftButton, pos=QPoint(-20, 115))
        QTest.qWait(20)
        assert shot.overlay is None and len(shot.history) == 1
        image = shot.history[0][1]
        assert image.size().toTuple() == (85, 151)
        assert image.pixelColor(0, 0).green() == 255

        for cancel in ('escape', 'right', 'disconnect'):
            shot.take_shot(0)
            view = shot.overlay
            if cancel == 'escape':
                QTest.keyClick(view, Qt.Key_Escape)
            elif cancel == 'right':
                QTest.mouseClick(view, Qt.RightButton)
            else:
                app.screenRemoved.emit(third)
            QTest.qWait(20)
            assert shot.selection is None and len(shot.history) == 1
            assert not any(isinstance(w, Canvas) for w in app.topLevelWidgets())

        QCursor.setPos(-220, 60)
        shot.series_options = (0, 2)
        with patch.object(shot, 'start_series') as series:
            shot.take_shot(0)
            b = next(v for v, s in shot.selection.layers.items() if s == second)
            QTest.mousePress(b, Qt.LeftButton, pos=QPoint(10, 20))
            QTest.mouseRelease(b, Qt.LeftButton, pos=QPoint(50, 70))
            QTest.qWait(20)
            series.assert_called_once()
            _, area, target, size, interval, count = series.call_args.args
            assert target is second and size.toTuple() == (1024, 768)
            assert area == QRect(20, 40, 81, 101) and (interval, count) == (0, 2)

        shot.series_options = None
        captures.clear()
        shot.take_shot(1)
        assert len(captures) == 1 and shot.selection is None
        with patch('niceshot.main.QMessageBox.warning') as warning, \
                patch('niceshot.capture.region.snapshot', side_effect=[image, RuntimeError('failure')]), \
                patch.object(shot, 'finish_capture') as finish:
            shot.take_shot(0)
            QTest.qWait(20)
            warning.assert_called_once()
            finish.assert_called_once()
            assert shot.selection is None
        shot.panel.close()


if __name__ == '__main__':
    exercise()

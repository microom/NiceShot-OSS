"""Click-to-capture window selection. No input is forwarded to the chosen app."""
import ctypes as c
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QProcess, QRect, Qt, Signal, QTimer
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPen, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from niceshot.i18n import tr
from niceshot.platform.native import MAC


class WindowPicker(QObject):
    finished = Signal(object, str)
    target = None

    def start(self, dialog=None, *, recording=False):
        self.recording = recording
        if MAC and not recording:
            self.folder = TemporaryDirectory()
            self.path = Path(self.folder.name) / 'shot.png'
            self.process = QProcess(self)
            self.process.finished.connect(self.mac_finished)
            self.process.errorOccurred.connect(self.mac_error)
            self.process.start('/usr/sbin/screencapture', ['-i', '-w', '-W', '-o', '-x', str(self.path)])
        else:
            windows = mac_windows() if MAC else windows_in_order(int(dialog.winId()) if dialog else None)
            if not windows:
                raise RuntimeError(tr('選択できるウィンドウがありません。'))
            self.layers = [WindowLayer(screen, windows, dialog) for screen in QApplication.screens()]
            for layer in self.layers:
                layer.chosen.connect(self.choose)
                layer.show()
                layer.raise_()
            self.layers[0].activateWindow()

    def mac_error(self, error):
        if error == QProcess.FailedToStart:
            self.folder.cleanup()
            self.finished.emit(None, tr('ウィンドウ選択を開始できませんでした。'))

    def mac_finished(self, code, status):
        try:
            image = QImage(str(self.path)) if self.path.exists() else None
            error = ''
            if status == QProcess.CrashExit or (image is not None and image.isNull()):
                error = tr('ウィンドウを撮影できませんでした。')
        finally:
            self.folder.cleanup()
        self.finished.emit(image, error)

    def choose(self, handle):
        if not self.layers:
            return
        for layer in self.layers:
            layer.close()
            layer.deleteLater()
        self.layers = []
        if handle is None:
            self.finished.emit(None, '')
        else:
            if self.recording:
                try:
                    self.target = WindowTarget(handle)
                except Exception as exc:
                    self.finished.emit(None, str(exc))
                else:
                    self.finished.emit(None, '')
            else:
                QTimer.singleShot(120, lambda: self.capture_handle(handle))

    def capture_handle(self, handle):
        try:
            self.target = WindowTarget(handle)
            image = self.target.grab()
        except Exception as exc:
            self.finished.emit(None, tr('ウィンドウを撮影できませんでした。\n{exc}', exc=exc))
        else:
            self.finished.emit(image, '')


def mac_windows():
    import Quartz as q
    info = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID)
    windows = []
    for item in info or ():
        pid = item[q.kCGWindowOwnerPID]
        if pid == os.getpid() or item[q.kCGWindowLayer] != 0:
            continue
        bounds = item[q.kCGWindowBounds]
        rect = QRect(*(round(bounds[k]) for k in ('X', 'Y', 'Width', 'Height')))
        windows.append(((item[q.kCGWindowNumber], pid), rect))
    return windows


class WindowTarget:
    """Retain the selected window and owner. Never fall back to a screen capture."""
    def __init__(self, handle):
        self.handle = handle
        if not MAC:
            self.owner = self.windows_owner()

    def windows_owner(self):
        from ctypes import wintypes as w
        pid = w.DWORD()
        hwnd = w.HWND(self.handle)
        user = c.windll.user32
        thread = user.GetWindowThreadProcessId(hwnd, c.byref(pid))
        if not thread or not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
            raise RuntimeError(tr('対象のウィンドウが閉じられたか、最小化されています。'))
        return pid.value, thread

    def grab(self):
        if MAC:
            if not any(key == self.handle for key, _ in mac_windows()):
                raise RuntimeError(tr('対象のウィンドウが見つかりません。'))
            with TemporaryDirectory() as folder:
                path = Path(folder) / 'shot.png'
                subprocess.run(['/usr/sbin/screencapture', '-x', '-o', '-l', str(self.handle[0]),
                                str(path)], check=True, timeout=5)
                image = QImage(str(path))
        else:
            # Reading a GPU-rendered window DC via BitBlt can return solid black.
            from niceshot.video.desktop import snapshot
            image = snapshot(self)
        if image.isNull():
            raise RuntimeError(tr('対象のウィンドウを取得できません。'))
        return image


def windows_in_order(allowed_hwnd=None):
    from ctypes import wintypes as w
    user = c.windll.user32
    dwm = c.windll.dwmapi
    result = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def collect(value, _):
        hwnd = w.HWND(value)
        if not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd):
            return True
        pid, cloaked = w.DWORD(), w.DWORD()
        user.GetWindowThreadProcessId(hwnd, c.byref(pid))
        dwm.DwmGetWindowAttribute(hwnd, 14, c.byref(cloaked), c.sizeof(cloaked))
        if cloaked.value or (pid.value == os.getpid() and value != allowed_hwnd):
            return True
        name = c.create_unicode_buffer(256)
        user.GetClassNameW(hwnd, name, len(name))
        if name.value in ('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'):
            return True
        rect = w.RECT()
        if dwm.DwmGetWindowAttribute(hwnd, 9, c.byref(rect), c.sizeof(rect)):
            if not user.GetWindowRect(hwnd, c.byref(rect)):
                return True
        if rect.right > rect.left and rect.bottom > rect.top:
            result.append((value, QRect(rect.left, rect.top, rect.right-rect.left, rect.bottom-rect.top)))
        return True

    user.EnumWindows(collect, 0)
    return result


class WindowLayer(QWidget):
    chosen = Signal(object)

    def __init__(self, screen, windows, parent=None):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_TranslucentBackground)
        # Qt on Windows leaves screen origins in physical desktop coordinates.
        origin = screen.geometry().topLeft()
        ratio = 1 if MAC else screen.devicePixelRatio()
        self.windows = [(handle, QRect(round((r.x()-origin.x())/ratio), round((r.y()-origin.y())/ratio),
                                       round(r.width()/ratio), round(r.height()/ratio)))
                        for handle, r in windows]
        self.highlight(self.mapFromGlobal(QCursor.pos()))

    def highlight(self, point):
        self.handle, self.area = next(((h, r) for h, r in self.windows if r.contains(point)),
                                      (None, QRect()))
        self.update()

    def mouseMoveEvent(self, event):
        self.highlight(event.position().toPoint())

    def leaveEvent(self, event):
        self.handle, self.area = None, QRect()
        self.update()

    def mouseReleaseEvent(self, event):
        self.highlight(event.position().toPoint())
        if event.button() == Qt.RightButton:
            self.chosen.emit(None)
        elif event.button() == Qt.LeftButton and self.handle:
            self.chosen.emit(self.handle)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.chosen.emit(None)

    def closeEvent(self, event):
        if event.spontaneous():
            self.chosen.emit(None)
        super().closeEvent(event)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor(32, 99, 223, 28))
            p.setClipRegion(QRegion(self.rect()) - QRegion(self.area))
            p.fillRect(self.rect(), QColor(0, 0, 0, 75))
            p.setClipping(False)
            if self.handle:
                p.setPen(QPen(QColor('#4996ff'), 4))
                p.drawRect(self.area.adjusted(2, 2, -2, -2))

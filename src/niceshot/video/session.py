import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from PySide6.QtCore import QObject, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QPushButton, QMessageBox

from niceshot.i18n import tr
from niceshot.video.border import RecordingBorder, outline, window_area
from niceshot.video.clip import VideoClip
from niceshot.video.editor import TrimDialog
from niceshot.video.backend import create_movie, region, protect_controls, start_window


class Recording(QObject):
    finished = Signal()
    captured = Signal(object)

    def __init__(self, parent):
        super().__init__(parent)
        self.button = QPushButton()
        self.button.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                                   Qt.WindowDoesNotAcceptFocus)
        self.button.setAttribute(Qt.WA_ShowWithoutActivating)
        self.button.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setStyleSheet('QPushButton { color: white; background: #bf2341; border-radius: 10px;'
                                  'padding: 12px 18px; font-weight: bold; }'
                                  'QPushButton:hover { background: #9a1932; }')
        self.button.clicked.connect(self.stop)
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.tick)
        self.movie = self.tmp = self.editor = None
        self.borders = {}
        self.border_disabled = False
        self.fps = 30
        self.started = None
        self.last_phase = None
        self.since = monotonic()
        self.closed = False
        QApplication.instance().aboutToQuit.connect(self.cleanup)

    def start(self, screen, area, pixels, cursor, fps=30, target=None):
        try:
            geometry = screen.geometry()
            if target is None:
                display, rect, width, height = region(screen, area, pixels)
                if sys.platform == 'win32':
                    self.area = QRect(*rect)
                else:
                    self.area = area.translated(geometry.topLeft())
                self.scale = pixels.width() / geometry.width(), pixels.height() / geometry.height()
            self.target = target
            self.screen = screen
            self.geometry = geometry
            self.fps = fps
            self.movie = create_movie(fps)
            self.tmp = TemporaryDirectory(prefix='NiceShot-')
            path = Path(self.tmp.name) / 'Recording.mp4'
            self.button.setText(tr('録画を準備中…'))
            self.button.setEnabled(False)
            self.button.adjustSize()
            bounds = screen.availableGeometry()
            self.button.setFixedWidth(max(178, self.button.sizeHint().width()))
            self.button.move(bounds.right()-self.button.width()-16, bounds.bottom()-self.button.height()-16)
            protect_controls(self.button)
            self.button.show()
            if target is None:
                self.movie.start_display_rect_width_height_cursor_(str(path), display, rect, width, height, cursor)
            else:
                start_window(self.movie, str(path), target, cursor)
            self.timer.start()
        except Exception as exc:
            self.fail(str(exc))

    def clear_borders(self):
        for border in self.borders.values():
            border.hide()
            border.deleteLater()
        self.borders.clear()

    def update_borders(self):
        if self.border_disabled or (self.target is None and self.borders):
            return
        try:
            area = self.area if self.target is None else window_area(self.target)
        except (RuntimeError, OSError):
            self.clear_borders()
            return
        screens = [self.screen] if self.target is None else QApplication.screens()
        for old in self.borders.keys() - set(screens):
            border = self.borders.pop(old)
            border.hide()
            border.deleteLater()
        for screen in screens:
            ratio = screen.devicePixelRatio() if sys.platform == 'win32' else 1
            sx, sy = self.scale if self.target is None else (ratio, ratio)
            rect = outline(area, screen.geometry(), sx, sy)
            border = self.borders.get(screen)
            if rect.isEmpty():
                if border:
                    border.hide()
                continue
            if border is None:
                border = RecordingBorder(screen)
                self.borders[screen] = border
                border.setGeometry(rect)
                try:
                    protect_controls(border)
                except OSError:
                    # Never show an unprotected window over a recording.
                    self.clear_borders()
                    self.border_disabled = True
                    return
            elif border.geometry() != rect:
                border.setGeometry(rect)
            if not border.isVisible():
                border.show()

    def stop(self):
        if self.movie and self.movie.phase() == 'recording':
            self.clear_borders()
            self.movie.stop()
            self.button.setEnabled(False)
            self.button.setText(tr('録画を終了中…'))

    def tick(self):
        phase = self.movie.phase()
        now = monotonic()
        if phase != self.last_phase:
            self.last_phase, self.since = phase, now
        if phase != 'recording':
            self.clear_borders()
        if phase == 'failed':
            self.fail(self.movie.failure())
        elif phase == 'recording':
            if self.started is None:
                self.started = now
                self.button.setEnabled(True)
            if self.screen not in QApplication.screens() or self.screen.geometry() != self.geometry:
                self.stop()
                return
            self.update_borders()
            elapsed = int(now - self.started)
            self.button.setText(tr('■  停止     {time}', time=f'{elapsed//60:02}:{elapsed%60:02}'))
            self.button.adjustSize()
        elif phase == 'ready':
            self.timer.stop()
            self.button.hide()
            if self.tmp and self.parent().limit:
                data = self.movie.poster()
                poster = QImage.fromData(bytes(data)) if data else QImage()
                duration = self.movie.duration()
                clip = VideoClip(self.tmp, poster, duration, 0., duration, fps=self.fps)
                self.tmp = None
                self.captured.emit(clip)
                self.finish()
                return
            settings = getattr(self.parent(), 'settings', None)
            mode = settings.value('appearance', 'system') if settings is not None else 'system'
            self.editor = TrimDialog(self.movie, mode, self.fps)
            self.editor.finished.connect(self.finish)
            self.editor.setWindowModality(Qt.ApplicationModal)
            self.editor.show()
            self.editor.raise_()
            self.editor.activateWindow()
        elif now - self.since > 30:
            self.fail(tr('録画の準備または終了に時間がかかりすぎています。'))

    def fail(self, message):
        self.timer.stop()
        self.clear_borders()
        self.button.hide()
        QMessageBox.warning(None, tr('録画できません'), message)
        self.finish()

    def cleanup(self):
        if self.closed:
            return
        self.closed = True
        self.clear_borders()
        self.timer.stop()
        self.button.hide()
        self.button.deleteLater()
        if self.editor:
            self.editor.controls.timer.stop()
            self.editor.deleteLater()
        if self.movie:
            self.movie.close()
        if self.tmp:
            self.tmp.cleanup()

    def finish(self):
        self.cleanup()
        self.finished.emit()
        self.deleteLater()

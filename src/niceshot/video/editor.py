from datetime import datetime
from time import monotonic
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import Qt, QTimer, Signal, QRectF, QStandardPaths
from PySide6.QtGui import QPainter, QColor, QShortcut, QImage
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

from niceshot.i18n import tr
from niceshot.ui.controls import apply_style, colors
from niceshot.video.backend import attach_player, create_movie


def clock(seconds):
    ticks = round(seconds * 10)
    return f'{ticks // 600:02}:{ticks // 10 % 60:02}.{ticks % 10}'


class Timeline(QWidget):
    seek = Signal(float)
    range_changed = Signal()

    def __init__(self, duration, fps=30):
        super().__init__()
        self.fps = fps
        self.scheme = colors('system')
        self.duration = self.end = duration
        self.start = self.position = 0.
        self.drag = None
        self.setFixedHeight(44)
        self.setMouseTracking(True)
        self.setAccessibleName(tr('両端をドラッグして切り抜き範囲を調整'))

    def x_at(self, t):
        return 12 + t / self.duration * (self.width() - 24)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.scheme['track']))
            p.drawRoundedRect(QRectF(5, 8, self.width()-10, 28), 6, 6)
            a, b = self.x_at(self.start), self.x_at(self.end)
            p.fillRect(QRectF(a, 8, b-a, 28), QColor(self.scheme['focus']))
            for i in range(1, 60):
                h = 10 if i % 5 == 0 else 4
                x = self.x_at(i*self.duration/60)
                tick = self.scheme['selected'] if a <= x <= b else self.scheme['outline']
                p.fillRect(QRectF(x, 22-h/2, 1, h), QColor(tick))
            p.fillRect(QRectF(self.x_at(self.position)-1, 2, 2, 40), QColor(self.scheme['ink']))
            for x in (a-10, b):
                p.setBrush(QColor(self.scheme['accent']))
                p.drawRoundedRect(QRectF(x, 5, 10, 34), 4, 4)
                p.fillRect(QRectF(x+4, 16, 2, 12), QColor(self.scheme['surface']))

    def handle(self, x):
        a, b = self.x_at(self.start), self.x_at(self.end)
        return ('start' if x < (a+b)/2 else 'end') if a-14 <= x <= a+5 or b-5 <= x <= b+14 else 'seek'

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            x = event.position().x()
            self.drag = self.handle(x)
            self.last_seek = None
            self.offset = 0 if self.drag == 'seek' else self.x_at(getattr(self, self.drag)) - x
            self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        x = event.position().x()
        mode = self.drag or self.handle(x)
        self.setCursor(Qt.PointingHandCursor if mode == 'seek' else Qt.SizeHorCursor)
        if not self.drag:
            return
        t = (x + self.offset - 12) * self.duration / (self.width() - 24)
        gap = min(.1, self.duration)
        if mode == 'start':
            self.start = max(0, min(t, self.end - gap))
            t = self.start
        elif mode == 'end':
            self.end = min(self.duration, max(t, self.start + gap))
            t = self.end - min(1/self.fps, gap/2)
        self.position = max(self.start, min(t, self.end))
        if self.position != self.last_seek:
            self.last_seek = self.position
            self.seek.emit(self.position)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.drag:
            self.mouseMoveEvent(event)
            trimmed = self.drag in ('start', 'end')
            self.drag = None
            if trimmed:
                self.range_changed.emit()


class VideoEditor(QWidget):
    frame_ready = Signal(object)
    saved = Signal(object)

    def __init__(self, movie, clip=None, fps=30):
        super().__init__()
        self.clip = clip
        self.movie = movie
        self.loading = clip is not None
        self.attached = self.extracting = self.retired = False
        self.staging = None
        self.setObjectName('videoEditor')
        self.setAttribute(Qt.WA_StyledBackground)

        body = QVBoxLayout(self)
        body.setContentsMargins(12, 10, 12, 10)
        body.setSpacing(10)
        self.preview = QWidget()
        self.preview.setAttribute(Qt.WA_DontCreateNativeAncestors)
        self.preview.setAttribute(Qt.WA_NativeWindow)
        body.addWidget(self.preview, 1)
        self.timeline = Timeline(clip.duration if clip else movie.duration(), fps)
        self.apply_appearance('system')
        if clip:
            self.timeline.start, self.timeline.end = clip.start, clip.end
        self.timeline.seek.connect(movie.seek_)
        body.addWidget(self.timeline)
        self.info = QLabel(alignment=Qt.AlignCenter)
        body.addWidget(self.info)
        row = QHBoxLayout()
        body.addLayout(row)
        row.setSpacing(6)

        # Give both sides equal space so translated labels never shift playback.
        left, right = QHBoxLayout(), QHBoxLayout()
        row.addLayout(left, 1)

        def button(title, callback, layout=row):
            control = QPushButton(title)
            control.setCursor(Qt.PointingHandCursor)
            control.setAutoDefault(False)
            control.clicked.connect(callback)
            layout.addWidget(control)
            return control

        self.previous = button('│◀︎', lambda: self.movie.step_(-1))
        self.play = button('', self.toggle)
        self.next = button('▶︎│', lambda: self.movie.step_(1))
        self.reset = button('', self.reset_range, left)
        left.addStretch()
        row.addLayout(right, 1)
        right.addStretch()
        self.frame = button('', self.extract_frame, right)
        self.frame.setVisible(clip is not None)
        self.save = None
        if clip is None:  # The standalone trim dialog has no toolbar.
            self.save = button('', self.save_clip, right)
            self.save.setObjectName('save')
        self.action_row = right
        self.retranslate()
        QShortcut(Qt.Key_Space, self, activated=self.toggle)
        self.timer = QTimer(self, interval=60)
        self.timer.timeout.connect(self.tick)
        if self.loading:
            self.setEnabled(False)
            self.info.setText(tr('録画を読み込み中…'))
            self.since = monotonic()
            movie.prepare_thumbnail_(str(clip.path), False)
        else:
            self.tick()

    def retranslate(self):
        self.play.setFixedWidth(max(self.play.fontMetrics().horizontalAdvance(label)
                                    for label in (tr('再生'), tr('一時停止'))) + 24)
        self.previous.setToolTip(tr('前のフレーム'))
        self.next.setToolTip(tr('次のフレーム'))
        self.previous.setAccessibleName(self.previous.toolTip())
        self.next.setAccessibleName(self.next.toolTip())
        self.reset.setText(tr('範囲をリセット'))
        self.frame.setText(tr('このコマを画像にする'))
        self.frame.setToolTip(tr('表示中のコマを静止画として履歴に追加します。'))
        if self.save is not None:
            self.save.setText(tr('MP4を保存…'))
        self.timeline.setAccessibleName(tr('両端をドラッグして切り抜き範囲を調整'))
        self.timeline.setToolTip(self.timeline.accessibleName())

    def apply_appearance(self, mode):
        self.timeline.scheme = apply_style(self, """
            QWidget#videoEditor { background: $surface; }
            QLabel { color: $ink; font-size: 13px; }
            QPushButton { background: $subtle; color: $ink; padding: 7px 9px;
                          border: 1px solid $line; border-radius: 7px; }
            QPushButton:hover { background: $hover; border-color: $focus; }
            QPushButton:pressed { background: $pressed; }
            QPushButton#save { background: #2063df; color: white; border-color: #2063df; font-weight: bold; }
            QPushButton#save:hover { background: #174eb5; }
            QPushButton:disabled { color: $inactive; background: $disabled; }
        """, mode)
        self.timeline.update()

    @classmethod
    def for_clip(cls, clip):
        return cls(create_movie(clip.fps), clip, clip.fps)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.attached:
            attach_player(self.movie, self.preview)
            self.attached = True
        self.timer.start()

    def hideEvent(self, event):
        self.movie.pause()
        if not (self.staging or self.extracting):
            self.timer.stop()
        super().hideEvent(event)

    def retire(self):
        # A save already requested by the user must finish across row changes.
        self.retired = True
        self.hide()
        if self.clip:
            self.clip.start, self.clip.end = self.timeline.start, self.timeline.end
            if not self.loading:
                self.clip.position = self.movie.position()
        if not self.staging:
            self.dispose()

    def dispose(self):
        self.timer.stop()
        self.movie.close()
        self.clip = None
        self.deleteLater()

    def extract_frame(self):
        self.extracting = True
        self.setEnabled(False)
        self.info.setText(tr('フレームを取得中…'))
        self.movie.extractFrame()

    def finish_frame(self, state):
        self.extracting = False
        data = self.movie.frame() if state == 'extracted' else None
        self.movie.resetOperation()
        self.setEnabled(True)
        image = QImage.fromData(bytes(data)) if data else QImage()
        if image.isNull():
            QMessageBox.warning(self, 'NiceShot', tr('フレームを取得できません'))
        else:
            self.frame_ready.emit(image.convertToFormat(QImage.Format_ARGB32))

    def toggle(self):
        if not self.isEnabled() or self.retired:
            return
        t = self.timeline
        if self.movie.playing():
            self.movie.pause()
        else:
            if self.movie.position() >= t.end - .05 or self.movie.position() < t.start:
                self.movie.seek_(t.start)
            self.movie.play_(t.end)

    def reset_range(self):
        t = self.timeline
        t.start, t.end = 0., t.duration
        t.range_changed.emit()
        self.movie.seek_(0.)

    def tick(self):
        t = self.timeline
        if self.loading:
            state = self.movie.phase()
            if state == 'ready':
                self.loading = False
                self.setEnabled(True)
                self.movie.seek_(self.clip.position)
            elif state == 'failed' or monotonic() - self.since > 30:
                self.timer.stop()
                self.info.setText(tr('録画を開けません'))
                return
            else:
                return
        if self.movie.phase() == 'failed':
            self.timer.stop()
            if self.staging:
                self.staging.cleanup()
                self.staging = None
            if self.retired:
                self.dispose()
                return
            self.setEnabled(False)
            self.info.setText(tr('録画を開けません'))
            return
        if self.extracting:
            state = self.movie.phase()
            if state in ('extracted', 'frameFailed'):
                self.finish_frame(state)
            return
        if self.staging:
            state = self.movie.phase()
            if state in ('saved', 'exportFailed'):
                self.complete(state)
            return
        if not t.drag:
            t.position = self.movie.position()
            t.update()
        self.play.setText(tr('一時停止') if self.movie.playing() else tr('再生'))
        self.info.setText(tr('再生 {now}     選択 {start} – {end}     長さ {length}',
                             now=clock(t.position), start=clock(t.start), end=clock(t.end),
                             length=clock(t.end-t.start)))

    def save_clip(self):
        if not self.isEnabled() or self.retired:
            return
        self.movie.pause()
        folder = QStandardPaths.writableLocation(QStandardPaths.MoviesLocation)
        dialog = QFileDialog(self, tr('MP4を保存…'), folder, 'MP4 (*.mp4)')
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.setDefaultSuffix('mp4')
        dialog.selectFile(datetime.now().strftime('NiceShot_%Y%m%d_%H%M%S.mp4'))
        if not dialog.exec() or self.retired:
            return
        self.destination = Path(dialog.selectedFiles()[0])
        try:
            self.staging = TemporaryDirectory(dir=self.destination.parent)
        except OSError as error:
            QMessageBox.warning(self, 'NiceShot', str(error))
            return
        self.output = Path(self.staging.name) / 'clip.mp4'
        self.movie.export_start_end_(str(self.output), self.timeline.start, self.timeline.end)
        self.setEnabled(False)
        self.info.setText(tr('MP4を書き出しています…'))

    def complete(self, state):
        error = self.movie.failure() if state == 'exportFailed' else None
        try:
            if state == 'saved':
                self.output.replace(self.destination)
        except OSError as exc:
            error = str(exc)
        self.staging.cleanup()
        self.staging = None
        self.movie.resetOperation()
        self.setEnabled(True)
        if error:
            QMessageBox.warning(self.window(), 'NiceShot', error)
        else:
            self.saved.emit(self.destination)
        if self.retired:
            self.dispose()


class TrimDialog(QDialog):
    """Standalone editor only when history is disabled."""

    def __init__(self, movie, mode='system', fps=30):
        super().__init__()
        self.setWindowTitle(tr('録画をトリミング'))
        self.resize(800, 570)
        self.setMinimumSize(590, 360)
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        self.controls = VideoEditor(movie, fps=fps)
        self.controls.apply_appearance(mode)
        body.addWidget(self.controls)
        self.controls.saved.connect(self.accept)
        self.cancel = QPushButton(tr('閉じる'))
        self.cancel.clicked.connect(self.reject)
        self.controls.action_row.addWidget(self.cancel)

    def reject(self):
        if self.controls.staging:
            return
        self.controls.movie.pause()
        if QMessageBox.question(self, 'NiceShot', tr('保存せずに録画を破棄しますか？'),
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            super().reject()

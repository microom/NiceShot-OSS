"""Read-only, equally scaled views of two rendered history entries."""
from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from niceshot.i18n import tr
from niceshot.ui.controls import apply_style


class Comparison(QWidget):
    zoom_changed = Signal()

    def __init__(self, colors):
        super().__init__()
        self.colors = colors
        self.images = ()
        self.split = .5
        self.wipe = False
        self.drag = None
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(480, 180)
        self.fit()

    def fit(self):
        self.native_size = False
        self.zoom = 1.
        self.offset = QPointF()
        self.drag = None
        self.zoom_changed.emit()
        self.update()

    def pixel_scale(self):
        # Qt measures geometry in logical points. At actual size each source
        # pixel must cover one physical display pixel, including on Retina.
        return self.frame()[1] * self.devicePixelRatioF()

    def actual_size(self):
        self.native_size = True
        self.drag = None
        self.offset = QPointF()
        self.sync_scale()

    def sync_scale(self):
        if not self.images:
            return
        if self.native_size:
            old = self.zoom
            self.zoom = 1. / self.pixel_scale()
            self.move_view(self.offset * (self.zoom / old))
        self.zoom_changed.emit()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sync_scale()

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.DevicePixelRatioChange:
            self.sync_scale()
        return result

    def frame(self):
        # In both modes one image pixel has the same display size on either side.
        a, b = self.images
        bounds = a.size().expandedTo(b.size())
        pane = self.width() if self.wipe else self.width()/2
        scale = min((pane-24)/bounds.width(), (self.height()-24)/bounds.height())
        return pane, scale, QPointF(bounds.width()*scale, bounds.height()*scale)

    def joined_image(self):
        # Map the visible pane back to source pixels. Exclude the window chrome,
        # outer margins and divider without resampling either screenshot.
        pane, scale, extent = self.frame()
        bounds = self.images[0].size().expandedTo(self.images[1].size())
        ratio = scale * self.zoom
        cx = bounds.width()/2 - self.offset.x()*extent.x()/ratio
        cy = bounds.height()/2 - self.offset.y()*extent.y()/ratio
        width, height = pane/ratio, self.height()/ratio
        viewport = QRectF(cx-width/2, cy-height/2, width, height).toAlignedRect()
        area = viewport.intersected(QRect(0, 0, bounds.width(), bounds.height()))
        # A very tall and a very wide screenshot can create huge empty margins.
        if area.width() * area.height() * 8 > 512 * 1024 * 1024:
            return QImage()
        result = QImage(area.width()*2, area.height(), QImage.Format_ARGB32)
        if result.isNull():
            return result
        result.fill(Qt.transparent)
        with QPainter(result) as painter:
            for i, image in enumerate(self.images):
                start = i * area.width()
                painter.setClipRect(start, 0, area.width(), area.height())
                x = start + (bounds.width()-image.width())//2 - area.x()
                y = (bounds.height()-image.height())//2 - area.y()
                painter.drawImage(QRect(x, y, image.width(), image.height()), image)
        return result

    def paintEvent(self, event):
        pane, scale, extent = self.frame()
        divider = round(self.width()*self.split) if self.wipe else round(pane)
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor(self.colors['canvas']))
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            for side, image in enumerate(self.images):
                p.save()
                left, right = (divider, self.width()) if side else (0, divider)
                p.setClipRect(left, 0, right-left, self.height())
                center = QPointF(pane/2 if self.wipe else pane*(side+.5), self.height()/2)
                center += QPointF(self.offset.x()*extent.x(), self.offset.y()*extent.y())
                rect = QRectF(0, 0, image.width()*scale*self.zoom, image.height()*scale*self.zoom)
                rect.moveCenter(center)
                p.drawImage(rect, image)
                p.restore()
            if not self.wipe:
                p.fillRect(divider, 0, 1, self.height(), QColor(self.colors['edge']))
                return
            p.fillRect(divider-1, 0, 2, self.height(), QColor('#2063df'))
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor('#2063df'))
            p.setPen(QPen(Qt.white, 1.5))
            y = self.height()//2
            p.drawEllipse(QPointF(divider, y), 14, 14)
            for sign in (-1, 1):
                for dy in (-4, 4):
                    p.drawLine(divider+sign*8, y, divider+sign*4, y+dy)

    def move_view(self, offset):
        limit = max(0., (self.zoom-1)/2)
        self.offset = QPointF(max(-limit, min(limit, offset.x())), max(-limit, min(limit, offset.y())))
        self.update()

    def wheelEvent(self, event):
        if self.drag:
            return
        angle, pixels = event.angleDelta(), event.pixelDelta()
        delta = angle.y() or angle.x() or (pixels.y() or pixels.x())*5
        pane, _, extent = self.frame()
        point = event.position()
        anchor = QPointF((point.x() % pane-pane/2)/extent.x(), (point.y()-self.height()/2)/extent.y())
        old = self.zoom
        self.native_size = False
        lower, upper = min(1., old), max(16., old)
        self.zoom = min(upper, max(lower, old * 1.25**max(-16, min(16, delta/120))))
        self.move_view(anchor + (self.offset-anchor)*(self.zoom/old))
        self.zoom_changed.emit()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        point = event.position()
        if self.wipe and (self.zoom <= 1 or abs(point.x()-self.split*self.width()) <= 16):
            self.drag = 'split'
        elif self.zoom > 1:
            self.drag = 'pan'
            self.origin = point, self.offset
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        point = event.position()
        if self.drag == 'split':
            self.split = min(1., max(0., point.x()/self.width()))
            self.update()
        elif self.drag == 'pan':
            _, _, extent = self.frame()
            origin, offset = self.origin
            delta = point - origin
            self.move_view(offset + QPointF(delta.x()/extent.x(), delta.y()/extent.y()))
        if self.drag == 'pan':
            self.setCursor(Qt.ClosedHandCursor)
        elif self.wipe and (self.zoom <= 1 or abs(point.x()-self.split*self.width()) <= 16):
            self.setCursor(Qt.SizeHorCursor)
        else:
            self.setCursor(Qt.OpenHandCursor if self.zoom > 1 else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.mouseMoveEvent(event)
            self.drag = None
            self.setCursor(Qt.SizeHorCursor if self.wipe and self.zoom <= 1 else Qt.ArrowCursor)

    def keyPressEvent(self, event):
        if self.wipe and event.key() in (Qt.Key_Left, Qt.Key_Right):
            step = .01 if event.key() == Qt.Key_Right else -.01
            self.split = max(0., min(1., self.split+step))
            self.update()
        else:
            super().keyPressEvent(event)


class CompareDialog(QDialog):
    joined = Signal(object)

    def __init__(self, panel, mode):
        super().__init__(panel)
        self.setWindowTitle(tr('画像を比較'))
        self.resize(panel.size())
        colors = apply_style(self, """
            QPushButton { min-height: 32px; padding: 0 12px; border-radius: 7px; color: $ink; }
            QPushButton:hover { background: $hover; }
            QPushButton#join { background: #2063df; color: white; font-weight: bold; }
            QPushButton#join:hover { background: #1557cf; }
            QWidget#modeSwitch { background: $subtle; border: 1px solid $line; border-radius: 9px; }
            QWidget#modeSwitch QPushButton { padding: 0 10px; min-height: 30px; border: none;
                                            border-radius: 6px; background: transparent; }
            QWidget#modeSwitch QPushButton:hover { background: $hover; }
            QWidget#modeSwitch QPushButton:checked { background: #2063df; color: white; }
            QWidget#modeSwitch QPushButton:focus { border: 1px solid $focus; }
            QPushButton#zoomAction { padding: 0 8px; border: 1px solid $line; }
            QLabel#zoomValue { color: $ink; font-size: 13px; }
            QPushButton:focus { border: 1px solid $focus; }
            QLabel { color: $muted; font-size: 12px; }
        """, mode)
        body = QVBoxLayout(self)
        body.setContentsMargins(12, 10, 12, 10)
        body.setSpacing(10)
        row = QHBoxLayout()
        body.addLayout(row)
        rows = [i for i, (_, image) in enumerate(panel.history) if isinstance(image, QImage)]
        self.entries = [panel.result(panel.history[i][1]) for i in rows]
        self.view = Comparison(colors)
        body.addWidget(self.view, 1)
        self.left, self.right = QComboBox(), QComboBox()
        self.swap = QPushButton('⇄')
        self.swap.setAccessibleName(tr('左右を入れ替え'))
        self.swap.setToolTip(self.swap.accessibleName())
        for box, name in [(self.left, tr('左の画像')), (self.right, tr('右の画像'))]:
            box.setAccessibleName(name)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(8)
            box.setIconSize(QSize(40, 28))
            box.setMinimumHeight(40)
            for i, image in enumerate(self.entries):
                stamp = panel.history[rows[i]][0]
                label = f'#{len(panel.history)-rows[i]:02d}  {stamp}  {image.width()}×{image.height()}'
                box.addItem(panel.thumbnail(image), label)
        row.addWidget(self.left, 1)
        row.addWidget(self.swap)
        row.addWidget(self.right, 1)
        bar = QHBoxLayout()
        body.addLayout(bar)
        switch = QWidget(objectName='modeSwitch')
        segments = QHBoxLayout(switch)
        segments.setContentsMargins(3, 3, 3, 3)
        segments.setSpacing(2)
        bar.addWidget(switch)
        self.modes = QButtonGroup(self)
        self.side = QPushButton(tr('横並び'))
        self.slider = QPushButton(tr('スライド'))
        for button in (self.side, self.slider):
            self.modes.addButton(button)
            button.setCheckable(True)
            segments.addWidget(button)
        self.side.setChecked(True)
        self.slider.toggled.connect(self.set_mode)
        self.magnification = QLabel(objectName='zoomValue', alignment=Qt.AlignCenter)
        self.magnification.setFixedWidth(self.magnification.fontMetrics().horizontalAdvance('99999.9%') + 8)
        self.actual = QPushButton(tr('等倍'), objectName='zoomAction')
        self.actual.setToolTip(tr('画像の1ピクセルを画面の1ピクセルで表示'))
        self.actual.clicked.connect(self.view.actual_size)
        self.fit = QPushButton(tr('フィット'), objectName='zoomAction')
        row.addWidget(self.magnification)
        row.addWidget(self.actual)
        row.addWidget(self.fit)
        self.fit.clicked.connect(self.view.fit)
        self.view.zoom_changed.connect(self.update_zoom)
        QShortcut('Ctrl+0', self, activated=self.view.fit)
        self.hint = QLabel()
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        bar.addWidget(self.hint, 1)
        self.join = QPushButton(tr('1枚にして履歴に追加'), objectName='join')
        self.join.setToolTip(tr('左右の表示範囲を元の解像度で1枚にまとめます'))
        self.join.clicked.connect(self.add_joined)
        bar.addWidget(self.join)
        close = QPushButton(tr('比較を終了'))
        close.clicked.connect(self.reject)
        bar.addWidget(close)
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.PointingHandCursor)
            button.setAutoDefault(False)
        row_index = panel.items.currentRow()
        current = rows.index(row_index) if row_index in rows else 0
        self.choose(current, current+1 if current+1 < len(self.entries) else current-1)
        self.left.currentIndexChanged.connect(lambda i: self.choose(i, self.indices[1]))
        self.right.currentIndexChanged.connect(lambda i: self.choose(self.indices[0], i))
        self.swap.clicked.connect(lambda: self.choose(*reversed(self.indices), keep_zoom=True))
        self.set_mode(False)

    def choose(self, left, right, *, keep_zoom=False):
        if left == right:
            left, right = reversed(self.indices)
        self.indices = left, right
        with QSignalBlocker(self.left), QSignalBlocker(self.right):
            self.left.setCurrentIndex(left)
            self.right.setCurrentIndex(right)
        self.view.images = self.entries[left], self.entries[right]
        if not keep_zoom:
            self.view.fit()
        self.view.update()

    def add_joined(self):
        if self.view.wipe:
            return
        panel = self.parentWidget()
        if len(panel.history) >= panel.limit:
            QMessageBox.information(self, 'NiceShot',
                                    tr('履歴がいっぱいです。不要な画像を削除するか、メニューの「履歴の枚数」で上限を増やしてください。'))
            return
        image = self.view.joined_image()
        if image.isNull():
            QMessageBox.warning(self, 'NiceShot', tr('比較画像を作成できませんでした。'))
            return
        self.accept()
        self.joined.emit(image)

    def set_mode(self, wipe):
        self.join.setVisible(not wipe)
        self.view.wipe = wipe
        self.view.split = .5
        self.view.setFocus()
        self.view.sync_scale()
        self.hint.setText(tr('境界をドラッグして比較') if wipe else tr('ホイールで同時に拡大・ドラッグで移動'))

    def update_zoom(self):
        percent = self.view.pixel_scale() * self.view.zoom * 100
        self.magnification.setText(f'{percent:.1f}'.removesuffix('.0') + '%')

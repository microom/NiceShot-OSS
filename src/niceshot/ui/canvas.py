from time import monotonic
from niceshot.i18n import tr
from niceshot.ui import crop
from niceshot.ui.annotations import Mark, snap_move, text_font
from PySide6.QtCore import Qt, QRect, QPoint, QPointF, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion, QGuiApplication, QFontMetricsF
from PySide6.QtWidgets import QWidget, QLineEdit, QMenu


DRAG_TOOLS = ('pen', 'arrow', 'rectangle', 'spotlight', 'blur')


class Caption(QLineEdit):
    """Native inline editing and IME, with glyphs drawn once by the canvas."""
    cancelled = Signal()
    composing = Signal()
    preedit = ''

    def inputMethodEvent(self, event):
        super().inputMethodEvent(event)
        self.preedit = event.preeditString()
        self.composing.emit()

    def composed_text(self):
        # Qt cursor offsets count UTF-16 code units.
        raw = self.text().encode('utf-16-le')
        at = self.cursorPosition() * 2
        return (raw[:at] + self.preedit.encode('utf-16-le') + raw[at:]).decode('utf-16-le')

    def paintEvent(self, event):
        with QPainter(self) as p:
            metrics = QFontMetricsF(self.font())
            def offset(index):
                return 2 + round(metrics.horizontalAdvance(self.text(), index))
            if self.hasSelectedText():
                left, right = offset(self.selectionStart()), offset(self.selectionEnd())
                p.fillRect(left, 0, right-left, self.height(), QColor(32, 99, 223, 65))
            else:
                x = offset(self.cursorPosition()) + round(metrics.horizontalAdvance(self.preedit))
                x = min(x, self.width()-2)
                p.fillRect(x-1, 0, 4, self.height(), Qt.white)
                p.fillRect(x, 0, 2, self.height(), QColor('#2063df'))

    def wheelEvent(self, event):
        event.ignore()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
        else:
            super().keyPressEvent(event)


class Canvas(QWidget):
    selected = Signal(object, QRect)
    changed = Signal()
    selection_changed = Signal()
    crop_changed = Signal()
    wheel_steps = Signal(int)
    zoom_changed = Signal()

    def __init__(self, image, overlay=False):
        super().__init__()
        self.base = self.image = image
        self.marks = ()
        self.moving = None
        self.snap_guides = []
        self.free_move = False
        self.active = None
        self.editing = None
        self.hover = None
        self.number_size = 40
        self.blur_radius = 12
        self.wheel_remainder = 0
        self.wheel_mark = None
        self.wheel_time = 0
        self.zoom = 1.
        self.view_offset = QPointF()
        self.pan_drag = None
        self.hand = False
        self.setMouseTracking(not overlay)
        self.overlay = overlay
        self.recording = False
        self.dimmed = overlay
        self.background = QColor('#e9edf2')
        self.mode = 'crop'
        self.crop_area = None
        self.crop_handle = None
        self.crop_drag = None
        self.text_size = 32
        self.text_style = dict(family='', bold=True, outlined=True)
        self.setFocusPolicy(Qt.ClickFocus)
        if not overlay:
            self.caption = Caption(self)
            self.caption.hide()
            self.caption.setFrame(False)
            self.caption.setAccessibleName(tr('画像上の文字'))
            self.caption.returnPressed.connect(self.finish_text)
            self.caption.cancelled.connect(self.cancel_text)
            self.caption.textChanged.connect(self.update_caption)
            self.caption.composing.connect(self.update_caption)
        self.color = QColor('#ff453a')
        self.thickness = 5
        self.start = None
        self.end = None
        self.undo_stack = []
        self.redo_stack = []
        self.setCursor(Qt.CrossCursor)
        if overlay:
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)

    def fitted(self):
        if self.overlay:
            return self.rect()
        margin = min(16, self.width()//5, self.height()//5) if self.mode == 'crop' else 0
        space = self.rect().adjusted(margin, margin, -margin, -margin)
        size = self.image.size().scaled(space.size(), Qt.KeepAspectRatio)
        size.setWidth(max(1, size.width()))
        size.setHeight(max(1, size.height()))
        rect = QRect(QPoint(), size)
        rect.moveCenter(self.rect().center())
        return rect

    def target(self):
        rect = self.fitted()
        if self.zoom != 1:
            rect.translate(round(self.view_offset.x() * rect.width()),
                           round(self.view_offset.y() * rect.height()))
            rect.setSize(rect.size() * self.zoom)
        return rect

    def move_view(self, offset):
        # Fractions of the fitted dimensions survive window and toolbar resizes.
        # Keep the original fitted rectangle covered, including at the edges.
        self.view_offset = QPointF(max(1-self.zoom, min(0., offset.x())),
                                   max(1-self.zoom, min(0., offset.y())))
        self.update_caption()

    def zoom_at(self, point, factor):
        previous = self.zoom
        self.zoom = max(1., min(16., previous * factor))
        if self.zoom < 1.000001:
            self.zoom = 1.
        if self.zoom == previous:
            return
        fit = self.fitted()
        anchor = QPointF((point.x()-fit.x()) / fit.width(), (point.y()-fit.y()) / fit.height())
        self.move_view(anchor + (self.view_offset - anchor) * (self.zoom / previous))
        if self.zoom == 1:
            self.stop_pan()
        self.zoom_changed.emit()

    def reset_zoom(self):
        if self.start is None and self.crop_drag is None:
            self.zoom_at(QPointF(), 0.)

    def stop_pan(self):
        self.pan_drag = None
        self.hand = False
        self.setCursor(Qt.IBeamCursor if self.mode == 'text' else Qt.CrossCursor)

    def crop_rect(self):
        return crop.display_rect(self.crop_area or self.base.rect(), self.base.rect(), self.target())

    def clear_crop(self):
        if self.crop_area is None:
            return
        self.crop_area = self.crop_handle = self.crop_drag = None
        self.crop_changed.emit()
        self.update()

    def apply_crop(self):
        area = self.crop_area
        self.clear_crop()
        if area is not None and area != self.base.rect():
            self.cut(area)

    def cut(self, area):
        marks = tuple(m.moved(-area.topLeft()) for m in self.marks
                      if m.bounds().intersects(area.toRectF()))
        self.commit(self.base.copy(area), marks)

    def adjust_crop(self, origin, dx, dy):
        self.crop_area = crop.adjusted(origin, self.base.rect(), self.crop_handle, dx, dy)
        self.crop_changed.emit()
        self.update()

    def pixel(self, point):
        r = self.target()
        return QPoint(max(0, min(self.image.width()-1, int((point.x()-r.x())*self.image.width()/r.width()))),
                      max(0, min(self.image.height()-1, int((point.y()-r.y())*self.image.height()/r.height()))))

    def selection_rect(self, a, b):
        if not self.overlay:
            return QRect(a, b).normalized()
        # Reversing an inclusive QRect can otherwise drop the outermost pixels.
        return QRect(QPoint(min(a.x(), b.x()), min(a.y(), b.y())),
                     QPoint(max(a.x(), b.x()), max(a.y(), b.y())))

    def next_number(self):
        used = {mark.number for mark in self.marks}
        number = 1
        while number in used:
            number += 1
        return number

    def badge_at(self, point):
        return Mark.badge(self.pixel(point), self.next_number(), self.number_size, self.color).fit(self.base.rect())

    def paste_mark(self, mark):
        if mark.number:
            mark = Mark.badge(mark.bounds().center(), self.next_number(), mark.size, mark.color)
        # Prefer a visible offset even when the original touches an image edge.
        box = mark.bounds()
        dx = 12 if box.right() + 12 < self.base.width() else -12
        dy = 12 if box.bottom() + 12 < self.base.height() else -12
        clone = mark.moved(QPoint(dx, dy)).fit(self.base.rect())
        if mark.number:
            # Try adjacent slots first so both numbers stay readable.
            occupied = [m.bounds() for m in self.marks if m.number]
            step = mark.size + 8
            for offset in (QPoint(step, 0), QPoint(0, step), QPoint(-step, 0), QPoint(0, -step)):
                candidate = mark.moved(offset).fit(self.base.rect())
                if not any(candidate.bounds().intersects(other) for other in occupied):
                    clone = candidate
                    break
        self.commit(self.base, self.marks + (clone,), len(self.marks))

    def draw_guides(self, p, target):
        # Guides are drawn on the widget only, never on the exported image.
        if self.start is not None or not self.caption.isHidden():
            return
        ghost = self.mode == 'number' and self.hover is not None
        if not ghost and self.active is None:
            return
        p.save()
        p.setClipRect(target)
        p.translate(target.topLeft())
        p.scale(target.width()/self.base.width(), target.height()/self.base.height())
        p.setRenderHint(QPainter.Antialiasing)
        if self.active is not None:
            rect = p.transform().mapRect(self.active_mark.bounds())
            p.save()
            p.resetTransform()
            rect.adjust(-4, -4, 4, 4)
            for color, width in [('#ffffff', 3), ('#2063df', 1.5)]:
                p.setPen(QPen(QColor(color), width))
                p.drawRoundedRect(rect, 5, 5)
            p.restore()
        if ghost:
            p.setOpacity(.45)
            self.badge_at(self.hover).draw(p)
        p.restore()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor('#181b21') if self.overlay else self.background)
            p.setRenderHint(QPainter.SmoothPixmapTransform, not self.overlay)
            target = self.target()
            editing = not self.overlay and not self.caption.isHidden()
            dragging = self.start is not None and (self.moving is not None or self.mode in DRAG_TOOLS)
            if editing or dragging:
                p.drawImage(target, self.base)
                p.save()
                p.setClipRect(target)
                p.translate(target.topLeft())
                p.scale(target.width()/self.base.width(), target.height()/self.base.height())
                if editing:
                    self.draw_marks(p, self.text_preview())
                else:
                    self.draw_marks(p, self.preview())
                    if self.moving is not None and self.snap_guides:
                        pen = QPen(QColor('#f02a88'), 1, Qt.DashLine)
                        pen.setCosmetic(True)
                        p.setPen(pen)
                        p.drawLines(self.snap_guides)
                p.restore()
            else:
                p.drawImage(target, self.image)
            if not self.overlay:
                self.draw_guides(p, target)
                if self.mode == 'blur' and self.start is not None and self.moving is None:
                    p.setPen(QPen(QColor('#2063df'), 1, Qt.DashLine))
                    p.drawRect(QRect(self.start, self.end).normalized().intersected(target))
            selecting = self.start is not None and self.mode == 'crop'
            if not self.overlay and self.mode == 'crop' and not selecting and not self.base.isNull():
                crop.draw(p, target, self.crop_rect(), self.crop_handle)
            if selecting:
                area = self.selection_rect(self.start, self.end).intersected(self.target())
                p.setClipRegion(QRegion(self.rect()) - QRegion(area))
            if self.dimmed or selecting:
                p.fillRect(self.rect(), QColor(0, 5, 17, 105))
            if selecting:
                p.setClipping(False)
                p.setPen(QPen(QColor('#ff4965' if self.recording else '#51e3d1'), 2))
                p.drawRect(area.adjusted(0, 0, -1, -1))
                size = self.selection_rect(self.pixel(self.start), self.pixel(self.end))
                label = QRect(max(0, min(area.x(), self.width()-140)), max(0, area.y()-32), 140, 28)
                p.fillRect(label, QColor('#192331'))
                p.setPen(Qt.white)
                p.drawText(label, Qt.AlignCenter, f'{size.width()} × {size.height()} px')

            if self.recording and self.dimmed and not selecting:
                tip = tr('ドラッグで範囲録画  ·  Escでキャンセル')
                width = p.fontMetrics().horizontalAdvance(tip) + 36
                badge = QRect((self.width()-width)//2, 48, width, 36)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor('#bf2341'))
                p.drawRoundedRect(badge, 10, 10)
                p.setPen(Qt.white)
                p.drawText(badge, Qt.AlignCenter, tip)

    def state(self):
        return self.base, self.marks

    def draw_marks(self, painter, marks):
        painter.setRenderHint(QPainter.Antialiasing)
        lights = QPainterPath()
        lights.setFillRule(Qt.WindingFill)
        source = self.base
        # Preserve the pen layer beneath blur, spotlights and labels.
        strokes = [m for m in marks if m.kind == 'pen']
        if strokes and any(m.kind == 'blur' for m in marks):
            source = self.base.copy()
            with QPainter(source) as layer:
                layer.setRenderHint(QPainter.Antialiasing)
                for stroke in strokes:
                    stroke.draw(layer)
        for stroke in strokes:
            stroke.draw(painter)
        for blur in sorted((m for m in marks if m.kind == 'blur'), key=lambda m: m.size):
            blur.draw_blur(painter, source)
        for mark in marks:
            if mark.kind == 'spotlight':
                lights.addPath(mark.shape)
        if not lights.isEmpty():
            # One mask for all windows keeps overlaps bright and the dimming uniform.
            background = QPainterPath()
            background.addRect(self.base.rect().toRectF())
            painter.fillPath(background.subtracted(lights), QColor(0, 0, 0, 110))
        for mark in marks:
            if mark.kind not in ('spotlight', 'blur', 'pen'):
                mark.draw(painter)

    def render_image(self):
        # Keep a flattened preview for thumbnails and output, never paint back into the marks.
        self.image = self.base
        if self.marks:
            self.image = self.base.copy()
            with QPainter(self.image) as painter:
                self.draw_marks(painter, self.marks)
        self.update()

    @property
    def active_mark(self):
        return self.marks[self.active] if self.active is not None else None

    def select_mark(self, index):
        self.hover = None
        self.update()
        if self.active != index:
            self.reset_wheel()
            self.active = index
            self.selection_changed.emit()

    def delete_mark(self):
        i = self.active
        if i is not None and self.start is None and self.caption.isHidden():
            self.commit(self.base, self.marks[:i] + self.marks[i+1:])

    def transform_stroke(self, factor=None):
        mark = self.active_mark
        if not mark or mark.kind != 'pen' or self.start is not None:
            return
        if factor is None:
            self.paste_mark(mark)
        else:
            scaled = mark.scaled_stroke(factor).fit(self.base.rect())
            i = self.active
            self.commit(self.base, self.marks[:i] + (scaled,) + self.marks[i+1:], i)

    def edit_mark(self, wheel=False, **changes):
        i = self.active
        if i is None or self.start is not None:
            return
        mark = self.active_mark.restyled(self.base.rect(), **changes)
        if mark != self.active_mark:
            marks = self.marks[:i] + (mark,) + self.marks[i+1:]
            now = monotonic()
            if wheel and self.active_mark is self.wheel_mark and now - self.wheel_time < .45:
                self.restore((self.base, marks), i)
            else:
                self.commit(self.base, marks, i)
            self.wheel_mark = mark if wheel else None
            self.wheel_time = now

    def commit(self, base, marks, active=None):
        self.redo_stack.clear()
        self.undo_stack = self.undo_stack[-7:] + [self.state()]
        self.restore((base, marks), active)

    def restore(self, state, active=None):
        self.clear_crop()
        if self.base.size() != state[0].size():
            self.reset_zoom()
        self.base, self.marks = state
        self.select_mark(active)
        self.render_image()
        self.changed.emit()

    def undo(self):
        self.finish_text()
        if self.crop_area is not None:
            self.clear_crop()
            return
        if self.undo_stack and self.start is None:
            self.redo_stack.append(self.state())
            self.restore(self.undo_stack.pop())

    def redo(self):
        self.finish_text()
        if self.redo_stack and self.start is None:
            self.undo_stack.append(self.state())
            self.restore(self.redo_stack.pop())

    def hit(self, point):
        if not self.marks or self.mode == 'crop':
            return None
        pixel = self.pixel(point)
        tolerance = max(2, 5 * self.image.width() / self.target().width())
        # Hit foreground annotations before the pen layer.
        indices = reversed(range(len(self.marks)))
        for i in sorted(indices, key=lambda i: self.marks[i].kind == 'pen'):
            mark = self.marks[i]
            if self.mode == 'pen' and mark.kind != 'pen':
                continue
            # The light boundary should not block a label or arrow placed over it.
            if mark.kind in ('spotlight', 'blur') and self.mode != mark.kind:
                continue
            if mark.hit(pixel, tolerance):
                return i
        return None

    def preview(self):
        start, end = self.pixel(self.start), self.pixel(self.end)
        if self.moving is not None:
            self.snap_guides = []
            if start == end:
                return self.marks
            i = self.moving
            mark = self.marks[i].moved(end - start).fit(self.base.rect())
            if not self.free_move:
                others = self.marks[:i] + self.marks[i+1:]
                scale = self.target().width() / self.base.width()
                mark, self.snap_guides = snap_move(mark, others, self.base.rect(), scale)
            return self.marks[:i] + (mark,) + self.marks[i+1:]
        if self.mode == 'pen':
            mark = Mark('pen', self.stroke, self.color, self.thickness)
        elif self.mode == 'arrow':
            mark = Mark.arrow(start, end, self.thickness, self.color)
        else:
            width = self.blur_radius if self.mode == 'blur' else self.thickness
            mark = Mark.rectangle(self.mode, start, end, width, self.color)
        return self.marks + (mark,) if mark else self.marks

    def mouseDoubleClickEvent(self, event):
        if self.hand:
            self.mousePressEvent(event)
            return
        if not self.overlay and event.button() == Qt.LeftButton and self.caption.isHidden():
            point = event.position().toPoint()
            i = self.hit(point)
            if i is not None and self.marks[i].kind == 'text':
                self.start = self.moving = None
                self.select_mark(i)
                origin = self.active_mark.shape.boundingRect().topLeft()
                r = self.target()
                self.begin_text(r.topLeft() + QPoint(round(origin.x()*r.width()/self.image.width()),
                                                     round(origin.y()*r.height()/self.image.height())), i)
                return
        super().mouseDoubleClickEvent(event)

    def begin_text(self, point, index=None):
        self.editing = index
        mark = self.active_mark if index is not None else None
        self.anchor = self.pixel(point)
        editor = self.caption
        editor.setText(mark.content if mark else '')
        editor.show()
        self.update_caption()
        editor.setFocus()
        editor.selectAll()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.overlay:
            self.update_caption()

    def update_caption(self):
        self.update()
        editor = self.caption
        if editor.isHidden() or self.base.isNull():
            return
        target = self.target()
        scale = target.width() / self.base.width()
        active = self.active_mark if self.editing is not None else None
        size = active.size if active else self.text_size
        family = active.family if active else self.text_style['family']
        bold = active.bold if active else self.text_style['bold']
        editor.setFont(text_font(max(1, round(size * scale)), family, bold))
        text = editor.composed_text()
        if text.strip():
            mark = self.text_preview()[self.editing if active else -1]
            bounds = mark.shape.boundingRect()
            origin, height = bounds.topLeft(), bounds.height()
        else:
            origin, height = self.anchor, size
        x = target.left() + round(origin.x()*scale) - 2
        y = target.top() + round(origin.y()*target.height()/self.base.height())
        width = max(12, editor.fontMetrics().horizontalAdvance(text) + 8)
        editor.setGeometry(x, y, width, max(8, round(height*scale)))
        editor.update()

    def text_preview(self):
        text = self.caption.composed_text()
        if self.editing is not None:
            i = self.editing
            if not text.strip():
                return self.marks[:i] + self.marks[i+1:]
            mark = self.marks[i].restyled(self.base.rect(), content=text)
            return self.marks[:i] + (mark,) + self.marks[i+1:]
        if not text.strip():
            return self.marks
        mark = Mark.text(self.anchor, text, self.text_size, self.color, **self.text_style)
        return self.marks + (mark.fit(self.base.rect()),)

    def cancel_text(self):
        self.caption.preedit = ''
        self.caption.hide()
        self.caption.clear()
        self.editing = None
        self.setFocus()
        self.update()

    def finish_text(self):
        if self.caption.isHidden():
            return
        if self.caption.preedit:
            QGuiApplication.inputMethod().commit()
            self.caption.preedit = ''
        marks = self.text_preview() if self.caption.text().strip() else self.marks
        index = self.editing
        self.cancel_text()
        if marks != self.marks:
            self.commit(self.base, marks, index)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton and self.overlay:
            self.close()
            return
        point = event.position().toPoint()
        if self.zoom > 1 and self.start is None and self.crop_drag is None and (
                event.button() == Qt.MiddleButton or (self.hand and event.button() == Qt.LeftButton)):
            self.pan_drag = point, self.view_offset, event.button()
            self.hover = None
            self.setCursor(Qt.ClosedHandCursor)
            return
        if not self.overlay:
            self.finish_text()
        if self.mode == 'crop' and not self.overlay and event.button() == Qt.LeftButton:
            handle = crop.handle_at(self.crop_rect(), point)
            if handle:
                self.crop_handle = handle
                self.crop_area = self.crop_area or self.base.rect()
                self.crop_drag = point, self.crop_area
                self.setCursor(crop.CURSORS[handle])
                self.crop_changed.emit()
                self.update()
                return
            if self.crop_area is not None:
                return
        if not self.target().contains(point):
            self.select_mark(None)
            return
        if event.button() == Qt.RightButton:
            self.select_mark(self.hit(point))
            if self.active is not None:
                menu = QMenu(self)
                if self.active_mark.kind == 'pen':
                    menu.addAction(tr('線を複製'), lambda: self.transform_stroke())
                    menu.addAction(tr('線を拡大'), lambda: self.transform_stroke(1.25))
                    menu.addAction(tr('線を縮小'), lambda: self.transform_stroke(.8))
                    menu.addSeparator()
                menu.addAction(tr('この注釈を削除'), self.delete_mark)
                menu.aboutToHide.connect(menu.deleteLater)
                menu.popup(event.globalPosition().toPoint())
            return
        if event.button() != Qt.LeftButton:
            return
        force_draw = self.mode == 'pen' and event.modifiers() & Qt.ShiftModifier
        self.moving = None if force_draw else self.hit(point)
        self.select_mark(self.moving)
        if self.moving is not None:
            self.setCursor(Qt.ClosedHandCursor)
        elif self.mode == 'text':
            self.begin_text(point)
            return
        elif self.mode == 'number':
            self.commit(self.base, self.marks + (self.badge_at(point),))
            return
        elif self.mode == 'pen':
            self.stroke = QPainterPath(self.pixel(point))
        self.start = self.end = point
        self.mouseMoveEvent(event)

    def reset_wheel(self):
        self.wheel_mark = None
        self.wheel_remainder = 0

    def wheelEvent(self, event):
        mode = self.active_mark.kind if self.active_mark else self.mode
        zooming = bool(event.modifiers() & Qt.ShiftModifier)
        if (self.overlay or self.image.isNull() or self.start is not None or self.crop_drag is not None
                or self.pan_drag or (not zooming and mode in ('crop', 'spotlight'))):
            event.ignore()
            return
        # High-resolution wheels and trackpads often send fractions of a notch.
        pixels, angle = event.pixelDelta().y(), event.angleDelta().y()
        if zooming:
            # Shift can turn a vertical scroll into a horizontal one on both OSes.
            pixels = pixels or event.pixelDelta().x()
            angle = angle or event.angleDelta().x()
        delta = angle if not pixels or abs(angle) >= 120 else pixels * 5
        if not delta:
            event.ignore()
            return
        if zooming:
            self.reset_wheel()
            self.zoom_at(event.position(), 1.25 ** max(-16, min(16, delta / 120)))
            if self.zoom > 1 and self.caption.isHidden():
                self.setFocus()
            event.accept()
            return
        if delta * self.wheel_remainder < 0:
            self.wheel_remainder = 0
        self.wheel_remainder += delta
        steps = int(self.wheel_remainder / 120)
        if steps:
            self.wheel_remainder -= steps * 120
            self.wheel_steps.emit(steps)
        event.accept()

    def leaveEvent(self, event):
        self.hover = None
        self.update()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        point = event.position().toPoint()
        if self.pan_drag:
            anchor, offset, _ = self.pan_drag
            delta = point - anchor
            fit = self.fitted()
            self.move_view(offset + QPointF(delta.x()/fit.width(), delta.y()/fit.height()))
            return
        if self.hand:
            return
        if self.crop_drag is not None:
            anchor, origin = self.crop_drag
            delta = point - anchor
            target = self.target()
            self.adjust_crop(origin, round(delta.x()*self.base.width()/target.width()),
                             round(delta.y()*self.base.height()/target.height()))
            return
        if self.start is None:
            if not self.overlay and self.mode == 'crop':
                handle = crop.handle_at(self.crop_rect(), point)
                default = Qt.ArrowCursor if self.crop_area is not None else Qt.CrossCursor
                self.setCursor(crop.CURSORS.get(handle, default))
                return
            inside = self.target().contains(point)
            over_mark = inside and self.hit(point) is not None
            if self.mode == 'number':
                self.hover = point if inside and not over_mark else None
                self.update()
            if over_mark:
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.setCursor(Qt.IBeamCursor if self.mode == 'text' else Qt.CrossCursor)
            return
        if self.moving is not None:
            self.free_move = bool(event.modifiers() & Qt.AltModifier)
        if self.mode == 'pen' and self.moving is None:
            self.stroke.lineTo(self.pixel(point))
        self.end = point
        self.update()

    def mouseReleaseEvent(self, event):
        if self.pan_drag and event.button() == self.pan_drag[2]:
            self.mouseMoveEvent(event)
            self.pan_drag = None
            self.setCursor(Qt.OpenHandCursor if self.hand else Qt.CrossCursor)
            return
        if self.crop_drag is not None and event.button() == Qt.LeftButton:
            self.mouseMoveEvent(event)
            self.crop_drag = None
            return
        if self.start is None or event.button() != Qt.LeftButton:
            return
        self.mouseMoveEvent(event)
        area = self.selection_rect(self.pixel(self.start), self.pixel(self.end))
        moving = self.moving is not None
        if moving or self.mode in DRAG_TOOLS:
            marks = self.preview()
        self.start = self.moving = None
        self.snap_guides = []
        self.update()
        if moving or self.mode in DRAG_TOOLS:
            if moving:
                self.setCursor(Qt.OpenHandCursor)
            if marks != self.marks:
                active = len(marks)-1 if self.mode == 'blur' and not moving else self.active
                self.commit(self.base, marks, active)
        elif self.mode == 'crop' and area.width() > 1 and area.height() > 1:
            if self.overlay:
                self.close()
                self.selected.emit(self.image.copy(area), area)
            else:
                self.cut(area)

    def focusOutEvent(self, event):
        if self.hand or self.pan_drag:
            self.stop_pan()
        super().focusOutEvent(event)

    def keyReleaseEvent(self, event):
        if self.hand and event.key() == Qt.Key_Space:
            if not event.isAutoRepeat():
                self.hand = False
                if not self.pan_drag:
                    self.stop_pan()
            return
        super().keyReleaseEvent(event)

    def keyPressEvent(self, event):
        if (event.key() == Qt.Key_Space and self.zoom > 1 and self.start is None
                and self.crop_drag is None and self.caption.isHidden()):
            self.hand = True
            self.hover = None
            if not self.pan_drag:
                self.setCursor(Qt.OpenHandCursor)
            self.update()
            return
        if not self.overlay and not self.caption.isHidden() and event.key() == Qt.Key_Escape:
            self.cancel_text()
            return
        if self.crop_area is not None:
            step = 10 if event.modifiers() & Qt.ShiftModifier else 1
            keys = {Qt.Key_Left: (-step, 0), Qt.Key_Right: (step, 0),
                    Qt.Key_Up: (0, -step), Qt.Key_Down: (0, step)}
            if event.key() in keys and self.crop_drag is None:
                self.adjust_crop(self.crop_area, *keys[event.key()])
                return
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.apply_crop()
                return
            if event.key() == Qt.Key_Escape:
                self.clear_crop()
                return
        if event.key() == Qt.Key_Escape:
            if self.overlay:
                self.close()
            else:
                self.select_mark(None)
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.active is not None:
            self.delete_mark()
        else:
            super().keyPressEvent(event)

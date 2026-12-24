"""Annotation geometry is stored in source image pixels, independent of zoom."""
from dataclasses import dataclass, replace
from functools import lru_cache
from math import hypot

from PIL import Image, ImageFilter
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen, QTransform


def contrast(color):
    return QColor('#101828' if color.lightnessF() > .65 or color.greenF() > .75 else '#ffffff')


def text_font(size, family='', bold=True):
    font = QFont(family) if family else QFont()
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def label(text, size, family='', bold=True):
    path = QPainterPath()
    path.addText(0, 0, text_font(size, family, bold), text)
    return path


@lru_cache(maxsize=256)
def badge_digits(number, diameter):
    """Balance uneven strokes without shifting the baseline or the badge itself."""
    path = label(str(number), max(8, round(diameter * .63)))
    box = path.boundingRect()
    center = box.center()
    # Blend the horizontal ink centroid with the bounding-box center. Pure
    # centroid alignment overcorrects narrow digits and asymmetric serifs.
    area = moment = 0.0
    for polygon in path.toFillPolygons():
        previous = polygon.last()
        for point in polygon:
            cross = previous.x() * point.y() - point.x() * previous.y()
            area += cross
            moment += (previous.x() + point.x()) * cross
            previous = point
    if area:
        offset = moment / (3 * area) - center.x()
        limit = box.height() * .055
        center.setX(center.x() + max(-limit, min(limit, offset * .6)))
    scale = min(1, diameter * .76 / max(1, box.width()))
    return path.translated(-center), scale


@dataclass(frozen=True)
class Mark:
    kind: str
    shape: QPainterPath
    color: QColor
    size: int
    number: int = 0
    content: str = ''
    endpoints: tuple = ()
    family: str = ''
    bold: bool = True
    outlined: bool = True

    @classmethod
    def text(cls, point, text, size, color, family='', bold=True, outlined=True):
        path = label(text, size, family, bold)
        return cls('text', path.translated(QPointF(point) - path.boundingRect().topLeft()),
                   color, size, content=text, family=family, bold=bold, outlined=outlined)

    @classmethod
    def badge(cls, point, number, size, color):
        path = QPainterPath()
        path.addEllipse(QPointF(point), size/2, size/2)
        return cls('number', path, color, size, number)

    @classmethod
    def rectangle(cls, kind, start, end, width, color):
        rect = QRectF(QPointF(start), QPointF(end)).normalized()
        if rect.width() < 2 or rect.height() < 2:
            return None
        path = QPainterPath()
        path.addRect(rect)
        return cls(kind, path, color, 0 if kind == 'spotlight' else width)

    @classmethod
    def arrow(cls, start, end, width, color):
        delta = QPointF(end - start)
        length = hypot(delta.x(), delta.y())
        if length < 2:
            return None
        axis = delta / length
        normal = QPointF(-axis.y(), axis.x())
        tip = QPointF(end)
        head = min(length * .55, max(10, 4 * width))
        neck = tip - axis * head
        side = normal * min(width / 2, head * .25)
        wing = normal * head * .48
        path = QPainterPath(tip)
        for point in (neck + wing, neck + side, QPointF(start) + side,
                      QPointF(start) - side, neck - side, neck - wing):
            path.lineTo(point)
        path.closeSubpath()
        return cls('arrow', path, color, width, endpoints=(QPointF(start), tip))

    def bounds(self):
        box = self.shape.boundingRect()
        if self.kind == 'pen':
            radius = self.size / 2
            return box.adjusted(-radius, -radius, radius, radius)
        return box

    def scaled_stroke(self, factor):
        center = self.shape.boundingRect().center()
        transform = QTransform.fromTranslate(center.x(), center.y())
        transform.scale(factor, factor)
        transform.translate(-center.x(), -center.y())
        return replace(self, shape=transform.map(self.shape))

    def moved(self, delta):
        offset = QPointF(delta)
        return replace(self, shape=self.shape.translated(offset),
                       endpoints=tuple(point + offset for point in self.endpoints))

    def restyled(self, rect, *, size=None, color=None, content=None, **style):
        if self.kind == 'text':
            updated = replace(self, **style)
            return Mark.text(self.shape.boundingRect().topLeft(), content or self.content,
                             size or self.size, color or self.color, updated.family,
                             updated.bold, updated.outlined).fit(rect)
        if size is None and content is None:
            return replace(self, color=color)
        size = size or self.size
        box = self.shape.boundingRect()
        if self.kind in ('rectangle', 'blur', 'pen'):
            return replace(self, size=size)
        if self.kind == 'arrow':
            return Mark.arrow(*self.endpoints, size, self.color)
        if self.kind == 'number':
            return Mark.badge(box.center(), self.number, size, self.color).fit(rect)
        return self

    def fit(self, rect):
        box = self.shape.boundingRect()
        pad = self.size / 2 if self.kind == 'pen' else self.outline() / 2
        x = max(pad, min(box.left(), rect.width() - box.width() - pad))
        y = max(pad, min(box.top(), rect.height() - box.height() - pad))
        return self.moved(QPointF(x, y) - box.topLeft())

    def hit(self, point, tolerance):
        if self.kind in ('rectangle', 'spotlight'):
            # Leave the interior free for other annotations and overlapping lights.
            box = self.shape.boundingRect()
            pad = tolerance + self.size/2
            inner = box.adjusted(pad, pad, -pad, -pad)
            return (box.adjusted(-pad, -pad, pad, pad).contains(QPointF(point))
                    and (inner.isEmpty() or not inner.contains(QPointF(point))))
        if self.kind == 'pen':
            radius = self.size / 2 + tolerance
            if not self.bounds().adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(QPointF(point)):
                return False
            if self.shape.isEmpty():
                delta = self.shape.currentPosition() - QPointF(point)
                return hypot(delta.x(), delta.y()) <= radius
            stroke = QPainterPathStroker()
            stroke.setCapStyle(Qt.RoundCap)
            stroke.setJoinStyle(Qt.RoundJoin)
            stroke.setWidth(2 * radius)
            return stroke.createStroke(self.shape).contains(QPointF(point))
        if self.kind != 'arrow':
            return self.shape.boundingRect().adjusted(-2, -2, 2, 2).contains(QPointF(point))
        stroke = QPainterPathStroker()
        stroke.setWidth(2 * tolerance)
        return self.shape.contains(QPointF(point)) or stroke.createStroke(self.shape).contains(QPointF(point))

    def outline(self):
        if self.kind == 'text' and not self.outlined:
            return 0
        if self.kind in ('spotlight', 'blur'):
            return 0
        if self.kind in ('arrow', 'rectangle'):
            return min(8, max(2, self.size * .6))
        return max(2, self.size * .12)

    def draw_blur(self, painter, source):
        area = self.shape.boundingRect().toAlignedRect().intersected(source.rect())
        if area.isEmpty():
            return
        # Sample only inside the rectangle. Reduce large patches before filtering.
        patch = source.copy(area)
        factor = max(1, self.size // 4)
        if factor > 1:
            patch = patch.scaled(max(1, area.width() // factor), max(1, area.height() // factor),
                                 Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        patch = patch.convertToFormat(QImage.Format_RGBA8888_Premultiplied)
        size = (patch.width(), patch.height())
        pixels = Image.frombytes('RGBA', size, bytes(patch.constBits()))
        filtered = pixels.filter(ImageFilter.GaussianBlur(self.size / factor)).tobytes()
        result = QImage(filtered, *size, QImage.Format_RGBA8888_Premultiplied)
        painter.save()
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.drawImage(area, result)
        painter.restore()

    def draw(self, painter):
        if self.kind == 'pen':
            pen = QPen(self.color, self.size, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            if self.shape.isEmpty():
                painter.save()
                painter.setPen(pen)
                painter.drawPoint(self.shape.currentPosition())
                painter.restore()
            else:
                painter.strokePath(self.shape, pen)
            return
        ink = contrast(self.color)
        width = self.size if self.kind == 'rectangle' else 0
        rim = width + self.outline()
        if self.kind != 'text':
            painter.strokePath(self.shape, QPen(QColor(0, 0, 0, 85), rim + 2,
                                                Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if rim:
            painter.strokePath(self.shape, QPen(ink, rim, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self.kind == 'rectangle':
            painter.strokePath(self.shape, QPen(self.color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            return
        painter.fillPath(self.shape, self.color)
        if self.number:
            text, scale = badge_digits(self.number, self.size)
            painter.save()
            painter.translate(self.shape.boundingRect().center())
            painter.scale(scale, scale)
            painter.fillPath(text, ink)
            painter.restore()


def snap_move(mark, others, image_rect, scale):
    """Align a translated mark in image space, with distances measured on screen."""
    box = mark.bounds()
    nearby = 120 / scale
    region = box.adjusted(-nearby, -nearby, nearby, nearby)
    targets = [rect for rect in map(Mark.bounds, others) if region.intersects(rect)]
    guides = []
    for horizontal in (True, False):
        def anchors(rect):
            if horizontal:
                return rect.left(), rect.center().x(), rect.right()
            return rect.top(), rect.center().y(), rect.bottom()

        best = None
        source = anchors(box)
        for target in targets:
            dest = anchors(target)
            # Match centers to centers, edges to either edge.
            for i, j in ((1, 1), (0, 0), (2, 2), (0, 2), (2, 0)):
                delta = dest[j] - source[i]
                if abs(delta) * scale > 5:
                    continue
                rank = (abs(delta), i != j, (target.center() - box.center()).manhattanLength())
                if best is None or rank < best[0]:
                    best = rank, delta, dest[j], target
        if best is None:
            continue
        _, delta, dest, target = best
        offset = QPointF(delta, 0) if horizontal else QPointF(0, delta)
        candidate = mark.moved(offset)
        if candidate.fit(image_rect).bounds() != candidate.bounds():
            continue
        mark = candidate
        extent = target.united(mark.bounds())
        if horizontal:
            guides.append(QLineF(dest, extent.top(), dest, extent.bottom()))
        else:
            guides.append(QLineF(extent.left(), dest, extent.right(), dest))
    return mark, guides

"""Crop handles use widget coordinates, but the pending rectangle is always in image pixels."""
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QRegion


CURSORS = {
    'l': Qt.SizeHorCursor, 'r': Qt.SizeHorCursor,
    't': Qt.SizeVerCursor, 'b': Qt.SizeVerCursor,
    'lt': Qt.SizeFDiagCursor, 'rb': Qt.SizeFDiagCursor,
    'rt': Qt.SizeBDiagCursor, 'lb': Qt.SizeBDiagCursor,
}


def display_rect(area, bounds, target):
    # Scale exclusive edges so the full image maps exactly onto the target.
    def x(px):
        return target.left() + round(px * target.width() / bounds.width())

    def y(px):
        return target.top() + round(px * target.height() / bounds.height())

    left, top = x(area.left()), y(area.top())
    return QRect(left, top, max(1, x(area.right()+1)-left), max(1, y(area.bottom()+1)-top))


def handles(rect):
    return {'lt': rect.topLeft(), 'rt': rect.topRight(),
            'lb': rect.bottomLeft(), 'rb': rect.bottomRight(),
            'l': QPoint(rect.left(), rect.center().y()), 'r': QPoint(rect.right(), rect.center().y()),
            't': QPoint(rect.center().x(), rect.top()), 'b': QPoint(rect.center().x(), rect.bottom())}


def handle_at(rect, point):
    distances = {key: (point - pos).manhattanLength() for key, pos in handles(rect).items()}
    nearest = min(distances, key=distances.get)
    if distances[nearest] <= 13:
        return nearest
    if rect.adjusted(-6, -6, 6, 6).contains(point):
        if abs(point.x()-rect.left()) <= 5:
            return 'l'
        if abs(point.x()-rect.right()) <= 5:
            return 'r'
        if abs(point.y()-rect.top()) <= 5:
            return 't'
        if abs(point.y()-rect.bottom()) <= 5:
            return 'b'
    return None


def adjusted(area, bounds, handle, dx, dy):
    result = QRect(area)
    if 'l' in handle:
        result.setLeft(max(0, min(area.right(), area.left()+dx)))
    if 'r' in handle:
        result.setRight(min(bounds.right(), max(area.left(), area.right()+dx)))
    if 't' in handle:
        result.setTop(max(0, min(area.bottom(), area.top()+dy)))
    if 'b' in handle:
        result.setBottom(min(bounds.bottom(), max(area.top(), area.bottom()+dy)))
    return result


def draw(painter, target, rect, active):
    painter.save()
    painter.setClipRegion(QRegion(target) - QRegion(rect))
    painter.fillRect(target, QColor(8, 18, 36, 125))
    painter.setClipping(False)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor('#2063df'), 1))
    painter.drawRect(rect.adjusted(0, 0, -1, -1))
    for key, pos in handles(rect).items():
        w, h = (22, 7) if key in ('t', 'b') else (7, 22) if key in ('l', 'r') else (10, 10)
        grip = QRect(0, 0, w, h)
        grip.moveCenter(pos)
        painter.setPen(QPen(QColor('#1247ab' if active == key else '#2063df'), 1.5))
        painter.setBrush(QColor('#2063df' if active == key else '#ffffff'))
        painter.drawRoundedRect(grip, 3, 3)
    painter.restore()

"""Click-through recording outlines, one per intersected display."""
import sys
from math import ceil, floor

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QRegion
from PySide6.QtWidgets import QWidget

THICKNESS = 2


def window_area(target):
    if sys.platform == 'darwin':
        from niceshot.capture.picker import mac_windows
        return dict(mac_windows()).get(target.handle, QRect())
    from niceshot.video.desktop import window_bounds
    x, y, w, h = window_bounds(target)
    return QRect(x, y, w & ~1, h & ~1)


def outline(area, screen, sx, sy):
    # Origins stay in desktop coordinates. Scale only offsets within this screen.
    x, y = screen.x(), screen.y()
    left = x + floor((area.x() - x) / sx)
    top = y + floor((area.y() - y) / sy)
    right = x + ceil((area.right() + 1 - x) / sx)
    bottom = y + ceil((area.bottom() + 1 - y) / sy)
    local = QRect(left, top, right - left, bottom - top)
    if not local.intersects(screen):
        return QRect()
    d = THICKNESS
    return local.adjusted(-d, -d, d, d).intersected(screen)


class RecordingBorder(QWidget):
    def __init__(self, screen):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput |
                         Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setScreen(screen)

    def paintEvent(self, event):
        d = THICKNESS
        with QPainter(self) as painter:
            painter.setClipRegion(QRegion(self.rect()) - QRegion(self.rect().adjusted(d, d, -d, -d)))
            painter.fillRect(self.rect(), QColor('#ef3340'))

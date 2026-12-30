"""One frozen image per display, with a single active region selection."""
from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import QApplication

from niceshot.i18n import tr
from niceshot.platform.native import MAC
from niceshot.ui.canvas import Canvas


def snapshot(screen):
    image = screen.grabWindow(0).toImage()
    if image.isNull():
        raise RuntimeError(tr('画面を取得できません。'))
    image.setDevicePixelRatio(1)
    return image


class RegionSelection(QObject):
    selected = Signal(object, object, object, object)
    finished = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.layers = {}
        self.active = None
        self.closing = False
        self.recording = False

    def begin(self, first, dialog=None):
        # Capture the cursor display first. Showing even one overlay before all
        # grabs complete can put selection UI into a neighbouring snapshot.
        screens = [first] + [s for s in QApplication.screens() if s != first]
        images = [(s, snapshot(s)) for s in screens]
        for screen, image in images:
            view = Canvas(image, overlay=True)
            view.recording = self.recording
            self.layers[view] = screen
            if dialog:
                view.setParent(dialog, view.windowFlags())
            view.setScreen(screen)
            view.setGeometry(screen.geometry())
            view.setMouseTracking(True)
            view.dimmed = screen == first
            view.installEventFilter(self)
            view.selected.connect(self.choose)
            screen.geometryChanged.connect(self.dismiss)
        self.active = next(iter(self.layers))
        app = QApplication.instance()
        app.screenRemoved.connect(self.dismiss)
        app.screenAdded.connect(self.dismiss)
        for view in reversed(self.layers):
            if MAC:
                view.show()
            else:
                view.showFullScreen()
        self.active.raise_()
        self.active.activateWindow()

    def eventFilter(self, view, event):
        if self.closing:
            return False
        kind = event.type()
        if kind == QEvent.Close:
            self.dismiss()
        elif kind in (QEvent.Enter, QEvent.MouseMove, QEvent.MouseButtonPress):
            if self.active is not None and self.active is not view:
                # Qt grabs the mouse for the pressed widget until release.
                if self.active.start is not None:
                    return True
                self.active.dimmed = False
                self.active.update()
                self.active = view
                view.dimmed = True
                view.update()
        return False

    def choose(self, frame, area):
        view = self.sender()
        if view is self.active:
            self.selected.emit(frame, area, self.layers[view], view.image.size())

    def dismiss(self):
        if self.closing:
            return
        self.closing = True
        for view in self.layers:
            view.hide()
            view.deleteLater()
        # Canvas emits selected immediately after close(). Keep its display
        # mapping until the current mouse event has finished.
        self.finished.emit()

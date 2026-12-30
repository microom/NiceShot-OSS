"""Prepare history exports without handing the recording itself to a drop target."""
from time import monotonic

from PySide6.QtCore import (QBuffer, QFile, QIODevice, QObject, QTemporaryDir,
                            QThreadPool, QTimer, Signal)
from PySide6.QtGui import QImage

from niceshot.video.backend import create_movie


class DragPng:
    """Keep one large selection encoded in memory. Never depend on the imported path."""
    def __init__(self, parent):
        self.key = None
        self.data = None
        self.pool = QThreadPool(parent)
        self.pool.setMaxThreadCount(1)

    def select(self, image):
        key = image.cacheKey() if image is not None else None
        if key == self.key:
            return
        self.pool.clear()
        self.key, self.data = key, None
        if image is None or not 4 * 1024**2 <= image.sizeInBytes() <= 64 * 1024**2:
            return
        snapshot = QImage(image)

        def encode():
            buf = QBuffer()
            if buf.open(QIODevice.WriteOnly) and snapshot.save(buf, 'PNG', 89):
                if self.key == key:
                    self.data = (key, buf.data())

        self.pool.start(encode)

    def write(self, image, path):
        cached = self.data
        if cached and cached[0] == image.cacheKey():
            file = QFile(path)
            data = cached[1]
            return file.open(QIODevice.WriteOnly) and file.write(data) == data.size() and file.flush()
        # PNG quality controls compression effort only. Do not block on a worker.
        return image.save(path, 'PNG', 100 if image.sizeInBytes() >= 4 * 1024**2 else -1)


class DragMovie(QObject):
    """Debounce trim changes and stage one selected range with a separate native player."""
    finished = Signal(bool)
    preparation_changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.request = self.active = self.ready = self.folder = None
        self.preparing_since = None
        self.delay = QTimer(self, singleShot=True, interval=450)
        self.delay.timeout.connect(self.begin)
        self.poll = QTimer(self, interval=100)
        self.poll.timeout.connect(self.tick)

    def select(self, clip, start=0., end=0.):
        key = (clip, start, end) if clip and (start != 0 or end != clip.duration) else None
        if self.request == key:
            return
        self.request = key
        self.ready = None
        self.preparing_since = monotonic() if key else None
        self.preparation_changed.emit()
        self.delay.stop()
        if not self.active:
            self.folder = None
            if key:
                self.delay.start()

    def source(self, clip, start, end):
        if start == 0 and end == clip.duration:
            return str(clip.path)
        self.select(clip, start, end)
        if self.ready == self.request:
            return self.path
        if not self.active and not self.delay.isActive():
            self.preparing_since = monotonic()
            self.preparation_changed.emit()
            self.delay.start()
        return None

    def begin(self):
        if not self.request or self.active:
            return
        self.active = self.request
        self.folder = QTemporaryDir()
        self.movie = None
        try:
            if not self.folder.isValid():
                raise OSError()
            self.path = self.folder.filePath('trim.mp4')
            clip = self.active[0]
            self.movie = create_movie(clip.fps)
            self.movie.prepare_thumbnail_(str(clip.path), False)
            self.since = monotonic()
            self.poll.start()
        except Exception:
            self.finish(False)

    def tick(self):
        state = self.movie.phase()
        if state == 'loading' and monotonic() - self.since < 30:
            return
        if state == 'ready' and self.active == self.request:
            self.movie.export_start_end_(self.path, *self.active[1:])
        elif state != 'exporting':
            self.finish(state == 'saved' and QFile.exists(self.path))

    def finish(self, success):
        self.poll.stop()
        if self.movie is not None:
            self.movie.close()
            self.movie = None
        completed, self.active = self.active, None
        if completed == self.request and success:
            self.ready = completed
        else:
            self.folder = None
        if completed == self.request:
            self.preparing_since = None
            self.preparation_changed.emit()
            self.finished.emit(success)
        elif self.request:
            self.delay.start()

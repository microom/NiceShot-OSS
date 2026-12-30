"""Windows recording and playback. One worker owns each movie's COM objects."""
from collections import deque
from queue import Queue, Empty
from threading import Event, Thread
from time import monotonic, sleep

from PySide6.QtCore import QBuffer, QIODevice, QRect, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QWidget

from niceshot.i18n import tr
from niceshot.video import desktop
from niceshot.video.media import TICKS, reader, runtime, writer


def png(image):
    data = QBuffer()
    data.open(QIODevice.WriteOnly)
    if not image.save(data, 'PNG'):
        raise ValueError('PNG')
    return bytes(data.data())


def record(path, rect, size, cursor, stop, started, fps, target=None):
    capture = desktop.capture(rect, cursor) if target is None else desktop.capture(rect, cursor, target)
    with capture as grab, writer(path, size, fps) as write:
        if target is not None:
            # The first WM_PRINT can return a blank surface until DWM repaints.
            for _ in range(2):
                if grab() is None:
                    raise RuntimeError(tr('対象のウィンドウを取得できません。'))
                sleep(0.03)
        start = monotonic()
        previous = None
        due = start
        while not stop.is_set():
            # Python 3.11+ sleep uses a high-resolution Windows timer.
            remaining = due - monotonic()
            if remaining > 0:
                sleep(remaining)
            if stop.is_set():
                break
            now = monotonic()
            frame = grab()
            if frame is None:
                if previous is None:
                    raise RuntimeError(tr('対象のウィンドウを取得できません。'))
                # Finalize frames already captured when the window closes or changes size.
                break
            if (frame.width(), frame.height()) != size:
                frame = frame.scaled(*size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if previous is None:
                started()
                timestamp = 0
            else:
                timestamp = round((now - start) * TICKS)
                write(previous, last, timestamp - last)
            previous, last = frame, timestamp
            due += 1 / fps
            if due <= now:
                due = now + 1 / fps
        if previous is not None:
            write(previous, last, max(TICKS // fps, round((monotonic() - start) * TICKS) - last))


def frames(source, start):
    """Decode from a keyframe, including the frame visible at start."""
    source.seek(start)
    current = source.read()
    while current:
        following = source.read()
        end = following[0] if following else source.duration
        if end > start:
            yield current[0], end, current[1]
        current = following


def trim(source, path, start, end, closing, fps=30):
    with writer(path, source.size, fps) as write:
        for time, until, image in frames(source, start):
            if closing.is_set():
                raise InterruptedError()
            if time >= end:
                break
            time = max(start, time)
            write(image, time - start, min(until, end) - time)
            if until >= end:
                break


class Preview(QWidget):
    def __init__(self, parent, movie):
        super().__init__(parent)
        self.movie = movie
        self.image = None
        self.timer = QTimer(self, interval=1000 // movie.fps, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()

    def refresh(self):
        if self.image is not self.movie.image:
            self.image = self.movie.image
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.palette().window())
        if self.image is not None:
            box = self.image.rect()
            box.setSize(box.size().scaled(self.size(), Qt.KeepAspectRatio))
            box.moveCenter(self.rect().center())
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(box, self.image)
        painter.end()


class Movie:
    def __init__(self, fps=30):
        self.fps = fps
        self.state = 'idle'
        self.error = ''
        self.image = self.thumbnail = self.extracted = None
        self.time = self.length = 0
        self.seek_id = self.decoded_seek_id = 0
        self.seek_time = 0
        self.running = False
        self.stop_capture = Event()
        self.closing = Event()
        self.commands = Queue()
        self.worker = None
        QApplication.instance().aboutToQuit.connect(self.close)

    def phase(self):
        return self.state

    def failure(self):
        return self.error

    def position(self):
        # The UI may poll between mouse release and completion of a slow seek.
        if self.decoded_seek_id != self.seek_id:
            return self.seek_time / TICKS
        return self.time / TICKS

    def duration(self):
        return self.length / TICKS

    def playing(self):
        return self.running

    def poster(self):
        return self.thumbnail

    def frame(self):
        return self.extracted

    def resetOperation(self):
        self.extracted = None
        self.state = 'ready'

    def start_display_rect_width_height_cursor_(self, path, display, rect, width, height, cursor):
        self.state = 'starting'
        self.launch(path, True, (rect, (width, height), cursor, None))

    def start_window(self, path, target, cursor):
        bounds = desktop.window_bounds(target)
        pixels = QRect(0, 0, *bounds[2:])
        rect, width, height = desktop.recording_geometry(pixels, pixels, bounds)
        self.state = 'starting'
        self.launch(path, True, (rect, (width, height), cursor, target))

    def prepare_thumbnail_(self, path, thumbnail):
        self.state = 'loading'
        self.launch(path, thumbnail, None)

    def launch(self, path, thumbnail, region):
        self.worker = Thread(target=self.run, args=(path, thumbnail, region), daemon=True)
        self.worker.start()

    def started(self):
        self.state = 'recording'

    def stop(self):
        self.state = 'stopping'
        self.stop_capture.set()

    def close(self):
        if self.closing.is_set():
            return
        self.closing.set()
        self.stop_capture.set()
        self.commands.put(('close', None))
        if self.worker:
            self.worker.join()
        self.image = None
        self.state = 'closed'

    def pause(self):
        self.running = False
        self.commands.put(('pause', None))

    def seek_(self, seconds):
        self.running = False
        self.seek_time = max(0, min(round(seconds * TICKS), self.length))
        self.seek_id += 1
        self.commands.put(('seek', (self.seek_id, self.seek_time)))

    def step_(self, count):
        self.running = False
        self.commands.put(('step', count))

    def play_(self, end):
        self.running = True
        self.commands.put(('play', round(end * TICKS)))

    def extractFrame(self):
        self.running = False
        self.state = 'extracting'
        self.commands.put(('extract', None))

    def export_start_end_(self, path, start, end):
        self.running = False
        self.state = 'exporting'
        self.commands.put(('export', (path, round(start * TICKS), round(end * TICKS))))

    def run(self, path, thumbnail, region):
        try:
            with runtime():
                if region:
                    rect, size, cursor, target = region
                    record(path, rect, size, cursor, self.stop_capture, self.started, self.fps, target)
                    if self.closing.is_set():
                        return
                    self.state = 'loading'
                with reader(path) as source:
                    self.playback(source, thumbnail)
        except Exception as exc:
            self.error = str(exc)
            self.running = False
            self.state = 'failed'

    def playback(self, source, thumbnail):
        self.length = source.duration
        stream = frames(source, 0)
        frame_start, until, self.image = next(stream)
        self.time = frame_start
        if thumbnail:
            self.thumbnail = png(self.image.scaled(960, 540, Qt.KeepAspectRatio))
        self.state = 'ready'
        deadline = None
        pending = deque()
        while not self.closing.is_set():
            try:
                delay = None if deadline is None else max(0, deadline - monotonic())
                action, arg = pending.popleft() if pending else self.commands.get(timeout=delay)
            except Empty:
                if until >= end:
                    self.running = False
                    deadline = None
                else:
                    frame_start, until, self.image = next(stream)
                    self.time = frame_start
                    deadline = clock + min(until, end) / TICKS
                continue
            deadline = None
            if action == 'play':
                end = min(arg, self.length)
                clock = monotonic() - self.time / TICKS
                deadline = clock + min(until, end) / TICKS
            elif action in ('seek', 'step'):
                if action == 'step':
                    arg = frame_start - 1 if arg < 0 else until
                else:
                    # Only the latest pointer position matters during a scrub.
                    while not self.commands.empty():
                        command = self.commands.get_nowait()
                        if command[0] != 'seek':
                            pending.append(command)
                            break
                        arg = command[1]
                    seek_id, arg = arg
                target = max(0, min(arg, self.length - 1))
                stream = frames(source, target)
                frame_start, until, self.image = next(stream)
                # A click can land anywhere inside a frame. Keep that exact time
                # for the playhead, but step from the decoded frame boundary.
                if action == 'seek':
                    self.time = arg
                    self.decoded_seek_id = seek_id
                else:
                    self.time = frame_start
            elif action == 'extract':
                try:
                    self.extracted = png(self.image)
                    self.state = 'extracted'
                except Exception as exc:
                    self.error, self.state = str(exc), 'frameFailed'
            elif action == 'export':
                try:
                    trim(source, *arg, self.closing, self.fps)
                    result = 'saved'
                except Exception as exc:
                    self.error, result = str(exc), 'exportFailed'
                if not self.closing.is_set():
                    stream = frames(source, frame_start)
                    frame_start, until, self.image = next(stream)
                    self.state = result

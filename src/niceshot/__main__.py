import sys
import niceshot


def check_runtime():
    """Exercise bundled libraries without creating the resident app or registering hotkeys."""
    from io import BytesIO
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    from niceshot.main import icon, notices
    from niceshot.export.images import encode

    app = QApplication([sys.argv[0]])
    image = icon().pixmap(64, 64).toImage()
    entries = notices()
    if image.isNull() or not entries or not all(entry[-1].strip() for entry in entries):
        return 1
    for fmt in ('png', 'jpeg'):
        stream = BytesIO()
        encode(image, stream, fmt)
        if QImage.fromData(stream.getvalue()).size() != image.size():
            return 1
    if '--check-video' in sys.argv:
        from concurrent.futures import ThreadPoolExecutor
        # Qt initializes the Windows UI thread as an STA. Media Foundation uses an MTA.
        with ThreadPoolExecutor(max_workers=1) as worker:
            result = worker.submit(check_video, image).result()
            if result:
                return result
    QTimer.singleShot(500, app.quit)
    return app.exec()


def check_video(image):
    from PySide6.QtGui import QImage
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from threading import Event
    from niceshot.video.backend import available
    from niceshot.video.media import TICKS, reader, runtime, writer
    from niceshot.video.windows import trim

    if not available():
        return 2
    with TemporaryDirectory() as directory, runtime():
        src = str(Path(directory) / 'synthetic.mp4')
        dst = str(Path(directory) / 'trim.mp4')
        frame = image.scaled(322, 182).convertToFormat(QImage.Format_RGB32)
        with writer(src, (322, 182)) as write:
            for i in range(30):
                write(frame, i * TICKS // 30, TICKS // 30)
        with reader(src) as source:
            trim(source, dst, TICKS // 4, 3 * TICKS // 4, Event())
        with reader(dst) as source:
            if abs(source.duration - TICKS // 2) > TICKS // 30 or source.read()[1].size() != frame.size():
                return 3


def run():
    event = open_event = record_event = None
    recording = False
    manual = not sys.argv[1:]
    args = []
    if sys.platform == 'win32' and sys.argv[1:] in (['--check-runtime'], ['--check-video']):
        sys.exit(check_runtime())
    if sys.platform == 'win32' and sys.argv[1:] != ['--smoke-test']:
        from niceshot.platform.screenclip import (OPEN_EVENT, RECORD_EVENT, ClipEvent,
                                                  is_clip_request, is_record_request)
        args = sys.argv[1:]
        if args == ['--startup']:
            args = []
        elif args:
            if args[0] == '--screenclip':
                args = args[1:]
            recording = is_record_request(args)
            if recording and not niceshot.VIDEO_ENABLED:
                return
            if not recording and not is_clip_request(args):
                return
            del sys.argv[1:]
        # Create the editor and recording channels before claiming the single-instance event.
        # A second launch during initialization can then queue a request.
        open_event = ClipEvent(OPEN_EVENT)
        record_event = ClipEvent(RECORD_EVENT)
        event = ClipEvent()
        if args:
            (record_event if recording else event).trigger()
        if event.existing:
            if manual:
                open_event.trigger()
            record_event.close()
            open_event.close()
            event.close()
            return

    from niceshot.main import main
    main(event, open_event=open_event, record_event=record_event, capture_requested=bool(args))

if __name__ == '__main__':
    run()

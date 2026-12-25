import sys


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
    QTimer.singleShot(500, app.quit)
    return app.exec()


def run():
    event = open_event = None
    manual = not sys.argv[1:]
    args = []
    if sys.platform == 'win32' and sys.argv[1:] == ['--check-runtime']:
        sys.exit(check_runtime())
    if sys.platform == 'win32' and sys.argv[1:] != ['--smoke-test']:
        from niceshot.platform.screenclip import OPEN_EVENT, ClipEvent, is_clip_request
        args = sys.argv[1:]
        if args == ['--startup']:
            args = []
        elif args:
            if args[0] == '--screenclip':
                args = args[1:]
            if not is_clip_request(args):
                return
            del sys.argv[1:]
        # Create the editor channel before claiming the single-instance event.
        # A second launch during initialization can then queue a request.
        open_event = ClipEvent(OPEN_EVENT)
        event = ClipEvent()
        if args:
            event.trigger()
        if event.existing:
            if manual:
                open_event.trigger()
            open_event.close()
            event.close()
            return

    from niceshot.main import main
    main(event, open_event=open_event, capture_requested=bool(args))

if __name__ == '__main__':
    run()

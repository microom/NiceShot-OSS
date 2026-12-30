"""Select the native recording stack without loading the other OS's libraries."""
import sys
import niceshot

VIDEO = 3
VIDEO_SCREEN = 4
VIDEO_WINDOW = 5
VIDEO_MODES = (VIDEO, VIDEO_SCREEN, VIDEO_WINDOW)

if sys.platform == 'darwin':
    from niceshot.video.macos import available as supported, attach_player, movie_class, recording_geometry, display_id

    def create_movie(fps=30):
        movie = movie_class().alloc().init()
        movie.setRecordingFPS_(fps)
        return movie

    def start_window(movie, path, target, cursor):
        window, owner = target.handle
        movie.start_window_owner_cursor_(path, window, owner, cursor)

    def region(screen, area, pixels):
        geometry = screen.geometry()
        return display_id(geometry), *recording_geometry(area, pixels, geometry)

    def protect_controls(button):
        # ScreenCaptureKit excludes the entire application.
        pass

elif sys.platform == 'win32':
    from niceshot.video import desktop, media
    from niceshot.video.windows import Movie, Preview

    def supported():
        if sys.getwindowsversion().build < 19041:
            return False
        try:
            media.libraries()
        except OSError:
            return False
        return True

    def create_movie(fps=30):
        return Movie(fps)

    def start_window(movie, path, target, cursor):
        movie.start_window(path, target, cursor)

    def region(screen, area, pixels):
        display = desktop.display_id(screen)
        return display, *desktop.recording_geometry(area, pixels, display)

    def protect_controls(button):
        desktop.checked(desktop.exclude(int(button.winId()), 0x11))

    def attach_player(movie, widget):
        from PySide6.QtWidgets import QVBoxLayout
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(Preview(widget, movie))

else:
    def supported():
        return False

    def unavailable(*args):
        raise RuntimeError('Video recording unavailable')

    create_movie = region = protect_controls = attach_player = start_window = unavailable


def available():
    return niceshot.VIDEO_ENABLED and supported()

"""Small PyObjC bridge to the native recorder. All calls run on Qt's main thread."""
import ctypes
from functools import lru_cache
from pathlib import Path
import platform
import sys

from niceshot.i18n import tr

VIDEO = 3


def library():
    root = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[3] / 'build'
    return root / 'NiceShotVideo.dylib'


def available():
    return (sys.platform == 'darwin' and int(platform.mac_ver()[0].split('.')[0]) >= 15
            and library().is_file())


@lru_cache(maxsize=1)
def movie_class():
    import objc

    ctypes.CDLL(str(library()))
    return objc.lookUpClass('NiceShotMovie')


def recording_geometry(area, pixels, screen):
    # Qt's overlay returns native pixels. SCStream expects display-local points.
    if area.width() < 16 or area.height() < 16 or not pixels.contains(area):
        raise ValueError(tr('録画範囲をもう少し大きくしてください。'))
    sx, sy = screen.width() / pixels.width(), screen.height() / pixels.height()
    rect = ((area.x() * sx, area.y() * sy), (area.width() * sx, area.height() * sy))
    factor = min(1, 3840 / max(area.width(), area.height()), 2160 / min(area.width(), area.height()))
    return rect, max(16, int(area.width() * factor) // 2 * 2), max(16, int(area.height() * factor) // 2 * 2)


def display_id(geometry):
    import Quartz

    error, displays, count = Quartz.CGGetDisplaysWithPoint(geometry.center().toTuple(), 1, None, None)
    if error or not count:
        raise RuntimeError(tr('画面を取得できません。'))
    return displays[0]


def attach_player(movie, widget):
    import objc

    # QWidget.winId() is an NSView pointer on Cocoa.
    movie.attach_(objc.objc_object(c_void_p=int(widget.winId())))

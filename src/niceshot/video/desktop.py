"""Physical-pixel region capture on a Windows desktop, including layered windows."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager, ExitStack
import struct

from PySide6.QtGui import QImage

from niceshot.i18n import tr

user = c.WinDLL('user32', use_last_error=True)
gdi = c.WinDLL('gdi32', use_last_error=True)


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


P, I = c.c_void_p, c.c_int
get_dc = bind(user, 'GetDC', P, P)
release_dc = bind(user, 'ReleaseDC', I, P, P)
memory_dc = bind(gdi, 'CreateCompatibleDC', P, P)
delete_dc = bind(gdi, 'DeleteDC', I, P)
select = bind(gdi, 'SelectObject', P, P, P)
delete = bind(gdi, 'DeleteObject', I, P)
dib = bind(gdi, 'CreateDIBSection', P, P, P, I, P, P, w.DWORD)
blit = bind(gdi, 'BitBlt', I, P, I, I, I, I, P, I, I, w.DWORD)
print_window = bind(user, 'PrintWindow', I, P, P, w.UINT)
window_rect = bind(user, 'GetWindowRect', I, P, c.POINTER(w.RECT))
client_rect = bind(user, 'GetClientRect', I, P, c.POINTER(w.RECT))
is_hung = bind(user, 'IsHungAppWindow', I, P)
draw = bind(user, 'DrawIconEx', I, P, I, I, P, I, I, I, P, I)
exclude = bind(user, 'SetWindowDisplayAffinity', I, P, w.DWORD)
monitor_info = bind(user, 'GetMonitorInfoW', I, P, P)
callback_type = c.WINFUNCTYPE(I, P, P, P, P)
enumerate_monitors = bind(user, 'EnumDisplayMonitors', I, P, P, callback_type, P)


class Monitor(c.Structure):
    _fields_ = [('size', w.DWORD), ('rect', w.RECT), ('work', w.RECT),
                ('flags', w.DWORD), ('device', w.WCHAR * 32)]


class Cursor(c.Structure):
    _fields_ = [('size', w.DWORD), ('flags', w.DWORD), ('handle', P), ('point', w.POINT)]


class Icon(c.Structure):
    _fields_ = [('icon', I), ('x', w.DWORD), ('y', w.DWORD), ('mask', P), ('bitmap', P)]


def display_id(screen):
    # Windows Qt keeps the native origin, but scales each display's size.
    # QScreen.name() can be a friendly label shared by multiple displays.
    monitors = {}

    @callback_type
    def collect(handle, dc, bounds, data):
        info = Monitor(size=c.sizeof(Monitor))
        if monitor_info(handle, c.byref(info)):
            r = info.rect
            monitors[r.left, r.top] = (r.left, r.top, r.right - r.left, r.bottom - r.top)
        return 1

    enumerate_monitors(None, None, collect, None)
    origin = screen.geometry().topLeft().toTuple()
    if origin not in monitors:
        raise RuntimeError(tr('画面を取得できません。'))
    return monitors[origin]


def window_bounds(target, *, client=False):
    if target.windows_owner() != target.owner:
        raise RuntimeError(tr('対象のウィンドウが変わりました。'))
    bounds = w.RECT()
    checked((client_rect if client else window_rect)(target.handle, c.byref(bounds)))
    return bounds.left, bounds.top, bounds.right - bounds.left, bounds.bottom - bounds.top


def recording_geometry(area, pixels, display):
    # Small H.264 regions fail at SetInputMediaType on Windows encoders.
    if min(area.width(), area.height()) < 48 or not pixels.contains(area):
        raise ValueError(tr('録画範囲をもう少し大きくしてください。'))
    x, y, w, h = display
    if (w, h) != (pixels.width(), pixels.height()):
        raise ValueError(tr('画面を取得できません。'))
    # Round inward so an odd selection cannot disclose pixels beyond the border.
    width, height = area.width() & ~1, area.height() & ~1
    factor = min(1, 3840 / max(width, height), 2160 / min(width, height))
    rect = (x + area.x(), y + area.y(), width, height)
    target = int(width * factor) & ~1, int(height * factor) & ~1
    if min(target) < 48:
        raise ValueError(tr('録画範囲をもう少し大きくしてください。'))
    return rect, *target


def draw_cursor(dc, x, y):
    cursor, icon = Cursor(size=c.sizeof(Cursor)), Icon()
    if user.GetCursorInfo(c.byref(cursor)) and cursor.flags == 1:
        if user.GetIconInfo(P(cursor.handle), c.byref(icon)):
            try:
                draw(dc, cursor.point.x - x - icon.x, cursor.point.y - y - icon.y,
                     cursor.handle, 0, 0, 0, None, 3)
            finally:
                if icon.bitmap:
                    delete(icon.bitmap)
                delete(icon.mask)


def checked(value):
    if not value:
        raise c.WinError(c.get_last_error())
    return value


def snapshot(target):
    """Keep the same client area as ImageGrab, including odd dimensions."""
    bounds = window_bounds(target, client=True)
    if min(bounds[2:]) <= 0:
        raise RuntimeError(tr('対象のウィンドウを取得できません。'))
    with capture(bounds, False, target, client=True) as grab:
        image = grab()
    if image is None:
        raise RuntimeError(tr('対象のウィンドウを取得できません。'))
    return image


@contextmanager
def capture(rect, cursor, target=None, *, client=False):
    x, y, width, height = rect
    with ExitStack() as stack:
        screen = checked(get_dc(None))
        stack.callback(release_dc, None, screen)
        dc = checked(memory_dc(screen))
        stack.callback(delete_dc, dc)
        header = struct.pack('<IiiHH24x', 40, width, -height, 1, 32)
        ptr = P()
        bitmap = checked(dib(screen, header, 0, c.byref(ptr), None, 0))
        stack.callback(delete, bitmap)
        previous = checked(select(dc, bitmap))
        stack.callback(select, dc, previous)
        buf = (c.c_byte * (width * height * 4)).from_address(ptr.value)

        def frame():
            if target is None:
                checked(blit(dc, 0, 0, width, height, screen, x, y, 0x40CC0020))
                if cursor:
                    draw_cursor(dc, x, y)
            else:
                # Render this HWND only. Never substitute desktop pixels on failure.
                try:
                    left, top, w_now, h_now = window_bounds(target, client=client)
                    size = (w_now, h_now) if client else (w_now & ~1, h_now & ~1)
                    if size != (width, height) or is_hung(target.handle):
                        return None
                    c.memset(ptr, 0, len(buf))
                    flags = 0x02  # PW_RENDERFULLCONTENT
                    if client:
                        flags |= 0x01  # PW_CLIENTONLY
                    checked(print_window(target.handle, dc, flags))
                    if target.windows_owner() != target.owner:
                        return None
                except (RuntimeError, OSError):
                    return None
                if cursor:
                    draw_cursor(dc, left, top)
            gdi.GdiFlush()
            return QImage(buf, width, height, QImage.Format_RGB32).copy()

        yield frame

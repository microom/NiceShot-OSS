"""Windows screen clipping activation. Only the local interactive picker is supported."""
import ctypes as c
from ctypes import wintypes as w
import re
import sys
from threading import Thread
from niceshot.i18n import tr

EVENT = r'Local\imoan.soft.NiceShot.ScreenClip.1'
RECORD_EVENT = r'Local\imoan.soft.NiceShot.RecordRegion.1'
OPEN_EVENT = r'Local\imoan.soft.NiceShot.OpenEditor.1'
NAME = 'NiceShot.ScreenClip'
PROGID = NAME + '.1'
CAPS = r'Software\imoan soft\NiceShot\ScreenClip\Capabilities'
CLASSES = 'Software\\Classes\\' + PROGID
APPS = r'Software\RegisteredApplications'


def is_clip_request(args):
    # Do not accept callback URLs, file paths, video requests or arbitrary switches.
    return len(args) == 1 and bool(re.fullmatch(
        r'ms-screenclip:(?://)?/?(?:\?source=hotkey)?', args[0], re.I | re.ASCII))


def is_record_request(args):
    # Accept only interactive shell requests, never callback or file parameters.
    return len(args) == 1 and bool(re.fullmatch(
        r'ms-screenclip:///?\?source=(?:screenrecorderhotkey(?:&type=recording)?|hotkey&type=recording)',
        args[0], re.I | re.ASCII))


def packaged():
    size = w.UINT()
    return c.windll.kernel32.GetCurrentPackageFullName(c.byref(size), None) == 122  # ERROR_INSUFFICIENT_BUFFER


def app_id():
    """Use the running package identity, including for test installations."""
    value = c.create_unicode_buffer(512)
    length = w.UINT(len(value))
    if c.windll.kernel32.GetCurrentApplicationUserModelId(c.byref(length), value) == 0:
        return value.value
    return ''


def defaults_url(is_packaged):
    base = 'ms-settings:defaultapps'
    if not is_packaged:
        return base + '?registeredAppUser=' + NAME
    from urllib.parse import quote
    identity = app_id()
    return base + '?registeredAUMID=' + quote(identity, safe='') if identity else base


def registration():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPS) as key:
            return winreg.QueryValueEx(key, NAME)[0] == CAPS
    except OSError:
        return False


def default_id():
    value = c.create_unicode_buffer(512)
    length = w.DWORD(len(value))
    # ASSOCF_IS_PROTOCOL, ASSOCSTR_PROGID
    result = c.windll.shlwapi.AssocQueryStringW(
        0x1000, 20, 'ms-screenclip', None, value, c.byref(length))
    if result == 0 and value.value and value.value.casefold() != 'ms-screenclip':
        return value.value
    # Windows can return the scheme itself. Read the explicit choice only.
    import winreg
    path = r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\ms-screenclip'
    for suffix in (r'\UserChoiceLatest\ProgId', r'\UserChoice'):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path + suffix) as key:
                return winreg.QueryValueEx(key, 'ProgId')[0]
        except FileNotFoundError:
            continue
        except OSError:
            return ''
    return 'ms-screenclip' if result == 0 else ''


def is_default():
    return default_id().casefold() == PROGID.casefold()


def package_is_default():
    import winreg
    handler = default_id()
    if not handler.startswith('AppX'):
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, handler + r'\Application') as key:
            owner = winreg.QueryValueEx(key, 'AppUserModelID')[0]
        return bool(owner) and owner.casefold() == app_id().casefold()
    except OSError:
        return False


def set_registration(enable):
    """Only edit our own app capabilities. Windows owns the association choice."""
    import winreg
    user = winreg.HKEY_CURRENT_USER
    exe = sys.executable
    entries = [
        (CLASSES, '', 'NiceShot'),
        (CLASSES, 'URL Protocol', ''),
        (CLASSES + r'\DefaultIcon', '', f'"{exe}",0'),
        (CLASSES + r'\shell\open\command', '', f'"{exe}" --screenclip "%1"'),
        (CAPS, 'ApplicationName', 'NiceShot (Portable)'),
        (CAPS, 'ApplicationDescription', tr('NiceShot で範囲を選択して撮影')),
        (CAPS, 'ApplicationIcon', f'"{exe}",0'),
        (CAPS + r'\URLAssociations', 'ms-screenclip', PROGID),
        (APPS, NAME, CAPS),
    ]
    if enable:
        for path, name, value in entries:
            with winreg.CreateKey(user, path) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    elif registration():
        current = default_id()
        if not current:
            raise OSError(tr('既定のアプリを確認できません。'))
        if current.casefold() == PROGID.casefold():
            return
        for path, name, _ in reversed(entries):
            try:
                with winreg.OpenKey(user, path, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
        for path in (CLASSES + r'\shell\open\command', CLASSES + r'\shell\open',
                     CLASSES + r'\shell', CLASSES + r'\DefaultIcon', CLASSES,
                     CAPS + r'\URLAssociations', CAPS):
            try:
                with winreg.OpenKey(user, path) as key:
                    empty = winreg.QueryInfoKey(key)[:2] == (0, 0)
                if empty:
                    winreg.DeleteKey(user, path)
            except FileNotFoundError:
                pass
    c.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)


class ClipEvent:
    """An auto-reset event carries one bit, never a URI or image."""
    def __init__(self, name=EVENT):
        self.api = c.WinDLL('kernel32', use_last_error=True)
        create = self.api.CreateEventW
        create.argtypes = [w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR]
        create.restype = w.HANDLE
        self.handle = create(None, False, False, name)
        self.existing = c.get_last_error() == 183  # ERROR_ALREADY_EXISTS
        if not self.handle:
            raise c.WinError(c.get_last_error())
        self.worker = None
        self.stopping = False

    def trigger(self):
        if not self.api.SetEvent(w.HANDLE(self.handle)):
            raise c.WinError(c.get_last_error())

    def listen(self, app, callback):
        def wait():
            while self.api.WaitForSingleObject(w.HANDLE(self.handle), -1) == 0:
                if self.stopping:
                    return
                callback()  # emits a queued Qt signal
        self.worker = Thread(target=wait, daemon=True)
        self.worker.start()
        app.aboutToQuit.connect(self.close)

    def close(self):
        if self.worker:
            self.stopping = True
            self.trigger()
            self.worker.join()
            self.worker = None
        if self.handle:
            self.api.CloseHandle(w.HANDLE(self.handle))
            self.handle = None

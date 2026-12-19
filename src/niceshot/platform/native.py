import ctypes as c
import sys
from PySide6.QtCore import QAbstractNativeEventFilter
from niceshot.i18n import tr

MAC = sys.platform == 'darwin'
KEYS = ('Ctrl + Alt + 4', 'Ctrl + Alt + 3', 'Ctrl + Alt + Shift + 4', 'Ctrl + Alt + 5')

if MAC:
    import Quartz as q
    import AppKit
    import objc

    class NiceShotReopenHandler(AppKit.NSObject):
        @objc.typedSelector(b'v@:@@')
        def reopen_withReplyEvent_(self, event, reply):
            self.callback()

    def install_reopen_handler(callback):
        # Handle only kAEReopenApplication, leaving Qt's other Apple events intact.
        handler = NiceShotReopenHandler.alloc().init()
        handler.callback = callback
        manager = AppKit.NSAppleEventManager.sharedAppleEventManager()
        manager.setEventHandler_andSelector_forEventClass_andEventID_(
            handler, b'reopen:withReplyEvent:', int.from_bytes(b'aevt', 'big'),
            int.from_bytes(b'rapp', 'big'))
        return handler

else:
    from ctypes import wintypes as w


def set_switcher_visible(visible):
    if MAC:
        app = AppKit.NSApplication.sharedApplication()
        policy = (AppKit.NSApplicationActivationPolicyRegular if visible
                  else AppKit.NSApplicationActivationPolicyAccessory)
        if app.activationPolicy() != policy:
            app.setActivationPolicy_(policy)


def ensure_window_visible(window):
    if MAC:
        return
    # STARTUPINFO can override the first ShowWindow with SW_HIDE even
    # though Qt already considers the widget visible.
    hwnd = w.HWND(int(window.winId()))
    user32 = c.windll.user32
    if not user32.IsWindowVisible(hwnd):
        user32.ShowWindow(hwnd, 5)  # SW_SHOW


def check_permission():
    if MAC and not q.CGPreflightScreenCaptureAccess():
        if not q.CGRequestScreenCaptureAccess():
            raise RuntimeError(tr('システム設定の「プライバシーとセキュリティ」で画面収録を許可し、NiceShotを再起動してください。'))


# Label, action index, virtual key. Extra bindings have independent OS IDs.
MAC_KEYS = (('⌘ ⇧ 4', 0, 21), ('⌘ ⇧ 3', 1, 20), ('⌘ ⇧ 5', 3, 23))
WINDOWS_KEYS = (('Print Screen', 0, 0x2c),)
EXTRA_KEYS = MAC_KEYS if MAC else WINDOWS_KEYS
EXTRA_BASE = len(KEYS)


def system_shortcuts(carbon):
    # Carbon's Copy rule gives us one reference in addition to PyObjC's wrapper.
    array = c.c_void_p()
    if carbon.CopySymbolicHotKeys(c.byref(array)) or not array:
        return None
    try:
        entries = objc.objc_object(c_void_p=array.value)
        return {item.get('kHISymbolicHotKeyCode') for item in entries
                if item.get('kHISymbolicHotKeyEnabled')
                and item.get('kHISymbolicHotKeyModifiers') == 0x300}
    finally:
        carbon.CFRelease(array)


class Hotkeys(QAbstractNativeEventFilter):
    def __init__(self, app, dispatch):
        super().__init__()
        self.refs = {}
        self.failed = []
        self.dispatch = dispatch
        if MAC:
            self.register_mac()
        else:
            app.installNativeEventFilter(self)
        for i, key in enumerate((21, 20, 21, 23) if MAC else map(ord, '4345')):
            modifiers = (0x1800 if MAC else 3)
            if i == 2:
                modifiers |= 0x200 if MAC else 4
            if not self.bind(i, key, modifiers):
                self.failed.append(KEYS[i])
        app.aboutToQuit.connect(self.unregister)

    def bind(self, index, code, modifiers):
        if MAC:
            if not self.handler:
                return False
            ref = c.c_void_p()
            if self.carbon.RegisterEventHotKey(code, modifiers, self.Pair(0x4e536874, index),
                                               self.target, 0, c.byref(ref)):
                return False
        else:
            ref = 101 + index
            if not c.windll.user32.RegisterHotKey(None, ref, 0x4000 | modifiers, code):
                return False
        self.refs[index] = ref
        return True

    def unbind(self, index):
        ref = self.refs.get(index)
        if ref is None:
            return True
        ok = (self.carbon.UnregisterEventHotKey(ref) == 0 if MAC else
              c.windll.user32.UnregisterHotKey(None, ref))
        if ok:
            del self.refs[index]
        return ok

    def update_extras(self, enabled):
        reserved = system_shortcuts(self.carbon) if MAC and any(enabled) else set()
        statuses = []
        for i, (_, _, code) in enumerate(EXTRA_KEYS):
            index = EXTRA_BASE + i
            if not enabled[i] or reserved is None or code in reserved:
                if not self.unbind(index):
                    status = '解除失敗'
                elif not enabled[i]:
                    status = 'オフ'
                else:
                    status = '確認できません' if reserved is None else 'macOS が使用中'
            elif index in self.refs or self.bind(index, code, 0x300 if MAC else 0):
                status = '登録済み'
            else:
                status = '登録できません'
            statuses.append(status)
        return statuses

    def route(self, index):
        if index in self.refs:
            self.dispatch(index if index < EXTRA_BASE else EXTRA_KEYS[index - EXTRA_BASE][1])

    def nativeEventFilter(self, kind, message):
        if not MAC and bytes(kind).startswith(b'windows'):
            msg = w.MSG.from_address(int(message))
            index = msg.wParam - 101
            if msg.message == 0x312 and index in self.refs:
                self.route(index)
                return True, 0
        return False, 0

    def register_mac(self):
        carbon = c.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
        self.carbon = carbon
        ptr = c.c_void_p
        uint = c.c_uint32
        class Pair(c.Structure):
            _fields_ = [('tag', uint), ('value', uint)]

        @c.CFUNCTYPE(c.c_int32, ptr, ptr, ptr)
        def receive(_, event, data):
            key = Pair()
            status = carbon.GetEventParameter(ptr(event), 0x2d2d2d2d, 0x686b6964,
                                              None, 8, None, c.byref(key))
            if status or key.tag != 0x4e536874:
                return -9874
            self.route(key.value)
            return 0

        self.Pair = Pair
        self.callback = receive
        carbon.GetApplicationEventTarget.restype = ptr
        self.target = ptr(carbon.GetApplicationEventTarget())
        self.handler = ptr()
        event = Pair(0x6b657962, 5)  # kEventClassKeyboard, kEventHotKeyPressed
        if carbon.InstallEventHandler(self.target, receive, 1, c.byref(event), None, c.byref(self.handler)):
            return
        carbon.RegisterEventHotKey.argtypes = [uint, uint, Pair, ptr, uint, c.POINTER(ptr)]

    def unregister(self):
        for index in list(self.refs):
            self.unbind(index)
        if MAC and self.handler:
            self.carbon.RemoveEventHandler(self.handler)
            self.handler = None

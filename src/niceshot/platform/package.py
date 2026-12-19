"""Read the identity of this process, even when a different Store build is installed."""
import ctypes
import re
import sys


def current_package():
    if sys.platform != 'win32':
        return None
    try:
        kernel = ctypes.WinDLL('kernel32')
        length = ctypes.c_uint32()
        get_name = kernel.GetCurrentPackageFullName
        if get_name(ctypes.byref(length), None) != 122:  # ERROR_INSUFFICIENT_BUFFER
            return None
        buffer = ctypes.create_unicode_buffer(length.value)
        if get_name(ctypes.byref(length), buffer):
            return None
        version = buffer.value.partition('_')[2].partition('_')[0]
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', version):
            return None
    except (AttributeError, OSError):
        return None
    origin = ctypes.c_int()
    try:
        result = kernel.GetStagedPackageOrigin(buffer, ctypes.byref(origin))
        store = result == 0 and origin.value == 3  # PackageOrigin_Store
    except (AttributeError, OSError):
        store = False
    return version, store

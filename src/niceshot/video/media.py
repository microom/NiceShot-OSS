"""Windows Media Foundation bindings for NiceShot's own silent H.264 files.

COM interfaces live on one MTA worker. Only Python-owned images leave it.
Method slots include IUnknown and (where applicable) IMFAttributes.
"""
import ctypes as c
from contextlib import contextmanager, ExitStack
from functools import lru_cache
from uuid import UUID

from PySide6.QtGui import QImage

P, U, L = c.c_void_p, c.c_uint32, c.c_int64
ref = c.byref
TICKS = 10_000_000
VIDEO_STREAM = 0xfffffffc
SOURCE = 0xffffffff


def guid(value):
    return (c.c_byte * 16).from_buffer_copy(UUID(value).bytes_le)


MAJOR = guid('48eba18e-f8c9-4687-bf11-0a74c9f96a8f')
SUBTYPE = guid('f7e34c9a-42e8-4714-b74b-cb29d72c35e5')
VIDEO = guid('73646976-0000-0010-8000-00aa00389b71')
RGB32 = guid('00000016-0000-0010-8000-00aa00389b71')
H264 = guid('34363248-0000-0010-8000-00aa00389b71')
SIZE = guid('1652c33d-d6b2-4012-b834-72030849a37d')
RATE = guid('c459a2e8-3d2c-4e44-b132-fee5156c7bb0')
ASPECT = guid('c6376a1e-8d0a-4027-be45-6d9a0ad39bb6')
INTERLACE = guid('e2724bb8-e676-4806-b4b2-a8d6efb44ccd')
BITRATE = guid('20332624-fb0d-4d9e-bd0d-cbf6786c102e')
STRIDE = guid('644b4e48-1e02-4516-b0eb-c01ca9d49ac6')
DURATION = guid('6c990d33-bb8e-477a-8598-0d5d96fcd88a')
PROCESSING = guid('fb394f3d-ccf1-42ee-bbb3-f9b845d5681d')
NULL_GUID = guid('00000000-0000-0000-0000-000000000000')


class Variant(c.Structure):
    _fields_ = [('vt', c.c_ushort), ('reserved', c.c_ushort * 3),
                ('value', L), ('padding', L)]


@lru_cache(maxsize=1)
def libraries():
    # Load only system libraries. N editions may lack the Media Feature Pack.
    return tuple(c.OleDLL(name, winmode=0x800) for name in ('mfplat.dll', 'mfreadwrite.dll'))


@contextmanager
def runtime():
    platform, _ = libraries()
    com = c.OleDLL('ole32.dll')
    com.CoInitializeEx(None, 0)
    try:
        platform.MFStartup(0x20070, 0)
        try:
            yield
        finally:
            platform.MFShutdown()
    finally:
        com.CoUninitialize()


class Interface(P):
    """Owning COM reference. All calls except Release return HRESULT."""
    def call(self, slot, *args):
        if not self.value:
            raise RuntimeError('Empty Media Foundation interface')
        table = c.cast(self, c.POINTER(c.POINTER(P)))[0]
        # All arguments here are pointers or explicitly sized ctypes scalars.
        types = [c.c_int if isinstance(arg, int) else type(arg) if isinstance(arg, (L, U))
                 else P for arg in args]
        fn = c.WINFUNCTYPE(c.c_long, P, *types)(table[slot])
        result = fn(self, *args)
        if result < 0 and slot != 2:
            raise OSError(f'Media Foundation 0x{result & 0xffffffff:08X} (slot {slot})')

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.value:
            self.call(2)
            self.value = None


def media_type(stack, subtype, size=None, fps=30):
    mt = stack.enter_context(Interface())
    libraries()[0].MFCreateMediaType(ref(mt))
    mt.call(24, MAJOR, VIDEO)  # SetGUID
    mt.call(24, SUBTYPE, subtype)
    if size:
        w, h = size
        mt.call(21, INTERLACE, 2)  # progressive
        for key, a, b in ((SIZE, w, h), (RATE, fps, 1), (ASPECT, 1, 1)):
            mt.call(22, key, L(a << 32 | b))
        if subtype is H264:
            mt.call(21, BITRATE, min(32_000_000, max(800_000, w * h * (8 if fps == 60 else 5))))
        else:
            mt.call(21, STRIDE, w * 4)
    return mt


@contextmanager
def writer(path, size, fps=30):
    """Yield a function taking a top-down RGB32 QImage and times in 100 ns."""
    platform, rw = libraries()
    with ExitStack() as stack:
        sink = stack.enter_context(Interface())
        rw.MFCreateSinkWriterFromURL(str(path), None, None, ref(sink))
        index = U()
        sink.call(3, media_type(stack, H264, size, fps), ref(index))
        sink.call(4, index, media_type(stack, RGB32, size, fps), None)
        sink.call(5)  # BeginWriting

        def write(image, timestamp, duration):
            if (image.width(), image.height()) != size or image.format() != QImage.Format_RGB32:
                raise ValueError('Expected RGB32 at the recording resolution')
            length = image.sizeInBytes()
            with Interface() as sample, Interface() as buffer:
                platform.MFCreateSample(ref(sample))
                platform.MFCreateMemoryBuffer(length, ref(buffer))
                ptr = P()
                buffer.call(3, ref(ptr), None, None)
                try:
                    c.memmove(ptr, c.addressof(c.c_char.from_buffer(image.bits())), length)
                finally:
                    buffer.call(4)
                buffer.call(6, length)
                sample.call(42, buffer)  # AddBuffer
                sample.call(36, L(timestamp))
                sample.call(38, L(duration))
                sink.call(6, index, sample)

        yield write
        sink.call(11)  # Finalize


@contextmanager
def reader(path):
    platform, rw = libraries()
    with ExitStack() as stack:
        attr = stack.enter_context(Interface())
        platform.MFCreateAttributes(ref(attr), 1)
        attr.call(21, PROCESSING, 1)
        source = stack.enter_context(Interface())
        rw.MFCreateSourceReaderFromURL(str(path), attr, ref(source))
        source.call(7, U(VIDEO_STREAM), None, media_type(stack, RGB32))
        mt = stack.enter_context(Interface())
        source.call(6, U(VIDEO_STREAM), ref(mt))
        size = L()
        mt.call(8, SIZE, ref(size))
        w, h = divmod(size.value, 1 << 32)
        duration = Variant()
        source.call(12, U(SOURCE), DURATION, ref(duration))
        if duration.vt != 21 or duration.value <= 0 or not (0 < w <= 3840 and 0 < h <= 3840):
            raise ValueError('Invalid recording')
        yield Reader(source, (w, h), duration.value)


class Reader:
    def __init__(self, source, size, duration):
        self.source, self.size, self.duration = source, size, duration

    def seek(self, time):
        pos = Variant(vt=20, value=time)
        self.source.call(8, NULL_GUID, ref(pos))

    def read(self):
        flags, time = U(), L()
        while True:
            with Interface() as sample:
                self.source.call(9, U(VIDEO_STREAM), 0, None, ref(flags), ref(time), ref(sample))
                if flags.value & 1:
                    raise OSError('Video decode failed')
                if flags.value & 2:
                    return None
                if not sample.value:
                    continue
                with Interface() as buf:
                    sample.call(41, ref(buf))  # ConvertToContiguousBuffer
                    ptr, length = P(), U()
                    buf.call(3, ref(ptr), None, ref(length))
                    try:
                        w, h = self.size
                        # Source Reader can return an RGB plane with H.264 macroblock padding.
                        pitch = w * 4
                        if length.value != pitch * h:
                            pitch = ((w + 15) & ~15) * 4
                            if length.value != pitch * ((h + 15) & ~15):
                                raise ValueError('Unexpected decoded stride')
                        image = QImage(w, h, QImage.Format_RGB32)
                        target = P(c.addressof(c.c_char.from_buffer(image.bits())))
                        libraries()[0].MFCopyImage(target, w * 4, ptr, pitch, w * 4, h)
                        return time.value, image
                    finally:
                        buf.call(4)

"""Play a bundled capture cue without extracting audio to disk."""
import sys
from pathlib import Path
from threading import Lock, Thread

from PySide6.QtWidgets import QApplication

try:
    from _niceshot_audio import WAV
except ImportError:
    WAV = b''
    if not getattr(sys, 'frozen', False):
        try:
            WAV = (Path(__file__).resolve().parents[3] / 'assets/sounds/capture.wav').read_bytes()
        except OSError:
            pass  # Source distributions can use the system sound.

_playing = Lock()
_mac_sound = None


def _play_windows():
    import winsound
    # SND_MEMORY requires synchronous playback. Keep it off the UI thread.
    with _playing:
        try:
            winsound.PlaySound(WAV, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except RuntimeError:
            pass  # No audio device available.


def play_capture_sound():
    global _mac_sound
    if not WAV:
        QApplication.beep()
    elif sys.platform == 'win32':
        if not _playing.locked():
            Thread(target=_play_windows, daemon=True).start()
    elif sys.platform == 'darwin':
        from AppKit import NSSound
        from Foundation import NSData
        if _mac_sound is None:
            data = NSData.dataWithBytes_length_(WAV, len(WAV))
            _mac_sound = NSSound.alloc().initWithData_(data)
        if _mac_sound is not None:
            _mac_sound.stop()
            _mac_sound.play()

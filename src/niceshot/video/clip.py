from dataclasses import dataclass
from pathlib import Path
from weakref import finalize
from tempfile import TemporaryDirectory

from PySide6.QtGui import QImage


@dataclass(eq=False)
class VideoClip:
    # Ownership follows the entry, including while it is recoverable after Delete.
    folder: TemporaryDirectory
    poster: QImage
    duration: float
    start: float
    end: float
    position: float = 0.
    fps: int = 30

    def __post_init__(self):
        # Remove the temporary MP4 on eviction or normal interpreter shutdown.
        finalize(self, self.folder.cleanup)

    @property
    def path(self):
        return Path(self.folder.name) / 'Recording.mp4'

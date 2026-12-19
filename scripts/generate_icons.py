"""Regenerate the checked-in app icons on macOS with python scripts/generate_icons.py."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ICONS = Path(__file__).resolve().parents[1] / 'assets' / 'icons'


def render(size, path):
    svg = QSvgRenderer(str(ICONS / ('Tray.svg' if size <= 32 else 'NiceShot.svg')))
    if not svg.isValid():
        raise ValueError('Invalid icon SVG')
    side = max(256, size)
    image = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        svg.render(painter)
    if not image.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).save(str(path)):
        raise OSError(path)


def generate(tmp):
    iconset = tmp / 'NiceShot.iconset'
    iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        render(size, iconset / f'icon_{size}x{size}.png')
        render(size * 2, iconset / f'icon_{size}x{size}@2x.png')
    subprocess.run(['iconutil', '-c', 'icns', '-o', str(ICONS / 'NiceShot.icns'),
                    str(iconset)], check=True)
    images = []
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        path = tmp / f'{size}.png'
        render(size, path)
        with Image.open(path) as image:
            images.append(image.convert('RGBA'))
    images[-1].save(ICONS / 'NiceShot.ico', sizes=[im.size for im in images],
                    append_images=images[:-1])


if __name__ == '__main__':
    with TemporaryDirectory() as directory:
        generate(Path(directory))

"""Verify Qt archives and package them locally. Use --download to fetch missing files."""
import argparse
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://download.qt.io/archive/qt/6.8/6.8.3/submodules/'
PYSIDE = 'https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/'
PSL = 'https://raw.githubusercontent.com/publicsuffix/list/47264b57765919188b9f4144de8d95cf77e1b6dc/'
# SHA-256 from the Qt distribution and the PSL revision referenced by qtbase.
SOURCES = {
    BASE + 'qtbase-everywhere-src-6.8.3.tar.xz': '56001b905601bb9023d399f3ba780d7fa940f3e4861e496a7c490331f49e0b80',
    BASE + 'qtsvg-everywhere-src-6.8.3.tar.xz': '35eb516460f00f264eb504baa253432384351cf23fb9980a5857190e8deef438',
    BASE + 'qtimageformats-everywhere-src-6.8.3.tar.xz': '049bfb99845e4801672aca07c3c4fc4c140f932a3a33faa899419579e33ef1c8',
    PYSIDE + 'pyside-setup-everywhere-src-6.8.3.tar.xz': 'd2c896f7f1a6a7ea4c9f98cfe317272fd139703ddf612b86999f09e48aeef0e6',
    PSL + 'public_suffix_list.dat': '6191286505f456f850fef3dbb88474a28cbf11215cd5395b2c425afdbd0efb29',
}


def prepare(download=False):
    cache = ROOT / 'dist/qt-sources-6.8.3'
    cache.mkdir(parents=True, exist_ok=True)
    files = {}
    checksums = []
    for url, digest in SOURCES.items():
        name = url.rsplit('/', 1)[1]
        path = cache / name
        if not path.exists() and download:
            with urlopen(url, timeout=120) as response:
                data = response.read()
        else:
            data = path.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f'SHA-256 mismatch for {name}')
        if not path.exists():
            path.write_bytes(data)
        files[name] = data
        checksums.append(f'{digest}  {name}\n')
    files['SHA256SUMS'] = ''.join(checksums).encode()
    files['SOURCES.txt'] = ('\n'.join(SOURCES) + '\n').encode()
    for name in ('GPL-3.0-only', 'LGPL-3.0-only', 'qt-network'):
        files[name + '.txt'] = (ROOT / 'assets/licenses' / (name + '.txt')).read_bytes()
    target = cache.parent / 'NiceShot-Qt-6.8.3-sources.zip'
    with ZipFile(target, 'w') as archive:
        for name, data in files.items():
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    print(sha256(target.read_bytes()).hexdigest(), target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    prepare(parser.parse_args().download)

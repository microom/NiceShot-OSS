"""Collect notices from the build interpreter, then read them offline in the app."""
import json
import sys
from pathlib import Path

from niceshot import COPYRIGHT, SOURCE_URL, __version__


def collect():
    from importlib.metadata import distribution, version
    import platform
    import sysconfig
    from PySide6.QtCore import qVersion

    assets = Path(__file__).resolve().parents[2] / 'assets' / 'licenses'

    def read(path):
        text = path.read_text(encoding='utf-8-sig').strip()
        if not text:
            raise ValueError(f'Empty license: {path}')
        return text

    def packaged(name):
        dist = distribution(name)
        for item in dist.files or ():
            if '.dist-info/' in str(item) and item.name.lower() in ('license', 'license.txt', 'copying.txt'):
                return read(Path(dist.locate_file(item)))
        raise FileNotFoundError(f'License text missing for {name}')

    qt = qVersion()
    pyside = version('PySide6-Essentials')
    if {qt, pyside, version('shiboken6')} != {'6.8.3'}:
        raise ValueError('Review assets/licenses for the new Qt / PySide6 / Shiboken6 version')
    gpl = read(assets / 'GPL-3.0-only.txt')
    qt_text = read(assets / 'LGPL-3.0-only.txt') + '\n\n' + gpl
    python = platform.python_version()
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if not python_license.exists():
        python_license = Path(sysconfig.get_path('stdlib')) / 'LICENSE.txt'
    entries = [
        ('NiceShot', 'GPL-3.0-only', __version__, SOURCE_URL,
         f'NiceShot {__version__}\n{COPYRIGHT}\n\n'
         'This program is free software. You may redistribute it and/or modify it under '
         'the GNU General Public License, version 3 only. It comes without any warranty. '
         'Third-party components retain their own licenses.\n\n' + gpl),
        ('Qt / PySide6 / Shiboken6', 'LGPL-3.0', f'Qt {qt} · PySide6 Essentials {pyside} · Shiboken6 {version("shiboken6")}',
         f'https://download.qt.io/archive/qt/{qt.rsplit(".", 1)[0]}/{qt}/submodules/',
         '© The Qt Company Ltd. and contributors\n'
         f'Qt for Python source (including Shiboken): https://download.qt.io/official_releases/'
         f'QtForPython/pyside6/PySide6-{pyside}-src/pyside-setup-everywhere-src-{pyside}.tar.xz\n'
         'You may replace the LGPL libraries and reverse engineer the application to debug '
         'changes to those libraries. See BUILD.md in the source distribution.\n\n' + qt_text),
        ('Python', 'PSF ほか', python, f'https://www.python.org/ftp/python/{python}/', read(python_license)),
        ('Pillow', 'MIT-CMU ほか', version('Pillow'), 'https://github.com/python-pillow/Pillow', packaged('Pillow')),
        ('PyInstaller', 'GPL-2.0+ / Bootloader Exception', version('PyInstaller'),
         'https://github.com/pyinstaller/pyinstaller', packaged('PyInstaller')),
    ]
    qt_sources = entries[0][3]
    for key, label in [('core', 'Core'), ('gui', 'GUI'), ('network', 'Network'),
                       ('images', '画像形式・SVG'), ('win', 'Windows'), ('mac', 'macOS')]:
        if key in ('win', 'mac') and sys.platform != {'win': 'win32', 'mac': 'darwin'}[key]:
            continue
        entries.append((f'Qt {label}', '第三者ライセンス', qt, qt_sources, read(assets / f'qt-{key}.txt')))
    entries.append(('Shiboken 内の Python', 'PSF', '3.7.0',
                    f'https://github.com/pyside/pyside-setup/tree/v{pyside}/sources/shiboken6',
                    read(assets / 'shiboken-python.txt')))
    entries.append(('Expat / libmpdec / zlib', 'Python 関連', f'(Python {python})',
                    f'https://github.com/python/cpython/tree/v{python}/Modules', read(assets / 'python-extras.txt')))
    if sys.platform == 'win32':
        import ssl
        if ssl.OPENSSL_VERSION_INFO[0] == 3:
            entries.append(('OpenSSL', 'Apache-2.0', '3.x',
                            'https://github.com/openssl/openssl', read(assets / 'openssl-3.txt')))
        entries.append(('Mesa / LLVM', 'MIT / NCSA ほか', '11.2.2 / 3.6.2',
                        'https://archive.mesa3d.org/older-versions/11.x/11.2.2/',
                        'LLVM: https://github.com/llvm/llvm-project/tree/llvmorg-3.6.2/llvm\n\n'
                        + read(assets / 'mesa-llvm.txt')))
    if sys.platform == 'darwin':
        core = version('pyobjc-core')
        entries.append(('PyObjC Core', 'MIT', core, f'https://github.com/ronaldoussoren/pyobjc/tree/v{core}',
                        read(assets / f'pyobjc-core-{core}.txt')))
        for framework in ('Cocoa', 'Quartz'):
            name = 'pyobjc-framework-' + framework
            entries.append(('PyObjC ' + framework, 'MIT', version(name),
                            'https://github.com/ronaldoussoren/pyobjc', packaged(name)))
    return entries


def notices():
    if getattr(sys, 'frozen', False):
        path = Path(sys._MEIPASS) / 'assets' / 'notices.json'
        return json.loads(path.read_text(encoding='utf-8'))
    return collect()


if __name__ == '__main__':
    Path(sys.argv[1]).write_text(json.dumps(collect(), ensure_ascii=False), encoding='utf-8')

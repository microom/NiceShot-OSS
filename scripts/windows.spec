"""Build the Windows 10+ desktop or portable package with PyInstaller."""
import sys
from pathlib import Path

root = Path(SPECPATH).parent
portable = '--portable' in sys.argv
crt = Path(sys.argv[sys.argv.index('--vc1444-dir') + 1]) if '--vc1444-dir' in sys.argv else None
work = root / 'build' / ('portable-vc1444' if crt else 'portable' if portable else '')
icons = root / 'assets/icons'
a = Analysis([str(root / 'src/niceshot/__main__.py')],
             pathex=[str(root / 'src'), str(work / 'generated')],
             datas=[(str(icons / '*.svg'), 'assets/icons'), (str(work / 'notices.json'), 'assets')])

# Windows 10+ supplies the Universal CRT. Never redistribute copies found on PATH.
def keep_binary(entry):
    name = Path(entry[0]).name.lower()
    if name == 'ucrtbase.dll' or name.startswith(('api-ms-win-core-', 'api-ms-win-crt-')):
        return False
    if name.startswith(('vcruntime', 'msvcp', 'concrt')) and name.endswith('.dll'):
        origin = Path(entry[1]).resolve()
        if not any(origin.is_relative_to(Path(base).resolve()) for base in (sys.prefix, sys.base_prefix)):
            raise ValueError(f'Unexpected VC runtime origin: {origin}')
    return True


a.binaries = [entry for entry in a.binaries if keep_binary(entry)]
if crt:
    from inventory import VCLIBS, is_vclib
    a.binaries = [entry for entry in a.binaries if not is_vclib(entry[0])]
    a.binaries.extend((name, str(crt / name), 'BINARY') for name in VCLIBS)
pyz = PYZ(a.pure)
payload = [a.binaries, a.datas] if portable else []
exe = EXE(pyz, a.scripts, *payload, [], name='NiceShot', console=False,
          icon=str(icons / 'NiceShot.ico'), exclude_binaries=not portable, upx=False)
if not portable:
    coll = COLLECT(exe, a.binaries, a.datas, name='NiceShot', upx=False)

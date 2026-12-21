"""Package the Windows x64 PyInstaller folder for Microsoft Store submission."""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pefile

from generate_icons import render
from inventory import VCLIBS, add_vc_notice, check_msix, is_vclib, verify_vc1444

ROOT = Path(__file__).resolve().parents[1]


def makeappx():
    sdk = Path(os.environ['ProgramFiles(x86)']) / 'Windows Kits/10/bin'
    tools = list(sdk.glob('10.0.*.0/x64/makeappx.exe'))
    if not tools:
        raise SystemExit('Install the Windows 10 or 11 SDK with MakeAppx.exe.')
    return max(tools, key=lambda path: tuple(map(int, path.parents[1].name.split('.'))))


def build(smoke_test=False, vc1444_dir=None):
    tool = makeappx()
    app = ROOT / 'dist/NiceShot'
    exe = app / 'NiceShot.exe'
    if not exe.is_file() or not (app / '_internal').is_dir():
        raise SystemExit('Run python scripts/build.py first.')
    with pefile.PE(str(exe), fast_load=True) as pe:
        if pe.FILE_HEADER.Machine != pefile.MACHINE_TYPE['IMAGE_FILE_MACHINE_AMD64']:
            raise SystemExit('NiceShot.exe must be x64.')

    output = ROOT / 'dist' / ('NiceShot-x64-vc1444.msix' if vc1444_dir else 'NiceShot-x64.msix')
    with tempfile.TemporaryDirectory(dir=ROOT / 'dist') as tmp:
        stage = Path(tmp) / 'package'
        stage.mkdir()
        shutil.copy2(exe, stage)
        shutil.copytree(app / '_internal', stage / '_internal',
                        ignore=lambda folder, names: [n for n in names if is_vclib(n)])
        shutil.copy2(Path(__file__).with_name('AppxManifest.xml'), stage)
        if vc1444_dir:
            verify_vc1444(VCLIBS, lambda n: (vc1444_dir / n).read_bytes())
            for name in VCLIBS:
                shutil.copy2(vc1444_dir / name, stage / name)
            add_vc_notice(stage / '_internal/assets/notices.json')
            manifest = stage / 'AppxManifest.xml'
            xml, count = re.subn(r'<PackageDependency\s+Name="Microsoft\.VCLibs\.140\.00\.UWPDesktop"[^>]*/>',
                                 '', manifest.read_text(encoding='utf-8'))
            if count != 1:
                raise ValueError('Expected one Desktop VCLibs declaration')
            manifest.write_text(xml, encoding='utf-8')
        assets = stage / 'Assets'
        assets.mkdir()
        for name, size in [('StoreLogo', 50), ('Square44x44Logo', 44), ('Square150x150Logo', 150)]:
            render(size, assets / f'{name}.png')
        package = Path(tmp) / output.name
        subprocess.run([tool, 'pack', '/d', stage, '/p', package], check=True)
        check_msix(package, app, bundled=bool(vc1444_dir))
        if smoke_test:
            print('Unpackaged startup only. Verify VCLibs separately with a registered package.')
            unpacked = Path(tmp) / 'unpacked'
            subprocess.run([tool, 'unpack', '/p', package, '/d', unpacked], check=True)
            subprocess.run([unpacked / 'NiceShot.exe', '--check-runtime'], cwd=unpacked,
                           check=True, timeout=90)
        package.replace(output)
    print(f'Unsigned MSIX: {output}')


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke-test', action='store_true', help='Test startup from the extracted MSIX')
    parser.add_argument('--vc1444-dir', type=Path, help='App-local trial with verified x64 VC143 release DLLs')
    args = parser.parse_args()
    build(args.smoke_test, args.vc1444_dir)

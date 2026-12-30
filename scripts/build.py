import argparse
import os
import platform
import plistlib
import re
import subprocess
import sys
from pathlib import Path

from PyInstaller.__main__ import run


def development_identity():
    override = os.environ.get('NICESHOT_SIGN_IDENTITY')
    if override:
        return override
    output = subprocess.check_output(
        ['/usr/bin/security', 'find-identity', '-v', '-p', 'codesigning'], text=True)
    identities = set(re.findall(r'([A-Fa-f0-9]{40}) "Apple Development:', output))
    if len(identities) == 1:
        return identities.pop()
    if identities:
        raise SystemExit('証明書が複数あります。NICESHOT_SIGN_IDENTITY に使用する証明書のSHA-1を指定してください。')
    raise SystemExit('Apple Development 証明書がありません。仮署名でビルドする場合は NICESHOT_SIGN_IDENTITY=- を指定してください。')


def build(portable=False, vc1444_dir=None, *, video_test=False):
    if vc1444_dir and not portable:
        raise SystemExit('Use --vc1444-dir with --portable or scripts/build_msix.py')
    root = Path(__file__).resolve().parents[1]
    src = root / 'src'
    dist = root / 'dist'
    work = root / 'build'
    if video_test:
        if sys.platform != 'win32' or portable:
            raise SystemExit('--video-test requires a Windows directory build')
        # Keep the registered MS-SCREENCLIP executable at its original path.
        dist = work / 'windows-video' / 'dist'
    if portable:
        if sys.platform != 'win32':
            raise SystemExit('--portable はWindows版専用です。')
        variant = 'portable-vc1444' if vc1444_dir else 'portable'
        work = work / variant
        dist = dist / variant
    work.mkdir(parents=True, exist_ok=True)
    # Compile the optional operation sound into PYZ, never ship a loose audio file.
    sound = root / 'build' / 'capture.wav'
    if not sound.is_file():
        sound = root / 'assets' / 'sounds' / 'capture.wav'
    audio = sound.read_bytes() if sound.is_file() else b''
    if audio and not (audio.startswith(b'RIFF') and audio[8:12] == b'WAVE'):
        raise ValueError(f'Expected a PCM WAV file in {sound}')
    generated = work / 'generated'
    generated.mkdir(exist_ok=True)
    (generated / '_niceshot_audio.py').write_text(f'WAV = {audio!r}\n', encoding='ascii')
    print('Capture sound:', 'embedded' if audio else 'system default', flush=True)
    notices = work / 'notices.json'
    subprocess.run([sys.executable, '-m', 'niceshot.notices', str(notices)], cwd=src, check=True)
    args = ['--workpath', str(work / 'pyinstaller'), '--distpath', str(dist), '--noconfirm']
    if sys.platform == 'win32':
        options = ['--portable'] if portable else []
        if vc1444_dir:
            from inventory import VCLIBS, add_vc_notice, verify_vc1444
            verify_vc1444(VCLIBS, lambda n: (vc1444_dir / n).read_bytes())
            add_vc_notice(notices)
            options.extend(['--vc1444-dir', str(vc1444_dir.resolve())])
        run([*args, str(root / 'scripts/windows.spec'), '--', *options])
    else:
        icons = root / 'assets' / 'icons'
        app_icon = icons / ('NiceShot.icns' if sys.platform == 'darwin' else 'NiceShot.ico')
        args.extend(['--paths', str(src), '--paths', str(generated),
                     '--specpath', str(work), '--windowed', '--onedir',
                     '--name=NiceShot', '--icon', str(app_icon),
                     '--add-data', f"{icons / '*.svg'}{os.pathsep}assets/icons",
                     '--add-data', f'{notices}{os.pathsep}assets',
                     '--osx-bundle-identifier=local.niceshot.app'])
        if sys.platform == 'darwin':
            if int(platform.mac_ver()[0].split('.')[0]) >= 15:
                movie = work / 'NiceShotVideo.dylib'
                subprocess.run(['xcrun', 'swiftc', '-swift-version', '5', '-O', '-emit-library',
                                '-target', platform.machine() + '-apple-macosx15.0',
                                '-module-name', 'NiceShotVideo', '-Xlinker', '-install_name',
                                '-Xlinker', '@rpath/' + movie.name,
                                str(src / 'niceshot/video/Movie.swift'), '-o', str(movie)], check=True)
                args.extend(['--add-binary', f'{movie}{os.pathsep}.'])
            identity = development_identity()
            if identity != '-':
                args.extend(['--codesign-identity', identity])
        run([*args, str(src / 'niceshot' / '__main__.py')])
    if sys.platform == 'win32':
        import json
        from inventory import inventory
        report = inventory(dist / ('NiceShot.exe' if portable else 'NiceShot'))
        if vc1444_dir:
            from PyInstaller.archive.readers import CArchiveReader
            archive = CArchiveReader(str(dist / 'NiceShot.exe'))
            verify_vc1444(archive.toc, archive.extract)
        (work / 'inventory.json').write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode())
    if sys.platform == 'darwin':
        bundle = dist / 'NiceShot.app'
        info = bundle / 'Contents/Info.plist'
        data = plistlib.loads(info.read_bytes())
        data['LSUIElement'] = True
        info.write_bytes(plistlib.dumps(data))
        # Editing Info.plist invalidates the outer signature. Keep the same identity.
        options = ['--options=runtime'] if identity != '-' else []
        subprocess.run(['codesign', '--force', '--sign', identity, '--timestamp=none',
                        *options, str(bundle)], check=True)
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(bundle)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--portable', action='store_true', help='Build a standalone Windows executable')
    parser.add_argument('--vc1444-dir', type=Path, help='Use verified x64 VC143 release DLLs for Portable')
    parser.add_argument('--video-test', action='store_true', help='Reuse the Windows video test install')
    args = parser.parse_args()
    build(args.portable, args.vc1444_dir, video_test=args.video_test)

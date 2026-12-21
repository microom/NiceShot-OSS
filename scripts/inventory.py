"""Read native Windows payloads and offline notices without launching NiceShot."""
import json
import re
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


# VS 2022 17.14, x64 Microsoft.VC143.CRT, release binaries only.
VCLIBS = {
    'msvcp140.dll': '0f885b509a685d2bbfa652fed26b5fb31d88fbdab0a978c641d1c7b8aa460aa9',
    'msvcp140_1.dll': 'bfad5aef4c63a669e3c140655cdfdf395b6c979b400a447bd5dcb65ed8826c3d',
    'msvcp140_2.dll': '3ea06f0ee098b4823cb79599df3780e7f23cce52c19aac31d2a0d47efe33a5e9',
    'vcruntime140.dll': 'd5e4d9a3e835fa679450145d6a7d94e36573a509317111904d9b3712c30d9066',
    'vcruntime140_1.dll': '1f2d41c4aa5db0bc33ebf7b66d72943a817d7ce6cbe880502a9403823633093f',
}
VC_NOTICE = [
    'Microsoft Visual C++ Runtime', 'Microsoft', '14.44.35211.0 (x64)',
    'https://github.com/microom/NiceShot-OSS/blob/main/docs/store/en.md',
    '© Microsoft Corporation. All rights reserved.\n\n'
    '以下の DLL は Microsoft のソフトウェアです。NiceShot 本体の GPL は適用されません。'
    '再頒布には別途 Microsoft の許諾が必要です。\n\n'
    'These Microsoft components are separate from the GPL-licensed NiceShot code. '
    'Redistribution requires separate rights from Microsoft.\n\n' + '\n'.join(VCLIBS)
]


def add_vc_notice(path):
    entries = json.loads(path.read_bytes())
    entries.append(VC_NOTICE)
    path.write_text(json.dumps(entries, ensure_ascii=False), encoding='utf-8')


def verify_vc1444(names, read):
    files = [p for p in names if is_vclib(p)]
    if sorted(files) != sorted(VCLIBS):
        raise ValueError('Expected exactly five VC runtime DLLs at the payload root')
    for name, digest in VCLIBS.items():
        if sha256(read(name)).hexdigest() != digest:
            raise ValueError(f'Unexpected VC 14.44 DLL: {name}')


def is_vclib(path):
    return Path(path).name.lower() in VCLIBS


def check_msix(package, desktop, *, bundled=False):
    with ZipFile(package) as archive:
        manifest = ElementTree.fromstring(archive.read('AppxManifest.xml'))
    dependencies = manifest.findall('./{*}Dependencies/{*}PackageDependency')
    if bundled:
        if any(d.get('Name', '').startswith('Microsoft.VCLibs.') for d in dependencies):
            raise ValueError('Unexpected VCLibs dependency in app-local trial')
        with ZipFile(package) as archive:
            verify_vc1444(archive.namelist(), archive.read)
    elif not any(d.get('Name') == 'Microsoft.VCLibs.140.00.UWPDesktop'
               and d.get('Publisher') == 'CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US'
               and d.get('MinVersion') == '14.0.33728.0' for d in dependencies):
        raise ValueError('Missing or incorrect Desktop VCLibs dependency')
    expected = inventory(desktop)
    expected['native'] = [p for p in expected['native'] if not is_vclib(p)]
    if bundled:
        expected['native'] = sorted(expected['native'] + list(VCLIBS))
        expected['components'].append(VC_NOTICE[:3])
    if inventory(package) != expected:
        raise ValueError('Only Desktop VCLibs may be omitted from the MSIX inventory')


def payload(target):
    if target.is_dir():
        root = target / '_internal'
        return [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()], \
            (root / 'assets/notices.json').read_bytes()
    if target.suffix.lower() == '.msix':
        with ZipFile(target) as package:
            return [p.removeprefix('_internal/') for p in package.namelist()], \
                package.read('_internal/assets/notices.json')
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(target))
    names = {p.replace('\\', '/'): p for p in archive.toc}
    return list(names), archive.extract(names['assets/notices.json'])


def inventory(target):
    paths, data = payload(target)
    native = sorted(p for p in paths if p.lower().endswith(('.dll', '.pyd')))
    entries = json.loads(data)
    if not entries or not all(e[4].strip() for e in entries):
        raise ValueError('Empty third-party notices')
    text = '\n'.join(e[4] for e in entries)
    required = {'GNU LESSER GENERAL PUBLIC LICENSE', 'University of Cambridge', 'Zoltan Herczeg',
                'HarfBuzz-NG', 'The FreeType Project', 'Stefan Krah', 'Expat', 'Shiboken'}
    if 'PySide6/opengl32sw.dll' in native:
        required.update(['Brian Paul', 'University of Illinois', 'VMware'])
    if any(p.lower().startswith(('libcrypto-3', 'libssl-3')) for p in native):
        required.update(['OpenSSL 3.x (Apache-2.0)', 'Apache License'])
    for file, credit in [('qjpeg', 'Independent JPEG Group'), ('qtiff', '#libtiff'),
                         ('qwebp', '#libwebp'), ('qsvg', '#xsvg'), ('qwindows', '#wintab'),
                         ('Qt6Network', '#psl-data')]:
        if any(p.endswith('/' + file + '.dll') for p in native):
            required.add(credit)
    missing = sorted(s for s in required if s not in text)
    if missing or 'PySide6/Qt6Core.dll' not in native:
        raise ValueError(f'Check Qt binaries and third-party notices in {target}: {missing}')
    return {'components': [entry[:3] for entry in entries], 'native': native,
            'qt_credits': sorted(re.findall(r'qt_attribution\.json #(\S+)', text))}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('target', type=Path, help='NiceShot folder, standalone EXE or MSIX')
    args = parser.parse_args()
    print(json.dumps(inventory(args.target), indent=2))

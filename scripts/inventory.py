"""Read native Windows payloads and offline notices without launching NiceShot."""
import json
import re
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


VCLIBS = {'msvcp140.dll', 'msvcp140_1.dll', 'msvcp140_2.dll',
          'vcruntime140.dll', 'vcruntime140_1.dll'}


def is_vclib(path):
    return Path(path).name.lower() in VCLIBS


def check_msix(package, desktop):
    with ZipFile(package) as archive:
        manifest = ElementTree.fromstring(archive.read('AppxManifest.xml'))
    dependencies = manifest.findall('./{*}Dependencies/{*}PackageDependency')
    if not any(d.get('Name') == 'Microsoft.VCLibs.140.00.UWPDesktop'
               and d.get('Publisher') == 'CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US'
               and d.get('MinVersion') == '14.0.33728.0' for d in dependencies):
        raise ValueError('Missing or incorrect Desktop VCLibs dependency')
    expected = inventory(desktop)
    expected['native'] = [p for p in expected['native'] if not is_vclib(p)]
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

import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from scripts.inventory import VCLIBS, check_msix, inventory, is_vclib, verify_vc1444


class InventoryTests(unittest.TestCase):
    def test_vc1444_rejects_wrong_layout_and_content(self):
        for names in ([], list(VCLIBS)[:-1], [*VCLIBS, 'PySide6/VCRUNTIME140.dll']):
            with self.assertRaisesRegex(ValueError, 'exactly five'):
                verify_vc1444(names, lambda _: b'')
        with self.assertRaisesRegex(ValueError, 'Unexpected VC'):
            verify_vc1444(VCLIBS, lambda _: b'unexpected')

    def test_msix_excludes_only_framework_dlls(self):
        manifest = (Path(__file__).resolve().parents[1] / 'scripts/AppxManifest.xml').read_bytes()
        credits = ('GNU LESSER GENERAL PUBLIC LICENSE University of Cambridge '
                   'Zoltan Herczeg HarfBuzz-NG The FreeType Project Stefan Krah Expat Shiboken')
        files = {'assets/notices.json': json.dumps([['Qt', '', '', '', credits]]).encode(),
                 'PySide6/Qt6Core.dll': b'', 'other.pyd': b'', 'VCRUNTIME140.dll': b'',
                 'PySide6/MSVCP140_2.dll': b'', 'shiboken6/vcruntime140_1.DLL': b''}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, data in files.items():
                target = root / '_internal' / name
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(data)
            package = root / 'test.msix'

            def verify(xml=manifest, keep_runtime=False, drop=None):
                with ZipFile(package, 'w') as archive:
                    archive.writestr('AppxManifest.xml', xml)
                    for name, data in files.items():
                        if name != drop and (keep_runtime or not is_vclib(name)):
                            archive.writestr('_internal/' + name, data)
                check_msix(package, root)

            verify()
            with self.assertRaisesRegex(ValueError, 'dependency'):
                verify(manifest.replace(b'CN=Microsoft Corporation', b'CN=NiceShot.Local'))
            with self.assertRaisesRegex(ValueError, 'inventory'):
                verify(keep_runtime=True)
            with self.assertRaisesRegex(ValueError, 'inventory'):
                verify(drop='other.pyd')

    def test_missing_credit_in_package(self):
        # Deliberately omit the graphics fallback's notices.
        credits = ('GNU LESSER GENERAL PUBLIC LICENSE University of Cambridge '
                   'Zoltan Herczeg HarfBuzz-NG The FreeType Project Stefan Krah Expat Shiboken')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sample.msix'
            with ZipFile(path, 'w') as package:
                package.writestr('_internal/PySide6/Qt6Core.dll', b'')
                package.writestr('_internal/PySide6/opengl32sw.dll', b'')
                package.writestr('_internal/assets/notices.json', json.dumps([['Qt', '', '', '', credits]]))
            with self.assertRaisesRegex(ValueError, 'Brian Paul'):
                inventory(path)

import unittest
from unittest.mock import Mock, patch

from niceshot.platform import package


class PackageTests(unittest.TestCase):
    @patch.object(package.sys, 'platform', 'win32')
    @patch.object(package.ctypes, 'WinDLL', create=True)
    def test_package_identity(self, load):
        kernel = load.return_value
        kernel.GetCurrentPackageFullName.return_value = 15700  # APPMODEL_ERROR_NO_PACKAGE
        self.assertIsNone(package.current_package())

        def name(length, buffer):
            if buffer is None:
                length._obj.value = 128
                return 122
            buffer.value = 'NiceShot.Local_1.12.3.4_x64__publisher'
            return 0

        def origin(buffer, value):
            value._obj.value = 3
            return 0

        kernel.GetCurrentPackageFullName.side_effect = name
        kernel.GetStagedPackageOrigin = Mock(side_effect=origin)
        self.assertEqual(package.current_package(), ('1.12.3.4', True))
        kernel.GetStagedPackageOrigin.side_effect = OSError
        self.assertEqual(package.current_package(), ('1.12.3.4', False))
        kernel.GetCurrentPackageFullName.side_effect = [122, 5]
        self.assertIsNone(package.current_package())

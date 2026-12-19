from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import install_mac as updater


class MacInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Path(tmp.name) / 'NiceShot.app'
        self.new = self.app.parent / 'stage' / self.app.name
        self.new.mkdir(parents=True)
        (self.new / 'new').touch()
        for name in ('signature', 'processes', 'stop', 'launch', 'subprocess.run'):
            mock = patch.object(updater.subprocess, 'run') if name == 'subprocess.run' else patch.object(updater, name)
            setattr(self, name.split('.')[-1], mock.start())
            self.addCleanup(mock.stop)
        self.processes.return_value = []

    def test_first_install(self):
        updater.replace(self.app, self.new)
        self.assertTrue((self.app / 'new').exists())
        self.stop.assert_not_called()
        self.launch.assert_called_once_with(self.app)

    def test_signature_change_preserves_running_app(self):
        self.app.mkdir()
        self.signature.side_effect = ['new', 'old']
        with self.assertRaises(RuntimeError):
            updater.replace(self.app, self.new)
        self.stop.assert_not_called()
        self.assertTrue(self.new.exists())

    def test_restore_running_app_if_startup_fails(self):
        self.app.mkdir()
        (self.app / 'old').touch()
        self.processes.side_effect = [[123], [], []]
        self.run.side_effect = updater.subprocess.TimeoutExpired('smoke-test', 30)
        with self.assertRaises(updater.subprocess.TimeoutExpired):
            updater.replace(self.app, self.new)
        self.assertTrue((self.app / 'old').exists())
        self.assertTrue((self.new / 'new').exists())
        self.launch.assert_called_once_with(self.app)

    def test_restore_after_launch_failure(self):
        self.app.mkdir()
        self.launch.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            updater.replace(self.app, self.new)
        self.assertTrue(self.app.exists())
        self.assertTrue((self.new / 'new').exists())

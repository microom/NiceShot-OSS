import sys
from threading import Event
import unittest
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from niceshot.platform import screenclip
from niceshot.__main__ import run


class ScreenClipTests(unittest.TestCase):
    def test_only_interactive_legacy_requests(self):
        for uri in ('ms-screenclip:', 'ms-screenclip://', 'ms-screenclip://?source=HotKey',
                    'MS-SCREENCLIP:///?source=hotkey'):
            self.assertTrue(screenclip.is_clip_request([uri]))
        for args in ([], ['ms-screenclip:', '--smoke-test'], ['ms-screenclip://capture/video'],
                     ['ms-screenclip://?source=HotKey&redirect-uri=https://example.org'],
                     ['ms-screenclip://discover'], ['https://example.org']):
            self.assertFalse(screenclip.is_clip_request(args))

    def test_activation_and_forwarding(self):
        import niceshot.main
        with patch.object(sys, 'platform', 'win32'), patch.object(screenclip, 'ClipEvent') as factory, \
                patch.object(niceshot.main, 'main') as main:
            event = factory.return_value
            event.existing = False
            with patch.object(sys, 'argv', ['NiceShot', '--screenclip', 'ms-screenclip://?source=HotKey']):
                run()
                self.assertEqual(sys.argv, ['NiceShot'])
            event.trigger.assert_called_once()
            main.assert_called_once_with(event, capture_requested=True)
            event.existing = True
            with patch.object(sys, 'argv', ['NiceShot', 'ms-screenclip:']):
                run()
            self.assertEqual(event.trigger.call_count, 2)
            event.close.assert_called_once()
            main.assert_called_once()
            with patch.object(sys, 'argv', ['NiceShot', '--screenclip', 'ms-screenclip://capture/video']):
                run()
            self.assertEqual(factory.call_count, 2)

    @unittest.skipUnless(sys.platform == 'win32', 'Requires Windows events')
    def test_event_before_and_after_listener_starts(self):
        name = screenclip.EVENT + str(uuid4())
        owner = screenclip.ClipEvent(name)
        self.addCleanup(owner.close)
        self.assertFalse(owner.existing)
        sender = screenclip.ClipEvent(name)
        self.addCleanup(sender.close)
        self.assertTrue(sender.existing)
        received = Event()
        owner.trigger()
        owner.listen(Mock(), received.set)
        self.assertTrue(received.wait(2))
        received.clear()
        sender.trigger()
        self.assertTrue(received.wait(2))

    @unittest.skipUnless(sys.platform == 'win32', 'Requires Windows settings')
    def test_candidate_never_changes_the_default(self):
        with patch.dict(sys.modules, winreg=MagicMock()) as modules, patch.object(screenclip.c, 'windll'):
            reg = modules['winreg']
            screenclip.set_registration(True)
            keys = [call.args[1] for call in reg.CreateKey.call_args_list]
            self.assertIn(screenclip.APPS, keys)
            self.assertIn(screenclip.CAPS + r'\URLAssociations', keys)
            self.assertTrue(all('UserChoice' not in key and 'ms-screenclip' not in key for key in keys))
            self.assertIn('ms-screenclip', [call.args[1] for call in reg.SetValueEx.call_args_list])
            with patch.object(screenclip, 'registration', return_value=True), \
                    patch.object(screenclip, 'is_default', return_value=True):
                screenclip.set_registration(False)
            reg.DeleteValue.assert_not_called()

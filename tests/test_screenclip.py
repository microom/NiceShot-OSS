import sys
from threading import Event
import unittest
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from niceshot.platform import screenclip
from niceshot.__main__ import run


def channels(event, editor, record):
    events = {None: event, screenclip.OPEN_EVENT: editor, screenclip.RECORD_EVENT: record}
    return lambda name=None: events[name]


class ScreenClipTests(unittest.TestCase):
    def test_only_interactive_legacy_requests(self):
        for uri in ('ms-screenclip:', 'ms-screenclip://', 'ms-screenclip://?source=HotKey',
                    'MS-SCREENCLIP:///?source=hotkey'):
            self.assertTrue(screenclip.is_clip_request([uri]))
        for args in ([], ['ms-screenclip:', '--smoke-test'], ['ms-screenclip://capture/video'],
                     ['ms-screenclip://?source=HotKey&redirect-uri=https://example.org'],
                     ['ms-screenclip://discover'], ['https://example.org']):
            self.assertFalse(screenclip.is_clip_request(args))

    def test_recording_only_accepts_interactive_shortcuts(self):
        for query in ('source=ScreenRecorderHotKey&type=recording', 'source=ScreenRecorderHotKey',
                      'source=HotKey&type=recording'):
            args = ['ms-screenclip://?' + query]
            self.assertTrue(screenclip.is_record_request(args))
            self.assertFalse(screenclip.is_clip_request(args))
            self.assertFalse(screenclip.is_record_request(args + ['--startup']))
            self.assertFalse(screenclip.is_record_request([args[0] + '&redirect-uri=custom:']))
        for uri in ('ms-screenclip://?source=HotKey', 'ms-screenclip://capture/video',
                    'ms-screenclip://?source=HotKey&type=textExtractor'):
            self.assertFalse(screenclip.is_record_request([uri]))

    @patch('niceshot.VIDEO_ENABLED', False)
    def test_stills_only_ignores_recording_uri(self):
        with patch.object(sys, 'platform', 'win32'), patch.object(screenclip, 'ClipEvent') as factory, \
                patch('niceshot.main.main') as main, patch.object(sys, 'argv', [
                    'NiceShot', '--screenclip', 'ms-screenclip://?source=ScreenRecorderHotKey&type=recording']):
            run()
            factory.assert_not_called()
            main.assert_not_called()

    @patch('niceshot.VIDEO_ENABLED', True)
    def test_recording_launch_and_forwarding(self):
        uri = 'ms-screenclip://?source=ScreenRecorderHotKey&type=recording'
        with patch.object(sys, 'platform', 'win32'), patch.object(screenclip, 'ClipEvent') as factory, \
                patch('niceshot.main.main') as main:
            event, editor, record = Mock(existing=False), Mock(), Mock()
            factory.side_effect = channels(event, editor, record)
            with patch.object(sys, 'argv', ['NiceShot', uri]):
                run()
            main.assert_called_once_with(event, open_event=editor, record_event=record, capture_requested=True)
            event.existing = True
            with patch.object(sys, 'argv', ['NiceShot', '--screenclip', uri]):
                run()
            self.assertEqual(record.trigger.call_count, 2)
            record.close.assert_called_once()
            editor.trigger.assert_not_called()
            event.trigger.assert_not_called()
            main.assert_called_once()

    def test_activation_and_forwarding(self):
        import niceshot.main
        with patch.object(sys, 'platform', 'win32'), patch.object(screenclip, 'ClipEvent') as factory, \
                patch.object(niceshot.main, 'main') as main:
            event, editor = Mock(), Mock()
            record = Mock()
            factory.side_effect = channels(event, editor, record)
            event.existing = False
            with patch.object(sys, 'argv', ['NiceShot', '--screenclip', 'ms-screenclip://?source=HotKey']):
                run()
                self.assertEqual(sys.argv, ['NiceShot'])
            event.trigger.assert_called_once()
            main.assert_called_once_with(event, open_event=editor, record_event=record, capture_requested=True)
            event.existing = True
            with patch.object(sys, 'argv', ['NiceShot', 'ms-screenclip:']):
                run()
            self.assertEqual(event.trigger.call_count, 2)
            editor.trigger.assert_not_called()
            editor.close.assert_called_once()
            event.close.assert_called_once()
            main.assert_called_once()
            with patch.object(sys, 'argv', ['NiceShot', '--screenclip', 'ms-screenclip://capture/video']):
                run()
            self.assertEqual(factory.call_count, 6)

    def test_manual_launch_forwards_only_to_editor(self):
        with patch.object(sys, 'platform', 'win32'), patch.object(sys, 'argv', ['NiceShot']), \
                patch.object(screenclip, 'ClipEvent') as factory, patch('niceshot.main.main') as main:
            event, editor = Mock(existing=False), Mock()
            record = Mock()
            factory.side_effect = channels(event, editor, record)
            run()
            main.assert_called_once_with(event, open_event=editor, record_event=record, capture_requested=False)
            editor.trigger.assert_not_called()
            event.existing = True
            run()
            editor.trigger.assert_called_once()
            event.trigger.assert_not_called()
            editor.close.assert_called_once()
            event.close.assert_called_once()
            main.assert_called_once()

    def test_launch_visibility(self):
        from niceshot import main
        for args, capture, visible in [([], False, True), (['--startup'], False, False),
                                       ([], True, False), (['--smoke-test'], False, False)]:
            with self.subTest(args=args, capture=capture), patch.object(sys, 'argv', ['NiceShot', *args]), \
                    patch.object(main, 'QApplication'), patch.object(main, 'NiceShot') as service, \
                    patch.object(main, 'MAC', False), patch.object(main, 'icon'), \
                    patch.object(main, 'set_language'), patch.object(main, 'QSettings'), patch('sys.exit'):
                main.main(capture_requested=capture)
                self.assertEqual(service.return_value.reopen.called, visible)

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
                    patch.object(screenclip, 'default_id', return_value=screenclip.PROGID):
                screenclip.set_registration(False)
            reg.DeleteValue.assert_not_called()
            with patch.object(screenclip, 'registration', return_value=True), \
                    patch.object(screenclip, 'default_id', return_value=''):
                with self.assertRaises(OSError):
                    screenclip.set_registration(False)
                reg.DeleteValue.assert_not_called()
            with patch.object(screenclip, 'registration', return_value=True), \
                    patch.object(screenclip, 'default_id', return_value='AppXOther'):
                screenclip.set_registration(False)
                reg.DeleteValue.assert_any_call(reg.OpenKey.return_value.__enter__.return_value, screenclip.NAME)

    @unittest.skipUnless(sys.platform == 'win32', 'Requires Windows settings')
    def test_latest_choice_precedes_legacy_choice(self):
        import winreg
        with patch.object(screenclip.c.windll.shlwapi, 'AssocQueryStringW', return_value=1), \
                patch.object(winreg, 'OpenKey') as opened, \
                patch.object(winreg, 'QueryValueEx', return_value=(screenclip.PROGID, 1)):
            self.assertTrue(screenclip.is_default())
            self.assertTrue(opened.call_args.args[1].endswith(r'\UserChoiceLatest\ProgId'))

    def test_settings_target(self):
        self.assertIn('registeredAppUser=NiceShot.ScreenClip', screenclip.defaults_url(False))
        with patch.object(screenclip, 'app_id', return_value=''):
            self.assertEqual(screenclip.defaults_url(True), 'ms-settings:defaultapps')

    def test_startup_does_not_capture(self):
        with patch.object(sys, 'platform', 'win32'), patch.object(sys, 'argv', ['NiceShot', '--startup']), \
                patch.object(screenclip, 'ClipEvent') as factory, patch('niceshot.main.main') as main:
            event, editor = Mock(), Mock()
            record = Mock()
            factory.side_effect = channels(event, editor, record)
            event.existing = False
            run()
            main.assert_called_once_with(event, open_event=editor, record_event=record, capture_requested=False)
            self.assertIn('--startup', sys.argv)
            event.existing = True
            run()
            event.trigger.assert_not_called()
            editor.trigger.assert_not_called()
            editor.close.assert_called_once()
            event.close.assert_called_once()
            main.assert_called_once()

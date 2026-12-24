import sys
import unittest
from unittest.mock import Mock, patch

from niceshot.platform import sound


class SoundTests(unittest.TestCase):
    def test_windows_plays_from_memory_without_default_alias(self):
        api = Mock(SND_MEMORY=4, SND_NODEFAULT=2)
        with patch.dict(sys.modules, winsound=api), patch.object(sound, 'WAV', b'cue'), \
                patch.object(sys, 'platform', 'win32'), patch.object(sound, 'Thread') as thread:
            sound.play_capture_sound()
            thread.return_value.start.assert_called_once()
            play = thread.call_args.kwargs['target']
            play()
            api.PlaySound.assert_called_once_with(b'cue', 6)
            api.PlaySound.side_effect = RuntimeError()
            play()
            self.assertFalse(sound._playing.locked())

    def test_mac_reuses_sound(self):
        cocoa, foundation = Mock(), Mock()
        with patch.dict(sys.modules, AppKit=cocoa, Foundation=foundation), \
                patch.object(sys, 'platform', 'darwin'), patch.object(sound, 'WAV', b'cue'), \
                patch.object(sound, '_mac_sound', None):
            sound.play_capture_sound()
            sound.play_capture_sound()
            foundation.NSData.dataWithBytes_length_.assert_called_once_with(b'cue', 3)
            self.assertEqual(sound._mac_sound.play.call_count, 2)

    def test_source_build_without_asset(self):
        with patch.object(sound, 'WAV', b''), patch.object(sound.QApplication, 'beep') as beep:
            sound.play_capture_sound()
            beep.assert_called_once()

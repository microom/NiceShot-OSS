"""Japanese source strings and translations shared by Windows and macOS."""
from niceshot.english import MESSAGES

_language = 'ja'


def resolve_language(preference, languages):
    if preference in ('ja', 'en'):
        return preference
    primary = languages[0] if languages else ''
    return 'ja' if primary.lower().replace('_', '-').split('-')[0] == 'ja' else 'en'


def set_language(preference):
    from PySide6.QtCore import QLocale

    global _language
    language = resolve_language(preference, QLocale.system().uiLanguages())
    changed = language != _language
    _language = language
    return changed


def tr(source, **values):
    text = MESSAGES.get(source, source) if _language == 'en' else source
    return text.format(**values) if values else text

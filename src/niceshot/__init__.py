"""NiceShot application metadata, independent of the Store package identity."""

__version__ = '1.0.1'
COPYRIGHT = '© 2026 imoan soft'
REPOSITORY = 'https://github.com/microom/NiceShot-OSS'
SOURCE_URL = REPOSITORY if '-' in __version__ else f'{REPOSITORY}/releases/tag/v{__version__}'

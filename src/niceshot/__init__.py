"""NiceShot application metadata, independent of the Store package identity."""

__version__ = '1.0.0-dev'
COPYRIGHT = '© 2026 NiceShot contributors'
REPOSITORY = 'https://github.com/microom/NiceShot-OSS'
SOURCE_URL = REPOSITORY if '-' in __version__ else f'{REPOSITORY}/releases/tag/v{__version__}'

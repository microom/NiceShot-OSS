import platform

from PySide6.QtCore import QEvent, Qt, QTimer, QUrl, qVersion
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from niceshot import COPYRIGHT, SOURCE_URL, __version__
from niceshot.i18n import tr
from niceshot.notices import notices
from niceshot.platform.native import MAC
from niceshot.platform.package import current_package
from niceshot.ui.shortcuts import ShortcutPane
from niceshot.video.backend import available as video_available
from niceshot.ui.controls import apply_style


STYLE = """
QDialog, QTabWidget::pane { background: $surface; }
QDialog, QLabel, QCheckBox, QPushButton, QSpinBox, QComboBox, QTabBar {
    color: $ink; font-size: 13px;
}
QTabWidget::pane { border: 0; border-top: 1px solid $line; }
QTabBar::tab { padding: 10px 18px; border-bottom: 2px solid transparent; color: $muted; }
QTabBar::tab:selected { color: $accent; border-bottom-color: #2063df; font-weight: 600; }
QTabBar::tab:hover { background: $hover; }
QLabel#heading { font-size: 16px; font-weight: 600; }
QLabel#name { font-size: 28px; font-weight: 700; }
QLabel#version { font-size: 17px; font-weight: 600; color: $accent; }
QLabel#ok { color: $success; }
QLabel#warning { color: $warning; }
QLabel#note { color: $muted; }
QLabel#key {
    color: $ink; background: $side; border: 1px solid $line;
    border-radius: 5px; font-size: 12px; font-weight: 500; padding: 3px 9px;
}
QFrame#shortcutGroup { background: $side; border: 1px solid $line; border-radius: 10px; }
QFrame#shortcutLine { background: $line; }
QLabel#shortcutName { color: $ink; font-weight: 600; }
QLabel#shortcutHint { color: $muted; font-size: 12px; }
QFrame#shortcutGroup QPushButton:focus { border-color: $focus; }
QFrame#shortcutGroup QPushButton:disabled { color: $inactive; }
QPushButton, QSpinBox, QPlainTextEdit {
    background: $surface; color: $ink; border: 1px solid $line; padding: 6px 10px; border-radius: 7px;
}
QPlainTextEdit { background: $side; font-size: 12px; }
QPushButton:hover { background: $hover; }
QPushButton#done { background: #2063df; color: white; border: none; padding: 8px 24px; }
QPushButton#done:hover { background: #1557cf; }
"""


def page():
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(8, 18, 8, 8)
    layout.setSpacing(12)
    return widget, layout


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, keys, limit, notifications, count, deleted):
        super().__init__(parent)
        self.setWindowTitle(tr('NiceShot  /  設定'))
        self.settings = settings
        self.resize(590, 560)
        self.original_limit = limit
        self.count = count
        self.deleted = deleted
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 12, 20, 16)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.shortcuts = ShortcutPane(self, settings, keys)
        self.tabs.addTab(self.general_page(limit, notifications), tr('一般'))
        self.tabs.addTab(self.shortcuts, tr('ショートカット'))
        self.tabs.addTab(self.license_page(), tr('ライセンス'))
        self.tabs.addTab(self.about_page(), 'About')
        self.tabs.currentChanged.connect(self.refresh_shortcuts)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setCursor(Qt.PointingHandCursor)
        buttons = QHBoxLayout()
        buttons.addStretch()
        done = QPushButton(tr('完了'), objectName='done')
        done.clicked.connect(self.accept)
        done.setDefault(True)
        done.setCursor(Qt.PointingHandCursor)
        buttons.addWidget(done)
        layout.addLayout(buttons)
        self.appearance.currentIndexChanged.connect(self.apply_appearance)
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_appearance)
        self.apply_appearance()

    def apply_appearance(self):
        apply_style(self, STYLE, self.appearance.currentData())

    def general_page(self, limit, notifications):
        widget, layout = page()
        layout.addWidget(QLabel(tr('外観'), objectName='heading'))
        self.appearance = QComboBox()
        self.appearance.setAccessibleName(tr('外観'))
        for title, key in [(tr('システム設定に合わせる'), 'system'), (tr('ライト'), 'light'), (tr('ダーク'), 'dark')]:
            self.appearance.addItem(title, key)
        self.appearance.setCurrentIndex(max(0, self.appearance.findData(self.settings.value('appearance', 'system'))))
        layout.addWidget(self.appearance)
        language_row = QHBoxLayout()
        language_row.addWidget(QLabel(tr('表示言語')))
        self.language = QComboBox()
        self.language.setAccessibleName(tr('表示言語'))
        self.language.addItem(tr('システム設定に合わせる'), 'system')
        self.language.addItem('日本語', 'ja')
        self.language.addItem('English', 'en')
        saved = self.settings.value('language', 'system')
        self.language.setCurrentIndex(max(0, self.language.findData(saved)))
        language_row.addWidget(self.language, 1)
        layout.addLayout(language_row)
        if not MAC and self.shortcuts.packaged:
            startup = QHBoxLayout()
            startup.addWidget(QLabel(tr('サインイン時に通知領域で起動')))
            startup.addStretch()
            self.startup = QPushButton(tr('スタートアップ設定を開く'))
            self.startup.clicked.connect(self.open_startup)
            startup.addWidget(self.startup)
            layout.addLayout(startup)
        layout.addSpacing(12)
        layout.addWidget(QLabel(tr('撮影後の動作'), objectName='heading'))
        self.notify = QCheckBox(tr('撮影後に通知を表示'))
        self.notify.setChecked(notifications)
        layout.addWidget(self.notify)
        self.sound = QCheckBox(tr('撮影後に通知音を鳴らす'))
        self.sound.setChecked(self.settings.value('captureSound', True, type=bool))
        layout.addWidget(self.sound)
        self.show_after_capture = QCheckBox(tr('撮影後にNiceShotを表示'))
        self.show_after_capture.setChecked(self.settings.value('showAfterCapture', False, type=bool))
        layout.addWidget(self.show_after_capture)
        layout.addWidget(QLabel(tr('撮影した画像は自動でクリップボードにコピーされます。'), objectName='note'))
        self.cursor_video = None
        if video_available():
            layout.addSpacing(12)
            layout.addWidget(QLabel(tr('録画'), objectName='heading'))
            self.cursor_video = QCheckBox(tr('録画にマウスカーソルを含める'))
            self.cursor_video.setChecked(self.settings.value('video/cursor', True, type=bool))
            video_row = QHBoxLayout()
            video_row.addWidget(self.cursor_video)
            video_row.addStretch()
            video_row.addWidget(QLabel(tr('フレームレート')))
            self.video_fps = QComboBox()
            self.video_fps.setAccessibleName(tr('フレームレート'))
            self.video_fps.setToolTip(tr('録画時の上限です。実際の速度は録画範囲とPCの負荷によって変わります。'))
            for fps in (30, 60):
                self.video_fps.addItem(f'{fps} fps', fps)
            self.video_fps.setCurrentIndex(int(str(self.settings.value('video/fps', 30)) == '60'))
            video_row.addWidget(self.video_fps)
            layout.addLayout(video_row)
        layout.addSpacing(12)
        layout.addWidget(QLabel(tr('履歴'), objectName='heading'))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr('保持する画像の枚数')))
        row.addStretch()
        self.limit = QSpinBox()
        self.limit.setAccessibleName(tr('履歴の枚数'))
        self.limit.setRange(0, 50)
        self.limit.setSpecialValueText(tr('オフ'))
        self.limit.setFixedWidth(88)
        self.limit.setButtonSymbols(QSpinBox.NoButtons)
        self.limit.setAlignment(Qt.AlignCenter)
        self.limit.setValue(limit)
        self.show_after_capture.setEnabled(limit > 0)
        self.limit.valueChanged.connect(lambda n: self.show_after_capture.setEnabled(n > 0))
        for name, title, step in [('−', tr('枚数を減らす'), self.limit.stepDown),
                                  ('＋', tr('枚数を増やす'), self.limit.stepUp)]:
            button = QPushButton(name)
            button.setAccessibleName(title)
            button.setFixedSize(36, 32)
            button.setAutoRepeat(True)
            button.clicked.connect(step)
            row.addWidget(button)
        row.insertWidget(3, self.limit)
        layout.addLayout(row)
        note = QLabel(tr('0枚で履歴をオフにできます。上限は50枚です。\n履歴と編集内容はアプリの終了時に消えます。'), objectName='note')
        layout.addWidget(note)
        layout.addStretch()
        layout.addWidget(QLabel(tr('一般設定は「完了」を押すと反映されます。'), objectName='note'))
        return widget

    def open_startup(self):
        if not QDesktopServices.openUrl(QUrl('ms-settings:startupapps')):
            QMessageBox.information(self, 'NiceShot', tr('Windows の「設定 → アプリ → スタートアップ」で NiceShot を切り替えてください。'))

    def license_page(self):
        widget, layout = page()
        layout.addWidget(QLabel(tr('使用しているソフトウェア'), objectName='heading'))
        self.components = QComboBox()
        self.components.setCursor(Qt.PointingHandCursor)
        self.components.setAccessibleName(tr('使用しているソフトウェア'))
        self.license_info = QLabel(objectName='note')
        self.license_info.setWordWrap(True)
        self.license_text = QPlainTextEdit()
        self.license_text.setReadOnly(True)
        self.license_text.setTabChangesFocus(True)
        self.license_text.setAccessibleName(tr('ライセンス原文'))
        self.source = QLabel()
        self.source.setOpenExternalLinks(True)
        layout.addWidget(self.components)
        layout.addWidget(self.license_info)
        layout.addWidget(self.license_text, 1)
        layout.addWidget(self.source)
        self.entries = notices()
        for name, terms, *_ in self.entries:
            self.components.addItem(f'{tr(name)}   ·   {tr(terms)}')
        self.components.currentIndexChanged.connect(self.show_notice)
        self.show_notice(self.components.currentIndex())
        return widget

    def show_notice(self, index):
        name, _, version, url, text = self.entries[index]
        self.license_info.setText(version if name == 'Qt / PySide6 / Shiboken6' else f'{tr(name)} {version}')
        self.license_text.setPlainText(text)
        self.source.setText(self.project_link() if name == 'NiceShot'
                            else tr('<a href="{url}">ソースコードの入手先 ↗</a>', url=url))

    @staticmethod
    def project_link():
        title = tr('公開準備中') if '-' in __version__ else tr('ソースコード')
        return f'<a href="{SOURCE_URL}">NiceShot-OSS ↗</a> · {title}'

    def about_page(self):
        widget, layout = page()
        layout.addStretch()
        logo = QLabel()
        logo.setPixmap(self.windowIcon().pixmap(88, 88))
        system = 'macOS' if MAC else 'Windows'
        package = current_package()
        version = package[0].rsplit('.', 1)[0] if package else __version__
        detail = f'{system}  {platform.machine()}   ·   Qt {qVersion()}'
        layout.addWidget(logo, alignment=Qt.AlignHCenter)
        layout.addWidget(QLabel('NiceShot', objectName='name'), alignment=Qt.AlignHCenter)
        layout.addWidget(QLabel(f'Version {version}', objectName='version'), alignment=Qt.AlignHCenter)
        if package:
            number, store = package
            channel = tr('Microsoft Store 版') if store else 'MSIX'
            layout.addWidget(QLabel(f'{channel} ({number})', objectName='package'), alignment=Qt.AlignHCenter)
        source = QLabel(self.project_link())
        source.setOpenExternalLinks(True)
        for item in (QLabel(tr('スクリーンショットの撮影・編集・共有')),
                     QLabel(detail, objectName='note'),
                     QLabel(f'{COPYRIGHT}   ·   GPL-3.0-only', objectName='note'), source):
            layout.addWidget(item, alignment=Qt.AlignHCenter)
        layout.addStretch()
        return widget

    def accept(self):
        n = self.limit.value()
        if n < self.original_limit and (n < self.count or self.deleted):
            message = tr('上限を超えた古い履歴と、削除後に復元できる画像が消えます。変更しますか？')
            if QMessageBox.question(self, tr('履歴の枚数'), message, QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) != QMessageBox.Yes:
                self.tabs.setCurrentIndex(0)
                return
        self.settings.setValue('appearance', self.appearance.currentData())
        if self.cursor_video:
            self.settings.setValue('video/cursor', self.cursor_video.isChecked())
            self.settings.setValue('video/fps', self.video_fps.currentData())
        self.settings.setValue('language', self.language.currentData())
        self.settings.setValue('captureSound', self.sound.isChecked())
        self.settings.setValue('showAfterCapture', self.show_after_capture.isChecked())
        super().accept()

    def refresh_shortcuts(self):
        if self.tabs.currentWidget() is self.shortcuts:
            self.shortcuts.refresh()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, 'tabs'):
            QTimer.singleShot(200, self, self.refresh_shortcuts)

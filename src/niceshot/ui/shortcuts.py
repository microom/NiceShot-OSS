import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QFrame, QWidget, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout)

from niceshot.i18n import tr
from niceshot.platform.native import EXTRA_KEYS, KEYS, MAC


def preferences(settings):
    return [settings.value(f'shortcuts/{key}', False, type=bool) for key, _, _ in EXTRA_KEYS]


class ShortcutPane(QWidget):
    def __init__(self, parent, settings, keys):
        super().__init__(parent)
        self.settings = settings
        self.keys = keys
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 16, 8, 8)
        layout.setSpacing(12)
        layout.addWidget(QLabel(tr('共通ショートカット'), objectName='heading'))
        common = QGridLayout()
        common.setVerticalSpacing(6)
        common.setColumnStretch(0, 1)
        titles = (tr('範囲指定'), tr('マウスのある画面'), tr('ウィンドウ選択'), tr('履歴を開く'))
        for i, (title, key) in enumerate(zip(titles, KEYS)):
            common.addWidget(QLabel(title), i, 0)
            common.addWidget(QLabel(key.replace('Alt', 'Option') if MAC else key, objectName='key'), i, 1, Qt.AlignRight)
        layout.addLayout(common)
        layout.addSpacing(6)
        self.checks, self.labels = [], []
        self.help = QLabel(objectName='note', wordWrap=True)
        self.system = QPushButton(tr('キーボード設定を開く'))
        self.system.clicked.connect(self.open_system)
        self.retry = QPushButton(tr('再確認'))
        self.retry.clicked.connect(self.refresh)
        if MAC:
            self.mac_keys(layout)
        else:
            self.windows_keys(layout)
        layout.addStretch()

    def add_key(self, i, button):
        key = EXTRA_KEYS[i][0]
        button.setChecked(preferences(self.settings)[i])
        button.toggled.connect(lambda value: self.change(key, value))
        self.checks.append(button)
        self.labels.append(QLabel())

    def mac_keys(self, layout):
        layout.addWidget(QLabel(tr('標準の撮影キーを追加'), objectName='heading'))
        layout.addWidget(QLabel(tr('追加キーの変更はすぐに反映されます。'), objectName='note'))
        rows = QGridLayout()
        rows.setVerticalSpacing(9)
        for i, (key, action, _) in enumerate(EXTRA_KEYS):
            check = QCheckBox({0: tr('範囲指定'), 1: tr('マウスのある画面'), 3: tr('履歴を開く')}[action])
            self.add_key(i, check)
            rows.addWidget(check, i, 0)
            rows.addWidget(QLabel(key), i, 1)
            rows.addWidget(self.labels[i], i, 2, Qt.AlignRight)
        layout.addLayout(rows)
        self.help.setMinimumWidth(430)
        layout.addWidget(self.help)
        buttons = QHBoxLayout()
        buttons.addWidget(self.system)
        buttons.addWidget(self.retry)
        buttons.addStretch()
        layout.addLayout(buttons)

    def windows_keys(self, layout):
        from niceshot.platform import screenclip
        from niceshot.video.backend import available
        video = available()
        self.packaged = screenclip.packaged()
        heading = QHBoxLayout()
        heading.addWidget(QLabel(tr('Windows の撮影キー'), objectName='heading'))
        heading.addStretch()
        heading.addWidget(QLabel(tr('範囲指定に使えます。変更はすぐに反映されます。'), objectName='shortcutHint'))
        layout.addLayout(heading)

        group = QFrame(objectName='shortcutGroup')
        rows = QGridLayout(group)
        rows.setContentsMargins(16, 13, 16, 13)
        rows.setVerticalSpacing(8)
        rows.setHorizontalSpacing(12)
        rows.setColumnMinimumWidth(0, 135)
        rows.setColumnStretch(1, 1)
        layout.addWidget(group)
        toggle = QPushButton(checkable=True)
        toggle.setMinimumWidth(118)
        self.add_key(0, toggle)
        rows.addWidget(QLabel(EXTRA_KEYS[0][0], objectName='shortcutName'), 0, 0)
        rows.addWidget(self.labels[0], 0, 1)
        rows.addWidget(toggle, 0, 2, Qt.AlignRight)
        rows.addWidget(self.help, 1, 0, 1, 3)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        for widget in (self.help, self.system, self.retry):
            widget.hide()
        buttons.addWidget(self.system)
        buttons.addWidget(self.retry)
        buttons.addStretch()
        rows.addLayout(buttons, 2, 0, 1, 3)
        line = QFrame(objectName='shortcutLine')
        line.setFixedHeight(1)
        rows.addWidget(line, 3, 0, 1, 3)

        keys = 'Win + Shift + S' + ('\nWin + Shift + R' if video else '')
        rows.addWidget(QLabel(keys, objectName='shortcutName'), 4, 0)
        self.clip_status = QLabel()
        rows.addWidget(self.clip_status, 4, 1)
        self.candidate = QPushButton()
        self.candidate.clicked.connect(self.toggle_candidate)
        self.defaults = QPushButton()
        self.defaults.setMinimumWidth(118)
        self.defaults.setToolTip(tr('MS-SCREENCLIP の既定を変更します。元に戻すには Snipping Tool を選びます。'))
        self.defaults.clicked.connect(self.open_defaults)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.candidate)
        actions.addWidget(self.defaults)
        rows.addLayout(actions, 4, 2, Qt.AlignRight)
        self.clip_help = QLabel(objectName='shortcutHint', wordWrap=True)
        rows.addWidget(self.clip_help, 5, 0, 1, 3)
        if video:
            rows.addWidget(QLabel(tr('Win + Shift + S で範囲撮影、Win + Shift + R で範囲録画。録画中は同じキーで停止します。'),
                                  objectName='shortcutHint', wordWrap=True), 6, 0, 1, 3)
        hint = (tr('試験機能です。Windows のバージョンによっては録画や他のアプリとの連携が動作しない場合があります。')
                if video else tr('Win + Shift + S は試験機能です。他のアプリとの連携に影響する場合があります。'))
        layout.addWidget(QLabel(hint, objectName='shortcutHint', wordWrap=True))
        self.refresh_clip()

    @staticmethod
    def status(label, text, style):
        label.setText(text)
        label.setObjectName(style)
        label.style().unpolish(label)
        label.style().polish(label)

    def refresh_clip(self):
        from niceshot.platform import screenclip
        ready = self.packaged or screenclip.registration()
        selected = screenclip.package_is_default() if self.packaged else screenclip.is_default()
        frozen = bool(getattr(sys, 'frozen', False))
        self.remove_candidate = ready
        self.candidate.setVisible(not self.packaged and not selected)
        self.candidate.setText(tr('登録を解除') if ready else tr('候補に追加'))
        self.candidate.setMinimumWidth(100 if ready else 118)
        self.candidate.setEnabled(frozen)
        self.defaults.setVisible(ready or selected)
        self.defaults.setText(tr('既定を変更') if selected else tr('既定のアプリを開く'))
        if selected:
            self.status(self.clip_status, tr('NiceShot が既定'), 'ok')
            message = tr('MS-SCREENCLIP の既定を変更します。元に戻すには Snipping Tool を選びます。')
            if not self.packaged:
                message += '\n' + tr('変更後、この画面で候補の登録を解除できます。')
        elif ready:
            self.status(self.clip_status, tr('Windows で設定') if self.packaged else tr('候補に追加済み'), 'note')
            message = tr('「既定のアプリ」で MS-SCREENCLIP の割り当てを変更できます。')
        else:
            self.status(self.clip_status, tr('未登録'), 'note')
            message = (tr('追加後、Windows の既定のアプリで NiceShot を選択してください。')
                       if frozen else tr('候補の追加にはビルドした NiceShot.exe を使用してください。'))
        if self.packaged and screenclip.registration():
            message += '\n' + tr('候補が重複する場合は、手動で追加した版の設定で登録を解除してください。')
        self.clip_message(message)

    def clip_message(self, message):
        self.clip_help.setText(message)
        self.clip_help.setVisible(bool(message))

    def toggle_candidate(self):
        from niceshot.platform import screenclip
        try:
            if self.packaged or self.remove_candidate != screenclip.registration():
                self.refresh_clip()
                return
            screenclip.set_registration(not self.remove_candidate)
            self.refresh_clip()
        except OSError as error:
            self.clip_message(tr('候補を変更できませんでした。{error}', error=error))

    def open_defaults(self):
        from niceshot.platform.screenclip import defaults_url
        url = defaults_url(self.packaged)
        if not QDesktopServices.openUrl(QUrl(url)):
            self.clip_message(tr('Windows の「設定 → アプリ → 既定のアプリ」で MS-SCREENCLIP を検索してください。'))

    def change(self, key, value):
        self.settings.setValue(f'shortcuts/{key}', value)
        self.refresh()

    def refresh(self):
        if not MAC:
            self.refresh_clip()
        states = self.keys.update_extras([button.isChecked() for button in self.checks])
        for label, state in zip(self.labels, states):
            self.status(label, tr(state), {'オフ': 'note', '登録済み': 'ok'}.get(state, 'warning'))
        if not MAC:
            toggle = self.checks[0]
            if states[0] == '登録できません':
                toggle.setText(tr('登録を取り消す'))
            else:
                toggle.setText(tr('登録を解除') if toggle.isChecked() else tr('登録する'))
            toggle.setAccessibleName('Print Screen ' + toggle.text())
            conflict = states[0] not in ('登録済み', 'オフ')
            for widget in (self.help, self.system, self.retry):
                widget.setVisible(conflict)
            self.help.setText(tr('Windows の画面切り取り設定や、Dropbox などの撮影キーを確認してください。'))
            return
        message = (tr('macOS が使用中の場合は「キーボードショートカット」→「スクリーンショット」で、追加したいキーだけをオフにしてください。'))
        if '登録できません' in states:
            message += tr(' 他のアプリでも同じキーを使っていないか確認してください。')
        self.help.setText(message + tr(' この画面に戻ると自動で再確認します。'))

    def open_system(self):
        url = ('x-apple.systempreferences:com.apple.Keyboard-Settings.extension' if MAC
               else 'ms-settings:easeofaccess-keyboard')
        if not QDesktopServices.openUrl(QUrl(url)):
            self.help.setText(tr('設定を開けませんでした。OSの設定から「キーボード」を開いてください。'))

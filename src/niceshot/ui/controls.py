"""Shared appearance for the editor and preferences, independent of image colors."""
from pathlib import Path
from string import Template
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QColor, QPalette


LIGHT = dict(surface='#ffffff', side='#f7f9fc', ink='#243041', line='#dce3ed', muted='#53617a',
             subtle='#eff2f7', hover='#eff4fc', pressed='#dce8fa', inactive='#8896ab', focus='#80aef5',
             accent='#165bce', danger='#feecee', success='#087557', selected='#e5eeff', track='#dfe5ef',
             edge='#c4cfde', outline='#8695aa', disabled='#edf1f6', warning='#a04a08', canvas='#e9edf2')
DARK = dict(surface='#20242c', side='#191d24', ink='#e6ebf3', line='#394351', muted='#b1bdd0',
            subtle='#2c3340', hover='#343f50', pressed='#41516b', inactive='#8592a7', focus='#639ff7',
            accent='#91bfff', danger='#62303a', success='#76dbb4', selected='#243e61', track='#475367',
            edge='#546277', outline='#8c9db4', disabled='#363e4b', warning='#ffc488', canvas='#12151b')


def set_app_appearance(mode):
    """Let Qt style native widgets and dialogs where the platform supports it."""
    hints = QGuiApplication.styleHints()
    if mode == 'system':
        hints.unsetColorScheme()
    else:
        hints.setColorScheme(Qt.ColorScheme.Dark if mode == 'dark' else Qt.ColorScheme.Light)


def colors(mode):
    dark = mode == 'dark' or (mode == 'system' and
                              QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    return DARK if dark else LIGHT


def apply_style(widget, style, mode):
    scheme = colors(mode)
    palette = QPalette()
    for role, key in ((QPalette.Window, 'surface'), (QPalette.Base, 'surface'),
                      (QPalette.Button, 'surface'), (QPalette.WindowText, 'ink'),
                      (QPalette.ButtonText, 'ink'), (QPalette.Text, 'ink'), (QPalette.Link, 'accent'),
                      (QPalette.Highlight, 'selected'), (QPalette.HighlightedText, 'accent')):
        palette.setColor(role, QColor(scheme[key]))
    widget.setPalette(palette)
    widget.setStyleSheet(Template(style + CONTROL_STYLE).substitute(scheme).replace('@icons', _icons))
    return scheme


_root = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[3]
_icons = (_root / 'assets' / 'icons').as_posix()

CONTROL_STYLE = """
QMenu { border: 1px solid $line; }
QCheckBox { color: $ink; spacing: 6px; }
QCheckBox::indicator {
    width: 14px; height: 14px; border-radius: 4px;
    border: 1px solid $outline; background: $surface;
}
QCheckBox::indicator:unchecked:hover, QCheckBox::indicator:unchecked:focus {
    background: $hover; border-color: #2063df;
}
QCheckBox::indicator:checked {
    background: #2063df; border-color: #2063df; image: url("@icons/Check.svg");
}
QCheckBox::indicator:checked:hover, QCheckBox::indicator:checked:focus {
    background: #1557cf; border-color: #1557cf;
}
QCheckBox::indicator:disabled { border-color: $edge; background: $disabled; }
QCheckBox::indicator:checked:disabled { background: #91acd9; }
QFontComboBox, QDialog QComboBox {
    color: $ink; background: $surface; border: 1px solid $edge;
    border-radius: 7px; padding: 0 28px 0 9px; min-height: 28px;
}
QFontComboBox:hover, QDialog QComboBox:hover { border-color: $outline; }
QFontComboBox:focus, QDialog QComboBox:focus { border-color: #2063df; }
QFontComboBox::drop-down, QDialog QComboBox::drop-down { width: 26px; border: none; }
QFontComboBox::down-arrow, QDialog QComboBox::down-arrow, QPushButton#recent::menu-indicator {
    image: url("@icons/Dropdown.svg"); width: 14px; height: 14px;
}
QComboBox QAbstractItemView, QMenu {
    background: $surface; color: $ink; selection-background-color: $selected; selection-color: $accent;
}
QMenu::item:selected { background: $selected; color: $accent; }
"""

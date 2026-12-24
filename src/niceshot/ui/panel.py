import sys
from datetime import datetime

from PySide6.QtCore import Qt, QSize, QTimer, Signal, QMimeData, QTemporaryDir, QUrl, QSignalBlocker
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QCheckBox, QFontComboBox
from niceshot.i18n import tr
from niceshot.ui.canvas import Canvas
from niceshot.ui.controls import LIGHT, apply_style
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QColor, QDrag, QImage, QPainter, QIcon, QPixmap, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QLabel, QListWidget, QListWidgetItem,
                               QHBoxLayout, QVBoxLayout, QPushButton, QComboBox,
                               QMenu, QSlider, QButtonGroup, QColorDialog, QSpinBox, QAbstractItemView, QLineEdit, QApplication)


class CaptureNotice(QPushButton):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                            Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet('''
            QPushButton { background: #162931; color: white; border: 1px solid #38525c;
                          padding: 13px 18px; font-size: 13px; text-align: left; }
            QPushButton:hover { background: #006e66; }
        ''')
        self.timeout = QTimer(self, singleShot=True, interval=2800)
        self.timeout.timeout.connect(self.hide)
        self.clicked.connect(self.hide)

    def notify(self, screen, has_history):
        self.setText(tr('✓  コピーしました') + (tr('       履歴を開く  ›') if has_history else ''))
        self.setCursor(Qt.PointingHandCursor if has_history else Qt.ArrowCursor)
        self.present(screen)
        self.timeout.start()

    def present(self, screen):
        self.adjustSize()
        area = screen.availableGeometry()
        self.move(area.right() - self.width() - 18, area.bottom() - self.height() - 18)
        self.show()


def symbol(name, color='#243041'):
    paths = {
        'settings': ('M10 2h4l.5 2.3 1.5.6 2-1.2 2.3 2.3-1.2 2 .6 1.5L22 10v4l-2.3.5-.6 1.5 1.2 2-2.3 2.3-2-1.2-1.5.6L14 22h-4l-.5-2.3-1.5-.6-2 1.2L3.7 18l1.2-2-.6-1.5L2 14v-4l2.3-.5.6-1.5-1.2-2L6 3.7l2 1.2 1.5-.6z '
                     'M15.5 12a3.5 3.5 0 1 1-7 0a3.5 3.5 0 1 1 7 0'),
        'crop': 'M6 3v14q0 1 1 1h14 M3 6h14q1 0 1 1v14',
        'pen': 'M4 16L16 4q2-2 4 0t0 4L8 20l-5 1z M14 6l4 4',
        'blur': 'M12 2C10 6 5 10 5 14a7 7 0 0 0 14 0C19 10 14 6 12 2Z M9 14q0 3 3 3',
        'rectangle': 'M3 5h18v14H3z',
        'spotlight': 'M3 3h18v18H3z M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0 M3 8l5-5 M16 21l5-5',
        'arrow': 'M4 20L20 4M8 4h12v12',
        'number': 'M12 2a10 10 0 1 0 .01 0 M10 9l2-2v10 M10 17h4',
        'text': 'M4 8V5h16v3 M12 5v15 M8 20h8',
        'undo': 'M9 4L3 10l6 6 M4 10h11a6 6 0 0 1 0 12',
        'redo': 'M15 4l6 6-6 6 M20 10H9a6 6 0 0 0 0 12',
        'delete': 'M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',
        'copy': 'M9 5H5v16h14V5h-4 M9 3h6v4H9z M9 12h6 M9 16h4',
        'paste': 'M9 5H4v16h8 M15 5h4v5 M9 3h6v4H9z M12 11v6h9 M17 13l4 4-4 4',
        'duplicate': 'M8 8h13v13H8z M4 16H3V3h13v1 M11 14.5h7 M14.5 11v7',
        'save': 'M12 3v12 M7 10l5 5 5-5 M4 16v4h16v-4',
        'plus': 'M5 12h14 M12 5v14',
        'chevron': 'M6 9l6 6 6-6',
        'repeat': 'M5 8h13l-4-4 M19 16H6l4 4 M19 8v4 M5 16v-4',
        'rect': 'M4 8V4h4 M16 4h4v4 M20 16v4h-4 M8 20H4v-4 M11 4h2 M11 20h2 M4 11v2 M20 11v2',
        'screen': 'M3 4h18v13H3z M12 17v3 M8 20h8',
        'window': 'M3 4h18v16H3z M3 9h18 M6 6.5h1',
        'reset': 'M4 4v6h6 M4 10a8 8 0 1 1 2 8',
        'timer': 'M12 6a8 8 0 1 1-0.1 0 M10 2h4 M12 10v4l3 2 M18 7l2-2',
    }
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{paths[name]}" fill="none" stroke="{color}" stroke-width="1.8" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pix = QPixmap(40, 40)
    pix.fill(Qt.transparent)
    with QPainter(pix) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    return QIcon(pix)


class Choice(QComboBox):
    """Keep keyboard navigation and popup behavior, draw the collapsed control."""
    def __init__(self, width):
        super().__init__()
        self.setFixedSize(width, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.arrow = symbol('chevron', '#647187')
        self.colors = LIGHT

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            if self.underMouse() or self.hasFocus():
                p.setPen(QColor(self.colors['focus']) if self.hasFocus() else Qt.NoPen)
                p.setBrush(QColor(self.colors['hover']))
                p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
            self.itemIcon(self.currentIndex()).paint(p, 10, 9, 18, 18)
            p.setPen(QColor(self.colors['ink']))
            p.drawText(self.rect().adjusted(34, 0, -26, 0),
                       Qt.AlignVCenter | Qt.AlignLeft, self.currentText())
            self.arrow.paint(p, self.width()-23, 11, 14, 14)


class Tool(QPushButton):
    def __init__(self, name, title):
        super().__init__(symbol(name), title)
        self.setObjectName('tool')
        self.setIconSize(QSize(18, 18))
        self.source_title = title
        self.name = name
        self.retranslate()
        self.setCheckable(True)
        self.colors = LIGHT
        self.toggled.connect(self.refresh_icon)

    def retranslate(self):
        self.title = tr(self.source_title)
        description = tr('スポットライト') if self.name == 'spotlight' else self.title
        self.setToolTip(description)
        self.setAccessibleName(description)
        self.compact(True)

    def refresh_icon(self):
        self.setIcon(symbol(self.name, self.colors['accent' if self.isChecked() else 'ink']))

    def label_width(self):
        return max(56, self.fontMetrics().horizontalAdvance(self.title) + 34)

    def compact(self, enabled):
        self.setText('' if enabled else self.title)
        self.setFixedSize(32 if enabled else self.label_width(), 32)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked() and self.isEnabled():
            with QPainter(self) as p:
                p.fillRect((self.width()-34)//2, self.height()-2, 34, 2, QColor(self.colors['accent']))


def divider():
    line = QWidget()
    line.setFixedSize(1, 20)
    line.setObjectName('divider')
    return line


STYLE = """
QWidget#divider { background: $line; }
QWidget#panel { background: $surface; }
QWidget#captureBar { background: $surface; border-bottom: 1px solid $line; }
QWidget#sidebar { background: $side; border-right: 1px solid $line; }
QLabel, QPushButton, QComboBox, QListWidget, QSpinBox, QCheckBox { color: $ink; font-size: 13px; }
QLabel#heading { font-size: 14px; font-weight: 600; }
QLabel#count { background: $subtle; color: $muted; font-size: 12px; font-weight: 600; border-radius: 12px; }
QLabel#hint, QLabel#meta { font-size: 12px; color: $muted; }
QPushButton { border: 1px solid transparent; border-radius: 8px; padding: 0 10px; }
QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $pressed; }
QPushButton:focus, QSpinBox:focus { border-color: $focus; }
QPushButton:disabled { color: $inactive; }
QPushButton#exportMenu { padding: 0; }
QPushButton#exportMenu::menu-indicator { subcontrol-position: center; }
QPushButton#new { background: #2063df; color: white; font-size: 14px; font-weight: 600; border-radius: 9px; }
QPushButton#new:hover { background: #1557cf; }
QPushButton#new:pressed { background: #0e46ad; }
QPushButton#delete:hover { background: $danger; }
QPushButton#icon, QPushButton#delete, QPushButton#tool { padding: 0; }
QWidget#segments { background: $subtle; border-radius: 10px; }
QPushButton#tool:hover { background: $hover; }
QPushButton#tool:checked:enabled { background: $surface; color: $accent; border-color: $line; }
QSpinBox { background: $surface; border: 1px solid $line; border-radius: 7px; padding: 0 2px; }
QSlider::groove:horizontal { height: 4px; background: $track; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #2063df; border-radius: 2px; }
QSlider::handle:horizontal { background: white; border: 4px solid #2063df; width: 6px; margin: -5px 0; border-radius: 7px; }
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus { border-color: $focus; }
QListWidget { background: transparent; border: none; outline: none; font-size: 12px; }
QListWidget::item { padding: 6px; margin-bottom: 5px; border: 1px solid transparent; border-radius: 9px; }
QListWidget::item:hover { background: $hover; }
QListWidget::item:selected { background: $selected; color: $accent; border-color: $focus; }
QLabel#empty { background: $subtle; color: $muted; }
QLabel#saved { color: $success; font-size: 12px; }
"""


class HistoryList(QListWidget):
    drag_requested = Signal()
    reordered = Signal(int, int)

    def __init__(self):
        super().__init__()
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.indicator = QWidget(self.viewport())
        self.indicator.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.indicator.setStyleSheet('background: #2063df')
        self.indicator.hide()
        self.setDefaultDropAction(Qt.CopyAction)

    def dragEnterEvent(self, event):
        if event.source() is self:
            event.acceptProposedAction()
        else:
            event.ignore()  # Let the panel import external files.

    def insertion(self, point):
        item = self.itemAt(point)
        if item is None:
            return self.count()
        return self.row(item) + int(point.y() > self.visualItemRect(item).center().y())

    def dragMoveEvent(self, event):
        if event.source() is not self or self.currentRow() < 0:
            event.ignore()
            return
        point = event.position().toPoint()
        bar = self.verticalScrollBar()
        if point.y() < 20:
            bar.setValue(bar.value() - 12)
        elif point.y() > self.viewport().height() - 20:
            bar.setValue(bar.value() + 12)
        row = self.insertion(point)
        if row < self.count():
            y = self.visualItemRect(self.item(row)).top()
        else:
            y = self.visualItemRect(self.item(row - 1)).bottom()
        self.indicator.setGeometry(0, max(0, y - 1), self.viewport().width(), 3)
        self.indicator.raise_()
        self.indicator.show()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.indicator.hide()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.indicator.hide()
        if event.source() is not self or self.currentRow() < 0:
            event.ignore()
            return
        source = self.currentRow()
        slot = self.insertion(event.position().toPoint())
        event.acceptProposedAction()
        self.reordered.emit(source, slot - int(slot > source))

    def startDrag(self, supported_actions):
        if self.currentRow() >= 0:
            self.drag_requested.emit()


class Panel(QWidget):
    capture = Signal(int, int, int, int)
    change_limit = Signal()
    settings_requested = Signal()
    import_requested = Signal(object)
    copy_image = Signal(object)
    remove_image = Signal(int)
    duplicate_image = Signal(int)
    restore_image = Signal()
    save_image = Signal(object)
    save_all = Signal(str)

    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings
        self.copied_mark = None
        QApplication.clipboard().dataChanged.connect(self.clear_mark_copy)
        self.setWindowTitle('NiceShot')
        self.setAcceptDrops(True)
        self.resize(1040, 670)
        self.setMinimumSize(800, 460)
        self.setObjectName('panel')
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        top = QWidget(objectName='captureBar')
        top.setFixedHeight(59)
        root.addWidget(top)
        bar = QHBoxLayout(top)
        bar.setContentsMargins(16, 0, 16, 0)
        bar.setSpacing(6)
        self.new = QPushButton(symbol('plus', 'white'), '')
        self.new.setObjectName('new')
        self.new.setFixedWidth(112)
        self.new.setIconSize(QSize(20, 20))
        self.mode = Choice(158)
        for name in ('rect', 'screen', 'window'):
            self.mode.addItem(symbol(name), '')
        self.delay = Choice(120)
        for seconds in (0, 3, 5, 10):
            self.delay.addItem(symbol('timer'), '', seconds)
        self.new.clicked.connect(self.request_capture)
        bar.addWidget(self.new)
        bar.addSpacing(2)
        bar.addWidget(self.mode)
        bar.addWidget(divider())
        bar.addWidget(self.delay)
        self.series = QCheckBox()
        bar.addWidget(self.series)
        bar.addStretch()
        self.actions = []
        for name, signal, shortcut in [('copy', self.copy_image, QKeySequence.Copy),
                                       ('save', self.save_image, QKeySequence.Save)]:
            button = QPushButton(symbol(name), '')
            button.setIconSize(QSize(18, 18))
            button.clicked.connect(lambda checked=False, s=signal: self.output(s))
            QShortcut(shortcut, self, activated=self.copy_shortcut if name == 'copy' else button.click)
            bar.addWidget(button)
            self.actions.append(button)
        self.batch_button = QPushButton()
        self.batch_button.clicked.connect(lambda: self.output_all('batch'))
        self.export_menu = QPushButton(objectName='exportMenu')
        self.export_menu.setFixedWidth(24)
        self.export_menu.setMenu(QMenu(self.export_menu))
        self.gif_action = self.export_menu.menu().addAction('', lambda: self.output_all('gif'))
        for button in (self.batch_button, self.export_menu):
            bar.addWidget(button)
            self.actions.append(button)
        self.delete = QPushButton(symbol('delete', '#647187'), '')
        self.delete.setObjectName('delete')
        self.delete.setFixedWidth(36)
        self.delete.setIconSize(QSize(18, 18))
        self.delete.clicked.connect(self.remove_current)
        bar.addWidget(divider())
        bar.addWidget(self.delete)
        self.actions.append(self.delete)
        self.settings_button = QPushButton(symbol('settings'), '', objectName='icon')
        self.settings_button.setFixedWidth(36)
        self.settings_button.setIconSize(QSize(20, 20))
        self.settings_button.clicked.connect(self.settings_requested.emit)
        bar.addWidget(self.settings_button)
        for key in ('Del', 'Backspace'):
            shortcut = QShortcut(key, self, activated=self.delete_selection)
            shortcut.setAutoRepeat(False)
        QShortcut(QKeySequence.New, self, activated=self.new.click)
        self.series_bar = QWidget()
        self.series_bar.setFixedHeight(50)
        root.addWidget(self.series_bar)
        options = QHBoxLayout(self.series_bar)
        options.setContentsMargins(16, 0, 16, 0)
        self.interval_label = QLabel()
        options.addWidget(self.interval_label)
        self.interval = Choice(154)
        self.interval.addItem(symbol('repeat'), '', 0)
        for seconds in (1, 3, 5, 10, 30, 60):
            self.interval.addItem(symbol('timer'), '', seconds)
        self.interval.setCurrentIndex(self.interval.findData(1))
        options.addWidget(self.interval)
        self.shot_count = QSpinBox()
        self.shot_count.setAlignment(Qt.AlignCenter)
        self.shot_count.setButtonSymbols(QSpinBox.NoButtons)
        self.shot_count.setRange(2, 50)
        self.shot_count.setValue(10)
        self.shot_count.setFixedSize(82, 30)
        self.less = QPushButton('−')
        self.more = QPushButton('＋')
        for button, step in [(self.less, self.shot_count.stepDown), (self.more, self.shot_count.stepUp)]:
            button.setFixedSize(30, 30)
            button.setObjectName('icon')
            button.setAutoRepeat(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(step)
        options.addWidget(self.less)
        options.addWidget(self.shot_count)
        options.addWidget(self.more)
        self.series_hint = QLabel(objectName='hint')
        options.addWidget(self.series_hint)
        options.addStretch()
        self.limit_button = QPushButton()
        self.limit_button.clicked.connect(self.change_limit.emit)
        options.addWidget(self.limit_button)
        self.series_bar.hide()
        self.series.toggled.connect(self.update_series)
        self.mode.currentIndexChanged.connect(self.update_series)
        self.mode.currentIndexChanged.connect(self.update_widths)
        self.interval.currentIndexChanged.connect(self.update_series)
        body = QHBoxLayout()
        body.setSpacing(0)
        root.addLayout(body, 1)
        sidebar = QWidget(objectName='sidebar')
        sidebar.setFixedWidth(192)
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(10, 0, 10, 8)
        left.setSpacing(0)
        body.addWidget(sidebar)
        header = QHBoxLayout()
        header.setContentsMargins(8, 0, 8, 0)
        self.history_label = QLabel(objectName='heading')
        self.history_label.setFixedHeight(60)
        header.addWidget(self.history_label)
        header.addStretch()
        self.count = QLabel(objectName='count', alignment=Qt.AlignCenter)
        self.count.setFixedSize(58, 24)
        header.addWidget(self.count)
        self.paste_key = QKeySequence(QKeySequence.Paste).toString(QKeySequence.NativeText)
        self.paste = QPushButton(symbol('paste'), '', objectName='icon')
        self.paste.setFixedSize(30, 30)
        self.paste.setIconSize(QSize(19, 19))
        self.paste.setCursor(Qt.PointingHandCursor)
        self.paste.clicked.connect(lambda: self.import_requested.emit(QApplication.clipboard().mimeData()))
        header.addWidget(self.paste)
        QShortcut(QKeySequence.Paste, self, activated=self.paste_shortcut)
        left.addLayout(header)
        self.items = HistoryList()
        self.items.drag_requested.connect(self.drag_current)
        self.items.setIconSize(QSize(56, 50))
        self.duplicate_icon = symbol('duplicate', '#47618a')
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.items.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.items.currentRowChanged.connect(self.select)
        self.items.itemClicked.connect(lambda item: self.canvas.select_mark(None))
        left.addWidget(self.items)
        self.reset_order = QPushButton()
        self.reset_order.setFixedHeight(34)
        self.reset_order.hide()
        left.addWidget(self.reset_order)
        self.restore_deleted = QPushButton(symbol('undo'), '')
        self.restore_deleted.setFixedHeight(34)
        self.restore_deleted.clicked.connect(self.restore_image.emit)
        self.restore_deleted.hide()
        left.addWidget(self.restore_deleted)
        self.undo_deletion = False
        right = QVBoxLayout()
        right.setSpacing(0)
        body.addLayout(right, 1)
        self.canvas = Canvas(QImage())
        self.canvas.changed.connect(self.edited)
        self.canvas.selection_changed.connect(self.sync_tools)
        self.tools = QWidget()
        self.tools.setFixedHeight(60)
        tools = QHBoxLayout(self.tools)
        tools.setContentsMargins(12, 0, 12, 0)
        tools.setSpacing(4)
        right.addWidget(self.tools)
        group = QWidget(objectName='segments')
        group.setFixedHeight(38)
        segments = QHBoxLayout(group)
        segments.setContentsMargins(3, 3, 3, 3)
        segments.setSpacing(2)
        self.modes = QButtonGroup(self)
        for name, title in [('crop', 'トリミング'), ('pen', 'ペン'), ('text', '文字'),
                            ('arrow', '矢印'), ('number', '番号'), ('rectangle', '矩形'),
                            ('spotlight', '強調'), ('blur', 'ぼかし')]:
            button = Tool(name, title)
            button.clicked.connect(lambda checked=False, mode=name: self.set_mode(mode))
            self.modes.addButton(button)
            segments.addWidget(button)
        self.modes.buttons()[0].setChecked(True)
        tools.addWidget(group)
        tools.addSpacing(7)
        self.swatch = QPushButton()
        self.swatch.setFixedSize(28, 28)
        self.swatch.clicked.connect(self.choose_color)
        self.update_color()
        tools.addWidget(self.swatch)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setTracking(False)  # One undo step per drag.
        self.slider.setRange(1, 60)
        self.slider.setMinimumWidth(42)
        self.slider.setMaximumWidth(112)
        self.slider.setFixedHeight(30)
        tools.addSpacing(6)
        tools.addWidget(self.slider, 2)
        self.size_box = QSpinBox()
        self.size_box.setButtonSymbols(QSpinBox.NoButtons)
        self.size_box.setAlignment(Qt.AlignCenter)
        self.size_box.setFixedSize(62, 30)
        self.size_box.setKeyboardTracking(False)
        self.size_box.setSuffix(' px')
        self.canvas.wheel_steps.connect(self.wheel_size)
        self.size_box.valueChanged.connect(self.set_size)
        self.slider.valueChanged.connect(self.size_box.setValue)
        self.size_box.valueChanged.connect(self.slider.setValue)
        tools.addSpacing(5)
        tools.addWidget(self.size_box)
        tools.addStretch(1)

        def action(name, callback):
            b = QPushButton(symbol(name), '')
            b.setObjectName('icon')
            b.setFixedSize(32, 32)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(callback)
            tools.addWidget(b)
            return b

        self.back = action('undo', self.undo)
        self.forward = action('redo', self.canvas.redo)
        QShortcut(QKeySequence.Undo, self, activated=self.undo)
        QShortcut(QKeySequence.Redo, self, activated=self.forward.click)
        tools.addWidget(divider())
        self.reset = action('reset', self.reset_image)
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.PointingHandCursor)
            if button.parentWidget() == top:
                button.setFixedHeight(36)
        self.text_bar = QWidget()
        line = QHBoxLayout(self.text_bar)
        line.setContentsMargins(12, 0, 12, 8)
        self.font_box = QFontComboBox()
        self.font_box.setMinimumWidth(118)
        self.font_box.setMaximumWidth(230)
        self.font_box.setEditable(False)
        line.addWidget(self.font_box, 2)
        self.recent = QPushButton('', objectName='recent')
        self.recent.setMenu(QMenu(self.recent, objectName='recentFonts'))
        self.recent.menu().aboutToShow.connect(self.recent_fonts)
        line.addWidget(self.recent)
        self.bold = QCheckBox()
        self.outlined = QCheckBox()
        line.addWidget(self.bold)
        line.addWidget(self.outlined)
        line.addStretch()
        self.text_bar.setFixedHeight(42)
        saved_fonts = settings.value('text/fonts', [], type=list) if settings is not None else []
        self.font_history = [name for name in saved_fonts if name in QFontDatabase.families()][:5]
        if self.font_history:
            self.canvas.text_style['family'] = self.font_history[0]
        self.recent.setEnabled(bool(self.font_history))
        self.font_box.currentFontChanged.connect(lambda font: self.change_text_style(family=font.family()))
        self.bold.toggled.connect(lambda on: self.change_text_style(bold=on))
        self.outlined.toggled.connect(lambda on: self.change_text_style(outlined=on))
        self.font_box.activated.connect(self.resume_typing)
        self.slider.sliderReleased.connect(self.resume_typing)
        self.size_box.editingFinished.connect(self.resume_typing)
        right.addWidget(self.text_bar)
        right.addWidget(self.canvas, 1)
        self.empty = QLabel()
        self.empty.setObjectName('empty')
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        right.addWidget(self.empty, 1)
        footer = QHBoxLayout()
        footer.setContentsMargins(16, 5, 16, 5)
        footer.setSpacing(8)
        right.addLayout(footer)
        self.saved = QLabel(objectName='saved')
        self.saved.hide()
        footer.addWidget(self.saved)
        self.feedback = QTimer(self, interval=4000, singleShot=True)
        self.feedback.timeout.connect(self.clear_feedback)
        self.hint = QLabel()
        self.hint.setObjectName('hint')
        footer.addWidget(self.hint)
        footer.addStretch()
        self.cancel_trim = QPushButton()
        self.apply_trim = QPushButton()
        self.apply_trim.setStyleSheet('background: #2063df; color: white;')
        for button, callback in [(self.cancel_trim, self.canvas.clear_crop),
                                 (self.apply_trim, self.canvas.apply_crop)]:
            button.setFixedHeight(26)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(callback)
            button.hide()
            footer.addWidget(button)
        self.canvas.crop_changed.connect(self.crop_feedback)
        self.fit = QPushButton()
        self.fit.setFixedHeight(26)
        self.fit.setCursor(Qt.PointingHandCursor)
        self.fit.clicked.connect(self.canvas.reset_zoom)
        self.canvas.zoom_changed.connect(self.update_zoom)
        QShortcut(QKeySequence('Ctrl+0'), self, activated=self.canvas.reset_zoom)
        footer.addWidget(self.fit)
        self.meta = QLabel()
        self.meta.setObjectName('meta')
        self.meta.setMinimumHeight(26)  # Keep the image stationary when crop controls appear.
        footer.addWidget(self.meta)
        self.current = None
        self.set_mode('crop')
        self.drafts = {}
        self.thumbnails = {}
        self.refresh([], 0)
        self.retranslate()
        QApplication.styleHints().colorSchemeChanged.connect(self.apply_appearance)
        self.apply_appearance()

    def retranslate(self):
        shortcut = QKeySequence(QKeySequence.Copy).toString(QKeySequence.NativeText)
        for i, title in enumerate((tr('範囲指定'), tr('画面全体'), tr('ウィンドウ選択'))):
            self.mode.setItemText(i, title)
        for i in range(self.delay.count()):
            seconds = self.delay.itemData(i)
            self.delay.setItemText(i, tr('{seconds} 秒', seconds=seconds) if seconds else tr('遅延なし'))
        for i in range(self.interval.count()):
            seconds = self.interval.itemData(i)
            self.interval.setItemText(i, tr('{seconds} 秒ごと', seconds=seconds) if seconds else tr('手動'))
        self.interval_label.setText(tr('撮影間隔'))
        self.history_label.setText(tr('履歴'))
        self.reset_order.setText(tr('撮影順に戻す'))
        self.limit_button.setText(tr('履歴の枚数…'))
        self.canvas.caption.setAccessibleName(tr('画像上の文字'))
        self.new.setText(tr(' 新規撮影'))
        self.mode.setAccessibleName(tr('撮影方法'))
        self.delay.setAccessibleName(tr('撮影タイマー'))
        self.delay.setToolTip(tr('撮影タイマー'))
        self.series.setText(tr('連続撮影'))
        self.series.setToolTip(tr('選んだ撮影方法で繰り返し撮影'))
        self.actions[0].setAccessibleName(tr('クリップボードにコピー'))
        self.actions[0].setToolTip(tr('クリップボードにコピー（{shortcut}）', shortcut=shortcut))
        self.actions[1].setToolTip(tr('名前を付けて保存…'))
        self.actions[1].setAccessibleName(tr('保存'))
        self.batch_button.setText(tr('全て保存'))
        self.batch_button.setToolTip(tr('履歴の番号順に全画像を保存…'))
        self.export_menu.setAccessibleName(tr('全て保存のオプション'))
        self.export_menu.setToolTip(tr('アニメGIFに保存…'))
        self.gif_action.setText(tr('アニメGIFに保存…'))
        self.delete.setToolTip(tr('履歴から削除（Delete）'))
        self.settings_button.setToolTip(tr('設定'))
        self.settings_button.setAccessibleName(tr('設定'))
        self.interval.setAccessibleName(tr('撮影間隔'))
        self.shot_count.setSuffix(tr(' 枚'))
        self.shot_count.setAccessibleName(tr('合計撮影枚数'))
        self.paste.setAccessibleName(tr('クリップボードの画像を履歴に追加'))
        self.paste.setToolTip(tr('画像を貼り付け（{paste_key}）または画像ファイルをドロップ', paste_key=self.paste_key))
        self.restore_deleted.setText(tr(' 削除した画像を戻す'))
        self.restore_deleted.setToolTip(tr('直前に削除した画像を編集内容ごと復元'))
        self.swatch.setToolTip(tr('色を選択'))
        self.swatch.setAccessibleName(tr('色を選択'))
        self.slider.setAccessibleName(tr('サイズ'))
        self.forward.setToolTip(tr('やり直す'))
        self.forward.setAccessibleName(tr('やり直す'))
        self.update_zoom()
        self.meta.setToolTip(tr('Shift＋ホイールで表示を拡大・縮小'))
        self.reset.setToolTip(tr('元画像に戻す'))
        self.reset.setAccessibleName(tr('元画像に戻す'))
        self.font_box.setAccessibleName(tr('フォント'))
        self.recent.setText(tr('最近'))
        self.bold.setText(tr('太字'))
        self.outlined.setText(tr('縁取り'))
        self.cancel_trim.setText(tr('取消'))
        self.apply_trim.setText(tr('切り抜く'))
        self.apply_trim.setToolTip(tr('切り抜きを確定（Enter）'))
        self.cancel_trim.setToolTip(tr('切り抜きを取り消す（Esc）'))
        for tool in self.modes.buttons():
            tool.retranslate()
        self.update_widths()
        self.update_series()
        self.refresh_items(self.items.currentRow())
        self.update_empty_text()
        self.crop_feedback()

    def apply_appearance(self):
        mode = self.settings.value('appearance', 'system') if self.settings is not None else 'system'
        colors = apply_style(self, STYLE, mode)
        self.canvas.background = QColor(colors['canvas'])
        self.canvas.update()
        for tool in self.modes.buttons():
            tool.colors = colors
            tool.refresh_icon()
        for choice, names in [(self.mode, ['rect', 'screen', 'window']),
                              (self.delay, ['timer'] * self.delay.count()),
                              (self.interval, ['repeat'] + ['timer'] * (self.interval.count()-1))]:
            choice.colors = colors
            choice.arrow = symbol('chevron', colors['muted'])
            for i, name in enumerate(names):
                choice.setItemIcon(i, symbol(name, colors['ink']))
        for button, name in [(self.actions[0], 'copy'), (self.actions[1], 'save'),
                             (self.delete, 'delete'), (self.settings_button, 'settings'),
                             (self.paste, 'paste'), (self.restore_deleted, 'undo'),
                             (self.back, 'undo'), (self.forward, 'redo'), (self.reset, 'reset')]:
            button.setIcon(symbol(name, colors['ink']))
        self.duplicate_icon = symbol('duplicate', colors['muted'])
        for button in self.items.findChildren(QPushButton):
            button.setIcon(self.duplicate_icon)

    def clear_mark_copy(self):
        self.copied_mark = None

    def copy_shortcut(self):
        if isinstance(QApplication.focusWidget(), (QLineEdit, QSpinBox)):
            return
        if self.canvas.active_mark is None:
            self.actions[0].click()
        elif self.canvas.start is None:
            # Marks are immutable. Keep this snapshot local until the clipboard changes.
            self.copied_mark = self.canvas.active_mark
            self.show_feedback(tr('注釈をコピーしました'))

    def paste_shortcut(self):
        if isinstance(QApplication.focusWidget(), (QLineEdit, QSpinBox)):
            return
        if self.copied_mark is None:
            self.paste.click()
        elif self.current is not None and self.canvas.start is None:
            mark = self.copied_mark
            if self.canvas.mode != mark.kind:
                next(button for button in self.modes.buttons() if button.name == mark.kind).click()
            self.canvas.paste_mark(mark)
            self.copied_mark = self.canvas.active_mark
            self.canvas.setFocus()

    def drag_current(self):
        if self.current is None:
            return
        image = self.output_image()
        folder = QTemporaryDir()
        name = datetime.now().strftime('NiceShot_%Y%m%d_%H%M%S_%f.png')
        if not folder.isValid() or not image.save(folder.filePath(name), 'PNG'):
            self.show_feedback(tr('ドラッグ用のPNGを作成できません'), success=False)
            return

        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(folder.filePath(name))])
        mime.setImageData(image)
        drag = QDrag(self.items)
        drag.setMimeData(mime)
        preview = self.thumbnail(image).pixmap(144, 96)
        drag.setPixmap(preview)
        drag.setHotSpot(preview.rect().center())
        if drag.exec(Qt.CopyAction) == Qt.CopyAction and drag.target() not in (self.items, self.items.viewport()):
            # Some targets read the file asynchronously after accepting the drop.
            QTimer.singleShot(10 * 60 * 1000, lambda: folder.remove())
        else:
            folder.remove()

    def dragEnterEvent(self, event):
        if event.source() is self.items:
            event.ignore()
            return
        if event.possibleActions() & Qt.CopyAction and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dropEvent(self, event):
        if event.source() is self.items:
            event.ignore()
            return
        if event.possibleActions() & Qt.CopyAction:
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.import_requested.emit(event.mimeData())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_widths()

    def update_widths(self):
        compact = self.width() < 940
        self.new.setFixedWidth(98 if compact else 112)
        self.actions[0].setText('' if compact else tr(' クリップボードにコピー') if self.width() >= 1160 else tr(' コピー'))
        self.actions[1].setText('' if compact else tr(' 保存'))
        mode_width = self.mode.fontMetrics().horizontalAdvance(self.mode.currentText()) + 62
        self.mode.setFixedWidth(max(120, mode_width))
        delay_width = max(self.delay.fontMetrics().horizontalAdvance(self.delay.itemText(i))
                          for i in range(self.delay.count())) + 62
        self.delay.setFixedWidth(max(100 if compact else 120, delay_width))
        buttons = self.modes.buttons()
        full_width = sum(button.label_width() for button in buttons)
        for button in buttons:
            # Allow for the sidebar, size controls, undo buttons and margins.
            button.compact(self.width() < max(1020, full_width + 511))

    def request_capture(self):
        self.canvas.finish_text()
        mode = self.mode.currentIndex()
        interval = self.interval.currentData() if self.series.isChecked() else -1
        self.capture.emit(mode, self.delay.currentData(), interval, self.shot_count.value())

    def update_series(self):
        self.series_bar.setVisible(self.series.isChecked())
        auto = bool(self.interval.currentData())
        for widget in (self.less, self.shot_count, self.more):
            widget.setVisible(auto and self.limit >= 2)
        if auto:
            self.series_hint.setText(tr('初回を含む合計（上限 {limit} 枚）', limit=self.limit) if self.limit >= 2
                                     else tr('履歴を2枚以上に増やしてください'))
        else:
            self.series_hint.setText(tr('撮影後に「次の1枚」で同じ対象を撮影'))

    def recent_fonts(self):
        menu = self.recent.menu()
        menu.clear()
        for family in self.font_history:
            action = menu.addAction(family)
            action.setFont(QFont(family))
            action.triggered.connect(lambda checked=False, name=family: self.font_box.setCurrentFont(QFont(name)))

    def resume_typing(self):
        if not self.canvas.caption.isHidden():
            self.canvas.caption.setFocus()

    def change_text_style(self, **style):
        c = self.canvas
        if c.active_mark:
            if c.active_mark.kind != 'text':
                return
            c.edit_mark(**style)
        else:
            c.text_style.update(style)
        c.update_caption()
        self.resume_typing()
        family = style.get('family')
        if family:
            c.text_style['family'] = family
            self.font_history = [family] + [f for f in self.font_history if f != family][:4]
            self.recent.setEnabled(True)
            if self.settings is not None:
                self.settings.setValue('text/fonts', self.font_history)

    def show_saved(self, path):
        name = self.saved.fontMetrics().elidedText(path.name, Qt.ElideMiddle, max(140, self.width()-540))
        self.show_feedback(tr('保存しました   {name}', name=name), str(path))

    def show_feedback(self, message, tooltip='', success=True):
        self.hint.hide()
        self.saved.setTextFormat(Qt.PlainText)
        self.saved.setText(f'✓  {message}' if success else message)
        self.saved.setToolTip(tooltip)
        self.saved.show()
        self.feedback.start()

    def clear_feedback(self):
        self.saved.hide()
        self.hint.setVisible(self.current is not None)

    def update_zoom(self):
        zoom = self.canvas.zoom
        self.fit.setVisible(zoom > 1)
        self.fit.setText(tr('{factor}×  フィット', factor=f'{zoom:.2f}'.rstrip('0').rstrip('.')))
        self.fit.setToolTip(tr('画面に合わせる（{key}）・スペース＋ドラッグで移動',
                               key=QKeySequence('Ctrl+0').toString(QKeySequence.NativeText)))

    def crop_feedback(self):
        area = self.canvas.crop_area
        pending = area is not None
        self.cancel_trim.setVisible(pending)
        self.apply_trim.setVisible(pending)
        self.feedback.stop()
        self.clear_feedback()
        self.update_controls()
        if pending:
            offsets = {'l': (tr('左'), area.left()), 't': (tr('上'), area.top()),
                       'r': (tr('右'), self.canvas.base.width()-1-area.right()),
                       'b': (tr('下'), self.canvas.base.height()-1-area.bottom())}
            inset = '  '.join(f'{offsets[k][0]} {offsets[k][1]}px' for k in self.canvas.crop_handle)
            self.hint.setText(tr('{inset}\u3000矢印で1px・Shiftで10px', inset=inset))
            self.meta.setText(f'{area.width()} × {area.height()} px')
            self.back.setEnabled(True)
            self.forward.setEnabled(False)
        else:
            self.sync_tools()

    def set_mode(self, mode):
        self.canvas.apply_crop()
        self.canvas.finish_text()
        if self.feedback.isActive():
            self.feedback.stop()
            self.clear_feedback()
        self.canvas.select_mark(None)
        self.canvas.reset_wheel()
        self.canvas.mode = mode
        if self.canvas.zoom > 1:
            self.canvas.setFocus()
        self.canvas.setCursor(Qt.IBeamCursor if mode == 'text' else Qt.CrossCursor)
        self.sync_tools()

    def sync_tools(self):
        mark = self.canvas.active_mark
        mode = mark.kind if mark else self.canvas.mode
        self.slider.setTracking(mode == 'text')
        self.text_bar.setVisible(mode == 'text' and self.current is not None)
        if mode == 'text':
            style = vars(mark) if mark else self.canvas.text_style
            with QSignalBlocker(self.font_box), QSignalBlocker(self.bold), QSignalBlocker(self.outlined):
                self.font_box.setCurrentFont(QFont(style['family']) if style['family'] else QFont())
                self.bold.setChecked(style['bold'])
                self.outlined.setChecked(style['outlined'])
        self.update_color()
        self.hint.setText({'crop': tr('辺・角をつかんで微調整\u3000画像の内側をドラッグで切り抜き'), 'pen': tr('線をドラッグで移動・Shift＋ドラッグで重ね描き'),
                           'text': tr('クリックで入力・Enter で確定・ドラッグで移動'),
                           'arrow': tr('始点から先端までドラッグ・矢印をつかんで移動'),
                           'rectangle': tr('ドラッグで矩形を描画・枠をつかんで移動'),
                           'blur': tr('ドラッグでぼかし・ホイールで強さを調整'),
                           'spotlight': tr('スポットライト\u3000ドラッグした範囲だけ明るく表示・複数指定可'),
                           'number': tr('クリックで連番を配置・ドラッグで移動')}[mode])
        if mark:
            self.hint.setText(tr('ダブルクリックで文字を編集・Del で削除') if mode == 'text'
                              else tr('色・サイズを変更できます・Del で削除'))
        if mode == 'spotlight' and mark:
            self.hint.setText(tr('スポットライト\u3000境界をドラッグで移動・Del で削除'))
        for control in (self.swatch, self.size_box, self.slider):
            control.setVisible(mode not in ('crop', 'spotlight'))
        if mode == 'blur':
            self.swatch.hide()
            if mark:
                self.hint.setText(tr('ドラッグで移動・ホイールで強さを調整・Del で削除'))
        if mark:
            key = 'Option' if sys.platform == 'darwin' else 'Alt'
            self.hint.setText(self.hint.text() + tr('・{key} で吸着解除', key=key))
        label = tr('ぼかしの強さ') if mode == 'blur' else tr('サイズ')
        for control in (self.slider, self.size_box):
            control.setAccessibleName(label)
            control.setToolTip(tr('{label}（画像上のホイールで調整）', label=label))
        self.slider.blockSignals(True)
        self.size_box.blockSignals(True)
        if mode == 'blur':
            self.size_box.setRange(1, 60)
            self.size_box.setValue(self.canvas.blur_radius)
        elif mode == 'number':
            self.size_box.setRange(16, 240)
            self.size_box.setValue(self.canvas.number_size)
        elif mode == 'text':
            self.size_box.setRange(8, 240)
            self.size_box.setValue(self.canvas.text_size)
        else:
            self.size_box.setRange(1, 60)
            self.size_box.setValue(self.canvas.thickness)
        if mark:
            self.size_box.setValue(mark.size)
        self.slider.setRange(self.size_box.minimum(), self.size_box.maximum())
        self.slider.setValue(self.size_box.value())
        self.slider.blockSignals(False)
        self.size_box.blockSignals(False)

    def wheel_size(self, steps):
        box = self.size_box
        mode = self.canvas.active_mark.kind if self.canvas.active_mark else self.canvas.mode
        step = 2 if mode in ('text', 'number') else 1
        size = min(box.maximum(), max(box.minimum(), box.value() + steps * step))
        if size != box.value():
            box.blockSignals(True)
            box.setValue(size)
            box.blockSignals(False)
            self.slider.setValue(size)
            self.set_size(size, wheel=True)

    def set_size(self, size, wheel=False):
        if self.canvas.active_mark:
            self.canvas.edit_mark(size=size, wheel=wheel or self.slider.isSliderDown())
        elif self.canvas.mode == 'blur':
            self.canvas.blur_radius = size
        elif self.canvas.mode == 'number':
            self.canvas.number_size = size
        elif self.canvas.mode == 'text':
            self.canvas.text_size = size
        else:
            self.canvas.thickness = size
        self.canvas.update_caption()

    @staticmethod
    def color_icon(color):
        chip = QPixmap(48, 48)
        chip.fill(Qt.transparent)
        with QPainter(chip) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(color)
            p.setPen(QColor('#d5dce6'))
            p.drawEllipse(1, 1, 46, 46)
        return QIcon(chip)

    def current_color(self):
        mark = self.canvas.active_mark
        return mark.color if mark else self.canvas.color

    def update_color(self):
        self.swatch.setIcon(self.color_icon(self.current_color()))
        self.swatch.setIconSize(QSize(22, 22))
        self.swatch.setStyleSheet('QPushButton { border: 1px solid #d5dce6; border-radius: 14px; padding: 0; }'
                                 'QPushButton:hover { border-color: #2063df; }')

    def choose_color(self):
        menu = QMenu(self)
        for name, value in [(tr('赤'), '#ff453a'), (tr('青'), '#2063df'), (tr('緑'), '#008456'),
                            (tr('黄'), '#ffda38'), (tr('白'), '#ffffff'), (tr('黒'), '#151923')]:
            menu.addAction(self.color_icon(QColor(value)), name).setData(value)
        menu.addSeparator()
        custom = menu.addAction(tr('その他の色…'))
        choice = menu.exec(self.swatch.mapToGlobal(self.swatch.rect().bottomLeft()))
        menu.deleteLater()
        if not choice:
            return
        color = QColorDialog.getColor(self.current_color(), self) if choice == custom else QColor(choice.data())
        if color.isValid():
            self.set_color(color)

    def set_color(self, color):
        if self.canvas.active_mark:
            self.canvas.edit_mark(color=color)
        else:
            self.canvas.color = color
        self.update_color()
        self.canvas.update_caption()
        self.resume_typing()

    def set_restore_available(self, available, immediate=True):
        self.restore_deleted.setVisible(available)
        self.undo_deletion = available and immediate
        self.update_controls()

    def undo(self):
        if self.canvas.start is not None:
            return
        if self.undo_deletion and self.canvas.crop_area is None:
            self.restore_image.emit()
        elif self.current is not None:
            self.canvas.undo()

    def delete_selection(self):
        if isinstance(QApplication.focusWidget(), (QLineEdit, QSpinBox)):
            return
        if self.canvas.active_mark:
            self.canvas.delete_mark()
        elif self.items.hasFocus():
            self.remove_current()

    def remove_current(self):
        if isinstance(QApplication.focusWidget(), (QLineEdit, QSpinBox)):
            return
        if self.items.currentRow() >= 0 and self.canvas.start is None:
            self.remove_image.emit(self.items.currentRow())

    def output_image(self):
        self.canvas.apply_crop()
        self.canvas.finish_text()
        return self.canvas.image

    def output(self, signal):
        if self.current is not None:
            signal.emit(self.output_image())

    def output_all(self, mode):
        if self.current is not None:
            self.output_image()
            self.save_all.emit(mode)

    def duplicate(self, original):
        # Use a distinct cache key and separate undo lists. Marks are immutable.
        clone = original.copy()
        draft = self.drafts.get(original.cacheKey())
        if draft:
            rendered, state, past, future = draft

            def remap(snapshot):
                base, marks = snapshot
                return (clone if base is original else base, marks)

            self.drafts[clone.cacheKey()] = (clone if rendered is original else rendered,
                                             remap(state), list(map(remap, past)), list(map(remap, future)))
        return clone

    def result(self, image):
        return self.drafts.get(image.cacheKey(), (image,))[0]

    def thumbnail(self, image):
        key = image.cacheKey()
        if key not in self.thumbnails:
            thumb = image.scaled(164, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.thumbnails[key] = QIcon(QPixmap.fromImage(thumb))
        return self.thumbnails[key]

    def refresh(self, history, limit, row=0):
        self.canvas.finish_text()
        self.history = list(history)
        keys = {im.cacheKey() for _, im in history}
        self.drafts = {k: draft for k, draft in self.drafts.items() if k in keys}
        needed = {self.result(im).cacheKey() for _, im in history}
        self.thumbnails = {k: icon for k, icon in self.thumbnails.items() if k in needed}
        self.limit = limit
        if limit >= 2:
            self.shot_count.setMaximum(limit)
        self.update_series()
        self.count.setText(f'{len(history)} / {limit}')
        self.refresh_items(row)
        self.select(self.items.currentRow())

    def refresh_items(self, row):
        history = self.history
        self.items.blockSignals(True)
        self.items.clear()
        for i, (stamp, image) in enumerate(history):
            item = QListWidgetItem(self.thumbnail(self.result(image)), f'#{len(history)-i:02d}\n{stamp}')
            item.setSizeHint(QSize(146, 70))
            item.setToolTip(tr('ドラッグで並べ替え・番号順に保存・外へドラッグでPNGをコピー'))
            self.items.addItem(item)
            controls = QWidget()
            layout = QHBoxLayout(controls)
            layout.setContentsMargins(0, 0, 4, 5)
            layout.addStretch()
            duplicate = QPushButton(self.duplicate_icon, '', objectName='icon')
            duplicate.setFixedSize(28, 30)
            duplicate.setIconSize(QSize(18, 18))
            duplicate.setToolTip(tr('履歴に複製（編集内容を含む）'))
            duplicate.setAccessibleName(tr('{stamp} の画像を履歴に複製', stamp=stamp))
            duplicate.setCursor(Qt.PointingHandCursor)
            duplicate.clicked.connect(lambda checked=False, row=i: self.duplicate_image.emit(row))
            layout.addWidget(duplicate)
            self.items.setItemWidget(item, controls)
        self.items.setCurrentRow(min(row, len(history)-1))
        self.items.blockSignals(False)

    def update_empty_text(self):
        self.empty.setText(
            tr('「新規撮影」で撮影  ·  {paste_key} で貼り付け\nここに画像ファイルをドロップできます', paste_key=self.paste_key)
            if self.limit else tr('履歴はオフです。トレイの「履歴の枚数」で変更できます。'))

    def select(self, row):
        self.canvas.clear_crop()
        self.canvas.finish_text()
        for button in self.actions:
            button.setEnabled(row >= 0)
        self.gif_action.setEnabled(self.items.count() > 1)
        self.tools.setEnabled(row >= 0)
        self.canvas.setVisible(row >= 0)
        self.empty.setVisible(row < 0)
        self.saved.hide()
        self.hint.setVisible(row >= 0)
        self.canvas.reset_wheel()
        self.canvas.start = self.canvas.moving = None
        selected = self.history[row][1] if row >= 0 else None
        if selected is not self.current:
            self.canvas.reset_zoom()
        self.canvas.select_mark(None)
        if row < 0:
            self.current = None
            self.text_bar.hide()
            self.canvas.base = self.canvas.image = QImage()
            self.canvas.marks = ()
            self.canvas.undo_stack = []
            self.canvas.redo_stack = []
            self.meta.clear()
            self.update_empty_text()
            return
        self.current = selected
        self.sync_tools()
        c = self.canvas
        c.image, (c.base, c.marks), c.undo_stack, c.redo_stack = self.drafts.get(
            self.current.cacheKey(), (self.current, (self.current, ()), [], []))
        self.canvas.update()
        self.update_controls()

    def update_controls(self):
        image = self.canvas.image
        if not image.isNull():
            self.meta.setText(f'{image.width()} × {image.height()} px')
        self.back.setToolTip(tr('削除した画像を戻す') if self.undo_deletion else tr('元に戻す'))
        self.back.setAccessibleName(self.back.toolTip())
        self.back.setEnabled(self.undo_deletion or bool(self.canvas.undo_stack))
        self.forward.setEnabled(bool(self.canvas.redo_stack))
        self.reset.setEnabled(image is not self.current)

    def edited(self):
        self.undo_deletion = False
        c = self.canvas
        key = self.current.cacheKey()
        self.thumbnails.pop(self.result(self.current).cacheKey(), None)
        self.drafts.pop(key, None)
        self.drafts[key] = (c.image, c.state(), c.undo_stack, c.redo_stack)
        # Bound extra snapshots across large captures, keeping the active undo stack.
        budget = 256 * 1024 * 1024
        counted = set()
        for state_key, (_, _, past, future) in reversed(self.drafts.items()):
            for im, _ in past + future:
                if im.cacheKey() not in counted:
                    budget -= im.sizeInBytes()
                    counted.add(im.cacheKey())
            if budget < 0 and state_key != key:
                past.clear()
                future.clear()
        row = next(i for i, (_, im) in enumerate(self.history) if im is self.current)
        self.items.item(row).setIcon(self.thumbnail(c.image))
        self.update_controls()

    def reset_image(self):
        self.canvas.cancel_text()
        self.canvas.commit(self.current, ())

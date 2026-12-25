import sys
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QRect, QEvent, QTimer, QSettings, Signal, QObject, QStandardPaths
from PySide6.QtGui import QCursor, QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (QApplication, QMenu, QSystemTrayIcon, QFileDialog,
                               QInputDialog, QMessageBox)
from niceshot.i18n import set_language, tr
from niceshot.platform.native import (MAC, KEYS, Hotkeys, check_permission,
                                      ensure_window_visible, set_switcher_visible)
from niceshot.platform.sound import play_capture_sound
from niceshot.ui.shortcuts import preferences
from niceshot.ui.settings import SettingsDialog
from niceshot.notices import notices
from niceshot.capture.picker import WindowPicker
from niceshot.capture.region import RegionSelection, snapshot
from niceshot.ui.controls import set_app_appearance
from niceshot.ui.panel import Panel, CaptureNotice
from niceshot.export.images import batch, encode, animation


def icon(name='NiceShot'):
    root = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[2]
    return QIcon(str(root / 'assets' / 'icons' / f'{name}.svg'))


class NiceShot(QObject):
    requested = Signal(int)
    reopen_requested = Signal()

    def __init__(self, app):
        super().__init__()
        self.settings = QSettings('NiceShot', 'NiceShot')
        set_app_appearance(self.settings.value('appearance', 'system'))
        self.limit = self.settings.value('limit', 10, type=int)
        self.history = []
        # Keep insertion order independent of display order, including deleted rows.
        self.capture_order = []
        self.deleted = []
        self.selection = None
        self.picker = None
        self.region = None
        self.series_options = None
        self.window_target = None
        self.period = QTimer(self, timerType=Qt.PreciseTimer)
        self.period.timeout.connect(self.repeat_region)
        self.settle = QTimer(self, interval=120, singleShot=True)
        self.settle.timeout.connect(self.grab_region)
        self.status = CaptureNotice()
        self.status.clicked.connect(self.show_panel)
        self.next_shot = CaptureNotice()
        self.next_shot.clicked.connect(self.repeat_region)
        app.screenRemoved.connect(self.screen_removed)
        self.panel = Panel(self.settings)
        self.panel.setWindowIcon(icon())
        if MAC:
            self.panel.installEventFilter(self)
        self.panel.capture.connect(self.capture)
        self.panel.change_limit.connect(self.configure)
        self.panel.settings_requested.connect(self.open_settings)
        self.panel.import_requested.connect(self.import_images)
        self.panel.copy_image.connect(self.copy_to_clipboard)
        self.panel.duplicate_image.connect(self.duplicate_image)
        self.panel.items.reordered.connect(self.move_image)
        self.panel.reset_order.clicked.connect(self.reset_order)
        self.panel.remove_image.connect(self.remove_image)
        self.panel.restore_image.connect(self.restore_image)
        self.panel.save_image.connect(lambda im: self.save([im]))
        self.panel.save_all.connect(lambda mode: self.save(self.ordered(), mode))
        self.notice = CaptureNotice()
        self.notice.clicked.connect(self.open_latest)
        self.notifications = self.settings.value('notifications', True, type=bool)
        self.timer = QTimer(self, interval=1000, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.countdown = CaptureNotice()
        self.countdown.clicked.connect(self.cancel_capture)
        self.pending = False
        self.restore_panel = False
        self.tray = QSystemTrayIcon(icon('Tray'), self)
        self.tray.setToolTip('NiceShot')
        self.menu = QMenu()
        self.tray.setContextMenu(self.menu)
        self.menu.aboutToShow.connect(self.populate)
        self.populate()
        self.click_timer = QTimer(self, singleShot=True)
        self.click_timer.timeout.connect(lambda: self.menu.popup(self.tray.geometry().center()
                                         if self.tray.geometry().isValid() else QCursor.pos()))
        self.tray.activated.connect(self.activate)
        self.requested.connect(self.dispatch, Qt.QueuedConnection)
        self.reopen_requested.connect(self.reopen, Qt.QueuedConnection)
        self.keys = Hotkeys(app, self.requested.emit)
        if '--smoke-test' not in sys.argv:
            self.keys.update_extras(preferences(self.settings))
        self.tray.show()
        if '--smoke-test' in sys.argv:
            print('Tray:', self.tray.isSystemTrayAvailable(), 'Hotkeys:', len(self.keys.refs), flush=True)
            icons_ok = all(not item.pixmap(16, 16).isNull()
                           for item in (app.windowIcon(), self.tray.icon()))
            notices_ok = all(entry[-1].strip() for entry in notices())
            QTimer.singleShot(500, lambda: app.exit(int(bool(self.keys.failed) or not icons_ok or not notices_ok)))
        elif self.keys.failed:
            QMessageBox.warning(None, 'NiceShot', tr('登録できないキーがあります。ほかのアプリとの競合を確認してください。\n') + '\n'.join(self.keys.failed))

    def install_reopen(self):
        # Qt installs its own Apple event handlers during application startup.
        from niceshot.platform.native import install_reopen_handler
        self.reopen_handler = install_reopen_handler(self.reopen_requested.emit)

    def open_settings(self):
        if self.pending or self.overlay or QApplication.activeModalWidget():
            return
        self.stop_series()
        dialog = SettingsDialog(self.panel if self.panel.isVisible() else None,
                                self.settings, self.keys, self.limit, self.notifications,
                                len(self.history), bool(self.deleted))
        if dialog.exec():
            if set_language(dialog.language.currentData()):
                self.notice.hide()
                self.panel.retranslate()
                self.populate()
            set_app_appearance(dialog.appearance.currentData())
            self.panel.apply_appearance()
            if dialog.notify.isChecked() != self.notifications:
                self.set_notifications(dialog.notify.isChecked())
            if dialog.limit.value() != self.limit:
                self.set_limit(dialog.limit.value())
        dialog.deleteLater()

    def screen_removed(self, screen):
        if self.region and self.region[0] == screen:
            self.stop_series()

    def dispatch(self, index):
        if index == 3:
            self.show_panel()
        elif 0 <= index < 3:
            self.capture(index)

    def activate(self, reason):
        if MAC:
            return
        self.click_timer.stop()
        if reason == QSystemTrayIcon.DoubleClick:
            self.show_panel()
        elif reason == QSystemTrayIcon.Trigger:
            self.click_timer.start(QApplication.doubleClickInterval())

    def eventFilter(self, watched, event):
        # Closing differs from temporarily hiding for a capture or minimizing.
        if event.type() == QEvent.Close:
            QTimer.singleShot(0, self.sync_switcher)
        return False

    def sync_switcher(self):
        if not QApplication.closingDown():
            visible = self.restore_panel or self.panel.isVisible()
            set_switcher_visible(visible)

    def reopen(self):
        # Reopening an app must not interrupt capture or reset the active edit.
        if self.pending or self.overlay or self.region or self.window_target:
            return
        modal = QApplication.activeModalWidget()
        if modal:
            self.bring_forward(modal)
        elif self.panel.isVisible():
            self.bring_forward(self.panel)
        else:
            self.show_panel(keep_selection=True)

    def show_panel(self, *, keep_selection=False):
        if self.pending or self.overlay:
            return
        self.stop_series()
        self.notice.hide()
        if MAC:
            set_switcher_visible(True)
        row = 0
        if keep_selection and self.panel.current is not None:
            row = next((i for i, (_, image) in enumerate(self.history)
                        if image is self.panel.current), 0)
        self.panel.refresh(self.history, self.limit, row)
        self.bring_forward(self.panel)

    @staticmethod
    def bring_forward(window):
        if window.isMinimized():
            window.showNormal()
        window.show()
        if QApplication.platformName() == 'windows':
            ensure_window_visible(window)
        window.raise_()
        window.activateWindow()

    def open_latest(self):
        if self.history:
            self.show_panel()

    def set_notifications(self, enabled):
        self.notifications = enabled
        self.settings.setValue('notifications', enabled)
        if not enabled:
            self.notice.hide()

    def update_panel(self):
        self.panel.refresh(self.history, self.limit)

    def chronological(self):
        entries = {id(entry): entry for entry in self.history}
        return [entries[key] for key in self.capture_order if key in entries]

    def move_image(self, source, target):
        if source == target or not (0 <= source < len(self.history) and 0 <= target < len(self.history)):
            return
        self.history.insert(target, self.history.pop(source))
        self.panel.refresh(self.history, self.limit, target)
        self.update_order_button()

    def reset_order(self):
        selected = self.panel.current
        self.history[:] = self.chronological()
        # Deleted rows return in LIFO order. Recompute their slots after a reset.
        order = [id(entry) for entry in self.history]
        for i in reversed(range(len(self.deleted))):
            _, entry, draft = self.deleted[i]
            newer = self.capture_order[:self.capture_order.index(id(entry))]
            slot = sum(key in newer for key in order)
            self.deleted[i] = (slot, entry, draft)
            order.insert(slot, id(entry))
        row = next((i for i, (_, im) in enumerate(self.history) if im is selected), 0)
        self.panel.refresh(self.history, self.limit, row)
        self.update_order_button()

    def update_order_button(self):
        self.panel.reset_order.setVisible(any(a is not b for a, b in zip(self.history, self.chronological())))

    def trim_history(self):
        keep = {id(entry) for entry in self.chronological()[:self.limit]}
        self.history[:] = [entry for entry in self.history if id(entry) in keep]
        self.update_order_button()

    def remove_image(self, row):
        if 0 <= row < len(self.history):
            self.notice.hide()
            self.panel.canvas.finish_text()
            entry = self.history.pop(row)
            draft = self.panel.drafts.pop(entry[1].cacheKey(), None)
            self.deleted.append((row, entry, draft))
            del self.deleted[:-5]
            self.panel.refresh(self.history, self.limit, row)
            self.update_order_button()
            self.panel.set_restore_available(True)
            self.populate()

    def restore_image(self):
        if not self.deleted or len(self.history) >= self.limit:
            return
        row, entry, draft = self.deleted.pop()
        self.history.insert(row, entry)
        self.update_order_button()
        if draft is not None:
            self.panel.drafts[entry[1].cacheKey()] = draft
        self.panel.refresh(self.history, self.limit, row)
        self.panel.set_restore_available(bool(self.deleted))
        self.populate()

    def forget_deleted(self):
        self.deleted.clear()
        self.panel.set_restore_available(False)

    def populate(self):
        self.menu.clear()
        shortcut = self.display_key(3)
        self.menu.addAction(tr('NiceShot を開く\t') + shortcut, self.show_panel)
        self.menu.addSeparator()
        for i, title in enumerate((tr('範囲を選択'), tr('マウスのある画面'), tr('ウィンドウを選択'))):
            keys = self.display_key(i)
            self.menu.addAction(title + '\t' + keys, lambda checked=False, mode=i:
                                QTimer.singleShot(200, lambda: self.capture(mode)))
        if self.region:
            if not self.interval:
                self.menu.addAction(tr('次の1枚'), lambda: QTimer.singleShot(200, self.repeat_region))
            self.menu.addAction(tr('連続撮影を終了'), self.show_panel)
        else:
            self.menu.addAction(tr('連続撮影…'), self.configure_series)
        self.menu.addSeparator()
        if self.history or self.deleted:
            self.menu.addAction(tr('履歴を消去'), self.clear)
            self.menu.addSeparator()
        notice = self.menu.addAction(tr('撮影後に通知を表示'))
        notice.setCheckable(True)
        notice.setChecked(self.notifications)
        notice.toggled.connect(self.set_notifications)
        self.menu.addAction(tr('設定…'), self.open_settings)
        self.menu.addAction(tr('履歴の枚数…'), self.configure)
        self.menu.addAction(tr('NiceShot を終了'), QApplication.quit)

    def ordered(self):
        return [self.panel.result(im) for _, im in reversed(self.history)]

    def configure(self):
        self.stop_series()
        n, ok = QInputDialog.getInt(None, 'NiceShot', tr('保持する枚数（0 で無効）\n減らすと古い履歴は消えます。'), self.limit, 0, 50)
        if ok:
            self.set_limit(n)

    def set_limit(self, n):
        if n < self.limit:
            self.forget_deleted()
        self.limit = n
        self.settings.setValue('limit', n)
        self.trim_history()
        self.notice.hide()
        self.panel.refresh(self.history, self.limit, self.panel.items.currentRow())

    def clear(self):
        self.stop_series()
        if QMessageBox.question(None, 'NiceShot', tr('すべての履歴を消去しますか？')) == QMessageBox.Yes:
            self.history.clear()
            self.capture_order.clear()
            self.update_order_button()
            self.forget_deleted()
            self.notice.hide()
            self.update_panel()

    def configure_series(self):
        self.panel.series.setChecked(True)
        self.show_panel()

    def capture(self, mode, seconds=0, interval=-1, count=0):
        modal = QApplication.activeModalWidget()
        if self.pending or self.overlay:
            return
        if modal and (not isinstance(modal, SettingsDialog) or interval >= 0 or seconds):
            return
        if interval > 0 and (self.limit < 2 or count < 2):
            QMessageBox.information(self.panel, 'NiceShot', tr('自動撮影には履歴を2枚以上に設定してください。'))
            return
        # Negative interval means single shot, zero means manual stepping.
        self.series_options = (interval, count) if interval >= 0 else None
        was_running = bool(self.region)
        self.stop_series()
        self.pending = True
        # Hiding the editor would also hide its modal settings dialog.
        self.restore_panel = modal is None and self.panel.isVisible() and not self.panel.isMinimized()
        delay = was_running or self.restore_panel or self.notice.isVisible() or mode == 2
        if self.restore_panel:
            self.panel.hide()
        self.notice.hide()
        if seconds:
            self.remaining = seconds
            self.timed_mode = mode
            self.show_countdown()
            self.timer.start()
        else:
            QTimer.singleShot(220 if delay else 0, lambda: self.take_shot(mode))

    def show_countdown(self):
        self.countdown.setText(tr('{remaining} 秒後に撮影     ×  キャンセル', remaining=self.remaining))
        self.countdown.present(QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen())

    def tick(self):
        self.remaining -= 1
        if self.remaining:
            self.show_countdown()
            return
        self.timer.stop()
        self.countdown.hide()
        QTimer.singleShot(150, lambda: self.take_shot(self.timed_mode))

    def cancel_capture(self):
        self.timer.stop()
        self.countdown.hide()
        self.pending = False
        self.finish_capture()

    def take_shot(self, mode):
        try:
            modal = QApplication.activeModalWidget()
            if modal and not isinstance(modal, SettingsDialog):
                return
            check_permission()
            if mode == 2:
                self.picker = WindowPicker(self)
                self.picker.finished.connect(self.window_finished)
                self.picker.start(repeat=self.series_options is not None, dialog=modal)
                return
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            if mode == 1:
                image = snapshot(screen)
                if self.series_options:
                    self.start_series(image, image.rect(), screen, image.size(), *self.series_options)
                else:
                    self.captured(image)
                return
            self.selection = RegionSelection(self)
            self.selection.selected.connect(self.region_selected)
            self.selection.finished.connect(self.release_overlay, Qt.QueuedConnection)
            self.selection.begin(screen, modal)
        except Exception as error:
            if self.selection:
                # The error dialog runs a nested event loop. Restore only in finally.
                self.selection.blockSignals(True)
                self.selection.dismiss()
                self.selection.deleteLater()
                self.selection = None
            if self.picker:
                self.picker.deleteLater()
                self.picker = None
            QMessageBox.warning(None, tr('撮影できません'), str(error))
        finally:
            self.pending = self.picker is not None
            if not self.pending and not self.selection:
                self.finish_capture()

    def window_finished(self, image, error):
        target = self.picker.target
        self.picker.deleteLater()
        self.picker = None
        self.pending = False
        if error:
            QMessageBox.warning(None, tr('撮影できません'), error)
        elif image is not None and self.series_options:
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            self.window_target = target
            self.start_series(image, image.rect(), screen, image.size(), *self.series_options)
        elif image is not None:
            self.captured(image)
        self.finish_capture()

    def start_series(self, image, area, screen, size, interval, count):
        self.region = (screen, screen.geometry(), size, area)
        self.interval = interval
        self.total = min(count, self.limit) if interval else 0
        self.shots = 0
        self.restore_panel = False
        self.record_frame(image)
        if MAC:
            self.sync_switcher()

    def record_frame(self, image):
        self.copy(image)
        self.shots += 1
        if self.interval and self.shots >= self.total:
            self.show_panel()
            return
        if self.interval:
            label = tr('{interval}秒ごと   {shots} / {total} 枚', interval=self.interval, shots=self.shots, total=self.total)
        else:
            label = tr('{shots} 枚', shots=self.shots)
        self.status.setText(tr('連続撮影   {label}      ■  停止', label=label))
        self.present_series()
        if self.interval and not self.period.isActive():
            self.period.start(self.interval * 1000)

    def present_series(self):
        self.status.present(self.region[0])
        if not self.interval:
            self.next_shot.setText(tr('＋ 次の1枚'))
            self.next_shot.adjustSize()
            self.next_shot.move(self.status.x() - self.next_shot.width() - 6, self.status.y())
            self.next_shot.show()

    def repeat_region(self):
        if not self.region or self.settle.isActive():
            return
        if QApplication.activeModalWidget() or self.menu.isVisible():
            return
        if self.window_target:
            self.grab_region()
            return
        _, geometry, size, area = self.region
        badge = self.status.geometry()
        if not self.interval:
            badge = badge.united(self.next_shot.geometry())
        badge = badge.translated(-geometry.topLeft())
        badge_pixels = QRect(round(badge.x()*size.width()/geometry.width()),
                             round(badge.y()*size.height()/geometry.height()),
                             round(badge.width()*size.width()/geometry.width()),
                             round(badge.height()*size.height()/geometry.height()))
        if area.intersects(badge_pixels.adjusted(-32, -32, 32, 32)):
            self.status.hide()
            self.next_shot.hide()
            # Allow the compositor to remove the Stop button before capture.
            self.settle.start()
        else:
            self.grab_region()

    def grab_region(self):
        if not self.region:
            return
        if QApplication.activeModalWidget() or self.menu.isVisible():
            self.present_series()
            return
        screen, geometry, size, area = self.region
        try:
            if self.window_target:
                self.record_frame(self.window_target.grab())
                return
            if screen not in QApplication.screens() or screen.geometry() != geometry:
                raise RuntimeError(tr('ディスプレイ構成が変わったため連続撮影を終了しました。'))
            frame = screen.grabWindow(0).toImage()
            if frame.isNull() or frame.size() != size:
                raise RuntimeError(tr('画面のサイズが変わったか、画像を取得できません。'))
            frame.setDevicePixelRatio(1)
            self.record_frame(frame.copy(area))
        except Exception as error:
            self.stop_series()
            QMessageBox.warning(None, tr('連続撮影を終了しました'), str(error))

    def stop_series(self):
        self.period.stop()
        self.settle.stop()
        self.region = None
        self.window_target = None
        self.next_shot.hide()
        self.status.hide()

    def display_key(self, index):
        return KEYS[index].replace('Alt', 'Option') if MAC else KEYS[index]

    def captured(self, image):
        self.copy(image)
        if image.isNull():
            return
        # Wait for the selection overlay to close before displaying the new image.
        if (self.history and self.settings.value('showAfterCapture', False, type=bool)
                and not isinstance(QApplication.activeModalWidget(), SettingsDialog)):
            self.restore_panel = True
        if self.notifications and not self.restore_panel:
            screen = QApplication.primaryScreen()
            if screen:
                self.notice.notify(screen, bool(self.history))

    def finish_capture(self):
        if self.restore_panel:
            self.restore_panel = False
            self.show_panel()
        elif isinstance(dialog := QApplication.activeModalWidget(), SettingsDialog):
            dialog.activateWindow()

    @property
    def overlay(self):
        return self.selection.active if self.selection else None

    def region_selected(self, image, area, screen, size):
        if self.series_options:
            self.start_series(image, area, screen, size, *self.series_options)
        else:
            self.captured(image)

    def release_overlay(self):
        self.selection.deleteLater()
        self.selection = None
        self.finish_capture()

    def copy_to_clipboard(self, image):
        QApplication.clipboard().setImage(image)
        if self.panel.isVisible():
            self.panel.show_feedback(tr('クリップボードにコピーしました'))

    def duplicate_image(self, row):
        if not 0 <= row < len(self.history):
            return
        if len(self.history) >= self.limit:
            QMessageBox.information(self.panel, 'NiceShot',
                                    tr('履歴がいっぱいです。不要な画像を削除するか、メニューの「履歴の枚数」で上限を増やしてください。'))
            return
        self.panel.canvas.finish_text()
        source = self.history[row][1]
        if self.panel.current is source:
            self.panel.canvas.apply_crop()
        clone = self.panel.duplicate(source)
        self.add_history(clone)
        self.panel.items.scrollToTop()
        self.panel.show_feedback(tr('履歴に複製しました'))

    def copy(self, image):
        if image.isNull():
            QMessageBox.warning(None, 'NiceShot', tr('画像を取得できません。'))
            return
        QApplication.clipboard().setImage(image)
        self.add_history(image)
        if self.settings.value('captureSound', True, type=bool):
            play_capture_sound()

    def import_images(self, mime):
        if not self.limit:
            self.panel.show_feedback(tr('設定で履歴の枚数を増やしてください'), success=False)
            return
        images = []
        urls = mime.urls() if mime is not None else []
        if any(url.isLocalFile() for url in urls):
            for url in urls:
                if len(images) >= self.limit:
                    break
                if not url.isLocalFile() or not Path(url.toLocalFile()).is_file():
                    continue
                reader = QImageReader(url.toLocalFile())
                reader.setAutoTransform(True)
                image = reader.read()
                if not image.isNull():
                    images.append(image.convertToFormat(QImage.Format_ARGB32))
        elif mime is not None and mime.hasImage():
            urls = []
            image = mime.imageData()
            if isinstance(image, QPixmap):
                image = image.toImage()
            if isinstance(image, QImage) and not image.isNull():
                # Each paste owns its draft, even when pasting our own clipboard.
                images.append(image.convertToFormat(QImage.Format_ARGB32).copy())
        if not images:
            self.panel.show_feedback(tr('取り込める画像がありません'), success=False)
            return
        for image in images:
            image.setDevicePixelRatio(1)
        self.prepend_images(images)
        self.panel.items.scrollToTop()
        message = tr('{count}枚を履歴に追加しました', count=len(images))
        if len(urls) > len(images):
            message += tr('（{skipped}件スキップ）', skipped=len(urls) - len(images))
        self.panel.show_feedback(message)

    def add_history(self, image):
        if self.limit and not any(im is image for _, im in self.history):
            self.prepend_images([image])

    def prepend_images(self, images):
        stamp = datetime.now().strftime('%H:%M:%S')
        added = [(stamp, im) for im in images]
        live = {id(entry) for entry in self.history}
        live.update(id(entry) for _, entry, _ in self.deleted)
        self.capture_order = [id(entry) for entry in added] + [key for key in self.capture_order if key in live]
        self.history[:0] = added
        self.trim_history()
        # New images take priority. Never evict a live image to undo a deletion.
        if self.deleted:
            slots = self.limit - len(self.history)
            self.deleted = [(row + len(images), entry, draft)
                            for row, entry, draft in self.deleted[-slots:]] if slots else []
            self.panel.set_restore_available(bool(self.deleted), immediate=False)
        self.update_panel()

    def save(self, images, mode='one'):
        gif = mode == 'gif'
        formats = 'GIF (*.gif)' if gif else 'PNG (*.png);;JPEG (*.jpg)'
        title = tr('連番の先頭名を指定（_001 から）') if mode == 'batch' else tr('画像を保存')
        parent = self.panel if self.panel.isVisible() else None
        name = datetime.now().strftime('NiceShot_%Y%m%d_%H%M%S') if mode != 'batch' else 'NiceShot'
        pictures = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
        folder = getattr(self, 'save_folder', None) or (Path(pictures) if pictures else Path.home())
        dialog = QFileDialog(parent, title, str(folder if folder.is_dir() else Path.home()), formats)
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.setDefaultSuffix('gif' if gif else 'png')
        if not gif:
            dialog.filterSelected.connect(lambda f: dialog.setDefaultSuffix('jpg' if 'jpg' in f else 'png'))
        dialog.selectFile(name)
        try:
            if not dialog.exec() or not dialog.selectedFiles():
                return
            path = Path(dialog.selectedFiles()[0])
        finally:
            dialog.deleteLater()
        ext = path.suffix.lower()
        if ext not in (('.gif',) if gif else ('.png', '.jpg', '.jpeg')):
            QMessageBox.warning(None, 'NiceShot', tr('選択した形式の拡張子を指定してください。'))
            return
        try:
            if mode == 'batch':
                batch(images, path)
            else:
                with path.open('wb') as stream:
                    if gif:
                        animation(images, stream)
                    else:
                        encode(images[0], stream, ext[1:])
        except Exception as error:
            QMessageBox.warning(parent, tr('保存できません'), str(error))
            return
        self.save_folder = path.parent
        if parent:
            destination = path.parent if mode == 'batch' else path
            self.panel.show_saved(destination)


def main(clip_event=None, *, open_event=None, capture_requested=False):
    app = QApplication(sys.argv)
    app.setApplicationName('NiceShot')
    app.setWindowIcon(icon())
    app.setQuitOnLastWindowClosed(False)
    set_language(QSettings('NiceShot', 'NiceShot').value('language', 'system'))
    service = NiceShot(app)
    if clip_event:
        clip_event.listen(app, lambda: service.requested.emit(0))
    if open_event:
        open_event.listen(app, service.reopen_requested.emit)
    if MAC:
        QTimer.singleShot(0, service.install_reopen)
    if not capture_requested and not {'--startup', '--smoke-test'}.intersection(sys.argv):
        service.reopen()
    sys.exit(app.exec())

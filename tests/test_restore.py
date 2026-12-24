import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QImage, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from niceshot.main import NiceShot

app = QApplication.instance() or QApplication([])


class RestoreTests(unittest.TestCase):
    def setUp(self):
        keys = patch('niceshot.main.Hotkeys', **{'return_value.failed': []})
        clipboard = patch('niceshot.main.QApplication.clipboard')
        keys.start()
        self.clipboard = clipboard.start().return_value
        self.addCleanup(keys.stop)
        self.addCleanup(clipboard.stop)
        self.service = NiceShot(app)
        self.service.limit = 10
        self.panel = self.service.panel
        self.addCleanup(self.service.tray.hide)
        self.addCleanup(self.panel.close)

    def add(self):
        image = QImage(400, 200, QImage.Format_ARGB32)
        image.fill(Qt.white)
        self.service.copy(image)
        return image

    @patch('niceshot.ui.panel.QDrag')
    def test_drag_edited_history_row(self, factory):
        p = self.panel
        original = self.add()
        edited = original.copy()
        edited.fill(Qt.red)
        p.canvas.commit(edited, ())
        self.add()
        p.show()
        QTest.qWait(60)
        drag = factory.return_value
        drag.exec.return_value = Qt.CopyAction
        view = p.items.viewport()
        pos = p.items.visualItemRect(p.items.item(1)).center()
        with patch('niceshot.ui.panel.QTimer.singleShot') as timer:
            QTest.mousePress(view, Qt.LeftButton, pos=pos)
            QTest.mouseMove(view, pos + QPoint(app.startDragDistance() + 10, 0))
            QTest.mouseRelease(view, Qt.LeftButton, pos=pos)
        drag.exec.assert_called_once_with(Qt.CopyAction)
        mime = drag.setMimeData.call_args.args[0]
        path = Path(mime.urls()[0].toLocalFile())
        self.assertEqual(path.suffix, '.png')
        self.assertEqual(QImage(str(path)).pixelColor(0, 0), Qt.red)
        self.assertEqual(mime.imageData(), edited)
        self.assertEqual(len(self.service.history), 2)
        self.assertIs(p.current, original)
        self.assertEqual(self.clipboard.setImage.call_count, 2)
        timer.call_args.args[1]()
        self.assertFalse(path.exists())

    @patch('niceshot.ui.panel.QDrag')
    def test_cancel_drag_removes_temporary_file(self, factory):
        self.add()
        drag = factory.return_value
        drag.exec.return_value = Qt.IgnoreAction
        self.panel.items.startDrag(Qt.CopyAction)
        mime = drag.setMimeData.call_args.args[0]
        self.assertFalse(Path(mime.urls()[0].toLocalFile()).exists())
        self.assertEqual(len(self.service.history), 1)

    def test_paste_from_empty_history_and_repeat(self):
        p = self.panel
        mime = QMimeData()
        image = QImage(300, 200, QImage.Format_ARGB32)
        image.fill(Qt.red)
        image.setDevicePixelRatio(2)
        mime.setUrls([QUrl("https://example.org/image.png")])
        mime.setImageData(image)
        self.clipboard.mimeData.return_value = mime
        p.refresh([], 10)
        p.show()
        p.activateWindow()
        QTest.qWait(60)
        QTest.keySequence(p, QKeySequence(QKeySequence.Paste))
        first = p.current
        self.assertEqual(first.size(), image.size())
        self.assertEqual(first.devicePixelRatio(), 1)
        self.assertEqual(image.devicePixelRatio(), 2)
        p.paste.click()
        self.assertEqual(len(self.service.history), 2)
        self.assertNotEqual(first.cacheKey(), p.current.cacheKey())
        self.assertEqual(first, p.canvas.image)
        self.clipboard.setImage.assert_not_called()

    def test_drop_files_in_order_with_limit(self):
        p = self.panel
        self.service.limit = 2
        self.add()
        with TemporaryDirectory() as folder:
            urls = []
            for name, width in [('bad.png', 0), ('画像.png', 140), ('test.jpg', 180), ('last.png', 220)]:
                path = Path(folder) / name
                if width:
                    image = QImage(width, 100, QImage.Format_RGB32)
                    image.fill(Qt.blue)
                    self.assertTrue(image.save(str(path)))
                else:
                    path.write_bytes(b'bad')
                urls.append(QUrl.fromLocalFile(str(path)))
            mime = QMimeData()
            mime.setUrls(urls)
            args = (QPoint(10, 10), Qt.CopyAction | Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
            enter = QDragEnterEvent(*args)
            p.dragEnterEvent(enter)
            self.assertTrue(enter.isAccepted())
            drop = QDropEvent(*args)
            p.dropEvent(drop)
            self.assertEqual(drop.dropAction(), Qt.CopyAction)
            self.assertTrue(all(Path(u.toLocalFile()).exists() for u in urls))
        self.assertEqual([im.width() for _, im in self.service.history], [140, 180])
        self.assertEqual(p.current.width(), 140)
        self.clipboard.setImage.assert_called_once()

    def test_invalid_paste_and_disabled_history(self):
        mime = QMimeData()
        mime.setText('hello')
        self.clipboard.mimeData.return_value = mime
        self.panel.paste.click()
        self.assertFalse(self.service.history)
        self.service.limit = 0
        mime.setImageData(QImage(10, 10, QImage.Format_RGB32))
        self.panel.paste.click()
        self.assertFalse(self.service.history)
        self.assertIn('設定', self.panel.saved.text())

    def test_restore_last_with_edits(self):
        original = self.add()
        p = self.panel
        p.show()
        p.activateWindow()
        QTest.qWait(60)
        p.set_mode('rectangle')
        c = p.canvas
        pos = c.target().center()
        QTest.mousePress(c, Qt.LeftButton, pos=pos)
        QTest.mouseRelease(c, Qt.LeftButton, pos=pos + QPoint(120, 60))
        edited = c.image
        self.assertNotEqual(edited, original)
        p.delete.click()
        self.assertTrue(p.empty.isVisible())
        self.assertTrue(p.restore_deleted.isVisible())
        QTest.keySequence(p, QKeySequence(QKeySequence.Undo))
        self.assertEqual(self.service.history[0][1], original)
        self.assertEqual(p.canvas.image, edited)
        self.assertEqual(c.marks[0].kind, 'rectangle')
        self.assertTrue(p.restore_deleted.isHidden())
        p.back.click()
        self.assertEqual(c.image, original)
        p.forward.click()
        self.assertEqual(c.image, edited)

    def test_reorder_export_and_reset(self):
        from unittest.mock import Mock
        from PIL import Image, ImageSequence
        s, p = self.service, self.panel
        a = self.add()
        b = a.copy()
        b.fill(Qt.blue)
        s.add_history(b)
        c = self.add()
        edited = c.copy()
        edited.fill(Qt.red)
        p.canvas.commit(edited, ())
        p.show()
        app.processEvents()
        view = p.items
        event = Mock()
        event.source.return_value = view
        event.position.return_value.toPoint.return_value = view.visualItemRect(view.item(2)).bottomLeft()
        view.dragEnterEvent(event)
        view.dragMoveEvent(event)
        self.assertTrue(view.indicator.isVisible())
        view.dropEvent(event)
        self.assertTrue(view.indicator.isHidden())
        self.assertIs(p.current, c)
        self.assertIs(p.canvas.image, edited)
        self.assertTrue(view.item(2).text().startswith('#01'))
        self.assertTrue(p.reset_order.isVisible())
        with TemporaryDirectory() as folder, patch('niceshot.main.QFileDialog') as dialog:
            expected = [(255, 0, 0), (255, 255, 255), (0, 0, 255)]
            root = Path(folder)
            for mode, filename in [('batch', 'steps.png'), ('gif', 'steps.gif')]:
                dialog.return_value.selectedFiles.return_value = [str(root / filename)]
                p.output_all(mode)
            pixels = []
            for path in sorted(root.glob('steps_*.png')):
                with Image.open(path) as image:
                    pixels.append(image.convert('RGB').getpixel((0, 0)))
            self.assertEqual(pixels, expected)
            with Image.open(root / 'steps.gif') as gif:
                self.assertEqual([f.convert('RGB').getpixel((0, 0))
                                  for f in ImageSequence.Iterator(gif)], expected)
        d = self.add()
        self.assertIs(s.history[0][1], d)
        view.setCurrentRow(3)
        p.reset_order.click()
        self.assertTrue(p.reset_order.isHidden())
        self.assertIs(p.current, c)
        self.assertEqual(view.currentRow(), 1)
        self.assertEqual(list(map(id, s.ordered())), list(map(id, (a, b, edited, d))))
        p.canvas.undo()
        self.assertIs(p.canvas.image, c)

    def test_reorder_delete_restore_and_reset(self):
        s = self.service
        a, b, c, d = self.add(), self.add(), self.add(), self.add()
        s.move_image(3, 0)
        s.remove_image(0)
        s.restore_image()
        self.assertIs(s.history[0][1], a)
        s.move_image(3, 1)
        s.remove_image(0)
        s.reset_order()
        s.restore_image()
        self.assertEqual(list(map(id, s.ordered())), list(map(id, (a, b, c, d))))

    def test_reorder_keeps_age_for_eviction(self):
        s = self.service
        s.limit = 3
        a, b, c = self.add(), self.add(), self.add()
        s.move_image(2, 0)
        d = self.add()
        self.assertEqual(list(map(id, s.ordered())), list(map(id, (b, c, d))))
        self.assertTrue(self.panel.reset_order.isHidden())

    def test_multiple_and_clear(self):
        s = self.service
        a, b, c = self.add(), self.add(), self.add()
        s.remove_image(1)
        s.remove_image(0)
        self.panel.restore_deleted.click()
        self.panel.restore_deleted.click()
        self.assertEqual([im.cacheKey() for _, im in s.history],
                         [im.cacheKey() for im in (c, b, a)])
        s.remove_image(0)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            s.clear()
        self.assertFalse(s.deleted)
        self.assertTrue(self.panel.restore_deleted.isHidden())

    def test_new_capture_takes_priority(self):
        s = self.service
        s.limit = 2
        a = self.add()
        s.remove_image(0)
        b = self.add()
        s.restore_image()
        self.assertIs(s.history[1][1], a)
        self.assertIs(s.history[0][1], b)
        s.remove_image(1)
        c = self.add()
        self.assertFalse(s.deleted)
        self.assertIs(s.history[0][1], c)

    def test_duplicate_inactive_row_and_edit_independently(self):
        p = self.panel
        source = self.add()
        p.show()
        app.processEvents()
        p.set_mode('number')
        c = p.canvas
        QTest.mouseClick(c, Qt.LeftButton, pos=c.target().center())
        edited = c.image
        self.assertEqual(len(c.marks), 1)
        other = self.add()
        app.processEvents()
        self.clipboard.reset_mock()
        controls = p.items.itemWidget(p.items.item(1))
        button = controls.findChild(QPushButton)
        QTest.mouseClick(button, Qt.LeftButton)
        app.processEvents()
        clone = p.current
        self.assertEqual(len(self.service.history), 3)
        self.assertEqual(p.items.currentRow(), 0)
        self.assertIs(self.service.history[1][1], other)
        self.assertIs(self.service.history[2][1], source)
        self.assertNotEqual(clone.cacheKey(), source.cacheKey())
        self.assertEqual(c.image, edited)
        self.assertEqual(len(c.marks), 1)
        self.assertIn('複製', p.saved.text())
        self.clipboard.setImage.assert_not_called()
        c.undo()
        self.assertIs(c.image, clone)
        self.assertFalse(p.reset.isEnabled())
        self.assertEqual(p.result(source), edited)
        QTest.mouseClick(p.items.itemWidget(p.items.item(2)), Qt.LeftButton, pos=QPoint(20, 25))
        self.assertIs(p.current, source)
        self.assertTrue(p.back.isEnabled())
        c.undo()
        self.assertIs(c.image, source)
        p.items.setCurrentRow(0)
        c.redo()
        self.assertEqual(c.image, edited)
        self.assertIs(p.result(source), source)
        p.actions[0].click()
        self.clipboard.setImage.assert_called_once_with(edited)
        self.assertIn('クリップボードにコピー', p.saved.text())
        self.assertEqual(len(self.service.history), 3)

    def test_duplicate_at_limit_keeps_source(self):
        self.service.limit = 1
        source = self.add()
        self.clipboard.reset_mock()
        with patch.object(QMessageBox, 'information') as notice:
            self.service.duplicate_image(0)
            notice.assert_called_once()
        self.assertIs(self.panel.current, source)
        self.clipboard.setImage.assert_not_called()

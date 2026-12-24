import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from niceshot.ui.canvas import Canvas
from niceshot.ui.panel import Panel

app = QApplication.instance() or QApplication([])


class AnnotationTests(unittest.TestCase):
    def test_badge_optical_correction_is_bounded(self):
        from niceshot.ui.annotations import badge_digits
        for number in (1, 2, 3, 8, 10, 123):
            for size in (16, 40, 102, 240):
                path, scale = badge_digits(number, size)
                bounds = path.boundingRect()
                self.assertAlmostEqual(bounds.center().y(), 0)
                self.assertLessEqual(abs(bounds.center().x()), .055 * bounds.height() + .001)
                self.assertLessEqual(bounds.width() * scale, .76 * size + .001)

    def test_inline_text_preview_and_font_preferences(self):
        from tempfile import TemporaryDirectory
        from PySide6.QtCore import QSettings
        from PySide6.QtGui import QFontDatabase, QInputMethodEvent
        with TemporaryDirectory() as folder:
            prefs = QSettings(folder + '/fonts.ini', QSettings.IniFormat)
            panel = Panel(prefs)
            panel.refresh([('now', self.original)], 10)
            panel.show()
            panel.set_mode('text')
            app.processEvents()
            c = panel.canvas
            point = c.target().topLeft() + QPoint(30, 25)
            QTest.mouseClick(c, Qt.LeftButton, pos=point)
            self.assertIs(c.caption.parentWidget(), c)
            self.assertTrue(c.caption.isVisible())
            QTest.keyClicks(c.caption, 'A')
            panel.size_box.setValue(240)
            self.assertEqual(c.caption.font().pixelSize(), round(240*c.target().width()/400))
            self.assertGreater(c.caption.font().pixelSize(), 64)
            app.sendEvent(c.caption, QInputMethodEvent('あ', []))
            self.assertEqual(c.text_preview()[0].content, 'Aあ')
            app.sendEvent(c.caption, QInputMethodEvent('', []))
            panel.bold.click()
            panel.outlined.click()
            families = QFontDatabase.families()
            if len(families) > 1:
                panel.font_box.setCurrentIndex(1 if panel.font_box.currentIndex() != 1 else 0)
                font = panel.font_box.currentFont().family()
                self.assertEqual(c.text_preview()[0].family, font)
                self.assertEqual(Panel(prefs).canvas.text_style['family'], font)
            preview = c.text_preview()
            self.assertFalse(preview[0].bold or preview[0].outlined)
            self.assertFalse(c.marks)
            c.grab()
            QTest.keyClick(c.caption, Qt.Key_Return)
            self.assertEqual(c.marks, preview)
            c.select_mark(0)
            panel.size_box.setValue(56)
            self.assertEqual(c.active_mark.family, preview[0].family)
            self.assertFalse(c.active_mark.outlined)
            c.begin_text(point, 0)
            c.caption.setText('cancel')
            QTest.keyClick(c.caption, Qt.Key_Escape)
            self.assertEqual(c.active_mark.content, 'A')
            panel.set_mode('arrow')
            self.assertTrue(panel.text_bar.isHidden())
            panel.close()

    def setUp(self):
        self.original = QImage(400, 200, QImage.Format_ARGB32)
        self.original.fill(Qt.white)
        self.canvas = Canvas(self.original)
        self.canvas.resize(400, 200)

    def drag(self, start, end):
        QTest.mousePress(self.canvas, Qt.LeftButton, pos=QPoint(*start))
        QTest.mouseMove(self.canvas, QPoint(*end))
        QTest.mouseRelease(self.canvas, Qt.LeftButton, pos=QPoint(*end))

    def test_pen_stroke_is_independent_and_hit_follows_path(self):
        c = self.canvas
        c.mode = 'pen'
        QTest.mousePress(c, Qt.LeftButton, pos=QPoint(30, 30))
        QTest.mouseMove(c, QPoint(130, 30))
        QTest.mouseRelease(c, Qt.LeftButton, pos=QPoint(130, 130))
        self.assertIs(c.base, self.original)
        self.assertEqual(len(c.marks), 1)
        self.assertIsNone(c.hit(QPoint(100, 60)))
        self.assertEqual(c.hit(QPoint(80, 30)), 0)
        self.drag((80, 30), (100, 50))
        self.assertEqual(c.image.pixelColor(80, 30), Qt.white)
        c.edit_mark(size=14)
        c.edit_mark(color=QColor('blue'))
        self.assertEqual(c.image.pixelColor(100, 55), Qt.blue)
        c.transform_stroke()
        self.assertEqual(len(c.marks), 2)
        c.transform_stroke(1.25)
        self.assertEqual(c.active_mark.shape.boundingRect().width(), 125)
        self.assertEqual(c.marks[0].shape.boundingRect().width(), 100)
        c.delete_mark()
        self.assertEqual(len(c.marks), 1)
        c.undo()
        self.assertEqual(len(c.marks), 2)
        c.redo()
        self.assertEqual(len(c.marks), 1)

    def test_pen_dot_overdraw_and_crop(self):
        from PySide6.QtCore import QRect
        c = self.canvas
        c.mode = 'pen'
        self.click(40, 40)
        self.assertEqual(c.image.pixelColor(40, 40), c.color)
        self.assertEqual(c.hit(QPoint(40, 40)), 0)
        QTest.mousePress(c, Qt.LeftButton, Qt.ShiftModifier, QPoint(40, 40))
        QTest.mouseRelease(c, Qt.LeftButton, Qt.ShiftModifier, QPoint(150, 40))
        self.assertEqual(len(c.marks), 2)
        c.cut(QRect(20, 20, 150, 60))
        self.assertEqual(len(c.marks), 2)
        self.assertEqual(c.image.pixelColor(90, 20), c.color)
        c.select_mark(1)
        c.delete_mark()
        self.assertEqual(c.image.pixelColor(90, 20), Qt.white)
        self.assertEqual(c.image.pixelColor(20, 20), c.color)

    def click(self, x, y):
        QTest.mouseClick(self.canvas, Qt.LeftButton, pos=QPoint(x, y))

    def test_snap_only_on_move_and_bypass(self):
        c = self.canvas
        c.mode = 'rectangle'
        self.drag((40, 30), (100, 70))
        self.drag((144, 34), (204, 74))
        self.assertEqual(c.marks[1].bounds().top(), 34)
        QTest.mousePress(c, Qt.LeftButton, pos=QPoint(144, 50))
        QTest.mouseMove(c, QPoint(155, 49))
        self.assertEqual(c.preview()[1].bounds().top(), 30)
        self.assertEqual(len(c.snap_guides), 1)
        c.grab()
        QTest.mouseRelease(c, Qt.LeftButton, pos=QPoint(155, 49))
        self.assertEqual(c.marks[1].bounds().top(), 30)
        self.assertFalse(c.snap_guides)
        self.assertEqual(c.image.pixelColor(125, 30), Qt.white)
        c.undo()
        QTest.mousePress(c, Qt.LeftButton, Qt.AltModifier, QPoint(144, 50))
        QTest.mouseRelease(c, Qt.LeftButton, Qt.AltModifier, QPoint(155, 49))
        self.assertEqual(c.marks[1].bounds().top(), 33)

    def test_snap_distance_is_in_screen_pixels(self):
        from niceshot.ui.annotations import Mark, snap_move
        rect = self.original.rect()
        def badge(x, y, size):
            return Mark.badge(QPoint(x, y), 1, size, QColor('red'))
        moving = badge(100, 50, 24)
        other = badge(103, 130, 40)
        result, guides = snap_move(moving, [other], rect, 1)
        self.assertEqual(result.bounds().center().x(), 103)
        self.assertEqual(len(guides), 1)
        self.assertEqual(snap_move(moving, [other], rect, 2), (moving, []))
        self.assertEqual(snap_move(moving, [badge(360, 52, 24)], rect, 1), (moving, []))

    def test_number_gap_and_copy_paste(self):
        p = Panel()
        self.addCleanup(p.close)
        p.refresh([('A', self.original), ('B', self.original.copy())], 10)
        p.show()
        p.activateWindow()
        QTest.qWait(50)
        c = self.canvas = p.canvas
        p.set_mode('number')
        for x in (70, 210, 350, 490):
            self.click(x, c.target().center().y())
        c.select_mark(1)
        c.delete_mark()
        self.assertEqual(c.badge_at(c.target().center()).number, 2)
        self.click(620, c.target().center().y())
        self.assertEqual([m.number for m in c.marks], [1, 3, 4, 2])
        c.select_mark(3)
        c.delete_mark()
        c.select_mark(0)
        c.setFocus()
        QTest.keySequence(c, QKeySequence(QKeySequence.Copy))
        QTest.keySequence(c, QKeySequence(QKeySequence.Paste))
        self.assertEqual([m.number for m in c.marks], [1, 3, 4, 2])
        self.assertEqual(c.active, 3)
        self.assertFalse(c.active_mark.bounds().intersects(c.marks[0].bounds()))
        c.edit_mark(color=QColor('blue'))
        self.assertNotEqual(c.marks[0].color, c.active_mark.color)
        c.undo()
        c.undo()
        self.assertEqual(c.next_number(), 2)
        p.items.setCurrentRow(1)
        p.paste_shortcut()
        self.assertEqual(c.active_mark.number, 1)
        self.assertEqual(len(p.history), 2)
        p.clear_mark_copy()
        self.assertIsNone(p.copied_mark)

    def test_copy_stroke_and_whole_image_shortcuts(self):
        panel = Panel()
        self.addCleanup(panel.close)
        panel.refresh([('image', self.original)], 10)
        panel.set_mode('pen')
        c = self.canvas = panel.canvas
        c.resize(400, 200)
        self.drag((30, 30), (90, 60))
        c.select_mark(0)
        copies = []
        panel.copy_image.connect(copies.append)
        panel.copy_shortcut()
        self.assertFalse(copies)
        c.edit_mark(size=20)
        panel.paste_shortcut()
        self.assertEqual(len(c.marks), 2)
        self.assertEqual(c.active_mark.size, 5)
        self.assertEqual(c.marks[0].size, 20)
        panel.actions[0].click()
        c.select_mark(None)
        panel.copy_shortcut()
        self.assertEqual(copies, [c.image, c.image])

    def test_arrow_and_badges(self):
        c = self.canvas
        c.mode = 'arrow'
        self.click(80, 80)
        self.assertFalse(c.undo_stack)
        self.drag((40, 50), (180, 50))
        red = c.color
        c.color = QColor('blue')
        c.mode = 'number'
        self.drag((90, 50), (90, 100))
        self.assertEqual(c.image.pixelColor(90, 50), QColor('white'))
        self.assertEqual(c.image.pixelColor(90, 100), red)
        self.click(240, 100)
        self.click(300, 100)
        self.drag((240, 100), (240, 150))
        self.assertEqual([m.number for m in c.marks], [0, 1, 2])
        self.assertEqual(c.image.pixelColor(252, 150), QColor('blue'))
        moved = c.image
        c.undo()
        self.assertEqual(c.image.pixelColor(252, 100), QColor('blue'))
        c.redo()
        self.assertEqual(c.image, moved)
        c.undo()
        c.undo()
        self.click(350, 100)
        self.assertEqual(c.marks[-1].number, 2)
        self.assertFalse(c.redo_stack)
        self.assertIs(c.base, self.original)

    def test_copy_move_switch_reset(self):
        p = Panel()
        p.refresh([('A', self.original), ('B', self.original.copy())], 10)
        c = self.canvas = p.canvas
        c.resize(400, 200)
        p.set_mode('text')
        self.click(30, 30)
        c.caption.setText('ABC')
        copies = []
        p.copy_image.connect(copies.append)
        p.actions[0].click()
        self.assertNotEqual(copies[0], self.original)
        p.items.setCurrentRow(1)
        self.assertFalse(c.marks)
        p.set_mode('number')
        self.click(110, 80)
        self.assertEqual(c.marks[0].number, 1)
        p.items.setCurrentRow(0)
        self.drag((40, 40), (190, 120))
        self.assertEqual(c.image.copy(0, 0, 140, 80), self.original.copy(0, 0, 140, 80))
        self.assertNotEqual(c.image, copies[0])
        self.assertEqual(p.result(self.original), c.image)
        p.reset.click()
        self.assertEqual(c.image, self.original)
        self.assertFalse(c.marks)
        p.back.click()
        self.assertEqual(c.marks[0].kind, 'text')
        p.back.click()
        self.assertEqual(c.image, copies[0])
        p.close()

    def test_crop_preserves_visible_marks_and_undo(self):
        c = self.canvas
        c.mode = 'number'
        self.click(70, 70)
        self.click(340, 100)
        before = c.image
        c.mode = 'crop'
        c.resize(432, 232)
        self.drag((36, 36), (236, 136))
        self.assertEqual(len(c.marks), 1)
        self.assertEqual(c.marks[0].shape.boundingRect().center().toPoint(), QPoint(50, 50))
        self.assertEqual(c.image, before.copy(20, 20, 201, 101))
        c.undo()
        self.assertEqual(len(c.marks), 2)
        self.assertEqual(c.image, before)

    def test_selection_tools_and_delete(self):
        panel = Panel()
        panel.refresh([('A', self.original)], 10)
        panel.show()
        panel.activateWindow()
        QTest.qWait(50)
        self.addCleanup(panel.close)
        removed = []
        panel.remove_image.connect(removed.append)
        c = self.canvas = panel.canvas
        panel.set_mode('number')
        point = c.target().center()
        for offset in (0, 180):
            self.click(point.x()+offset, point.y())
        image = c.image
        self.click(point.x(), point.y())
        self.assertEqual(c.active, 0)
        self.assertIs(c.image, image)
        panel.set_color(QColor('blue'))
        panel.slider.setValue(54)
        self.assertEqual(c.marks[0].size, 54)
        self.assertEqual(c.marks[0].color, QColor('blue'))
        self.assertEqual(c.marks[1].size, 40)
        self.assertEqual(c.marks[1].color, c.color)
        c.setFocus()
        QTest.keyClick(c, Qt.Key_Delete)
        self.assertEqual([m.number for m in c.marks], [2])
        QTest.keyClick(c, Qt.Key_Backspace)
        self.assertFalse(removed)
        c.undo()
        self.assertEqual(c.marks[0].size, 54)
        self.assertEqual(panel.size_box.value(), 40)
        self.click(point.x(), point.y())
        QTest.keyClick(c, Qt.Key_Escape)
        self.assertIsNone(c.active)
        self.assertFalse(removed)

    def test_text_reedit_and_cancel(self):
        c = self.canvas
        c.mode = 'text'
        self.click(20, 20)
        c.caption.setText('ABC')
        c.finish_text()
        c.mode = 'arrow'
        for key in (Qt.Key_Escape, Qt.Key_Return):
            QTest.mouseDClick(c, Qt.LeftButton, pos=QPoint(30, 30))
            self.assertEqual(c.caption.selectedText(), 'ABC')
            c.caption.setText('変更')
            QTest.keyClick(c.caption, key)
            self.assertEqual(len(c.marks), 1)
        self.assertEqual(c.marks[0].content, '変更')
        c.edit_mark(size=48)
        self.assertEqual(c.active_mark.content, '変更')
        c.undo()
        c.undo()
        self.assertEqual(c.marks[0].content, 'ABC')

    def test_arrow_style_after_move(self):
        c = self.canvas
        c.mode = 'arrow'
        self.drag((30, 20), (180, 20))
        self.drag((70, 20), (70, 110))
        c.edit_mark(size=12)
        c.edit_mark(color=QColor('blue'))
        self.assertEqual(c.image.pixelColor(70, 114), QColor('blue'))
        self.assertEqual(c.active_mark.endpoints[1].toPoint(), QPoint(180, 110))
        c.delete_mark()
        self.assertEqual(c.image, self.original)
        c.undo()
        self.assertEqual(c.marks[0].size, 12)

    def test_preview_is_not_exported(self):
        c = self.canvas
        c.mode = 'number'
        self.click(40, 50)
        self.click(40, 50)
        output = c.image.copy()
        c.hover = QPoint(150, 50)
        self.assertEqual(c.badge_at(c.hover).number, 2)
        shown = c.grab().toImage()
        shown.setDevicePixelRatio(1)
        shown = shown.scaled(400, 200)
        self.assertNotEqual(shown.pixelColor(161, 50), output.pixelColor(161, 50))
        self.assertEqual(c.image, output)
        self.assertEqual(len(c.undo_stack), 1)

    def test_spotlight_union_and_edits(self):
        c = self.canvas
        c.mode = 'spotlight'
        self.drag((20, 20), (160, 110))
        single = c.image
        self.drag((250, 175), (100, 70))
        self.assertEqual(len(c.marks), 2)
        for x, y in [(50, 40), (125, 90), (185, 150)]:
            self.assertEqual(c.image.pixelColor(x, y), QColor('white'))
        self.assertLess(c.image.pixelColor(300, 10).red(), 200)
        self.assertEqual(c.image.pixelColor(300, 10), single.pixelColor(300, 10))
        self.drag((250, 125), (300, 125))
        self.assertEqual(c.image.pixelColor(275, 120), QColor('white'))
        c.delete_mark()
        self.assertEqual(c.image, single)
        c.undo()
        c.mode = 'number'
        self.click(20, 45)
        self.assertEqual(c.marks[-1].number, 1)
        self.assertEqual(c.image.pixelColor(9, 45), c.color)
        self.assertEqual(c.base, self.original)

    def test_rectangle_style_and_outline(self):
        c = self.canvas
        c.base = c.image = QImage(self.original)
        c.base.fill(Qt.black)
        c.mode = 'rectangle'
        self.drag((200, 120), (40, 40))
        self.assertEqual(c.image.pixelColor(120, 40), c.color)
        self.assertEqual(c.image.pixelColor(120, 75), QColor('black'))
        self.assertGreater(c.image.pixelColor(120, 43).green(), 100)
        self.drag((120, 40), (120, 60))
        c.edit_mark(size=12)
        c.edit_mark(color=QColor('blue'))
        self.assertEqual(c.image.pixelColor(120, 64), QColor('blue'))
        self.assertEqual(c.image.pixelColor(120, 40), QColor('black'))
        c.delete_mark()
        self.assertIs(c.image, c.base)
        c.undo()
        self.assertEqual(c.marks[0].kind, 'rectangle')

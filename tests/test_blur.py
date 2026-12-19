import unittest

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from niceshot.ui.panel import Panel

app = QApplication.instance() or QApplication([])


class BlurWheelTests(unittest.TestCase):
    def setUp(self):
        self.panel = Panel()
        self.addCleanup(self.panel.close)
        self.image = QImage(400, 200, QImage.Format_ARGB32)
        self.image.fill(Qt.white)
        with QPainter(self.image) as painter:
            painter.fillRect(0, 0, 200, 200, QColor('black'))
        self.panel.refresh([('A', self.image), ('B', self.image.copy())], 10)
        self.canvas = self.panel.canvas
        self.canvas.resize(400, 200)

    def wheel(self, angle=120, pixels=0):
        pos = QPointF(200, 100)
        event = QWheelEvent(pos, pos, QPoint(0, pixels), QPoint(0, angle),
                            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        QApplication.sendEvent(self.canvas, event)
        self.assertEqual(self.panel.slider.value(), self.panel.size_box.value())

    def drag(self, start, end):
        QTest.mousePress(self.canvas, Qt.LeftButton, pos=QPoint(*start))
        QTest.mouseMove(self.canvas, QPoint(*end))
        QTest.mouseRelease(self.canvas, Qt.LeftButton, pos=QPoint(*end))

    def test_wheel_steps_and_limits(self):
        p = self.panel
        c = self.canvas
        for mode, field, step in [('pen', 'thickness', 1), ('arrow', 'thickness', 1),
                                  ('text', 'text_size', 2), ('number', 'number_size', 2),
                                  ('rectangle', 'thickness', 1), ('blur', 'blur_radius', 1)]:
            p.set_mode(mode)
            p.size_box.setValue(32)
            start = getattr(c, field)
            self.wheel(60)
            self.assertEqual(getattr(c, field), start)
            self.wheel(60)
            self.assertEqual(getattr(c, field), start + step)
            self.wheel(0, -24)
            self.assertEqual(getattr(c, field), start)
            self.wheel(-120000)
            self.assertEqual(getattr(c, field), p.size_box.minimum())
            self.wheel(120000)
            self.assertEqual(getattr(c, field), p.size_box.maximum())
        p.set_mode('crop')
        self.wheel(-120)
        self.assertEqual(c.thickness, 60)
        self.assertFalse(c.undo_stack)

    def test_wheel_while_typing(self):
        self.panel.set_mode('text')
        c = self.canvas
        QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(40, 40))
        c.caption.setText('Hello')
        self.wheel(120, 8)
        c.finish_text()
        self.assertEqual(c.marks[0].size, 34)
        self.assertEqual(c.marks[0].content, 'Hello')

    def test_selected_size_and_single_undo(self):
        self.panel.set_mode('number')
        c = self.canvas
        for _ in range(2):
            QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(150, 80))
        self.wheel()
        self.wheel()
        self.assertEqual(c.active_mark.size, 44)
        self.assertEqual(c.number_size, 40)
        c.undo()
        self.assertEqual(c.marks[0].size, 40)
        c.redo()
        self.assertEqual(c.marks[0].size, 44)

    def test_blur_output_move_and_delete(self):
        p = self.panel
        c = self.canvas
        p.set_mode('blur')
        self.drag((260, 150), (140, 50))
        self.assertEqual(c.active_mark.kind, 'blur')
        self.assertTrue(p.swatch.isHidden())
        self.assertGreater(c.image.pixelColor(196, 90).red(), 0)
        self.assertLess(c.image.pixelColor(204, 90).red(), 255)
        self.assertEqual(c.image.pixelColor(196, 49), QColor('black'))
        self.assertEqual(c.base, self.image)
        self.wheel(240)
        self.assertEqual(c.active_mark.size, 14)
        copies = []
        p.copy_image.connect(copies.append)
        p.actions[0].click()
        p.items.setCurrentRow(1)
        p.items.setCurrentRow(0)
        self.assertEqual(c.image, copies[0])
        self.drag((200, 100), (280, 100))
        self.assertEqual(c.image.pixelColor(196, 90), QColor('black'))
        c.undo()
        self.assertEqual(c.image, copies[0])
        QTest.mouseClick(c, Qt.LeftButton, pos=QPoint(190, 90))
        c.delete_mark()
        self.assertEqual(c.image, self.image)

    def test_overlapping_blurs_keep_stronger_effect(self):
        c = self.canvas
        self.panel.set_mode('blur')
        self.drag((120, 50), (275, 140))
        strong = c.image.pixelColor(194, 90).red()
        c.select_mark(None)
        self.panel.size_box.setValue(1)
        self.drag((110, 30), (290, 130))
        self.assertEqual(len(c.marks), 2)
        self.assertEqual(c.image.pixelColor(194, 90).red(), strong)

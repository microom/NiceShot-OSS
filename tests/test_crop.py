import unittest

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from niceshot.ui import crop
from niceshot.ui.canvas import Canvas
from niceshot.ui.panel import Panel

app = QApplication.instance() or QApplication([])


class CropTests(unittest.TestCase):
    def setUp(self):
        self.image = QImage(800, 400, QImage.Format_ARGB32)
        self.image.fill(Qt.white)
        self.c = Canvas(self.image)
        self.c.resize(432, 232)

    def grip(self, name, dx=0, dy=0):
        pos = crop.handles(self.c.crop_rect())[name]
        QTest.mousePress(self.c, Qt.LeftButton, pos=pos)
        QTest.mouseRelease(self.c, Qt.LeftButton, pos=pos + QPoint(dx, dy))

    def test_multiple_edges_one_undo(self):
        c = self.c
        self.assertEqual(c.target(), QRect(16, 16, 400, 200))
        self.grip('lt', 5, 4)
        QTest.keyClick(c, Qt.Key_Right)
        QTest.keyClick(c, Qt.Key_Down, Qt.ShiftModifier)
        self.grip('r', -2)
        QTest.keyClick(c, Qt.Key_Left)
        self.assertEqual(c.crop_area, QRect(11, 18, 784, 382))
        self.assertIs(c.image, self.image)
        QTest.keyClick(c, Qt.Key_Return)
        self.assertEqual(c.image.rect(), QRect(0, 0, 784, 382))
        c.undo()
        self.assertIs(c.image, self.image)
        c.redo()
        self.assertEqual(c.image.width(), 784)

    def test_click_outside_and_cancel(self):
        c = self.c
        pos = c.target().bottomRight() + QPoint(4, 4)
        QTest.mouseClick(c, Qt.LeftButton, pos=pos)
        QTest.keyClick(c, Qt.Key_Up)
        self.assertEqual(c.crop_area.height(), 399)
        QTest.keyClick(c, Qt.Key_Escape)
        self.assertIsNone(c.crop_area)
        self.assertFalse(c.undo_stack)
        self.grip('b', 0, 5)
        c.apply_crop()
        self.assertIs(c.image, self.image)
        self.assertFalse(c.undo_stack)

    def test_footer_stable_and_copy(self):
        p = Panel()
        self.addCleanup(p.close)
        p.resize(800, 500)
        p.refresh([('A', self.image), ('B', self.image.copy())], 10)
        p.show()
        app.processEvents()
        self.c = p.canvas
        original = self.c.target()
        self.grip('l')
        QTest.keyClick(self.c, Qt.Key_Right)
        app.processEvents()
        self.assertEqual(self.c.target(), original)
        self.assertIn('799', p.meta.text())
        self.assertTrue(p.apply_trim.isVisible())
        images = []
        p.copy_image.connect(images.append)
        p.actions[0].click()
        self.assertEqual(images[0].width(), 799)
        self.assertTrue(p.apply_trim.isHidden())
        self.grip('b', 0, -5)
        p.items.setCurrentRow(1)
        self.assertIsNone(self.c.crop_area)
        self.assertEqual(self.c.image.width(), 800)

    def test_capture_has_no_margin(self):
        c = Canvas(self.image, overlay=True)
        c.resize(400, 200)
        self.assertEqual(c.target(), c.rect())
        frames = []
        c.selected.connect(lambda image, area: frames.append(area))
        QTest.mousePress(c, Qt.LeftButton, pos=QPoint(1, 1))
        QTest.mouseRelease(c, Qt.LeftButton, pos=QPoint(399, 199))
        self.assertEqual(frames, [QRect(2, 2, 797, 397)])

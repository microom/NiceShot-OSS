import unittest

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from niceshot.ui.canvas import Canvas
from niceshot.ui.panel import Panel

app = QApplication.instance() or QApplication([])


def wheel(canvas, point, angle=120, horizontal=False, pixels=0):
    pos = QPointF(point)
    delta = QPoint(angle, 0) if horizontal else QPoint(0, angle)
    event = QWheelEvent(pos, pos, QPoint(pixels, 0), delta, Qt.NoButton,
                        Qt.ShiftModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(canvas, event)


class ZoomTests(unittest.TestCase):
    def setUp(self):
        self.image = QImage(800, 400, QImage.Format_ARGB32)
        self.image.fill(Qt.white)
        self.c = Canvas(self.image)
        self.c.resize(432, 232)

    def test_anchor_limits_and_overlay(self):
        c = self.c
        pos = QPoint(116, 96)
        fit, pixel = c.target(), c.pixel(pos)
        wheel(c, pos, horizontal=True)
        self.assertEqual(c.zoom, 1.25)
        self.assertEqual(c.pixel(pos), pixel)
        wheel(c, pos, angle=0, pixels=24)
        self.assertGreater(c.zoom, 1.25)
        wheel(c, pos, 120000)
        self.assertEqual(c.zoom, 16)
        wheel(c, pos, -120000)
        self.assertEqual(c.target(), fit)
        wheel(c, pos, -120)
        self.assertEqual(c.target(), fit)
        self.assertFalse(c.undo_stack)
        overlay = Canvas(self.image, overlay=True)
        wheel(overlay, pos)
        self.assertEqual(overlay.target(), overlay.rect())

    def test_pan_and_crop(self):
        c = self.c
        center = QPoint(216, 116)
        wheel(c, center)
        before = c.target()
        delta = QPoint(20, 10)
        QTest.keyPress(c, Qt.Key_Space)
        QTest.mousePress(c, Qt.LeftButton, pos=center)
        QTest.mouseRelease(c, Qt.LeftButton, pos=center+delta)
        QTest.keyRelease(c, Qt.Key_Space)
        self.assertEqual(c.target(), before.translated(delta))
        QTest.mousePress(c, Qt.MiddleButton, pos=center)
        QTest.mouseRelease(c, Qt.MiddleButton, pos=center+QPoint(200, 200))
        self.assertEqual(c.target().topLeft(), c.fitted().topLeft())
        self.assertIsNone(c.crop_area)
        self.assertFalse(c.undo_stack)
        start, end = QPoint(66, 66), QPoint(166, 116)
        QTest.mousePress(c, Qt.LeftButton, pos=start)
        wheel(c, center)
        self.assertEqual(c.zoom, 1.25)
        QTest.mouseRelease(c, Qt.LeftButton, pos=end)
        self.assertEqual(c.image.size().toTuple(), (161, 81))
        self.assertEqual(c.zoom, 1)
        c.undo()
        self.assertEqual(c.image, self.image)

    def test_zoom_while_typing(self):
        c = self.c
        c.mode = 'text'
        point = c.target().center()
        QTest.mouseClick(c, Qt.LeftButton, pos=point)
        c.caption.setText('NiceShot')
        before = c.caption.font().pixelSize()
        wheel(c, point, 240)
        self.assertGreater(c.caption.font().pixelSize(), before)
        self.assertEqual(c.caption.text(), 'NiceShot')
        self.assertFalse(c.undo_stack)
        self.assertEqual(c.text_size, 32)

    def test_footer_zoom_and_responsive_edit_buttons(self):
        p = Panel()
        self.addCleanup(p.close)
        p.refresh([('A', self.image), ('B', self.image.copy())], 10)
        p.set_restore_available(True)
        p.resize(800, 500)
        p.show()
        app.processEvents()
        self.assertLess(p.restore_deleted.y(), p.compare.y())
        self.assertFalse(p.reset.text())
        self.assertTrue(p.zoom_slider.isVisible())
        self.assertLess(p.zoom_slider.x(), p.meta.x())
        start = p.zoom_slider.geometry()
        p.zoom_slider.setValue(100)
        app.processEvents()
        self.assertEqual(p.canvas.zoom, 2.)
        self.assertEqual(p.zoom_slider.geometry(), start)
        p.zoom_icon.click()
        self.assertEqual(p.canvas.zoom, 1.)
        self.assertEqual(p.zoom_slider.value(), 0)
        p.canvas.zoom_at(p.canvas.target().center(), 4.)
        self.assertEqual(p.zoom_slider.value(), 200)
        p.items.setCurrentRow(1)
        self.assertEqual(p.zoom_slider.value(), 0)
        p.resize(1800, 560)
        app.processEvents()
        self.assertTrue(p.reset.text())
        self.assertEqual(p.reset.text(), p.reset.accessibleName())
        self.assertFalse(p.drafts)
        p.refresh([], 10)
        self.assertFalse(p.zoom_slider.isVisible())

    def test_zoom_annotation_copy_and_selection(self):
        p = Panel()
        self.addCleanup(p.close)
        p.refresh([('A', self.image), ('B', self.image.copy())], 10)
        p.resize(800, 500)
        p.show()
        app.processEvents()
        p.set_mode('pen')
        c = p.canvas
        point = c.target().center()
        size = c.thickness
        wheel(c, point, 360)
        self.assertEqual(size, c.thickness)
        self.assertTrue(p.fit.isVisible())
        self.assertFalse(p.drafts)
        self.assertEqual(p.output_image(), self.image)
        px = c.pixel(point)
        QTest.mousePress(c, Qt.LeftButton, pos=point)
        QTest.mouseRelease(c, Qt.LeftButton, pos=point+QPoint(50, 0))
        self.assertNotEqual(c.image.pixelColor(px), self.image.pixelColor(px))
        self.assertEqual(len(c.undo_stack), 1)
        self.assertGreater(c.zoom, 1)
        p.fit.click()
        self.assertEqual(c.zoom, 1)
        self.assertEqual(len(c.undo_stack), 1)
        wheel(c, point)
        p.items.setCurrentRow(1)
        self.assertEqual(c.zoom, 1)
        self.assertFalse(p.fit.isVisible())

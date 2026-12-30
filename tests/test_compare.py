import tempfile
import unittest
from niceshot.video.clip import VideoClip
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QColor, QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from niceshot.ui.compare import CompareDialog
from niceshot.ui.panel import Panel

app = QApplication.instance() or QApplication([])


def sample(color, width=400, height=200):
    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(QColor(color))
    return image


def render(view):
    # Keep pixel assertions in widget coordinates, including on Retina displays.
    image = QImage(view.size(), QImage.Format_ARGB32)
    view.render(image)
    return image


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.panel = Panel()
        self.addCleanup(app.sendPostedEvents, self.panel, QEvent.DeferredDelete)
        self.addCleanup(self.panel.deleteLater)
        self.addCleanup(self.panel.close)
        self.entries = [('12:03', sample('red')), ('12:02', sample('blue')),
                        ('12:01', sample('black', 200, 100))]
        self.panel.resize(900, 560)
        self.panel.show()

    def open(self):
        self.panel.compare.click()
        app.processEvents()
        dialog = QApplication.activeModalWidget()
        self.assertIsInstance(dialog, CompareDialog)
        self.addCleanup(dialog.reject)
        return dialog

    def test_compare_skips_video_and_keeps_history_numbers(self):
        clip = VideoClip(tempfile.TemporaryDirectory(), sample('green'), 2, 0, 2)
        mixed = [self.entries[0], ('12:00', clip), self.entries[1]]
        self.panel.refresh(mixed[:2], 10)
        self.assertFalse(self.panel.compare.isEnabled())
        self.panel.refresh(mixed, 10, 2)
        dialog = self.open()
        self.assertEqual(dialog.indices, (1, 0))
        self.assertEqual(dialog.entries, [self.entries[0][1], self.entries[1][1]])
        self.assertTrue(dialog.left.itemText(0).startswith('#03'))
        self.assertTrue(dialog.left.itemText(1).startswith('#01'))
        self.assertIn('12:02', dialog.left.itemText(1))
        dialog.reject()
        self.assertIs(self.panel.history[1][1], clip)
        self.assertEqual(self.panel.items.currentRow(), 2)

    def test_choose_swap_and_preserve_edits(self):
        p = self.panel
        self.assertFalse(p.compare.isEnabled())
        p.refresh(self.entries[:1], 10)
        self.assertFalse(p.compare.isEnabled())
        p.refresh(self.entries, 10, 1)
        p.set_mode('number')
        QTest.mouseClick(p.canvas, Qt.LeftButton, pos=p.canvas.target().center())
        before = p.canvas.image.copy()
        self.assertNotEqual(before, self.entries[1][1])
        state = p.canvas.state()
        undo = list(p.canvas.undo_stack)
        d = self.open()
        self.assertEqual(d.indices, (1, 2))
        self.assertEqual(d.view.images[0], before)
        d.right.setCurrentIndex(0)
        d.swap.click()
        self.assertEqual(d.indices, (0, 1))
        d.left.setCurrentIndex(1)
        self.assertEqual(d.indices, (1, 0))
        QTest.keyClick(d, Qt.Key_Escape)
        self.assertFalse(d.isVisible())
        self.assertEqual(p.items.currentRow(), 1)
        self.assertEqual(p.history, self.entries)
        self.assertEqual(p.canvas.state(), state)
        self.assertEqual(p.canvas.undo_stack, undo)
        self.assertEqual(p.canvas.image, before)
        self.assertEqual(p.current, sample('blue'))

    def test_fixed_zoom_readout_actual_size_and_fit(self):
        self.panel.refresh(self.entries, 10)
        d = self.open()
        self.assertIs(d.side.parentWidget(), d.slider.parentWidget())
        hint, label = d.hint.geometry(), d.magnification.geometry()
        d.actual.click()
        app.processEvents()
        self.assertEqual(d.magnification.text(), '100%')
        self.assertAlmostEqual(d.view.pixel_scale() * d.view.zoom, 1.)
        self.assertEqual(d.hint.geometry(), hint)
        self.assertEqual(d.magnification.geometry(), label)
        d.slider.click()
        d.resize(1040, 640)
        app.processEvents()
        self.assertAlmostEqual(d.view.pixel_scale() * d.view.zoom, 1.)
        self.assertTrue(d.slider.isChecked())
        self.assertFalse(d.side.isChecked())
        d.fit.click()
        self.assertEqual(d.view.zoom, 1.)
        self.assertFalse(d.view.native_size)

    def test_wipe_and_synchronized_zoom(self):
        p = self.panel
        p.refresh(self.entries, 10)
        d = self.open()
        v = d.view
        center = v.rect().center()
        image = render(v)
        self.assertEqual(image.pixelColor(v.width()//4, center.y()), QColor('red'))
        self.assertEqual(image.pixelColor(3*v.width()//4, center.y()), QColor('blue'))
        d.slider.click()
        QTest.mousePress(v, Qt.LeftButton, pos=center)
        QTest.mouseRelease(v, Qt.LeftButton, pos=QPoint(v.width()//4, center.y()))
        self.assertAlmostEqual(v.split, .25, places=2)
        image = render(v)
        self.assertEqual(image.pixelColor(center), QColor('blue'))
        self.assertEqual(image.pixelColor(v.width()//5, center.y()), QColor('red'))
        wheel = QWheelEvent(center, center, QPoint(), QPoint(0, 240),
                            Qt.NoButton, Qt.ShiftModifier, Qt.NoScrollPhase, False)
        QApplication.sendEvent(v, wheel)
        self.assertGreater(v.zoom, 1.)
        QTest.mousePress(v, Qt.LeftButton, pos=center)
        QTest.mouseRelease(v, Qt.LeftButton, pos=center+QPoint(40, 0))
        self.assertGreater(v.offset.x(), 0.)
        d.fit.click()
        self.assertEqual(v.zoom, 1.)
        self.assertTrue(v.offset.isNull())

    def test_join_at_source_resolution_with_padding_and_swap(self):
        self.panel.refresh(self.entries, 10, 2)
        d = self.open()
        d.slider.click()
        self.assertTrue(d.join.isHidden())
        d.side.click()
        d.swap.click()
        self.assertTrue(d.join.isVisible())
        images = []
        d.joined.connect(images.append)
        d.join.click()
        self.assertFalse(d.isVisible())
        image, = images
        self.assertEqual(image.size().toTuple(), (800, 200))
        self.assertEqual(image.copy(0, 0, 400, 200), self.entries[1][1])
        self.assertEqual(image.copy(500, 50, 200, 100), self.entries[2][1])
        self.assertEqual(image.pixelColor(499, 50).alpha(), 0)
        self.assertEqual(image.pixelColor(700, 50).alpha(), 0)

    def test_join_zoomed_and_panned_without_crossing_center(self):
        self.panel.refresh(self.entries, 10)
        d = self.open()
        v = d.view
        v.setFixedSize(848, 224)
        v.zoom = 2.
        v.offset.setX(.25)
        v.images[0].setPixelColor(44, 44, QColor('yellow'))
        result = v.joined_image()
        self.assertEqual(result.size().toTuple(), (424, 112))
        self.assertEqual(result.pixelColor(0, 0), QColor('yellow'))
        self.assertEqual(result.pixelColor(211, 111), QColor('red'))
        self.assertEqual(result.pixelColor(212, 0), QColor('blue'))
        self.assertEqual(result.pixelColor(423, 111), QColor('blue'))

    def test_extreme_padding_does_not_allocate_oversized_image(self):
        self.panel.refresh([('A', sample('red', 16000, 20)), ('B', sample('blue', 20, 16000))], 10)
        d = self.open()
        with patch('niceshot.ui.compare.QMessageBox.warning') as warning:
            d.join.click()
            warning.assert_called_once()
        self.assertTrue(d.isVisible())

    def test_full_history_preserves_comparison(self):
        self.panel.refresh(self.entries, 3)
        d = self.open()
        with patch('niceshot.ui.compare.QMessageBox.information') as notice:
            d.join.click()
            notice.assert_called_once()
        self.assertTrue(d.isVisible())
        self.assertEqual(self.entries, self.panel.history)

    def test_different_sizes_use_same_scale_and_keep_crop(self):
        p = self.panel
        p.refresh(self.entries, 10, 2)
        p.canvas.crop_area = p.current.rect().adjusted(5, 4, -3, -2)
        area = p.canvas.crop_area
        d = self.open()
        self.assertEqual(d.indices, (2, 1))
        v = d.view
        picture = render(v)
        y = v.height()//2
        widths = [sum(picture.pixelColor(x, y) == QColor(color) for x in range(v.width()))
                  for color in ('black', 'blue')]
        self.assertGreater(widths[0], 0)
        self.assertAlmostEqual(widths[0]*2, widths[1], delta=2)
        d.reject()
        self.assertEqual(p.canvas.crop_area, area)
        self.assertFalse(p.canvas.undo_stack)

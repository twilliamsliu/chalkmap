import unittest

from geomaps import render

A4 = {"width": 210, "height": 297}
A2 = {"width": 420, "height": 594}


class ResolutionTest(unittest.TestCase):
    def test_an_offered_resolution_is_accepted(self):
        self.assertEqual(render.check_resolution(300, render.EXPORT_CHOICES, A4), 300)
        self.assertEqual(render.check_resolution(600, render.EXPORT_CHOICES, A4), 600)

    def test_anything_else_is_refused(self):
        for bad in (301, "300", None, True, 1e9):
            with self.assertRaises(render.ResolutionError):
                render.check_resolution(bad, render.EXPORT_CHOICES, A4)

    def test_too_many_pixels_is_refused_for_a_picture_but_not_a_pdf(self):
        with self.assertRaises(render.ResolutionError):
            render.check_resolution(600, render.EXPORT_CHOICES, A2)
        self.assertEqual(render.check_resolution(600, render.EXPORT_CHOICES, A2, vector=True), 600)
        self.assertEqual(render.check_resolution(300, render.EXPORT_CHOICES, A2), 300)

    def test_every_preview_choice_fits_the_largest_page(self):
        for dpi in render.PREVIEW_CHOICES:
            self.assertEqual(render.check_resolution(dpi, render.PREVIEW_CHOICES, A2), dpi)


if __name__ == "__main__":
    unittest.main()

import unittest
from pathlib import Path

from geomaps import layout, render

A4 = {"width": 210, "height": 297}
A2 = {"width": 420, "height": 594}


class ResolutionTest(unittest.TestCase):
    def test_an_offered_resolution_is_accepted(self):
        self.assertEqual(render.check_resolution(300, render.EXPORT_CHOICES, A4), 300)
        self.assertEqual(render.check_resolution(600, render.EXPORT_CHOICES, A4), 600)

    def test_anything_else_is_refused(self):
        for bad in (301, "300", None, True, 1e9, [300], {"dpi": 300}, 300.0):     # a list or an object used to be a 500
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


class MissingDataTest(unittest.TestCase):
    """A layer whose data set the teacher has not added is not drawn, and the page is told, but kept."""

    def test_the_layer_is_left_out_and_named(self):
        import tempfile
        from unittest import mock
        from geomaps import catalog, translate
        seen = {}

        def build(recipe, cat, out, dpi, canvas=None):
            seen["rivers"] = recipe["rivers"]["show"]
            return layout.Job([], [], {})

        def run(data, commands):
            out.write_bytes(b"png")
            return []
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "map.png"
            with mock.patch.object(catalog, "PACKS_FOLDER", Path(folder) / "none"), \
                    mock.patch.object(translate, "build", build), mock.patch.object(render.engine, "run", run):
                result = render.render({"rivers": {"show": True}}, out, 72)
        self.assertFalse(seen["rivers"])
        self.assertEqual(result["meta"]["missingPacks"], ["rivers"])
        self.assertTrue(result["recipe"]["rivers"]["show"])


if __name__ == "__main__":
    unittest.main()

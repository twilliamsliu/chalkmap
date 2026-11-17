import unittest

from geomaps import sheet, tm


class FrameTest(unittest.TestCase):
    def test_hidden_elements_give_their_room_to_the_map(self):
        full = sheet.frame_rect(210, 297, True, True, True)
        bare = sheet.frame_rect(210, 297, False, False, False)
        self.assertGreater(bare.h, full.h)
        self.assertEqual(bare.y, sheet.MARGIN)
        self.assertAlmostEqual(bare.h, 297 - 2 * sheet.MARGIN)

    def test_frame_stays_inside_the_page(self):
        for w, h in [(210, 297), (297, 210), (150, 150), (148, 210)]:
            f = sheet.frame_rect(w, h, True, True, True)
            self.assertGreater(f.w, 0)
            self.assertLessEqual(f.y + f.h, h - sheet.MARGIN)


class WrapTest(unittest.TestCase):
    def test_a_cjk_glyph_is_wider_than_a_latin_letter(self):
        self.assertAlmostEqual(sheet.text_width("地圖", 10), 2 * 10 * sheet.POINT_MM)
        self.assertLess(sheet.text_width("ab", 10), sheet.text_width("地圖", 10))

    def test_items_fill_a_line_before_starting_the_next(self):
        lines = sheet.wrap(["甲甲甲", "乙乙乙", "丙丙丙"], "來源", sheet.text_width("來源甲甲甲　乙乙乙", 7), 7)
        self.assertEqual(lines, ["來源甲甲甲　乙乙乙", "丙丙丙"])

    def test_an_item_wider_than_the_sheet_is_kept_whole(self):
        self.assertEqual(sheet.wrap(["甲" * 50, "乙"], "", 10, 7), ["甲" * 50, "乙"])

    def test_no_items_no_lines(self):
        self.assertEqual(sheet.wrap([], "來源", 100, 7), [])


class FitTest(unittest.TestCase):
    FRAME = sheet.Rect(12, 30, 186, 240)

    def test_centre_is_the_middle_of_the_bounds(self):
        view = sheet.fit([121.0, 24.0, 122.0, 25.0], self.FRAME)
        self.assertEqual(view.center, [121.5, 24.5])

    def test_the_whole_area_fits_in_the_frame(self):
        bounds = [120.0, 21.9, 122.0, 25.3]
        view = sheet.fit(bounds, self.FRAME)
        per_lon, per_lat = tm.metres_per_degree(view.center[1])
        self.assertLessEqual((bounds[2] - bounds[0]) * per_lon / view.scale * 1000, self.FRAME.w)
        self.assertLessEqual((bounds[3] - bounds[1]) * per_lat / view.scale * 1000, self.FRAME.h)

    def test_a_tall_area_is_limited_by_height_and_a_wide_one_by_width(self):
        tall = sheet.fit([121.0, 22.0, 121.1, 25.0], self.FRAME)
        wide = sheet.fit([119.0, 24.0, 123.0, 24.1], self.FRAME)
        _, per_lat = tm.metres_per_degree(23.5)
        self.assertAlmostEqual(tall.scale, 3.0 * per_lat / 0.240 * sheet.FIT_MARGIN, delta=tall.scale * 0.001)
        self.assertGreater(wide.scale, 1_000_000)

    def test_insets_push_the_area_left_and_shrink_it(self):
        bounds = [120.0, 21.9, 122.0, 25.3]
        plain = sheet.fit_beside_insets(bounds, sheet.Rect(12, 30, 186, 120), False)
        beside = sheet.fit_beside_insets(bounds, sheet.Rect(12, 30, 186, 120), True)
        self.assertGreater(beside.center[0], plain.center[0])
        self.assertGreaterEqual(beside.scale, plain.scale)


class VisibleRectTest(unittest.TestCase):
    def test_a_fitted_view_shows_the_bounds_it_was_fitted_to(self):
        frame, bounds = sheet.Rect(12, 30, 186, 240), [120.0, 21.9, 122.0, 25.3]
        west, south, east, north = sheet.visible_rect(sheet.fit(bounds, frame), frame, inset=1.0)
        self.assertLessEqual(west, bounds[0])
        self.assertLessEqual(south, bounds[1])
        self.assertGreaterEqual(east, bounds[2])
        self.assertGreaterEqual(north, bounds[3])

    def test_zooming_in_shrinks_what_is_visible(self):
        frame = sheet.Rect(12, 30, 186, 240)
        wide = sheet.visible_rect(sheet.View([121, 24], 2_000_000), frame)
        near = sheet.visible_rect(sheet.View([121, 24], 500_000), frame)
        self.assertAlmostEqual((wide[2] - wide[0]) / (near[2] - near[0]), 4, places=5)


class SheetTest(unittest.TestCase):
    def test_elements_are_numbered_in_the_order_added(self):
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        first = paper.text("標題", sheet.Rect(0, 0, 10, 10))
        frame = paper.frame(sheet.Rect(10, 10, 100, 100), sheet.View([121, 24], 1000000))
        arrow = paper.furniture("northArrow", frame, sheet.Rect(0, 0, 9, 13))
        self.assertEqual((first, frame, arrow), (1, 2, 3))

    def test_the_page_is_given_its_orientation(self):
        # The engine turns a custom size on its side unless told which way up it is.
        import json
        for size, expected in [((210, 297), "portrait"), ((297, 210), "landscape"), ((150, 150), "portrait")]:
            params = json.loads(sheet.Sheet("Noto Sans TC", *size).commands[1].split("=", 1)[1])
            self.assertEqual((params["width"], params["height"], params["orientation"]), (*size, expected))

    def test_empty_legend_adds_nothing(self):
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        paper.legend(sheet.Rect(10, 10, 100, 100), "", [], "#000000")
        self.assertEqual(paper.count, 0)

    def test_legend_has_a_box_a_title_and_two_elements_per_row(self):
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        paper.legend(sheet.Rect(10, 10, 150, 200), "圖例", [("swatch", "#ff0000", "甲"), ("line", "#0000ff", 0.5, "乙")], "#000000")
        self.assertEqual(paper.count, 1 + 1 + 2 * 2)

    def test_side_by_side_a_legend_is_one_line_when_it_fits(self):
        rows = [("swatch", "#ff0000", "甲"), ("swatch", "#00ff00", "乙"), ("line", "#0000ff", 0.5, "丙")]
        self.assertEqual(sheet.legend_lines(rows, 150), [rows])
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        box = paper.legend(sheet.Rect(10, 10, 150, 200), "", rows, "#000000", layout="horizontal")
        self.assertAlmostEqual(box.h, 2 * sheet.LEGEND_PAD + sheet.LEGEND_ROW)

    def test_side_by_side_a_legend_wraps_and_stays_in_the_frame(self):
        rows = [("swatch", "#ff0000", f"人口密度第 {n} 級") for n in range(8)]
        frame = sheet.Rect(10, 10, 120, 200)
        lines = sheet.legend_lines(rows, frame.w - 2 * sheet.LEGEND_INSET - 2 * sheet.LEGEND_PAD)
        self.assertGreater(len(lines), 1)
        self.assertEqual([row for line in lines for row in line], rows)
        for position in sheet.LEGEND_POSITIONS:
            box = sheet.Sheet("Noto Sans TC", 210, 297).legend(frame, "圖例", rows, "#000000", position, "horizontal")
            self.assertGreaterEqual(box.x, frame.x)
            self.assertLessEqual(box.x + box.w, frame.x + frame.w)
            self.assertGreaterEqual(box.y, frame.y)
            self.assertLessEqual(box.y + box.h, frame.y + frame.h)

    def test_an_entry_too_wide_for_the_frame_still_gets_a_line(self):
        rows = [("swatch", "#ff0000", "很" * 80), ("swatch", "#00ff00", "乙")]
        self.assertEqual(sheet.legend_lines(rows, 50), [[rows[0]], [rows[1]]])


if __name__ == "__main__":
    unittest.main()

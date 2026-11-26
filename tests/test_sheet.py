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

    def test_an_item_wider_than_a_line_is_broken_so_that_nothing_runs_off_the_sheet(self):
        lines = sheet.wrap(["甲" * 50, "乙"], "", 10, 7)
        self.assertEqual("".join(lines), "甲" * 50 + sheet.SEPARATOR + "乙")       # what is left of it shares its line with the next
        self.assertGreater(len(lines), 10)
        for line in lines:
            self.assertLessEqual(sheet.text_width(line, 7), 10)

    def test_a_long_item_after_a_short_one_starts_its_own_line_and_is_broken_there(self):
        lines = sheet.wrap(["短", "資料：" + "長" * 40], "來源　", 60, 7)
        self.assertEqual(lines[0], "來源　短")
        self.assertEqual("".join(lines[1:]), "資料：" + "長" * 40)
        self.assertTrue(all(sheet.text_width(line, 7) <= 60 for line in lines))

    def test_a_line_is_not_broken_in_front_of_a_closing_mark(self):
        lines = sheet.wrap(["行政界（二零二五年版）"], "", sheet.text_width("行政界（二零二五年版", 7), 7)
        self.assertEqual(lines, ["行政界（二零二五年", "版）"])

    def test_a_line_is_not_broken_behind_an_opening_mark(self):
        lines = sheet.wrap(["行政界（二零二五年版）"], "", sheet.text_width("行政界（", 7), 7)
        self.assertEqual(lines[0], "行政界")
        self.assertEqual("".join(lines), "行政界（二零二五年版）")

    def test_marks_alone_still_end_one_to_a_line(self):
        self.assertEqual(sheet.wrap(["甲）））"], "", sheet.text_width("甲", 7), 7), ["甲", "）", "）", "）"])

    def test_capitals_figures_and_dashes_are_given_the_room_they_take(self):
        # Counted as half a glyph each, forty capitals would be set half as wide again as the line they were put on.
        english = "MINISTRY OF HEALTH AND WELFARE 2025 — ANNUAL REPORT"
        self.assertGreater(sheet.room_for(english, 7), sheet.text_width(english, 7) * 1.2)
        self.assertEqual(sheet.room_for("玉山", 7), sheet.text_width("玉山", 7))
        self.assertEqual(sheet.room_for("—…", 7), sheet.text_width("玉山", 7))
        for line in sheet.wrap([english * 3], "資料來源　", 124, 7):
            self.assertLessEqual(len(line) * 0.64 * 7 * sheet.POINT_MM, 124 + 1)       # all capitals, at what the engine draws them

    def test_a_latin_word_is_not_cut_in_two_where_a_space_would_do(self):
        lines = sheet.wrap(["MEDICAL CARE INSTITUTIONS AND HOSPITALS"], "", sheet.room_for("MEDICAL CARE INSTITU", 7), 7)
        self.assertEqual(lines, ["MEDICAL CARE", "INSTITUTIONS AND", "HOSPITALS"])
        long_word = sheet.wrap(["A " + "B" * 60], "", sheet.room_for("B" * 20, 7), 7)       # no space near enough: the word is cut after all
        self.assertEqual("".join(long_word).replace(" ", ""), "A" + "B" * 60)

    def test_a_line_too_narrow_for_one_glyph_still_ends(self):
        self.assertEqual(sheet.wrap(["甲乙"], "", 0.1, 7), ["甲", "乙"])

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

    def test_one_under_another_a_long_title_or_label_widens_the_box(self):
        frame = sheet.Rect(10, 10, 190, 200)
        plain = sheet.Sheet("Noto Sans TC", 210, 297).legend(frame, "圖例", [("swatch", "#ff0000", "甲")], "#000000")
        self.assertAlmostEqual(plain.w, sheet.LEGEND_W)                     # as wide as it always was
        title = "臺灣各縣市人口密度（每平方公里人數）"
        for heading, rows in ((title, [("swatch", "#ff0000", "甲")]), ("", [("swatch", "#ff0000", "人口密度第一級：每平方公里五千人以上")])):
            with self.subTest(heading=heading):
                box = sheet.Sheet("Noto Sans TC", 210, 297).legend(frame, heading, rows, "#000000")
                needed = max(sheet.text_width(heading, sheet.LEGEND_TITLE_SIZE), sheet.legend_item_width(rows[0]))
                self.assertGreaterEqual(box.w, needed + 2 * sheet.LEGEND_PAD)

    def test_an_entry_too_wide_for_the_frame_still_gets_a_line(self):
        rows = [("swatch", "#ff0000", "很" * 80), ("swatch", "#00ff00", "乙")]
        self.assertEqual(sheet.legend_lines(rows, 50), [[rows[0]], [rows[1]]])


if __name__ == "__main__":
    unittest.main()

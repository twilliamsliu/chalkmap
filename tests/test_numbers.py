import unittest

from geomaps import numbers, sheet

PLAIN = numbers.PLAIN


class WrittenTest(unittest.TestCase):
    def test_plain_figures_are_as_the_legend_always_wrote_them(self):
        self.assertEqual(numbers.written(12345), "12,345")
        self.assertEqual(numbers.written(1.25), "1.25")
        self.assertEqual(numbers.labels([100, 500, 2000]), ["未滿 100", "100 – 499", "500 – 1,999", "2,000 以上"])
        self.assertEqual(numbers.labels([1.5, 2.5]), ["未滿 1.5", "1.5 – 未滿 2.5", "2.5 以上"])

    def test_ten_thousands_with_a_unit(self):
        fmt = {"decimals": 1, "grouping": True, "scale": "萬", "unit": "人"}
        self.assertEqual(numbers.written(235000, fmt), "23.5 萬人")
        self.assertEqual(numbers.labels([100000, 500000], fmt), ["未滿 10.0 萬人", "10.0 – 未滿 50.0 萬人", "50.0 萬人以上"])

    def test_a_per_cent_sign_sits_against_the_figure_and_grouping_can_be_left_off(self):
        self.assertEqual(numbers.written(12.5, {**PLAIN, "unit": "%"}), "12.5%")
        self.assertEqual(numbers.written(12345, {**PLAIN, "grouping": False, "unit": "元"}), "12345 元")

    def test_decimals_are_fixed_and_no_minus_zero(self):
        self.assertEqual(numbers.written(2.0, {**PLAIN, "decimals": 2}), "2.00")
        self.assertEqual(numbers.written(-0.0001, {**PLAIN, "decimals": 2}), "0.00")
        self.assertEqual(numbers.labels([1, 2], {**PLAIN, "decimals": 1}), ["未滿 1.0", "1.0 – 未滿 2.0", "2.0 以上"])

    def test_a_template_names_the_place_and_writes_its_figure(self):
        fmt = {"decimals": 0, "grouping": True, "scale": "", "unit": "人"}
        self.assertEqual(numbers.filled("{名稱} {數值}", "花蓮縣", 312000, fmt), "花蓮縣 312,000 人")
        self.assertEqual(numbers.filled("{名稱}：{數值}", "金門縣", None, fmt), "金門縣：—")


class LegendCellsTest(unittest.TestCase):
    rows = [("swatch", "#ffffff", f"第 {n} 級") for n in range(7)]

    def test_one_column_is_one_row_a_line(self):
        cells, _, lines = sheet.legend_cells(self.rows, "vertical", 1, 200)
        self.assertEqual(lines, 7)
        self.assertEqual({cell[1] for cell in cells}, {0.0})

    def test_columns_run_down_then_across(self):
        cells, width, lines = sheet.legend_cells(self.rows, "vertical", 3, 200)
        self.assertEqual(lines, 3)
        self.assertEqual([cell[2] for cell in cells], [0, 1, 2, 0, 1, 2, 0])
        self.assertEqual(len({cell[1] for cell in cells}), 3)
        self.assertGreater(width, 2 * sheet.legend_item_width(self.rows[0]))

    def test_more_columns_than_rows_is_a_column_a_row(self):
        _, _, lines = sheet.legend_cells(self.rows[:2], "vertical", 4, 200)
        self.assertEqual(lines, 1)

    def test_a_note_is_wrapped_between_characters(self):
        lines = sheet.wrapped("資料來源：內政部，人口以 115 年 10 月底戶籍登記為準。", 6.5, 30)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(sheet.text_width(line, 6.5) <= 30 for line in lines))
        self.assertEqual("".join(lines).replace(" ", ""), "資料來源：內政部，人口以115年10月底戶籍登記為準。")


if __name__ == "__main__":
    unittest.main()

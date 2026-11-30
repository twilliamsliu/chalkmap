import unittest

from geomaps import catalog, layout, recipe as recipes, years


class YearsTest(unittest.TestCase):
    def test_western_years_followed_by_nian_are_written_as_minguo_years(self):
        cases = {
            "行政界線：內政部國土測繪中心（2025 年 3 月版）": "行政界線：內政部國土測繪中心（民國 114 年 3 月版）",
            "（各站 1991–2020 年月平均）": "（各站 民國 80–109 年月平均）",
            "道路（2024–2026 年版）": "道路（民國 113–115 年版）",
            "工廠（2026 年 10 月）": "工廠（民國 115 年 10 月）",
            "2026年版": "民國 115年版",
        }
        for western, minguo in cases.items():
            self.assertEqual(years.written(western, years.MINGUO), minguo)
            self.assertEqual(years.written(western, years.WESTERN), western)

    def test_codes_and_numbers_without_nian_are_left_alone(self):
        for text in ["鄉鎮市區界線，1140318 版", "20 公尺網格", "資料集 178729", "規模 5 以上", "1900 年"]:
            self.assertEqual(years.written(text, years.MINGUO), text)

    def test_a_map_credits_the_programs_sources_in_the_years_chosen_and_the_users_own_words_as_typed(self):
        cat = catalog.load()
        base = recipes.normalize({"data": {"source": "custom", "values": {"臺北市": 1}, "credit": "自己調查（2025 年）"}}, cat)
        self.assertEqual(base["years"], "western")
        minguo = recipes.normalize({**base, "years": "minguo"}, cat)
        lines = layout.sources_of(minguo)
        self.assertIn("民國 114 年 3 月版", lines[0])
        self.assertEqual(lines[-1], "資料：自己調查（2025 年）")
        self.assertEqual(layout.sources_of(base)[0], catalog.SOURCE_BOUNDARY)

    def test_another_choice_is_refused(self):
        with self.assertRaises(recipes.RecipeError):
            recipes.normalize({"years": "lunar"}, catalog.load())


if __name__ == "__main__":
    unittest.main()

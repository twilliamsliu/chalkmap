"""Dividing values into classes, and naming the classes."""
import unittest

from geomaps import catalog, classify

DENSITIES = [9500.3, 3900.1, 2300.0, 1900.5, 1140.8, 1000.0, 620.4, 484.4, 300.2, 209.6, 150.0, 90.3, 63.9]


class ClassOfTest(unittest.TestCase):
    def test_a_value_on_a_break_belongs_to_the_class_above(self):
        self.assertEqual([classify.class_of(v, [200, 500]) for v in (0, 199.9, 200, 499.9, 500, 9999)], [0, 0, 1, 1, 2, 2])

    def test_without_breaks_everything_is_one_class(self):
        self.assertEqual(classify.class_of(5, []), 0)


class LabelsTest(unittest.TestCase):
    def test_whole_counts_divided_at_whole_numbers_read_as_ranges(self):
        self.assertEqual(classify.labels(catalog.DENSITY_BREAKS, [12, 350, 4000]), ["未滿 200", "200 – 499", "500 – 999", "1,000 – 1,999", "2,000 以上"])

    def test_figures_that_are_not_whole_never_get_a_range_they_could_fall_outside(self):
        # 499.6 is drawn in the second class: a legend saying "200 – 499" would have nowhere for it.
        self.assertEqual(classify.labels(catalog.DENSITY_BREAKS, [12.5, 499.6]),
                         ["未滿 200", "200 – 未滿 500", "500 – 未滿 1,000", "1,000 – 未滿 2,000", "2,000 以上"])

    def test_breaks_that_are_not_whole_say_where_each_class_stops(self):
        self.assertEqual(classify.labels([1.5, 2.5], [1, 2, 3]), ["未滿 1.5", "1.5 – 未滿 2.5", "2.5 以上"])

    def test_below_zero_reads_plainly(self):
        self.assertEqual(classify.labels([-5, 0], [-9, -2, 4]), ["未滿 -5", "-5 – -1", "0 以上"])
        self.assertEqual(classify.written(-1e-9), "0")

    def test_one_class_is_called_all(self):
        self.assertEqual(classify.labels([]), ["全部"])

    def test_numbers_have_thousands_separated_and_no_trailing_zeros(self):
        self.assertEqual([classify.written(v) for v in (1234567, 0.5, 1200.25, 3.0)], ["1,234,567", "0.5", "1,200.25", "3"])


class RoundingTest(unittest.TestCase):
    def test_to_three_significant_digits(self):
        self.assertEqual([classify.rounded(v) for v in (1234.5, 0.012345, 987654, 5, 0)], [1230, 0.0123, 988000, 5, 0])

    def test_the_roundest_number_that_still_divides_the_same_values(self):
        self.assertEqual(classify.round_between(484.4, 620.4), 600)
        self.assertEqual(classify.round_between(1900.5, 2300.0), 2000)
        self.assertTrue(0.31 < classify.round_between(0.31, 0.38) <= 0.38)
        self.assertEqual(classify.round_between(99, 100), 100)
        self.assertEqual(classify.round_between(-5, 0), 0)


class MethodsTest(unittest.TestCase):
    def check(self, bounds: list, classes: int) -> None:
        self.assertEqual(bounds, sorted(set(bounds)), "breaks rise, with none twice")
        self.assertLessEqual(len(bounds), classes - 1)
        self.assertTrue(all(min(DENSITIES) < bound <= max(DENSITIES) for bound in bounds), bounds)

    def test_manual_breaks_are_used_as_given(self):
        self.assertEqual(classify.breaks(DENSITIES, "manual", 5, [200, 500, 1000, 2000]), [200, 500, 1000, 2000])

    def test_equal_intervals_are_of_one_width(self):
        self.assertEqual(classify.equal([0, 100], 4), [25, 50, 75])
        bounds = classify.equal(DENSITIES, 5)
        self.check(bounds, 5)
        self.assertEqual(len(bounds), 4)

    def test_quantiles_put_about_as_many_values_in_each_class(self):
        for classes in range(2, 8):
            bounds = classify.quantile(DENSITIES, classes)
            self.check(bounds, classes)
            counts = [sum(classify.class_of(v, bounds) == k for v in DENSITIES) for k in range(len(bounds) + 1)]
            self.assertLessEqual(max(counts) - min(counts), 1, (classes, bounds, counts))

    def test_natural_breaks_fall_in_the_gaps(self):
        values = [1, 2, 3, 50, 51, 52, 900, 910, 920]
        bounds = classify.natural(values, 3)
        self.assertEqual([classify.class_of(v, bounds) for v in values], [0, 0, 0, 1, 1, 1, 2, 2, 2])
        self.assertEqual(bounds, [50, 900])

    def test_natural_breaks_are_never_worse_than_quantiles(self):
        def spread(bounds: list) -> float:
            total = 0.0
            for k in range(len(bounds) + 1):
                group = [v for v in DENSITIES if classify.class_of(v, bounds) == k]
                if group:
                    mean = sum(group) / len(group)
                    total += sum((v - mean) ** 2 for v in group)
            return total
        for classes in range(2, 8):
            natural = classify.natural(DENSITIES, classes)
            self.check(natural, classes)
            self.assertLessEqual(spread(natural), spread(classify.quantile(DENSITIES, classes)) + 1e-6, classes)

    def test_fewer_different_values_than_classes_gives_fewer_classes(self):
        for method in ("equal", "quantile", "natural"):
            self.assertEqual(classify.breaks([5, 5, 5], method, 5, []), [], method)
        for method in ("quantile", "natural"):       # equal widths may leave classes empty; these two never do
            self.assertEqual(classify.breaks([1, 1, 2, 2], method, 5, []), [2], method)

    def test_no_values_no_breaks(self):
        for method in ("equal", "quantile", "natural"):
            self.assertEqual(classify.breaks([], method, 5, []), [])

    def test_large_figures_close_together_still_divide_at_their_gaps(self):
        values = [1e9 + n for n in (1, 2, 3, 50, 51, 52, 900, 910, 920)]
        bounds = classify.natural(values, 3)
        self.assertEqual([classify.class_of(v, bounds) for v in values], [0, 0, 0, 1, 1, 1, 2, 2, 2])

    def test_negative_and_tiny_values_are_handled(self):
        for method in ("equal", "quantile", "natural"):
            for values in ([-30.5, -2, 0, 4.25, 18], [0.001, 0.002, 0.0035, 0.009, 0.012]):
                bounds = classify.breaks(values, method, 3, [])
                self.assertEqual(bounds, sorted(set(bounds)), (method, values))
                self.assertTrue(all(min(values) < b <= max(values) for b in bounds), (method, values, bounds))


if __name__ == "__main__":
    unittest.main()

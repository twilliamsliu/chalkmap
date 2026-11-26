import unittest

from geomaps.checks import is_number


class IsNumberTest(unittest.TestCase):
    def test_whole_and_decimal_numbers_are_numbers(self):
        for value in (0, -3, 2.5, 10 ** 400):        # a whole number too large for a float is still one
            self.assertTrue(is_number(value), value)

    def test_truth_values_infinities_nan_and_text_are_not(self):
        for value in (True, False, float("inf"), float("-inf"), float("nan"), "3", None, [1]):
            self.assertFalse(is_number(value), value)

"""Notes on the map: checking them, placing them on the sheet, and what the engine is told."""
import json
import unittest

from geomaps import notes, sheet

FRAME = sheet.Rect(10, 20, 100, 200)
VIEW = sheet.View([121.0, 24.0], 1_000_000)
TO_PAGE = sheet.to_page(VIEW, FRAME)
PAGE = sheet.Rect(0, 0, 120, 240)


def text(**more) -> dict:
    return {"type": "text", "anchor": "page", "at": [50, 60], "text": "玉山", **more}


class NormalizeTest(unittest.TestCase):
    def test_a_note_is_completed_with_the_usual_look(self):
        self.assertEqual(notes.normalize([text()]), [{"type": "text", "anchor": "page", "at": [50, 60], "colour": "#222222", "text": "玉山",
                                                       "size": "medium", "bold": False, "backed": True}])
        arrow = notes.normalize([{"type": "arrow", "anchor": "map", "from": [120.9, 23.5], "to": [121.0, 23.47]}])[0]
        self.assertEqual((arrow["colour"], arrow["width"], arrow["from"]), ("#c0392b", "medium", [120.9, 23.5]))
        self.assertEqual(notes.normalize([{"type": "box", "from": [1, 2], "to": [3, 4]}])[0]["filled"], False)

    def test_choices_are_kept_and_what_a_kind_does_not_have_is_dropped(self):
        given = {"type": "ellipse", "anchor": "page", "from": [1, 2], "to": [30, 40], "colour": "#00AA00", "width": "thick", "filled": True, "text": "不該留下"}
        self.assertEqual(notes.normalize([given]), [{"type": "ellipse", "anchor": "page", "from": [1, 2], "to": [30, 40], "colour": "#00aa00",
                                                     "width": "thick", "filled": True}])

    def test_what_makes_no_sense_is_refused(self):
        bad = [{"type": "cloud"}, "text", {**text(), "at": [1]}, {**text(), "at": ["1", 2]}, {**text(), "at": [float("nan"), 2]},
               {**text(), "at": [10 ** 400, 2]}, {**text(), "at": [True, 2]}, {**text(), "anchor": "sky"}, {**text(), "colour": "red"},
               {**text(), "colour": '#12345"'}, {**text(), "size": "huge"}, {**text(), "text": "長" * 200}, {**text(), "text": "兩\n行"},
               {**text(), "text": 5}, {**text(), "anchor": "map", "at": [500, 24]}, {**text(), "at": [99999, 1]},
               {"type": "arrow", "from": [1, 2]}, {"type": "line", "from": [1, 2], "to": [3, 4], "width": "fat"},
               {**text(), "size": []}, {**text(), "anchor": {}}, {"type": ["text"]}, {"type": "line", "from": [1, 2], "to": [3, 4], "width": {}},
               {**text(), "bold": "false"}, {**text(), "backed": 1}, {"type": "box", "from": [1, 2], "to": [3, 4], "filled": "yes"},
               {**text(), "text": "a\u2028b"}, {**text(), "text": "a\x7fb"}, {**text(), "at": [[1], 2]}, {**text(), "at": None}]
        for note in bad:
            with self.assertRaises(notes.NoteError, msg=repr(note)[:60]):
                notes.normalize([note])

    def test_no_more_than_the_most_and_only_a_list(self):
        notes.normalize([text()] * notes.MOST)
        for given in ([text()] * (notes.MOST + 1), {"0": text()}, None):
            with self.assertRaises(notes.NoteError):
                notes.normalize(given)


class PlacedTest(unittest.TestCase):
    def one(self, note: dict, to_page=TO_PAGE) -> dict:
        return notes.placed(notes.normalize([note]), FRAME, to_page, PAGE)[0]

    def test_a_note_held_on_the_page_lies_where_it_says(self):
        place = self.one(text(at=[5, 5]))
        self.assertEqual((place["points"], place["drawn"]), ([[5, 5]], True))      # outside the frame, on the sheet: still drawn
        self.assertAlmostEqual(place["box"]["x"] + place["box"]["w"] / 2, 5, places=1)

    def test_a_note_held_on_the_map_lies_where_its_place_is_drawn(self):
        place = self.one(text(anchor="map", at=[121.0, 24.0]))
        self.assertEqual((place["points"], place["drawn"]), ([[60.0, 120.0]], True))

    def test_a_note_held_on_the_map_is_not_drawn_once_any_of_it_leaves_the_frame(self):
        arrow = {"type": "arrow", "anchor": "map", "from": [121.0, 24.0], "to": [123.5, 24.0]}
        place = self.one(arrow)
        self.assertEqual(place["drawn"], False)
        self.assertEqual(len(place["points"]), 2)          # the page still learns where it would be

    def test_on_a_world_map_a_note_held_on_the_map_has_no_place(self):
        place = self.one(text(anchor="map", at=[121.0, 24.0]), to_page=None)
        self.assertEqual((place["points"], place["box"], place["drawn"]), ([], None, False))

    def test_a_note_held_on_the_page_is_drawn_only_while_some_of_it_is_on_the_sheet(self):
        self.assertTrue(self.one(text(at=[119, 239]))["drawn"])         # its box reaches onto the sheet's corner
        self.assertFalse(self.one(text(at=[900, 900]))["drawn"])
        self.assertFalse(self.one({"type": "box", "anchor": "page", "from": [500, 500], "to": [1900, 1900]})["drawn"])
        self.assertTrue(self.one({"type": "box", "anchor": "page", "from": [-50, -50], "to": [10, 10]})["drawn"])

    def test_words_in_latin_capitals_and_bold_get_room_enough(self):
        plain, bold = self.one(text(text="ABCDEFGH 2024")), self.one(text(text="ABCDEFGH 2024", bold=True))
        type_mm = notes.TEXT_SIZES["medium"] * sheet.POINT_MM
        self.assertGreater(plain["box"]["w"], 13 * 0.6 * type_mm)
        self.assertGreater(bold["box"]["w"], plain["box"]["w"])

    def test_a_text_with_no_words_yet_is_placed_but_not_drawn(self):
        place = self.one(text(text=""))
        self.assertEqual(place["drawn"], False)
        self.assertGreater(place["box"]["w"], 0)

    def test_a_larger_or_longer_text_takes_a_larger_box(self):
        small, large, long = (self.one(text(size="small")), self.one(text(size="large")), self.one(text(text="玉山國家公園管理處")))
        self.assertGreater(large["box"]["h"], small["box"]["h"])
        self.assertGreater(long["box"]["w"], self.one(text())["box"]["w"])

    def test_a_level_line_still_has_a_box_the_engine_will_take(self):
        place = self.one({"type": "line", "anchor": "page", "from": [20, 50], "to": [80, 50]})
        self.assertEqual((place["box"]["w"], place["box"]["h"]), (60, notes.FLAT))


class LineLookTest(unittest.TestCase):
    """The engine calls the right-hand end of a line its end, and the lower end of an upright one."""

    def test_the_lean_follows_the_two_ends(self):
        cases = {((0, 10), (10, 0)): "rising", ((10, 0), (0, 10)): "rising", ((0, 0), (10, 10)): "falling", ((10, 10), (0, 0)): "falling",
                 ((0, 5), (10, 5)): "horizontal", ((5, 0), (5, 10)): "vertical"}
        for (start, end), lean in cases.items():
            self.assertEqual(notes.line_look(list(start), list(end), False), {"dir": lean, "head": "none"}, (start, end))

    def test_the_head_is_at_the_end_the_arrow_points_to(self):
        cases = {((0, 10), (10, 0)): "end", ((10, 0), (0, 10)): "start", ((0, 0), (10, 10)): "end", ((10, 10), (0, 0)): "start",
                 ((0, 5), (10, 5)): "end", ((10, 5), (0, 5)): "start", ((5, 0), (5, 10)): "end", ((5, 10), (5, 0)): "start"}
        for (start, end), head in cases.items():
            self.assertEqual(notes.line_look(list(start), list(end), True)["head"], head, (start, end))


class DrawTest(unittest.TestCase):
    def drawn(self, *given) -> list:
        made = notes.normalize(list(given))
        paper = sheet.Sheet("Noto Sans TC", 210, 297)
        before = len(paper.commands)
        notes.draw(paper, made, notes.placed(made, FRAME, TO_PAGE, PAGE))
        return [json.loads(c.split("=", 1)[1]) for c in paper.commands[before:] if c != "--cmd"]

    def test_a_text_is_its_words_centred_over_a_pale_backing(self):
        backing, words = self.drawn(text(bold=True, colour="#aa0000"))
        self.assertEqual((backing["kind"], backing["fill"]), ("rectangle", notes.BACKING))
        self.assertEqual((words["kind"], words["text"], words["align"], words["bold"], words["color"]), ("text", "玉山", "center", True, "#aa0000"))
        self.assertEqual((words["x"], words["w"]), (backing["x"], backing["w"]))

    def test_the_backing_has_an_outline_the_engine_will_take_though_none_shows(self):
        backing = self.drawn(text())[0]
        self.assertGreater(backing["width"], 0)
        self.assertTrue(backing["color"].endswith("00"))

    def test_a_text_can_go_without_its_backing(self):
        self.assertEqual([e["kind"] for e in self.drawn(text(backed=False))], ["text"])

    def test_an_arrow_is_a_line_with_a_head_and_a_line_has_none(self):
        arrow, line = self.drawn({"type": "arrow", "from": [20, 80], "to": [60, 40], "width": "thick"}, {"type": "line", "from": [20, 80], "to": [60, 40]})
        self.assertEqual((arrow["kind"], arrow["dir"], arrow["head"], arrow["width"]), ("line", "rising", "end", 2.0))
        self.assertEqual((arrow["x"], arrow["y"], arrow["w"], arrow["h"]), (20, 40, 40, 40))
        self.assertEqual(line["head"], "none")

    def test_a_box_and_an_ellipse_are_outlines_unless_filled(self):
        box, ellipse = self.drawn({"type": "box", "from": [20, 40], "to": [60, 80]}, {"type": "ellipse", "from": [20, 40], "to": [60, 80], "filled": True})
        self.assertEqual((box["kind"], box["fill"][-2:], ellipse["kind"], ellipse["fill"][-2:]), ("rectangle", "00", "ellipse", notes.SOFT_FILL))

    def test_what_is_not_to_be_drawn_adds_nothing(self):
        self.assertEqual(self.drawn(text(text=""), text(anchor="map", at=[125.0, 24.0])), [])


if __name__ == "__main__":
    unittest.main()

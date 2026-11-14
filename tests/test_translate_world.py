import unittest

from geomaps import catalog, sheet, translate_world as world

FRAME = sheet.Rect(12, 30, 273, 160)


class BoxTest(unittest.TestCase):
    def test_all_continents_is_the_whole_world(self):
        self.assertEqual(world.box_of(list(catalog.CONTINENTS)), catalog.WORLD_BOX)

    def test_one_continent_is_its_own_box(self):
        self.assertEqual(world.box_of(["非洲"]), catalog.CONTINENTS["非洲"][0])

    def test_continents_far_apart_fall_back_to_the_world(self):
        self.assertEqual(world.box_of(["亞洲", "北美洲"]), catalog.WORLD_BOX)

    def test_neighbours_share_a_box(self):
        box = world.box_of(["歐洲", "非洲"])
        self.assertLess(box[2] - box[0], catalog.WHOLE_WORLD_SPAN)


class FitTest(unittest.TestCase):
    def test_world_map_is_centred_where_asked(self):
        self.assertEqual(world.fit(catalog.WORLD_BOX, FRAME, "robinson", 150).center[0], 150)
        self.assertEqual(world.fit(catalog.WORLD_BOX, FRAME, "robinson", 0).center[0], 0)

    def test_a_continent_is_centred_on_itself(self):
        box = catalog.CONTINENTS["非洲"][0]
        self.assertEqual(world.fit(box, FRAME, "robinson", None).center, [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2])

    def test_the_whole_width_fits(self):
        view = world.fit(catalog.WORLD_BOX, FRAME, "robinson", 0)
        self.assertLessEqual(360 * world.DEGREE_METRES / view.scale * 1000, FRAME.w)

    def test_mercator_needs_more_room_for_high_latitudes(self):
        tall = sheet.Rect(12, 30, 400, 100)
        self.assertGreater(world.fit(catalog.WORLD_BOX, tall, "mercator", 0).scale, world.fit(catalog.WORLD_BOX, tall, "robinson", 0).scale)

    def test_mercator_latitude_is_clamped(self):
        self.assertEqual(world.mercator_y(89.9), world.mercator_y(world.MERCATOR_LIMIT))
        self.assertAlmostEqual(world.mercator_y(0), 0)


class VisibleRectTest(unittest.TestCase):
    def test_a_fitted_world_shows_the_whole_span_of_the_map(self):
        view = world.fit(catalog.WORLD_BOX, FRAME, "robinson", 150)
        west, _, east, _ = world.visible_rect(view, FRAME, "robinson", 150, inset=1.0)
        self.assertEqual((west, east), (-30, 330))

    def test_zooming_in_narrows_it_around_the_centre(self):
        west, south, east, north = world.visible_rect(sheet.View([121, 24], 20_000_000), FRAME, "robinson", 150)
        self.assertTrue(west < 121 < east and south < 24 < north)
        self.assertLess(east - west, 60)

    def test_a_centre_past_the_date_line_is_read_in_the_maps_own_longitudes(self):
        west, _, east, _ = world.visible_rect(sheet.View([-160, 0], 20_000_000), FRAME, "robinson", 150)
        self.assertTrue(west < 200 < east)

    def test_more_longitude_fits_in_the_frame_at_high_latitudes(self):
        low = world.visible_rect(sheet.View([150, 0], 30_000_000), FRAME, "robinson", 150)
        high = world.visible_rect(sheet.View([150, 60], 30_000_000), FRAME, "robinson", 150)
        self.assertGreater(high[2] - high[0], low[2] - low[0])
        self.assertAlmostEqual(world.parallel_length(0), 1.0)
        self.assertAlmostEqual(world.parallel_length(62.5), (0.7986 + 0.7597) / 2)
        self.assertAlmostEqual(world.parallel_length(-90), 0.5322)

    def test_mercator_latitudes_are_unstretched(self):
        _, south, _, north = world.visible_rect(sheet.View([0, 60], 60_000_000), FRAME, "mercator", 0)
        self.assertTrue(south < 60 < north)
        self.assertLess(north - 60, 60 - south)


class ProjectionTest(unittest.TestCase):
    def recipe(self, projection):
        return {"world": {"projection": projection}}

    def test_pacific_world_is_recentred(self):
        self.assertEqual(world.projection_of(self.recipe("robinson"), True, sheet.View([150, 13], 1)), "robinson +lon_0=150")

    def test_atlantic_world_is_plain(self):
        self.assertEqual(world.projection_of(self.recipe("robinson"), True, sheet.View([0, 13], 1)), "robinson")

    def test_a_region_is_centred_on_itself(self):
        self.assertEqual(world.projection_of(self.recipe("equalEarth"), False, sheet.View([87.5, 22], 1)), "equalEarth +lon_0=88")

    def test_mercator_takes_no_centre(self):
        self.assertEqual(world.projection_of(self.recipe("mercator"), False, sheet.View([87.5, 22], 1)), "mercator")


if __name__ == "__main__":
    unittest.main()

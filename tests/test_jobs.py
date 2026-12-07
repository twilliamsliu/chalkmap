"""The server's record of drawings under way, and waiting a turn at the engine."""
import threading
import unittest

from editor import jobs as running
from geomaps import engine


class JobsTest(unittest.TestCase):
    def test_a_named_job_is_found_until_it_is_closed(self):
        jobs = running.Jobs()
        watch = jobs.open("a")
        self.assertIs(jobs.find("a"), watch)
        jobs.close(watch)
        self.assertIsNone(jobs.find("a"))

    def test_a_job_without_a_usable_name_is_not_kept(self):
        jobs = running.Jobs()
        for name in (None, "", 7, "x" * (running.MAX_JOB_NAME + 1), ["a"]):
            jobs.open(name)
            self.assertIsNone(jobs.find(name))

    def test_a_name_in_use_stays_with_the_first(self):
        jobs = running.Jobs()
        first = jobs.open("a")
        second = jobs.open("a")
        self.assertIs(jobs.find("a"), first)
        jobs.close(second)
        self.assertIs(jobs.find("a"), first)

    def test_closing_one_leaves_the_others(self):
        jobs = running.Jobs()
        first, second = jobs.open("a"), jobs.open("b")
        jobs.close(first)
        self.assertIs(jobs.find("b"), second)


class TakeTurnTest(unittest.TestCase):
    def test_a_free_engine_is_taken_at_once(self):
        watch = engine.Watch()
        running.take_turn(watch)
        self.addCleanup(running.let_go)
        self.assertTrue(running.ENGINE.locked())
        self.assertEqual(watch.stage, running.STAGE_STARTING)

    def test_called_off_while_waiting_it_gives_up_without_the_engine(self):
        running.ENGINE.acquire()
        self.addCleanup(running.ENGINE.release)
        watch = engine.Watch()
        threading.Timer(0.2, watch.cancel).start()
        with self.assertRaises(engine.Cancelled):
            running.take_turn(watch)
        self.assertEqual(watch.stage, running.STAGE_WAITING)


if __name__ == "__main__":
    unittest.main()


class BackgroundTurnTest(unittest.TestCase):
    """The template wall's pictures give way to the maps someone waits on."""

    def test_a_picture_waits_while_a_map_is_drawn(self):
        running.take_turn(engine.Watch())
        took = threading.Event()

        def picture():
            with running.background_turn(engine.Watch()):
                took.set()
        threading.Thread(target=picture, daemon=True).start()
        self.assertFalse(took.wait(0.6))                    # the map holds the engine
        running.let_go()
        self.assertTrue(took.wait(3))

    def test_a_map_calls_off_the_picture_being_drawn_and_goes_first(self):
        drawing, stopped = threading.Event(), threading.Event()
        picture_watch = engine.Watch()

        def picture():
            with running.background_turn(picture_watch):
                drawing.set()
                while not picture_watch.cancelled:          # as the engine checks while it draws
                    threading.Event().wait(0.05)
                stopped.set()
        threading.Thread(target=picture, daemon=True).start()
        self.assertTrue(drawing.wait(3))
        map_watch = engine.Watch()
        running.take_turn(map_watch)                         # calls the picture off, then gets the engine
        self.addCleanup(running.let_go)
        self.assertTrue(stopped.is_set())
        self.assertEqual(map_watch.stage, running.STAGE_STARTING)

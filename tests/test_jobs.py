"""The server's record of drawings under way, and waiting a turn at the engine."""
import threading
import unittest

from editor import server
from geomaps import engine


class JobsTest(unittest.TestCase):
    def test_a_named_job_is_found_until_it_is_closed(self):
        jobs = server.Jobs()
        watch = jobs.open("a")
        self.assertIs(jobs.find("a"), watch)
        jobs.close(watch)
        self.assertIsNone(jobs.find("a"))

    def test_a_job_without_a_usable_name_is_not_kept(self):
        jobs = server.Jobs()
        for name in (None, "", 7, "x" * (server.MAX_JOB_NAME + 1), ["a"]):
            jobs.open(name)
            self.assertIsNone(jobs.find(name))

    def test_a_name_in_use_stays_with_the_first(self):
        jobs = server.Jobs()
        first = jobs.open("a")
        second = jobs.open("a")
        self.assertIs(jobs.find("a"), first)
        jobs.close(second)
        self.assertIs(jobs.find("a"), first)

    def test_closing_one_leaves_the_others(self):
        jobs = server.Jobs()
        first, second = jobs.open("a"), jobs.open("b")
        jobs.close(first)
        self.assertIs(jobs.find("b"), second)


class TakeTurnTest(unittest.TestCase):
    def test_a_free_engine_is_taken_at_once(self):
        watch = engine.Watch()
        server.take_turn(watch)
        self.addCleanup(server.ENGINE.release)
        self.assertTrue(server.ENGINE.locked())
        self.assertEqual(watch.stage, server.STAGE_STARTING)

    def test_called_off_while_waiting_it_gives_up_without_the_engine(self):
        server.ENGINE.acquire()
        self.addCleanup(server.ENGINE.release)
        watch = engine.Watch()
        threading.Timer(0.2, watch.cancel).start()
        with self.assertRaises(engine.Cancelled):
            server.take_turn(watch)
        self.assertEqual(watch.stage, server.STAGE_WAITING)


if __name__ == "__main__":
    unittest.main()

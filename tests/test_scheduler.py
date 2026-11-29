'''
Unit tests of the fair queue, without a server:

    python3 -m unittest tests.test_scheduler
'''

import time
import unittest
from types import SimpleNamespace

from scheduler import Scheduler


def project(client_id, name, weight=1):
    return SimpleNamespace(client_id=client_id, name=name, pending=[], busy=False, active=time.time(),
                           weight=weight, queued=0)


class SchedulerTest(unittest.TestCase):
    def setUp(self):
        self.started = []
        self.evicted = []

    def scheduler(self, max_runs, per_client=2, idle_limit=1000, capacity=float("inf"), patience=1000):
        def evict(p):
            self.evicted.append(p.name)
            self.sched.release(p)

        self.sched = Scheduler(max_runs, per_client, idle_limit, evict, lambda: capacity, patience)
        return self.sched

    def submit(self, p):
        return self.sched.submit(p, lambda: self.started.append(p.name))

    def release(self, p):
        self.sched.release(p)
        time.sleep(0.05)  # queued work starts in a thread of its own

    def test_runs_at_once_up_to_the_limit(self):
        self.scheduler(max_runs=2)
        a, b, c = project(1, "a"), project(2, "b"), project(3, "c")

        self.assertTrue(self.submit(a))
        self.assertTrue(self.submit(b))
        self.assertFalse(self.submit(c))
        self.assertEqual(self.started, ["a", "b"])

        self.release(a)
        self.assertEqual(self.started, ["a", "b", "c"])

    def test_clients_take_turns(self):
        self.scheduler(max_runs=1)
        many = [project(1, "a%d" % i) for i in range(1, 5)]
        other = project(2, "b1")

        for p in many + [other]:
            self.submit(p)

        for name in ("a1", "b1", "a2", "a3"):
            self.release(next(p for p in self.sched.running if p.name == name))

        # first come, first served would start b1 last
        self.assertEqual(self.started, ["a1", "b1", "a2", "a3", "a4"])

    def test_limit_per_client(self):
        self.scheduler(max_runs=10, per_client=2)
        a = [project(1, "a%d" % i) for i in range(1, 4)]

        self.assertEqual([self.submit(p) for p in a], [True, True, False])
        self.assertTrue(self.submit(project(2, "b1")))

        self.release(a[0])
        self.assertEqual(self.started, ["a1", "a2", "b1", "a3"])

    def test_released_while_waiting(self):
        self.scheduler(max_runs=1)
        a, b, c = project(1, "a"), project(2, "b"), project(3, "c")

        for p in (a, b, c):
            self.submit(p)

        self.release(b)
        self.release(a)
        self.assertEqual(self.started, ["a", "c"])

    def test_more_work_for_a_project_with_a_slot_runs_at_once(self):
        self.scheduler(max_runs=1)
        a = project(1, "a")

        self.assertTrue(self.submit(a))
        self.assertTrue(self.submit(a))
        self.assertEqual(self.started, ["a", "a"])

    def test_idle_project_is_evicted_only_when_others_wait(self):
        self.scheduler(max_runs=1, idle_limit=0.1)
        a, b = project(1, "a"), project(2, "b")

        self.submit(a)
        time.sleep(0.2)
        self.sched.dispatch()
        self.assertEqual(self.evicted, [])  # idle, but nobody waits

        self.submit(b)
        time.sleep(0.05)
        self.assertEqual(self.evicted, ["a"])
        self.assertEqual(self.started, ["a", "b"])

    def test_weights_have_to_fit_into_the_capacity(self):
        self.scheduler(max_runs=10, capacity=100)
        heavy1, heavy2, light = project(1, "heavy1", 60), project(2, "heavy2", 60), project(3, "light", 30)

        self.assertTrue(self.submit(heavy1))
        self.assertFalse(self.submit(heavy2))  # 120 > 100
        self.assertTrue(self.submit(light))    # 90 fit, it overtakes heavy2

        self.release(heavy1)
        self.assertEqual(self.started, ["heavy1", "light", "heavy2"])

    def test_nothing_overtakes_a_project_that_waited_long(self):
        self.scheduler(max_runs=10, capacity=100, patience=0.1)
        heavy1, heavy2, light = project(1, "heavy1", 60), project(2, "heavy2", 60), project(3, "light", 30)

        self.submit(heavy1)
        self.submit(heavy2)
        time.sleep(0.2)
        self.assertFalse(self.submit(light))

        self.release(heavy1)
        self.assertEqual(self.started, ["heavy1", "heavy2", "light"])

    def test_a_single_project_runs_whatever_it_weighs(self):
        self.scheduler(max_runs=10, capacity=100)
        self.assertTrue(self.submit(project(1, "huge", 500)))

    def test_lower_weight_of_a_running_project_makes_room(self):
        self.scheduler(max_runs=10, capacity=100)
        a, b = project(1, "a", 80), project(2, "b", 80)

        self.submit(a)
        self.assertFalse(self.submit(b))
        a.weight = 5  # measured: it needs far less than estimated
        self.sched.dispatch()
        time.sleep(0.05)
        self.assertEqual(self.started, ["a", "b"])

    def test_heaviest_idle_project_is_evicted_for_memory(self):
        self.scheduler(max_runs=10, capacity=100, idle_limit=0.1)
        small, big, new = project(1, "small", 5), project(2, "big", 80), project(3, "new", 50)

        self.submit(small)
        self.submit(big)
        time.sleep(0.2)
        self.submit(new)
        time.sleep(0.05)
        self.assertEqual(self.evicted, ["big"])
        self.assertEqual(self.started, ["small", "big", "new"])

    def test_busy_project_is_not_evicted(self):
        self.scheduler(max_runs=1, idle_limit=0.1)
        a, b = project(1, "a"), project(2, "b")

        self.submit(a)
        a.busy = True
        time.sleep(0.2)
        self.submit(b)
        time.sleep(0.05)
        self.assertEqual(self.evicted, [])
        self.assertEqual(self.started, ["a"])


if __name__ == "__main__":
    unittest.main()

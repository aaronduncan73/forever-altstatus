import unittest

from forever_app.maps.mapview import Latest, coordinates, zone_box


class MapView(unittest.TestCase):
    def test_zone_and_margin(self):
        zone = zone_box((0, -10, -10, 110, 110), (0, 0, 0, 100, 100))
        rect = (5, 30, 1200, 960)
        for x, y, label in ((105, 110, "0.0, 0.0"), (1105, 110, "100.0, 0.0"),
                            (605, 510, "50.0, 50.0"), (105, 910, "0.0, 100.0"),
                            (1105, 910, "100.0, 100.0"), (104, 311, ""), (600, 911, "")):
            self.assertEqual(coordinates(x, y, rect, zone), label)

    def test_floor_letterbox_and_pan(self):
        self.assertEqual(coordinates(200, 99, (0, 100, 400, 200)), "")
        self.assertEqual(coordinates(200, 200, (0, 100, 400, 200)), "50.0, 50.0")
        self.assertEqual(coordinates(323, 418, (-100, -200, 1000, 1000)), "42.3, 61.8")
        self.assertEqual(coordinates(0, 0, None), "")

    def test_only_latest_motion(self):
        jobs, seen = {}, []

        class Clock:
            def after(self, ms, fn):
                jobs[len(jobs)] = (ms, fn)
                return len(jobs)-1

            def after_cancel(self, token):
                jobs.pop(token)

        timer = Latest(Clock(), seen.append)
        for n in range(500):
            timer.put(n)
        self.assertEqual(len(jobs), 1)
        delay, call = jobs.pop(0)
        self.assertEqual(delay, 33)
        call()
        self.assertEqual(seen, [499])
        timer.put(501)
        timer.cancel()
        self.assertFalse(jobs)

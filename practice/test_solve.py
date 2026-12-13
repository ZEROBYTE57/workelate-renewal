"""Boundary cases and live changes for the four exercises.  python -m unittest"""
import itertools
import unittest
from pathlib import Path

from solve import ALL_BY, BACKOFF, FAIL, Context, Memory, People, read, rush, rush_report

DATA = Path(__file__).parent / "data/1000"


class PeopleTest(unittest.TestCase):
    def test_deactivation_after_preview(self):
        people = People(DATA)
        q = {"q": "x", "org": "TW", "caller": "U00804", "name": " priya RAO ", "route": "R017", "role": "marshal"}
        a = people.answer(q)
        self.assertEqual("match", a["action"])
        self.assertEqual("ask", people.answer(dict(q, role=None))["action"])
        self.assertEqual("none", people.answer(dict(q, name="Priya"))["action"])
        people.directory.put(dict(people.directory.rows["TW", a["user"]], active=False))
        self.assertEqual(("none", None), (people.answer(q)["action"], people.answer(q)["user"]))


    def test_other_operator_may_reuse_a_user_id(self):
        people = People(DATA)
        q = {"q": "x", "org": "TW", "caller": "U00804", "name": "Priya Rao", "route": "R017", "role": "marshal"}
        a = people.answer(q)
        people.directory.put(dict(people.directory.rows["TW", a["user"]], org="ZZ", name="Someone Else"))
        self.assertEqual(a, people.answer(q))


class MemoryTest(unittest.TestCase):
    def test_cache_hit_rechecks_deletion(self):
        m = Memory(DATA)
        m.put({"id": "f", "org": "TW", "route": "R017", "owner": "V", "field": "note", "value": "secret",
               "start": "08:40", "end": None, "forgot_at": "08:55", "revoked_at": None})
        q = {"q": "x", "org": "TW", "route": "R017", "viewer": "V", "at": "08:54", "as_of": "08:43"}
        self.assertEqual(("secret", 4), (m.answer(q)["note"], m.answer(q)["gate"]))
        before = m.hits
        later = m.answer(dict(q, at="08:55"))
        self.assertEqual(before + 1, m.hits)
        self.assertEqual((None, 4), (later["note"], later["gate"]))
        self.assertNotIn("f", later["sources"])
        self.assertNotIn("secret", m.say(dict(q, at="08:55")))

    def test_late_change_clears_the_cache(self):
        m = Memory(DATA)
        q = {"q": "x", "org": "TW", "route": "R017", "viewer": "V", "at": "08:43", "as_of": None}
        self.assertEqual(4, m.answer(q)["gate"])
        fact = m.facts.rows[m.answer(q)["sources"][0]]
        self.assertFalse(m.put(dict(fact)))
        self.assertTrue(m.put(dict(fact, value=9)))
        self.assertEqual(9, m.answer(q)["gate"])


class ContextTest(unittest.TestCase):
    def test_no_other_choice_fits_more_topics(self):
        c = Context(DATA)
        for q in read(DATA, "context_queries"):
            a = c.answer(q)
            if a["action"] == "hold":
                self.assertEqual(a["citations"], a["packed"])
                continue
            guides = [b for b in c.blocks.get((q["org"], q["route"], q["day"])) if b["kind"] == "guide"
                      and b["readable"] and b["state"] == "approved" and b["gate"] == a["gate"]]
            left = q["budget"] - sum(c.blocks.rows[i]["cost"] for i in a["citations"])
            best = max(len(s) for n in range(len(guides) + 1) for s in itertools.combinations(guides, n)
                       if sum(b["cost"] for b in s) <= left and len({b["topic"] for b in s}) == n)
            self.assertEqual(best, len(a["packed"]) - 2)

    def test_losing_permission_stops_the_print(self):
        c = Context(DATA)
        q = next(q for q in read(DATA, "context_queries") if q["route"] == "R017")
        sheet, board = c.answer(q)["citations"]
        c.blocks.put(dict(c.blocks.rows[board], readable=False))
        a = c.answer(q)
        self.assertEqual(("hold", None, [sheet]), (a["action"], a["gate"], a["citations"]))


class RushTest(unittest.TestCase):
    def test_full_briefs_reach_the_ceiling(self):
        for workers in (20, 24):
            rows, ceiling = rush(DATA.parent / "10000", workers)
            report = rush_report(rows)
            self.assertEqual(ceiling, report["full"])
            self.assertLessEqual(report["last_ms"], ALL_BY)

    def test_one_delivery_each_and_backoff(self):
        rows, _ = rush(DATA)
        sent = {}
        for r in rows:
            sent.setdefault(r["user"], []).append(r["start_ms"])
        for j in read(DATA, "jobs"):
            starts = sorted(sent[j["user"]])
            self.assertEqual(1 + j["fail_first"], len(starts))
            if j["fail_first"]:
                self.assertGreaterEqual(starts[1], starts[0] + FAIL + BACKOFF)

    def test_impossible_load_is_refused(self):
        with self.assertRaises(ValueError):
            rush(DATA.parent / "10000", 15)


if __name__ == "__main__":
    unittest.main()

"""Boundary cases and live changes on the Pune renewal.  python -m unittest"""
import json
import random
import unittest
from pathlib import Path

from solve import Case, KEYS, ReminderBoard, ScanStore, Store, basis_points, load, read, rupees

PILOT = Path(__file__).parent / "data/1000/renewal"
TASK, LEENA, ROOM = "x79d7179279ab", "xaa10b75e30fd", "room0d8cfacf8903"
DESK = "pune.nights@copperleaf.example"
ARJUN, NISHA = "arjun.mehta.cceb75b3@tamarind.example", "nisha.paul.09ec3b00@tamarind.example"
VP, OTHER_VP, FINANCE = "x39d0d89b2229", "xcc1235e0f83d", "xfc80735f88ac"
R2 = "xd45d4a1e193d"


def t(hhmm):
    return "2026-12-14T%s+05:30" % hhmm


class Pune(unittest.TestCase):
    def setUp(self):
        self.store = load(PILOT)

    def ask(self, at="16:12", viewer=LEENA):
        return Case(self.store, {"id": "q", "org": "TW", "viewer": viewer, "task": TASK, "at": t(at), "text": ""}).answer()

    def put(self, table, id, at, **row):
        return self.store.put(table, dict({"id": id, "org": "TW", "room": ROOM, "at": t(at)}, **row))

    def mail(self, id, at, sender=ARJUN, to=DESK, body="HOLD PN-N12 / please", delivery="delivered"):
        return self.put("mail", id, at, thread="t", sender=sender, to=to, subject="", body=body, delivery=delivery, files=[])

    def test_access_is_checked_at_question_time(self):
        self.put("access", "revoke", "16:30", viewer=LEENA, state="revoke")
        self.assertIsNotNone(self.ask("16:29")["agreement"])
        self.assertEqual([None] * 5, list(self.ask("16:30").values())[1:])
        self.assertEqual([None] * 5, list(self.ask(viewer="nobody").values())[1:])

    def test_request_must_meet_every_condition(self):
        bad = [dict(delivery="bounced"), dict(delivery="draft"), dict(to="desk@copperleaf.example"),
               dict(body="HOLD PN-N12-B / please"), dict(body="Re: HOLD PN-N12 / please"), dict(sender=NISHA)]
        for i, change in enumerate(bad):
            self.mail("bad%d" % i, "16:10", **change)
            self.assertIsNone(self.ask()["followup"]["receipt"], change)
        self.mail("good", "16:11")
        a = self.ask()
        self.assertEqual(("good", "late"), (a["followup"]["receipt"], a["followup"]["state"]))
        self.assertEqual(("closed", "cancel", None), (a["next"]["action"], a["next"]["reminder"], a["next"]["ring"]))

    def test_owner_is_judged_when_the_message_was_sent(self):
        self.mail("old-owner", "16:21")  # Nisha accepted at 16:20
        self.assertIsNone(self.ask("16:24")["followup"]["receipt"])
        self.mail("just-before", "16:19")
        self.assertEqual("just-before", self.ask("16:24")["followup"]["receipt"])

    def test_cut_off_is_exclusive(self):
        self.store.put("mail", dict(self.store.rows["mail"]["x1621e74b446a"], delivery="bounced"))
        self.mail("on-time", "17:00", sender=NISHA)
        a = self.ask("17:00")
        self.assertEqual(("expired", None), (a["followup"]["state"], a["followup"]["receipt"]))
        self.assertEqual(("escalate", "cancel"), (a["next"]["action"], a["next"]["reminder"]))
        self.mail("on-time", "16:59", sender=NISHA)
        self.assertEqual("on-time", self.ask("17:00")["followup"]["receipt"])

    def test_promise_time_is_inclusive(self):
        self.mail("kept", "15:30")
        self.assertEqual("kept", self.ask()["followup"]["state"])

    def test_pause_counts_only_from_this_vp_on_this_task(self):
        say = lambda id, at, writer, text, link=TASK: self.put("chat", id, at, writer=writer, text=text, link=link)
        say("a", "16:05", OTHER_VP, "Pause supplier contact now.")
        say("b", "16:05", VP, "Pause supplier contact now.", link="x6db5beea3554")
        self.assertFalse(self.ask()["approval"]["paused"])
        say("c", "16:06", VP, "Pause supplier contact now.")
        self.assertEqual("pause_contact", self.ask()["next"]["action"])
        say("d", "16:07", VP, "You can contact the supplier again.")
        self.assertEqual("request_hold", self.ask()["next"]["action"])

    def test_above_the_limit_needs_an_exception(self):
        vote = lambda id, at, what: self.put("signoffs", id, at, quote=R2, by=VP, decision=what)
        vote("a", "16:05", "approved")
        self.assertEqual((True, False), (self.ask()["approval"]["over_limit"], self.ask()["approval"]["cleared"]))
        vote("b", "16:06", "exception")
        self.assertEqual("review_price", self.ask()["next"]["action"])
        vote("c", "16:07", "withdrawn")
        self.assertFalse(self.ask()["approval"]["cleared"])

    def test_rate_is_compared_before_rounding(self):
        offer = self.store.rows["documents"][R2]
        policy = dict(self.store.rows["policy"]["xd08f8b22adbc"], max_bps=1000, year_one_limit=10**9)
        self.store.put("policy", policy)
        self.assertFalse(self.ask()["approval"]["over_limit"])  # exactly 10.00%
        self.store.put("documents", dict(offer, text=offer["text"].replace("8,800 | month", "1,05,601 | year")))
        a = self.ask()
        self.assertEqual((1000, True), (a["price"]["bps"], a["approval"]["over_limit"]))

    def test_withdrawn_quote_falls_back_and_stays_out_of_the_trace(self):
        self.store.put("documents", dict(self.store.rows["documents"][R2], access_ends=t("16:12")))
        self.assertEqual("xb4dc5f8e15fa", self.ask()["price"]["quote"])
        q = {"id": "q", "org": "TW", "viewer": LEENA, "task": TASK, "at": t("16:12"), "text": ""}
        self.assertNotIn(R2, Case(self.store, q).explain())

    def test_access_alone_does_not_let_an_analyst_book(self):
        analyst = next(s["id"] for s in self.store.rows["staff"].values() if s["email"].startswith("kavya.rao.49b9ada8"))
        self.put("access", "grant-analyst", "16:10", viewer=analyst, state="grant")
        a = self.ask(viewer=analyst)  # this analyst sent a perfect request at 15:48
        self.assertEqual((None, "request_hold"), (a["followup"]["receipt"], a["next"]["action"]))
        self.mail("from-lead", "16:11", sender=self.store.rows["staff"][LEENA]["email"])
        self.assertEqual("from-lead", self.ask()["followup"]["receipt"])

    def rewrite(self, id, old, new):
        row = self.store.rows["documents"][id]
        self.assertIn(old, row["text"])
        self.store.put("documents", dict(row, text=row["text"].replace(old, new)))

    def test_unreadable_offer_is_never_understated(self):
        line = "Fleet | INR 4,75,200 | month"
        self.rewrite(R2, line, line + " ")
        self.assertEqual(5808000, self.ask()["price"]["annual"])
        for text in ("Fleet | INR 4,75,200.50 | month", "Fleet | INR 14,25,600 | quarter", "Fleet: INR 4,75,200 a month"):
            self.setUp()
            self.rewrite(R2, line, text)
            a = self.ask()
            self.assertEqual((None, False, "request_hold"), (a["price"], a["approval"]["cleared"], a["next"]["action"]), text)

    def test_unreadable_agreement_goes_to_a_person(self):
        source = self.ask()["agreement"]["source"]
        for text in ("Fleet | INR 0 | month", "Fleet | INR four lakh | month"):
            self.setUp()
            self.rewrite(source, "Fleet | INR 4,00,000 | month", text)
            self.assertEqual([None] * 5, list(self.ask().values())[1:], text)

    def test_status_withdrawn_hides_the_offer(self):
        self.store.put("documents", dict(self.store.rows["documents"][R2], status="withdrawn"))
        q = {"id": "q", "org": "TW", "viewer": LEENA, "task": TASK, "at": t("16:12"), "text": ""}
        self.assertNotIn(R2, Case(self.store, q).explain())

    def test_supplier_draft_is_private(self):
        q = {"id": "q", "org": "TW", "viewer": LEENA, "task": TASK, "at": t("16:12"), "text": ""}
        case = Case(self.store, q)
        case.answer()
        draft = case.supplier_draft()
        self.assertTrue(draft.split("\n")[1].startswith("HOLD PN-N12 / "))
        for word in ("INR", "%", "limit", "approv", "VP", "Finance", "price"):
            self.assertNotIn(word, draft)

    def test_replay_keeps_one_reminder(self):
        board = ReminderBoard()
        q = {"org": "TW", "task": TASK}
        self.assertTrue(board.show(q, self.ask()))
        self.assertFalse(board.show(q, self.ask()))
        self.assertEqual(1, len(board.visible))
        self.assertTrue(self.mail("good", "16:11"))
        self.assertFalse(self.mail("good", "16:11"))  # duplicate event
        self.assertTrue(board.show(q, self.ask()))
        self.assertEqual(0, len(board.visible))


class Whole(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual([1, -1, 0, 2], [basis_points(*x) for x in ((1, 20000), (-1, 20000), (1, 20001), (3, 20000))])
        self.assertEqual("INR 52,80,000", rupees(5280000))
        self.assertEqual("INR -800", rupees(-800))

    def test_row_order_and_repeats_do_not_matter(self):
        rows = [(n, r) for n in KEYS for r in read(PILOT, n)]
        random.Random(1).shuffle(rows)
        plain, mixed, scan = load(PILOT), Store(), load(PILOT, ScanStore)
        for name, row in rows + rows[:200]:
            mixed.put(name, row)
        for q in read(PILOT, "questions"):
            answers = {json.dumps(Case(s, q).answer()) for s in (plain, mixed, scan)}
            self.assertEqual(1, len(answers))


if __name__ == "__main__":
    unittest.main()

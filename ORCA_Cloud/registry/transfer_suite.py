"""Use the actual venue HTTP client against an isolated live Django test site."""
import asyncio
from copy import deepcopy
from unittest.mock import patch

from django.test import LiveServerTestCase, override_settings
from django.urls import reverse

from engine import Tournament, generate
# Only integration tests need the local HTTP client.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ORCA_Local"))
from venue_transfer import transfer
from .models import Event, Entry, User, Revision, Team, VenueKey
from .services import create_team, add_robot


class Transfers(LiveServerTestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin@example.org", "test-only")
        self.owner = User.objects.create_user("owner@example.org")
        self.t = Tournament(":memory:")
        self.addCleanup(self.t.store.db.close)
        self.now = 0

    def code(self, user, event=None):
        self.client.force_login(user)
        url = (reverse("connect", args=[event.pk]) if event else
               reverse("connect_offline", args=[self.t.event["uid"]]))
        self.token = self.client.post(url).context["code"]
        self.assertRegex(self.token, r"^[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$")
        self.token = self.token.lower()

    def call(self, operation, **args):
        return asyncio.run(transfer(self.t, dict(operation=operation,code=self.token,**args),
                                    self.live_server_url))

    def send(self, action, generated=None, **args):
        t = self.t
        t.advance(self.now)
        t.apply(dict(action=action, stage=t.match.stage, run=t.match.run, revision=t.match.revision,
                     **args), self.now, generated)

    def play(self, number, goals=1):
        self.send("run", number=number)
        self.send("start")
        self.now += 125
        self.send("set", side="red", key="goal", value=goals)
        self.send("save")

    def finish(self):
        t = self.t
        self.send("pass_all")
        self.send("generate", generate(t.event["robots"],"Standard",1,1,42))
        self.send("finalize")
        if t.event["test"]:
            self.send("remaining")
        else:
            self.play(1)
        self.send("select_alliances")
        for _ in range(min(8, len(t.event["robots"]) // 2)):
            self.send("accept", robot=t.snapshot(self.now, True)["event"]["playoff"]["available"][0])
        self.send("finalize_alliances")
        self.send("configure", kind="double" if t.event["test"] else "single", extended=False, bronze=False)
        self.send("start_bracket")
        if t.event["test"]:
            self.send("simulate_bracket")
        else:
            self.play("F1",0)
            self.play("F1")
        self.send("lock")

    @override_settings(DEV_MODE=True)
    def test_download_simulate_publish(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post("/demo/").status_code,403)
        self.client.force_login(self.admin)
        self.client.post("/demo/", {"game":"OVERLOAD"})
        self.code(self.admin, Event.objects.get())
        self.assertEqual(Team.objects.count(),16)
        count = Entry.objects.filter(status="accepted").count()
        self.assertGreaterEqual(count,16)
        self.assertEqual(Entry.objects.values("robot__team").distinct().count(),16)
        self.assertFalse(Team.objects.filter(name__regex=r"^TEAM [A-P]$").exists())
        response = self.client.post("/api/v1/venue/", {"version":1,"action":"list"},
            content_type="application/json", HTTP_AUTHORIZATION="Bearer "+self.token)
        self.assertEqual(response.status_code,200)
        target = self.call("list")["events"][0]["id"]
        self.call("download",target=target)
        self.assertEqual(self.t.store.codes.get(self.t.event)[0], self.token.upper())
        self.assertTrue(self.t.event["test"])
        self.assertEqual(len(self.t.event["robots"]),count)
        self.finish()
        before = deepcopy(self.t.event)
        with patch("venue_transfer.request",side_effect=ValueError("offline")):
            with self.assertRaises(ValueError):
                self.call("publish")
        self.assertEqual(before,self.t.store.load())
        with override_settings(DEV_MODE=False):
            with self.assertRaises(ValueError):
                self.call("publish")
        self.call("publish")
        self.assertEqual(self.t.event["platform"]["status"],"published")
        self.t.event = before  # lost acknowledgement
        self.call("publish")
        self.assertEqual(Revision.objects.count(),1)
        result = self.client.post("/api/v1/venue/", {"version":1,"action":"list"},
            content_type="application/json", HTTP_AUTHORIZATION="Bearer "+self.token).json()
        self.assertIn("error", result)
        self.assertIsNone(self.t.store.codes.get(self.t.event))
        self.assertContains(self.client.get("/results/%s/" % Revision.objects.get().pk),"Double elimination")
        self.assertNotContains(self.client.get("/teams/%s/" % Team.objects.first().pk),"Rank 1")

    @override_settings(DEV_MODE=False)
    def test_registered_event(self):
        event = Event.objects.create(organizer=self.owner, approved_by=self.admin,
            name="Registered", game="LIFTOFF", date="2026-12-31")
        team = create_team(self.owner,"WAVE","Wave")
        for i in range(5):
            robot = add_robot(self.owner,team.pk,i,"Wave")
            Entry.objects.create(robot=robot,event=event,status="accepted" if i<4 else "waitlisted")
        self.code(self.admin, event)
        self.call("download",target=str(event.pk))
        self.assertEqual(self.t.event["eventId"], event.public_id)
        self.assertEqual(len(self.t.event["robots"]),4)
        self.finish()
        self.call("publish")
        first = Revision.objects.get()
        other = Event.objects.create(organizer=self.owner, name="Other", game="LIFTOFF", date=event.date)
        self.code(self.owner, other)
        for action in ("status", "publish"):
            with self.assertRaises(ValueError):
                self.call(action)
        self.code(self.owner, event)
        self.assertEqual(first.status,"published")
        self.send("reopen")
        self.send("correct",number="F1")
        self.send("set",side="red",key="goal",value=4)
        self.send("save")
        self.send("lock")
        self.call("publish")
        with self.assertRaises(ValueError):
            self.call("publish")
        second = Revision.objects.get(number=2)
        self.assertEqual(second.status,"pending")
        self.client.force_login(self.admin)
        self.client.post(reverse("results",args=[second.pk]),{"decision":"approve"})
        self.code(self.owner, event)
        self.call("status")
        self.assertEqual(self.t.event["platform"]["status"],"published")
        first.refresh_from_db()
        self.assertEqual(first.status,"superseded")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("results",args=[first.pk])).status_code,403)
        self.assertContains(self.client.get(reverse("results",args=[second.pk])),"REVISION 2")

    @override_settings(DEV_MODE=False)
    def test_offline_and_correction(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post("/demo/").status_code,403)
        team = create_team(self.owner, "HAWK","Hawks")
        robot = add_robot(self.owner,team.pk,0,"Bird")
        self.send("new", name="Offline", game="LIFTOFF", date="2026-12-31")
        self.code(self.owner)
        self.send("roster", robots=[dict(id=f"HAWK-{i}",team="Hawks",name="Bird") for i in range(4)])
        self.finish()
        before = deepcopy(self.t.event)
        self.t.event["uid"] = "1" * 32
        with self.assertRaises(ValueError):
            self.call("publish")
        self.t.event = deepcopy(before)
        self.call("publish")
        self.t.event = before
        self.call("publish")
        event = Event.objects.get()
        self.assertEqual(self.t.event["eventId"], event.public_id)
        rev = Revision.objects.get()
        url = reverse("results",args=[rev.pk])
        self.assertEqual(self.client.post(url,{"decision":"approve"}).status_code,403)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code,403)
        self.assertEqual(self.client.get(reverse("event",args=[event.pk])).status_code,404)
        self.client.force_login(self.admin)
        self.client.post(url,{"decision":"approve"})
        self.code(self.owner, event)
        self.call("status")
        self.assertEqual(self.t.event["platform"]["status"],"published")
        self.client.logout()
        self.assertContains(self.client.get(url),"F1-2")
        self.assertContains(self.client.get(reverse("robot",args=[robot.pk])),"Offline")
        self.send("reopen")
        self.send("correct",number="F1")
        self.send("set",side="red",key="goal",value=6)
        self.send("save")
        self.send("lock")
        self.call("publish")
        self.assertEqual(self.t.event["platform"]["status"],"pending")
        self.assertEqual(Event.objects.get().published_id,rev.pk)
        self.client.force_login(self.admin)
        pending = Revision.objects.get(number=2)
        self.client.post(reverse("results",args=[pending.pk]),{"decision":"reject","note":"Check score"})
        self.code(self.owner, event)
        self.call("status")
        self.assertEqual(self.t.event["platform"]["note"],"Check score")
        self.assertEqual(Event.objects.get().published_id,rev.pk)
        self.code(self.admin, event)
        self.call("status")
        self.client.post(reverse("connect",args=[event.pk]), {"revoke":"1"})
        with self.assertRaises(ValueError):
            self.call("status")

    def test_event_scope_and_permissions(self):
        a, b = [Event.objects.create(organizer=self.owner, approved_by=self.admin,
                name=name, game="LIFTOFF", date="2026-12-31") for name in ("A", "B")]
        url = reverse("connect", args=[a.pk])
        page = reverse("event", args=[a.pk])
        self.assertNotContains(self.client.get(page), "Start event")
        self.client.force_login(User.objects.create_user("other@example.org"))
        self.assertNotContains(self.client.get(page), "Start event")
        self.assertEqual(self.client.post(url).status_code, 403)
        self.code(self.owner, a)
        self.assertContains(self.client.get(page), "Start event")
        token_a = self.token
        self.code(self.owner, b)
        token_b = self.token
        self.assertEqual([e["id"] for e in self.call("list")["events"]], [str(b.pk)])
        self.token = token_a
        self.assertEqual([e["id"] for e in self.call("list")["events"]], [str(a.pk)])
        with self.assertRaises(ValueError):
            self.call("download", target=str(b.pk))
        self.code(self.admin, a)
        self.assertContains(self.client.get(page), "Start event")
        self.token = token_a
        with self.assertRaises(ValueError):
            self.call("list")
        self.client.post(url, {"revoke":"1"})
        self.token = token_b
        self.assertEqual(len(self.call("list")["events"]), 1)

    def test_platform_selection(self):
        normal = "http://127.0.0.1:8100"
        dev = "http://127.0.0.1:8101"
        cmd = dict(operation="list", platform=dev, code="ABCD-1234-EFGH")
        with patch("venue_transfer.request", return_value={"events":[]}) as request:
            asyncio.run(transfer(self.t, cmd, normal))
            self.assertEqual(request.call_args.args[0], dev)
            with self.assertRaises(ValueError):
                asyncio.run(transfer(self.t, cmd, self.live_server_url))
            request.assert_called_once()

    @override_settings(DEV_MODE=True)
    def test_live_three_venues_and_recovery(self):
        from live_sync import LiveSync
        from venue_transfer import request, submission
        from .models import LiveSnapshot
        venues = []
        self.client.force_login(self.admin)
        for game in ("OVERLOAD", "LIFTOFF", "OVERLOAD"):
            created = self.client.post("/demo/", {"game":game})
            event = Event.objects.get(public_id=created.url.strip("/").split("/")[-1])
            self.code(self.admin, event)
            self.t = Tournament(":memory:")
            self.addCleanup(self.t.store.db.close)
            self.call("download", target=str(event.pk))
            worker = LiveSync()
            worker.command(self.t.event, dict(operation="connect", code=self.token), self.live_server_url)
            venues.append((event, self.t, worker, self.token))

        async def push_all():
            await asyncio.gather(*(w.push(t, lambda: None) for _, t, w, _ in venues))

        asyncio.run(push_all())
        for event, tournament, worker, token in venues:
            self.assertIsNone(worker.error)
            event.refresh_from_db()
            self.assertEqual(event.source.hex, tournament.event["uid"])
            self.assertEqual(event.live.data["game"], event.game)
            self.assertNotIn(token.upper(), str(tournament.store.load()))
            self.assertNotIn("checks", str(event.live.data))
        self.assertEqual(LiveSnapshot.objects.count(), 3)
        event, self.t, worker, token = venues[0]
        old = dict(action="live", revision=0, sequence=worker.sent, target=str(event.pk),
                   bundle=submission(self.t.event, live=True))
        from django.utils import timezone
        from datetime import timedelta
        LiveSnapshot.objects.filter(event=event).update(last_seen=timezone.now()-timedelta(minutes=2))
        public = reverse("live", args=[event.public_id])
        self.assertContains(self.client.get(public), "Venue updates delayed")
        worker.check_at = 0
        asyncio.run(push_all())
        self.assertFalse(self.client.get(public, {"check":1}).json()["delayed"])
        self.send("pass_all")
        self.send("generate", generate(self.t.event["robots"],"Standard",1,1,42))
        self.send("finalize")
        asyncio.run(push_all())
        self.assertEqual(self.client.get(public).context["on_deck"], 1)
        self.send("run", number=2)
        self.assertNotIn("active", submission(self.t.event, live=True)["event"])
        asyncio.run(push_all())
        page = self.client.get(public)
        self.assertEqual(page.context["on_field"], 2)
        self.assertEqual(page.context["on_deck"], 1)
        self.assertContains(page, "ON FIELD", count=1)
        self.assertContains(page, "ON DECK", count=1)
        self.send("exit")
        with patch("venue_transfer.request", side_effect=ValueError("offline")):
            asyncio.run(push_all())
            self.assertEqual(worker.error, "offline")
            self.send("remaining")
            self.assertTrue(all(m["result"] for m in self.t.store.load()["schedule"]))
        worker.retry_at = 0
        asyncio.run(push_all())
        self.assertIsNone(worker.error)
        snapshot = LiveSnapshot.objects.get(event=event)
        self.assertTrue(all(m["totals"] for m in snapshot.data["qualifications"]))
        self.assertNotContains(self.client.get(public), "ON DECK")
        self.assertNotContains(self.client.get(public), "ON FIELD")
        self.assertEqual(LiveSnapshot.objects.exclude(event=event).filter(sequence=1).count(), 2)
        with self.assertRaisesRegex(ValueError, "behind"):
            request(self.live_server_url, token.upper(), old)
        with self.assertRaises(ValueError):
            request(self.live_server_url, venues[1][3].upper(), old)
        self.send("select_alliances")
        def lost(*args):
            request(*args)
            raise ValueError("lost response")
        with patch("venue_transfer.request", side_effect=lost):
            asyncio.run(push_all())
        self.assertEqual(worker.error, "lost response")
        worker.command(self.t.event, dict(operation="retry"), self.live_server_url)
        asyncio.run(push_all())
        self.assertIsNone(worker.error)
        worker.command(self.t.event, dict(operation="disconnect"), self.live_server_url)
        self.assertIsNone(worker.status(self.t.event))
        self.assertFalse(Revision.objects.exists())


    def test_code_lifetime(self):
        from datetime import timedelta
        from django.utils import timezone
        event = Event.objects.create(organizer=self.owner, approved_by=self.admin,
            name="Lifetime", game="OVERLOAD", date="2027-01-01")
        self.code(self.owner, event)
        issued = VenueKey.objects.get()
        self.assertAlmostEqual((issued.expires-timezone.now()).total_seconds(),86400,delta=10)
        issued.expires = timezone.now()+timedelta(minutes=5)
        issued.save()
        self.call("download",target=str(event.pk))
        issued.refresh_from_db()
        self.assertAlmostEqual((issued.expires-timezone.now()).total_seconds(),86400,delta=10)
        self.assertTrue(issued.downloaded)
        issued.expires = timezone.now()-timedelta(seconds=1)
        issued.save()
        self.t.event = None
        with self.assertRaises(ValueError):
            self.call("list")

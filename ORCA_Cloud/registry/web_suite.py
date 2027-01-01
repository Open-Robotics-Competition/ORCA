from datetime import timedelta

from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from .forms import PolicyForm
from .models import Entry, Event, RegistrationPolicy, User
from .services import add_robot, create_team, set_access


class WebPermissions(TestCase):
    def test_public_ids(self):
        def create(game, date):
            return Event.objects.create(name="Open", game=game, date=date,
                                        organizer=self.owner, approved_by=self.admin)

        first = create("OVERLOAD", "2040-02-01")
        second = create("LIFTOFF", "2040-02-01")
        self.assertEqual(first.public_id, "ORC-OVERLOAD-02-01-2040-1")
        self.assertEqual(second.public_id, "ORC-LIFTOFF-02-01-2040-2")
        self.assertContains(self.client.get("/events/", {"q": second.public_id.lower()}), second.get_absolute_url())
        old_url = first.get_absolute_url()
        first.date = "2040-02-02"
        first.save(update_fields=["date"])
        self.assertEqual(first.public_id, "ORC-OVERLOAD-02-02-2040-1")
        self.assertRedirects(self.client.get(old_url), first.get_absolute_url())
        self.assertEqual(create("OVERLOAD", "2040-02-01").public_id, "ORC-OVERLOAD-02-01-2040-3")
        first.game = "LIFTOFF"
        first.save()
        self.assertEqual(first.public_id, "ORC-LIFTOFF-02-02-2040-1")
        first.approved_by = None
        first.save(update_fields=["approved_by"])
        for url in (old_url, first.get_absolute_url()):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_my_teams_events(self):
        self.client.force_login(self.owner)
        response = self.client.get("/workspace/", follow=True)
        self.assertRedirects(response, "/my-teams-events/", status_code=301)
        self.assertContains(response, "<h1>My teams/events</h1>")

    def test_robot_limits(self):
        form = PolicyForm()
        self.assertEqual(form["capacity"].label, "Capacity")
        self.assertIn('min="1"', str(form["per_team"]))
        self.assertIn('max="10"', str(form["per_team"]))
        for limit, capacity, valid in [(0,24,False), (1,24,True), (10,24,True),
                                       (11,24,False), (5,4,False)]:
            with self.subTest(limit=limit, capacity=capacity):
                policy = PolicyForm(dict(opens="2027-01-01T08:00", closes="2027-01-02T08:00",
                                         per_team=limit, capacity=capacity))
                self.assertEqual(policy.is_valid(), valid, policy.errors)
                if not valid:
                    self.assertIn("per_team", policy.errors)

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin@example.org", "local-fixture")
        cls.owner = User.objects.create_user("owner@example.org")
        cls.other = User.objects.create_user("manager@example.org")
        cls.team = create_team(cls.owner, "A", "Ace")
        cls.a = add_robot(cls.owner, cls.team.pk, 0, "Zero")
        cls.b = add_robot(cls.owner, cls.team.pk, 1, "One")
        now = timezone.now()
        cls.event = Event.objects.create(name="Private Regional", organizer=cls.owner,
                                         date=now.date(), game="OVERLOAD")
        RegistrationPolicy.objects.create(event=cls.event, capacity=2, per_team=2,
                                          opens=now-timedelta(days=1), closes=now+timedelta(days=1))
        cls.url = reverse("event", args=[cls.event.pk])
        cls.action = reverse("event_action", args=[cls.event.pk])
        cls.team_url = reverse("team", args=[cls.team.pk])

    def test_public_privacy_and_review(self):
        self.assertNotContains(self.client.get("/"), self.event.name)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertNotContains(self.client.get(self.team_url), self.owner.email)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get("/reviews/").status_code, 403)
        self.assertEqual(self.client.post(self.action, {"action":"approve"}).status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(self.action, {"action":"return", "note":"Add location"})
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.url), "Add location")
        edit = self.client.get(self.url+"edit/")
        self.assertContains(edit, "All events must be reviewed before being publicly listed.")
        self.assertContains(edit, "Submit for review")
        self.client.post(self.url+"edit/", dict(name="Revised", date=self.event.date, game="OVERLOAD",
                         opens="2027-01-01T08:00", closes="2027-01-02T08:00", capacity=8,
                         per_team=2, location="Gym"))
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/reviews/"), "Revised")
        self.client.post(self.action, {"action":"approve"})
        self.client.logout()
        self.assertContains(self.client.get("/"), "Revised")
        self.assertNotContains(self.client.get(self.url), self.owner.email)

    def test_scoped_permissions(self):
        self.client.force_login(self.owner)
        data = dict(action="access", email=self.other.email, scope="selected", robots=[self.a.pk])
        self.client.post(self.team_url, data)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(self.team_url), self.owner.email)
        self.assertEqual(self.client.post(self.team_url, data).status_code, 403)
        for robot, status in [(self.b, 403), (self.a, 302)]:
            response = self.client.post(self.team_url, dict(action="rename_robot", robot=robot.pk, name="New"))
            self.assertEqual(response.status_code, status)
        self.assertEqual(self.client.post(self.team_url, dict(action="remove_robot", robot=self.a.pk)).status_code, 403)
        self.client.force_login(self.owner)
        self.client.post(self.team_url, dict(data, scope="remove"))
        self.assertFalse(self.a.managers.exists())

    def test_public_accepted_only_and_withdrawal(self):
        self.event.approved_by = self.admin
        self.event.save()
        set_access(self.owner, self.team.pk, self.other, robot_ids=[self.a.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.action, dict(action="register",robot=self.b.pk)).status_code,404)
        self.client.post(self.action, dict(action="register",robot=self.a.pk))
        entry = Entry.objects.get()
        self.assertContains(Client().get(self.url), "A-0")
        self.assertNotContains(Client().get(self.url), self.other.email)
        self.client.post(self.action, dict(action="withdraw",entry=entry.pk))
        self.assertFalse(Entry.objects.exists())
        self.assertEqual(Client(enforce_csrf_checks=True).post("/signup/",{}).status_code,403)

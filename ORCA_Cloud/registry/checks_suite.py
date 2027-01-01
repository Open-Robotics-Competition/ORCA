from datetime import timedelta

from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from .models import Entry, Event, RegistrationPolicy, User
from .services import accept, add_robot, approve_event, create_team, public_events, register, set_access


class RegistryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin@example.org", "admin-fixture")
        cls.owner = User.objects.create_user("Owner@example.org", "owner-fixture")
        cls.member = User.objects.create_user("member@example.org")
        cls.team = create_team(cls.owner, "hawk", "Falcons")
        cls.a = add_robot(cls.owner, cls.team.pk, 0, "Alpha")
        cls.b = add_robot(cls.owner, cls.team.pk, 1, "Beta")
        cls.other = create_team(cls.owner, "OWL", "Owls")
        cls.c = add_robot(cls.owner, cls.other.pk, 1, "Gamma")
        now = timezone.now()
        cls.event = Event.objects.create(organizer=cls.owner, game="OVERLOAD",
                                         date=now.date(), name="Regional")
        cls.policy = RegistrationPolicy.objects.create(event=cls.event, opens=now-timedelta(days=1),
            closes=now+timedelta(days=1), capacity=2, per_team=1)

    def test_account_and_ids(self):
        self.assertEqual(authenticate(email="OWNER@example.org", password="owner-fixture"), self.owner)
        self.assertEqual(self.a.identifier, "HAWK-0")
        with self.assertRaises(ValidationError):
            create_team(self.member, "Hawk", "Other")
        with self.assertRaises(ValidationError):
            add_robot(self.owner, self.team.pk, 10, "Invalid")

    def test_visibility(self):
        offline = Event.objects.create(organizer=self.owner, game="LIFTOFF",
                                       date=self.event.date, name="Offline", offline=True)
        self.assertFalse(public_events().exists())
        with self.assertRaises(PermissionDenied):
            approve_event(self.owner, offline.pk)
        approve_event(self.admin, offline.pk)
        self.assertEqual(public_events().get()["id"], offline.pk)
        self.assertNotIn("organizer", public_events().get())
        for event in (offline, self.event):
            with self.assertRaises(ValidationError):
                register(self.owner, event.pk, self.a.pk)

    def test_delegation(self):
        approve_event(self.admin, self.event.pk)
        set_access(self.owner, self.team.pk, self.member, robot_ids=[self.a.pk])
        register(self.member, self.event.pk, self.a.pk)
        with self.assertRaises(PermissionDenied):
            register(self.member, self.event.pk, self.b.pk)
        with self.assertRaises(PermissionDenied):
            set_access(self.member, self.team.pk, self.member, all_robots=True)
        with self.assertRaises(ValidationError):
            set_access(self.owner, self.team.pk, self.member, robot_ids=[self.c.pk])
        set_access(self.owner, self.team.pk, self.member, all_robots=True)
        add_robot(self.member, self.team.pk, 2, "Spare")
        set_access(self.owner, self.team.pk, self.member)
        with self.assertRaises(PermissionDenied):
            register(self.member, self.event.pk, self.a.pk)

    def test_waitlist_and_limits(self):
        approve_event(self.admin, self.event.pk)
        self.assertEqual(register(self.owner,self.event.pk,self.a.pk).status, Entry.Status.ACCEPTED)
        self.assertEqual(register(self.owner,self.event.pk,self.b.pk).status, Entry.Status.WAITLISTED)
        with self.assertRaises(ValidationError):
            register(self.owner,self.event.pk,self.a.pk)
        self.assertEqual(register(self.owner,self.event.pk,self.c.pk).status, Entry.Status.ACCEPTED)

    def test_manual_capacity_and_window(self):
        approve_event(self.admin, self.event.pk)
        self.policy.automatic = self.policy.waitlist = False
        self.policy.capacity = 1
        self.policy.save()
        a = register(self.owner, self.event.pk, self.a.pk)
        b = register(self.owner, self.event.pk, self.c.pk)
        self.assertEqual(a.status, Entry.Status.PENDING)
        with self.assertRaises(PermissionDenied):
            accept(self.member, self.event.pk, a.pk)
        accept(self.owner, self.event.pk, a.pk)
        with self.assertRaises(ValidationError):
            accept(self.owner, self.event.pk, b.pk)
        with self.assertRaises(ValidationError):
            register(self.owner, self.event.pk, self.b.pk)
        self.policy.waitlist = True
        self.policy.closes = timezone.now()
        self.policy.save()
        with self.assertRaises(ValidationError):
            register(self.owner, self.event.pk, self.b.pk)

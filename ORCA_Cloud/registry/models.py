"""Platform identities and registration. Never use a local event UID as ownership."""
from uuid import uuid4

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.urls import reverse
from django.db.models.functions import Lower, Upper


class AccountManager(BaseUserManager):
    def get_by_natural_key(self, username):
        return self.get(email=username.strip().lower())

    def create_user(self, email, password=None, **fields):
        user = self.model(email=email, **fields)
        user.set_password(password)
        user.full_clean()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **fields):
        fields.update(is_staff=True, is_superuser=True)
        return self.create_user(email, password, **fields)


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = AccountManager()

    def clean(self):
        super().clean()
        self.email = self.email.strip().lower()

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(email=Lower("email")),
                                              name="lowercase_email")]


class Team(models.Model):
    owner = models.ForeignKey(User, on_delete=models.PROTECT)
    prefix = models.CharField(max_length=5, unique=True,
                              validators=[RegexValidator(r"\A[A-Z0-9]{1,5}\Z")])
    name = models.CharField(max_length=30)
    managers = models.ManyToManyField(User, related_name="managed_teams", blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(prefix=Upper("prefix")),
                                              name="uppercase_prefix")]


class Robot(models.Model):
    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    digit = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=15)
    managers = models.ManyToManyField(User, related_name="managed_robots", blank=True)

    @property
    def identifier(self):
        return f"{self.team.prefix}-{self.digit}"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["team", "digit"], name="robot_number"),
            models.CheckConstraint(condition=models.Q(digit__lte=9), name="one_digit"),
        ]


class EventDay(models.Model):
    date = models.DateField(primary_key=True)
    last_number = models.PositiveIntegerField(default=0)

    @classmethod
    def allocate(cls, date):
        # Called inside Event.save's transaction. SQLite uses IMMEDIATE writes.
        day, _ = cls.objects.select_for_update().get_or_create(date=date)
        day.last_number += 1
        day.save(update_fields=["last_number"])
        return day.last_number


class Event(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    public_id = models.CharField(max_length=64, unique=True, editable=False)
    organizer = models.ForeignKey(User, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    date = models.DateField()
    game = models.CharField(max_length=30)
    offline = models.BooleanField(default=False)
    local_reserved = models.BooleanField(default=False)
    test = models.BooleanField(default=False)
    source = models.UUIDField(unique=True, null=True)
    published = models.ForeignKey("Revision", null=True, on_delete=models.PROTECT,
                                  related_name="+")
    location = models.CharField(max_length=150, blank=True)
    description = models.TextField(max_length=2000, blank=True)
    review_note = models.CharField(max_length=500, blank=True, editable=False)
    approved_by = models.ForeignKey(User, null=True, editable=False, related_name="approvals",
                                    on_delete=models.PROTECT)

    def get_absolute_url(self):
        return reverse("public_event", args=[self.public_id])

    @transaction.atomic
    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        if fields is not None and not {"date", "game"}.intersection(fields):
            return super().save(*args, **kwargs)
        old = None if self._state.adding else Event.objects.select_for_update().get(pk=self.pk)
        date = self._meta.get_field("date").to_python(self.date)
        game = self.game
        if old and fields is not None:
            date = date if "date" in fields else old.date
            game = game if "game" in fields else old.game
        if not old or old.date != date or old.game != game:
            number = (old.public_id.rsplit("-", 1)[1] if old and old.date == date
                      else EventDay.allocate(date))
            self.public_id = f"ORC-{game.upper()}-{date:%m-%d-%Y}-{number}"
            if old:
                EventAlias.objects.get_or_create(public_id=old.public_id, event=old)
            if fields is not None:
                kwargs["update_fields"] = set(fields) | {"public_id"}
        else:
            self.public_id = old.public_id
        super().save(*args, **kwargs)

    @property
    def before_registration(self):
        from django.utils import timezone
        return hasattr(self, "policy") and timezone.now() < self.policy.opens

    @property
    def registration_open(self):
        from django.utils import timezone
        return bool(not self.source and self.approved_by_id and hasattr(self, "policy") and
                    self.policy.opens <= timezone.now() < self.policy.closes)


class EventAlias(models.Model):
    public_id = models.CharField(max_length=64, primary_key=True)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)


class RegistrationPolicy(models.Model):
    # Completed offline uploads have no registration window.
    event = models.OneToOneField(Event, on_delete=models.CASCADE, related_name="policy")
    opens = models.DateTimeField()
    closes = models.DateTimeField()
    capacity = models.PositiveIntegerField()
    per_team = models.PositiveIntegerField()
    automatic = models.BooleanField(default=True)
    waitlist = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(opens__lt=models.F("closes")), name="valid_window"),
            models.CheckConstraint(condition=models.Q(per_team__gt=0, per_team__lte=models.F("capacity")),
                                   name="valid_capacity"),
        ]


class Entry(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        ACCEPTED = "accepted"
        WAITLISTED = "waitlisted"

    event = models.ForeignKey(Event, on_delete=models.PROTECT)
    robot = models.ForeignKey(Robot, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status)
    submitted = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event", "robot"], name="one_entry")]


class Revision(models.Model):
    event = models.ForeignKey(Event, related_name="revisions", on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    data = models.JSONField()
    submitted = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, default="pending")
    reviewer = models.ForeignKey(User, null=True, on_delete=models.PROTECT)
    note = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event", "number"], name="one_revision")]


class VenueKey(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    event = models.OneToOneField(Event, null=True, on_delete=models.CASCADE)
    offline_source = models.UUIDField(null=True)
    digest = models.CharField(max_length=64, unique=True)
    expires = models.DateTimeField()
    downloaded = models.BooleanField(default=False)
    upload_digest = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=(
                models.Q(event__isnull=False, offline_source__isnull=True) |
                models.Q(event__isnull=True, offline_source__isnull=False)
            ), name="venue_key_one_event"),
            models.UniqueConstraint(fields=["owner", "offline_source"], name="one_offline_key"),
        ]


class LiveSnapshot(models.Model):
    event = models.OneToOneField(Event, related_name="live", on_delete=models.CASCADE)
    sequence = models.PositiveBigIntegerField()
    data = models.JSONField()
    updated = models.DateTimeField(auto_now=True)
    last_seen = models.DateTimeField(null=True)

    @property
    def delayed(self):
        from django.utils import timezone
        if HostedEvent.objects.filter(event_id=self.event_id).exists():
            return False
        return (timezone.now() - (self.last_seen or self.updated)).total_seconds() > 90


class HostedEvent(models.Model):
    event = models.OneToOneField(Event, related_name="hosted", on_delete=models.CASCADE)
    state = models.JSONField()
    generation = models.UUIDField(default=uuid4)
    secret = models.UUIDField(default=uuid4)
    active = models.BooleanField(default=True)
    serial = models.PositiveBigIntegerField(default=0)
    base = models.PositiveIntegerField(default=0)

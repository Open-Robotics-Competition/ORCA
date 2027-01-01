"""Application operations. Actors must come from a trusted authenticated session."""
import re

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Entry, Event, Robot, Team


def require(actor, allowed):
    if not actor.is_active or not allowed:
        raise PermissionDenied


def create_team(actor, prefix, name):
    require(actor, True)
    if not re.fullmatch("[A-Za-z0-9]{1,5}", prefix.strip()):
        raise ValidationError("Choose 1–5 ASCII letters or digits.")
    team = Team(owner=actor, prefix=prefix.strip().upper(), name=name.strip())
    team.full_clean()
    team.save()
    return team


def add_robot(actor, team_id, digit, name):
    team = Team.objects.get(pk=team_id)
    require(actor, actor.pk == team.owner_id or team.managers.filter(pk=actor.pk).exists())
    robot = Robot(team=team, digit=digit, name=name.strip())
    robot.full_clean()
    robot.save()
    return robot


@transaction.atomic
def set_access(actor, team_id, member, *, all_robots=False, robot_ids=()):
    """Replace this member's grants for one team. An empty set revokes access."""
    team = Team.objects.select_for_update().get(pk=team_id)
    require(actor, actor.pk == team.owner_id and member.pk != actor.pk)
    selected = set(robot_ids)
    robots = list(team.robot_set.all())
    if (all_robots and selected) or not selected.issubset({r.pk for r in robots}):
        raise ValidationError("Choose this team's robots or full team access.")
    if all_robots:
        team.managers.add(member)
    else:
        team.managers.remove(member)
    for robot in robots:
        if robot.pk in selected:
            robot.managers.add(member)
        else:
            robot.managers.remove(member)


def approve_event(actor, event_id):
    require(actor, actor.is_superuser)
    return Event.objects.filter(pk=event_id, approved_by=None, review_note="", source=None).update(approved_by=actor)


def public_events():
    return Event.objects.filter(approved_by__isnull=False).values("id", "name", "game", "date")


def has_space(event, robot):
    accepted = event.entry_set.filter(status=Entry.Status.ACCEPTED)
    return (accepted.count() < event.policy.capacity and
            accepted.filter(robot__team_id=robot.team_id).count() < event.policy.per_team)


@transaction.atomic
def register(actor, event_id, robot_id):
    # Serialize capacity checks with organizer approvals for this event.
    event = Event.objects.select_for_update().get(pk=event_id)
    robot = Robot.objects.select_related("team").get(pk=robot_id)
    require(actor, actor.pk == robot.team.owner_id or
            robot.team.managers.filter(pk=actor.pk).exists() or
            robot.managers.filter(pk=actor.pk).exists())
    if not event.registration_open:
        raise ValidationError("Registration is closed.")
    if event.entry_set.filter(robot=robot).exists():
        raise ValidationError("Robot already entered.")
    if not has_space(event, robot):
        if not event.policy.waitlist:
            raise ValidationError("Registration limit reached.")
        status = Entry.Status.WAITLISTED
    else:
        status = Entry.Status.ACCEPTED if event.policy.automatic else Entry.Status.PENDING
    return Entry.objects.create(event=event, robot=robot, status=status)


@transaction.atomic
def accept(actor, event_id, entry_id):
    event = Event.objects.select_for_update().get(pk=event_id)
    require(actor, actor.pk == event.organizer_id or actor.is_superuser)
    entry = event.entry_set.get(pk=entry_id)
    if (event.source or not event.approved_by_id or entry.status == Entry.Status.ACCEPTED or
            not has_space(event, entry.robot)):
        raise ValidationError("Cannot accept this entry.")
    entry.status = Entry.Status.ACCEPTED
    entry.save(update_fields=["status"])

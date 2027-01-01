from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import forms, services
from .models import Entry, Event, Robot, Team, Revision
from .results import history


def signup(request):
    form = forms.Signup(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            user = form.save()
        except IntegrityError:
            form.add_error("email", "This email is already registered.")
        else:
            login(request, user)
            return redirect("workspace")
    return render(request, "signup.html", {"form": form})


def robots_for(user):
    if not user.is_authenticated:
        return Robot.objects.none()
    return Robot.objects.filter(Q(team__owner=user) | Q(team__managers=user) | Q(managers=user)
                                ).distinct().select_related("team").order_by("team__prefix", "digit")


@login_required
def workspace(request):
    user = request.user
    teams = Team.objects.filter(Q(owner=user) | Q(managers=user) | Q(robot__managers=user)).distinct()
    entries = Entry.objects.filter(robot__in=robots_for(user)).select_related("event", "robot__team")
    return render(request, "workspace.html", dict(teams=teams.order_by("prefix"), entries=entries,
                  events=Event.objects.filter(organizer=user).order_by("date")))


def teams(request):
    q = request.GET.get("q", "").strip()
    rows = Team.objects.filter(Q(prefix__icontains=q) | Q(name__icontains=q))
    return render(request, "teams.html", dict(teams=rows.annotate(total=Count("robot")).order_by("prefix"), q=q))


@login_required
def new_team(request):
    form = forms.TeamForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            obj = services.create_team(request.user, **form.cleaned_data)
            return redirect("team", obj.pk)
        except (ValidationError, IntegrityError):
            form.add_error("prefix", "Choose an unused ID with 1–5 ASCII letters or digits.")
    return render(request, "new_team.html", {"form": form})


def team(request, pk):
    obj = get_object_or_404(Team, pk=pk)
    user = request.user
    owner = user.pk == obj.owner_id
    full = owner or obj.managers.filter(pk=user.pk).exists()
    robots = list(obj.robot_set.order_by("digit"))
    editable = set(robots_for(user).filter(team=obj).values_list("pk", flat=True))
    robot_form = forms.RobotForm()
    access = forms.AccessForm(robots) if owner else None
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "access" and owner:
                access = forms.AccessForm(robots, request.POST)
                if access.is_valid():
                    data = access.cleaned_data
                    ids = list(map(int, data["robots"])) if data["scope"] == "selected" else []
                    services.set_access(user, pk, data["email"], all_robots=data["scope"] == "team",
                                        robot_ids=ids)
                    messages.success(request, "Access updated.")
                    return redirect("team", pk)
            elif action == "add" and full:
                robot_form = forms.RobotForm(request.POST)
                if robot_form.is_valid():
                    services.add_robot(user, pk, **robot_form.cleaned_data)
                    return redirect("team", pk)
            elif action == "rename" and full:
                obj.name = request.POST.get("name", "").strip()
                obj.full_clean()
                obj.save(update_fields=["name"])
                return redirect("team", pk)
            elif action in ("rename_robot", "remove_robot") and user.is_authenticated:
                robot = get_object_or_404(obj.robot_set, pk=number(request, "robot"))
                if robot.pk not in editable:
                    raise PermissionDenied
                if action == "remove_robot":
                    if not full:
                        raise PermissionDenied
                    if robot.entry_set.exists() or any(history([robot])):
                        raise ValidationError("Registered robots cannot be removed.")
                    robot.delete()
                else:
                    robot.name = request.POST.get("name", "").strip()
                    robot.full_clean()
                    robot.save(update_fields=["name"])
                return redirect("team", pk)
            else:
                raise PermissionDenied
        except (IntegrityError, ValidationError) as exc:
            messages.error(request, " ".join(exc.messages) if isinstance(exc, ValidationError)
                           else "Robot number unavailable.")
    return render(request, "team.html", dict(team=obj, owner=owner, full=full, robots=robots,
                  history=history(robots),
                  editable=editable, robot_form=robot_form, access=access))


def number(request, field):
    value = request.POST.get(field, "")
    if not value.isdecimal() or len(value) > 18:
        raise ValidationError("Choose a valid record.")
    return int(value)


def events(request, home=False):
    q = request.GET.get("q", "").strip()
    rows = Event.objects.filter(approved_by__isnull=False).select_related("policy", "live")
    rows = rows.filter(Q(name__icontains=q) | Q(game__icontains=q) | Q(location__icontains=q)
                       | Q(public_id__icontains=q))
    return render(request, "events.html", dict(events=rows.order_by("date"), q=q, home=home))


@login_required
@transaction.atomic
def edit_event(request, pk=None):
    obj = None
    if pk:
        obj = get_object_or_404(Event.objects.select_for_update(), pk=pk, organizer=request.user,
                                approved_by=None, policy__isnull=False)
    data = request.POST if request.method == "POST" else None
    form = forms.EventForm(data, instance=obj)
    policy = forms.PolicyForm(data, instance=obj.policy if obj else None)
    if data is not None and all([form.is_valid(), policy.is_valid()]):
        event = form.save(commit=False)
        event.organizer = request.user
        event.review_note = ""
        event.save()
        policy.instance.event = event
        policy.save()
        messages.success(request, "Submitted for administrator approval.")
        return redirect(event)
    return render(request, "edit_event.html", dict(form=form, policy=policy, editing=bool(pk)))


@login_required
def reviews(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    return render(request, "reviews.html", dict(events=Event.objects.filter(
        approved_by=None, review_note="", source=None).order_by("date"),
        revisions=Revision.objects.filter(status="pending").select_related("event")))


def event(request, pk=None, public_id=None):
    user = request.user
    visible = Event.objects.select_related("policy", "live")
    if not user.is_superuser:
        visible = visible.filter(Q(approved_by__isnull=False) | Q(organizer_id=user.pk))
    if public_id:
        obj = get_object_or_404(visible.distinct(), Q(public_id=public_id.upper()) |
                               Q(eventalias__public_id=public_id.upper()))
        if public_id != obj.public_id:
            return redirect(obj)
    else:
        obj = get_object_or_404(visible, pk=pk)
    manage = user.is_superuser or obj.organizer_id == user.pk
    entries = obj.entry_set.select_related("robot__team").order_by("submitted")
    robots = robots_for(user)
    mine = entries.filter(robot__in=robots)
    accepted = entries.filter(status=Entry.Status.ACCEPTED)
    return render(request, "event.html", dict(event=obj, manage=manage, mine=mine,
                  choices=robots.exclude(entry__event=obj), accepted=accepted,
                  waiting=entries.exclude(status=Entry.Status.ACCEPTED) if manage else []))


@login_required
@require_POST
def event_action(request, pk):
    obj = get_object_or_404(Event, pk=pk)
    actor = request.user
    action = request.POST.get("action")
    try:
        with transaction.atomic():
            if action == "approve":
                if not services.approve_event(actor, pk):
                    raise ValidationError("This request has already been reviewed.")
                message = "Event approved and listed publicly."
            elif action == "return" and actor.is_superuser:
                note = request.POST.get("note", "").strip()
                if not 1 <= len(note) <= 500:
                    raise ValidationError("Provide a review note of up to 500 characters.")
                if not Event.objects.filter(pk=pk, approved_by=None, review_note="").update(review_note=note):
                    raise ValidationError("This request has already been reviewed.")
                message = "Changes requested."
            elif action == "register":
                robot = get_object_or_404(robots_for(actor), pk=number(request, "robot"))
                entry = services.register(actor, pk, robot.pk)
                message = f"{robot.identifier} · {entry.get_status_display()}"
            elif action in ("accept", "withdraw", "decline"):
                obj = Event.objects.select_for_update().get(pk=pk)
                entry = get_object_or_404(obj.entry_set, pk=number(request, "entry"))
                if action == "accept":
                    services.accept(actor, pk, entry.pk)
                    message = "Entry accepted."
                else:
                    if action == "withdraw":
                        if not obj.registration_open or not robots_for(actor).filter(pk=entry.robot_id).exists():
                            raise PermissionDenied
                    elif obj.source or entry.status == Entry.Status.ACCEPTED or not (
                            actor.is_superuser or actor.pk == obj.organizer_id):
                        raise PermissionDenied
                    entry.delete()
                    message = "Entry removed."
            else:
                raise PermissionDenied
        messages.success(request, message)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    return redirect(obj)

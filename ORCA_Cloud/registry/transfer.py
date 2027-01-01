"""Authenticated venue transfers. No cookie authentication on the machine endpoint."""
import hashlib
import json
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, RequestDataTooBig
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Entry, Event, LiveSnapshot, Revision, Robot, Team, User, VenueKey


@transaction.atomic
def simulation_roster():
    """Reserve a non-login owner and stable robot IDs in the development database."""
    if not settings.DEV_MODE:
        raise PermissionDenied
    owner, _ = User.objects.get_or_create(email="simulator@orca.invalid",
        defaults={"password":"!", "is_active":False})
    if owner.is_active:
        raise ValueError("The simulation account must be disabled.")
    from engine import events
    # Preserve previously registered placeholder IDs for old events. Use the
    # local generator for new teams, retaining every robot in each group.
    teams = list(Team.objects.filter(owner=owner, name__regex=r"^Team [A-Z0-9]{1,5}$")
                 .order_by("pk")[:16])
    used = set(Team.objects.values_list("prefix", flat=True))
    while len(teams) < 16:
        groups = {}
        for row in events.samples(48):
            prefix, digit = row["id"].split("-")
            groups.setdefault(prefix, []).append((int(digit), row))
        for prefix, group in groups.items():
            if prefix in used:
                continue
            team = Team.objects.create(owner=owner, prefix=prefix, name=group[0][1]["team"])
            used.add(prefix)
            teams.append(team)
            for digit, row in group:
                Robot.objects.create(team=team, digit=digit, name=row["name"])
            if len(teams) == 16:
                break
    return Robot.objects.filter(team__in=teams).order_by("team_id", "pk")


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


@login_required
@never_cache
@transaction.atomic
def connect(request, pk=None, source=None):
    event = None
    if pk:
        event = get_object_or_404(Event.objects.select_for_update(), pk=pk)
        if not (request.user.is_superuser or event.organizer_id == request.user.pk):
            raise PermissionDenied
        if hasattr(event, "hosted"):
            raise PermissionDenied
        scope = {"event": event}
    else:
        try:
            source = UUID(source)
        except ValueError:
            raise PermissionDenied
        existing = Event.objects.filter(source=source).first()
        if existing:
            if existing.organizer_id != request.user.pk and not request.user.is_superuser:
                raise PermissionDenied
            return redirect("connect", existing.pk)
        scope = {"offline_source": source, "owner": request.user}
    code = None
    if request.method == "POST":
        if "revoke" in request.POST:
            VenueKey.objects.filter(**scope).delete()
        else:
            from engine import generate_code
            code = generate_code()
            VenueKey.objects.update_or_create(**scope, defaults={
                "owner": request.user, "digest": digest(code),
                "downloaded": False, "upload_digest": "",
                "expires": timezone.now() + timedelta(hours=24)})
    active = VenueKey.objects.filter(**scope, expires__gt=timezone.now(), upload_digest="").first()
    return render(request, "connect.html", dict(event=event, source=source, code=code, active=active))


@login_required
@require_POST
@transaction.atomic
def demo(request):
    if not settings.DEV_MODE or not request.user.is_superuser:
        raise PermissionDenied
    game = request.POST.get("game", "OVERLOAD")
    if game not in ("OVERLOAD", "LIFTOFF"):
        raise PermissionDenied
    event = Event.objects.create(organizer=request.user, approved_by=request.user,
        name=f"Test event · {game} · {timezone.now():%H%M%S}", date=timezone.localdate(),
        location="Simulation lab", game=game, test=True)
    for robot in simulation_roster():
        Entry.objects.create(event=event, robot=robot, status=Entry.Status.ACCEPTED)
    return redirect(event)


def roster(event):
    return [dict(id=row.robot.identifier, team=row.robot.team.name, name=row.robot.name)
            for row in event.entry_set.filter(status="accepted").select_related("robot__team")
            .order_by("submitted", "pk")]


def receipt(revision):
    return dict(target=str(revision.event_id), publicId=revision.event.public_id, revision=revision.number,
                status=revision.status, note=revision.note)


@transaction.atomic
def publish(key, payload, *, live=False, hosted_id=None):
    from publication import preview
    from engine import events
    bundle = payload["bundle"]
    raw = bundle["event"]
    source = UUID(raw["uid"])
    target = payload.get("target")
    target_id = hosted_id if hosted_id else key.event_id
    if live and (not target_id or not target):
        raise PermissionDenied
    if target_id:
        event = Event.objects.select_for_update().get(pk=target_id)
        if bool(hosted_id) != hasattr(event, "hosted"):
            raise PermissionDenied
        # An offline retry may have lost the first receipt and still lack a target.
        if target:
            if UUID(target) != event.pk:
                raise PermissionDenied
        elif not event.offline or event.source != source:
            raise PermissionDenied
        if event.source not in (None, source) or (not event.approved_by_id and not event.offline):
            raise PermissionDenied
        if Event.objects.filter(source=source).exclude(pk=event.pk).exists():
            raise PermissionDenied
    elif target or source != key.offline_source or Event.objects.filter(source=source).exists():
        raise PermissionDenied
    base = payload["revision"]
    if type(base) is not int or base < 0:
        raise ValueError("Invalid revision.")
    if live:
        sequence = payload["sequence"]
        if type(sequence) is not int or not 0 < sequence < 2**63 or base:
            raise ValueError("Invalid live sequence.")
        if event.offline or event.published_id or event.revisions.exists():
            raise ValueError("Event already submitted. Check the original publication.")
        previous = LiveSnapshot.objects.filter(event=event).first()
        if previous and sequence < previous.sequence:
            raise ValueError("This venue copy is behind the platform.")
    data = preview(bundle, live=live, allow_test=settings.DEV_MODE and (bool(hosted_id) or key.owner.is_superuser))
    robots = events.roster(raw["robots"])
    data["names"] = [dict(team=r["team"], name=r["name"]) for r in robots]
    if not target_id:
        if base:
            raise PermissionDenied
        details = events.metadata(raw)
        details.pop("eventId")
        event = Event.objects.create(**details, organizer=key.owner, offline=True, test=data["test"])
        key.event = event
        key.offline_source = None
        key.save(update_fields=["event", "offline_source"])
    if event.game != data["game"] or event.test != data["test"] or str(event.date) != data["date"]:
        raise ValueError("Game, date or test designation differs from the platform event.")
    latest = event.revisions.order_by("-number").first()
    if latest:
        data["profiles"] = latest.data["profiles"]
    if latest and latest.data == data and base in (latest.number, latest.number - 1):
        return receipt(latest)
    if base != (latest.number if latest else 0):
        raise ValueError("Stale revision. Check the latest submission on the platform.")
    if latest and latest.status == "pending":
        raise ValueError("Wait for administrator review before another correction.")
    if latest and data["robots"] != latest.data["robots"]:
        raise ValueError("Corrections must preserve robot identities and order.")
    if not latest and not event.offline:
        registered = {r["id"] for r in roster(event)}
        if set(data["robots"]) != registered:
            raise ValueError("Roster differs from accepted registrations. Reconcile robot IDs first.")
    if not latest:
        # Snapshot profile associations. Never attach historical results by a mutable name.
        data["profiles"] = {r.identifier:r.pk for r in Robot.objects.select_related("team").filter(
            team__prefix__in=[rid.split("-")[0] for rid in data["robots"]])
            if r.identifier in data["robots"]}
    if live:
        if previous and sequence == previous.sequence:
            if previous.data != data:
                raise ValueError("Conflicting live update.")
            snapshot = previous
        else:
            snapshot, _ = LiveSnapshot.objects.update_or_create(
                event=event, defaults={"sequence": sequence, "data": data})
            if not event.source:
                event.source = source
                event.save(update_fields=["source"])
        LiveSnapshot.objects.filter(pk=snapshot.pk).update(last_seen=timezone.now())
        return dict(target=str(event.pk), sequence=sequence, updated=snapshot.updated.isoformat(),
                    expires=None if hosted_id else key.expires.timestamp())
    LiveSnapshot.objects.filter(event=event).delete()
    revision = Revision.objects.create(event=event, number=base+1, data=data)
    event.source = source
    if not latest and event.approved_by_id:
        revision.status = "published"
        revision.save(update_fields=["status"])
        event.published = revision
    event.review_note = ""
    event.save()
    return receipt(revision)


@csrf_exempt
@require_POST
@never_cache
@transaction.atomic
def venue(request):
    header = request.headers.get("Authorization", "")
    from engine import normalize_code
    try:
        code = normalize_code(header.removeprefix("Bearer "))
    except ValueError:
        return JsonResponse({"error":"Generate a new venue code on the platform."}, status=401)
    key = VenueKey.objects.select_for_update().select_related("owner").filter(digest=digest(code),
        expires__gt=timezone.now(), owner__is_active=True).first()
    if not header.startswith("Bearer ") or not key:
        return JsonResponse({"error":"Generate a new venue code on the platform."}, status=401)
    if key.event_id and hasattr(key.event, "hosted"):
        return JsonResponse({"error":"Remote event in use."}, status=403)
    if key.event_id and not (key.owner.is_superuser or key.event.organizer_id == key.owner_id):
        return JsonResponse({"error":"Venue access revoked."}, status=403)
    available = Event.objects.filter(pk=key.event_id, approved_by__isnull=False,
                                     source=None, offline=False)
    if not settings.DEV_MODE:
        available = available.filter(test=False)
    try:
        body = json.loads(request.body)
        if body["version"] != 1:
            raise ValueError("Unsupported transfer version.")
        action = body["action"]
        if action == "publish":
            # After an upload, only an identical lost-ack retry may read its receipt.
            fingerprint = digest(json.dumps(body, sort_keys=True, separators=(",", ":")))
        if key.upload_digest:
            if action != "publish" or fingerprint != key.upload_digest:
                return JsonResponse({"error":"Code retired after upload."}, status=401)
            return JsonResponse(receipt(key.event.revisions.latest("number")))
        if action == "list":
            reason = None
            if not key.event_id:
                reason = "This code is for publishing offline results only."
            elif hasattr(key.event, "live"):
                reason = "Live synchronization has started. Open the original saved tournament."
            elif key.event.source:
                reason = (f"{key.event.public_id} already has submitted results. "
                          "Open the original saved event for corrections or use a new event for another run.")
            elif not key.event.approved_by_id:
                reason = f"{key.event.public_id} must be approved before download."
            return JsonResponse(dict(events=list(available.order_by("date").values(
                "id","public_id","name","date","game","test")), dev=settings.DEV_MODE, reason=reason))
        if action == "download":
            event = available.get(pk=UUID(body["target"]))
            if not event.local_reserved:
                event.local_reserved = True
                event.save(update_fields=["local_reserved"])
            if not key.downloaded:
                key.downloaded = True
                key.expires = timezone.now() + timedelta(hours=24)
                key.save(update_fields=["downloaded", "expires"])
            return JsonResponse(dict(expires=key.expires.timestamp(), event=dict(name=event.name, game=event.game, date=event.date,
                description=event.description, location=event.location, test=event.test,
                eventId=str(event.pk), publicId=event.public_id, robots=roster(event))))
        if action == "live":
            return JsonResponse(publish(key, body, live=True))
        if action == "heartbeat":
            snapshot = LiveSnapshot.objects.filter(event_id=key.event_id,
                event__source=UUID(body["source"]), event__pk=UUID(body["target"]))
            if not snapshot.update(last_seen=timezone.now()):
                raise PermissionDenied
            return JsonResponse(dict(target=str(key.event_id)))
        if action == "publish":
            result = publish(key, body)
            key.upload_digest = fingerprint
            key.save(update_fields=["upload_digest"])
            return JsonResponse(result)
        if action == "status":
            event = Event.objects.filter(pk=key.event_id).get(pk=UUID(body["target"]),
                                      source=UUID(body["source"]))
            return JsonResponse(receipt(event.revisions.latest("number")))
        raise ValueError("Unknown transfer.")
    except (PermissionDenied, Event.DoesNotExist, Revision.DoesNotExist):
        return JsonResponse({"error":"Event unavailable for this venue code."}, status=403)
    except (ValueError, TypeError, LookupError, AttributeError, OverflowError, RecursionError,
            StopIteration, RequestDataTooBig) as exc:
        return JsonResponse({"error":str(exc) if isinstance(exc, ValueError) else "Invalid event data."}, status=400)

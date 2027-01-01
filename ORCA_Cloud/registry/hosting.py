"""HTTP provisioning and event-specific role access for hosted tournaments."""
import secrets
from uuid import uuid4
from pathlib import Path
import mimetypes

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.signing import TimestampSigner, BadSignature
from django.db import transaction
from django.http import HttpResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache

from engine import events, playoffs, source
from orca_shared.inspection import invitation
from .models import Event, HostedEvent, VenueKey
from .transfer import roster, publish

DIST = source / "dist"
ROLES = {"control": "Control", "inspection": "Inspector", "info": "Info"}
AGE = 24 * 3600


def code(host, role):
    # Separate role credentials from the session signing key.
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    raw = salted_hmac("orca.role", role + host.generation.hex,
                      secret=host.secret.hex, algorithm="sha256").digest()
    length = 12 if role == "control" else 8
    text = "".join(alphabet[n % len(alphabet)] for n in raw[:length])
    return "-".join(text[i:i+4] for i in range(0, length, 4))


def cookie_name(host, role):
    return f"{settings.SESSION_COOKIE_NAME}_{host.event_id.hex}_{role}"


def signer(host, role):
    return TimestampSigner(key=host.secret.hex, salt="orca.session."+role, fallback_keys=[])


def authorized(host, role, cookies):
    try:
        token = cookies.get(cookie_name(host, role), "")
        return host.active and signer(host, role).unsign(token, max_age=AGE) == host.generation.hex
    except BadSignature:
        return False


def access(host, role, origin):
    url = origin + reverse("display", args=[host.event.public_id, role])
    return dict(invitation(url, code(host, role)), role=ROLES[role])


def available(event):
    return (event.approved_by_id and not event.offline and not event.source
            and not event.local_reserved and not event.published_id
            and (not event.test or settings.DEV_MODE)
            and (not hasattr(event, "policy") or event.policy.closes <= timezone.now()))


@login_required
@never_cache
@transaction.atomic
def start(request, public_id):
    event = get_object_or_404(Event.objects.select_for_update(), public_id=public_id)
    if not (request.user.is_superuser or request.user.pk == event.organizer_id):
        raise PermissionDenied
    host = getattr(event, "hosted", None)
    if request.method == "POST":
        if request.POST.get("action") == "initialize" and not host and available(event):
            robots = events.roster(roster(event))
            if len(robots) < 4:
                messages.error(request, "Confirm at least four robots before initializing a remote event.")
                return redirect("start", public_id)
            state = events.create(dict(name=event.name, date=event.date.isoformat(), game=event.game,
                eventId=event.public_id, location=event.location, description=event.description))
            state.update(test=event.test, robots=robots)
            host = HostedEvent.objects.create(event=event, state=state, serial=1)
            VenueKey.objects.filter(event=event).delete()
            save_public(host, live=True)
        elif request.POST.get("action") == "reopen" and host and not host.active:
            latest = event.revisions.latest("number")
            if latest.status == "pending":
                messages.error(request, "Wait for review before reopening.")
                return redirect("start", public_id)
            host.state["playoff"] = playoffs.change(host.state, {"action":"reopen"})
            host.active, host.base, host.generation = True, latest.number, uuid4()
            host.save()
        else:
            raise PermissionDenied
        return redirect("start", public_id)
    control = access(host, "control", request.build_absolute_uri("/").rstrip("/")) if host and host.active else None
    return render(request, "start.html", dict(event=event, host=host, control=control,
                  available=available(event), local=not host and (event.local_reserved or event.source)))


def save_public(host, live):
    from orca_shared.projection import submission
    return publish(None, dict(bundle=submission(host.state, live=live), target=str(host.event_id),
        revision=host.base, sequence=host.serial), live=live, hosted_id=host.event_id)


@never_cache
def display(request, public_id, role):
    host = get_object_or_404(HostedEvent.objects.select_related("event").defer("state"),
                             event__public_id=public_id.upper())
    if public_id != host.event.public_id:
        return redirect('display', host.event.public_id, role)
    if not host.active:
        return redirect(host.event)
    if request.method == "POST":
        limit = ("role-" + host.generation.hex + role + str(request.META.get("REMOTE_ADDR")))
        cache.add(limit, 0, 60)
        if cache.incr(limit) > 20:
            return render(request, "role.html", dict(event=host.event, role=ROLES[role],
                          error="Too many attempts. Try again in one minute."),status=429)
        value = request.POST.get("code","").strip().upper().replace("-","")
        if value.isascii() and secrets.compare_digest(value, code(host,role).replace("-","")):
            cache.delete(limit)
            response = redirect("display", host.event.public_id, role)
            response.set_cookie(cookie_name(host,role), signer(host,role).sign(host.generation.hex),
                httponly=True, secure=request.is_secure(), samesite="Strict", max_age=AGE)
            return response
    elif authorized(host, role, request.COOKIES):
        return asset(request, "index.html")
    return render(request, "role.html", dict(event=host.event, role=ROLES[role],
                  error="Incorrect event passcode." if request.method=="POST" else ""),
                  status=400 if request.method=="POST" else 200)


def asset(request, path):
    file = DIST / path
    if not file.is_file() or DIST.resolve() not in file.resolve().parents:
        raise Http404
    mime = {".js":"text/javascript", ".css":"text/css"}.get(file.suffix) or mimetypes.guess_type(path)[0]
    return HttpResponse(file.read_bytes(), content_type=mime)

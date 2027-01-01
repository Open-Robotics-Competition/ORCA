from pathlib import Path
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .models import Event, Robot, Revision


def display_snapshot(event, data):
    """Adapt published revisions, including older ones without topology keys."""
    from engine import playoffs
    playoff = dict(data["format"], locked=True, count=len(data["alliances"]), pairs=data["alliances"],
                   started=True, history={})
    # Byes can change the visible numbering. Resolve keys through the same
    # topology used at the venue and replay only the saved public scores.
    skeleton, _ = playoffs.bracket(playoff)
    playoff["history"] = {row["key"]: match["history"]
                          for row, match in zip(skeleton, data["eliminations"])}
    playoff["rows"], playoff["podium"] = playoffs.bracket(playoff)
    return dict(game=event.game,
                robots=[dict(names, id=rid) for rid, names in zip(data["robots"], data["names"])],
                playoff=playoff)


def standings(data):
    for row in data["standings"]:
        i = row["number"] - 1
        rid = data["robots"][i]
        yield dict(row, id=rid, profile=data["profiles"].get(rid), **data["names"][i])


def history(robots):
    ids = {robot.pk for robot in robots}
    if not ids:
        return
    events = Event.objects.filter(published__isnull=False, approved_by__isnull=False,
                                  test=False).select_related("published").order_by("-date")
    for event in events:
        for row in standings(event.published.data):
            if row["profile"] in ids:
                yield event, row


def robot(request, pk):
    item = get_object_or_404(Robot, pk=pk)
    return render(request, "robot.html", dict(robot=item, history=history([item])))


def detail(request, pk):
    rev = get_object_or_404(Revision.objects.select_related("event"), pk=pk)
    event = rev.event
    if request.method == "POST":
        if not request.user.is_superuser:
            raise PermissionDenied
        with transaction.atomic():
            event = Event.objects.select_for_update().get(pk=rev.event_id)
            rev = get_object_or_404(Revision.objects.select_for_update(), pk=pk, status="pending")
            decision = request.POST.get("decision")
            rev.reviewer = request.user
            if decision == "approve":
                if event.published_id:
                    event.published.status = "superseded"
                    event.published.save(update_fields=["status"])
                event.published = rev
                event.approved_by = event.approved_by or request.user
                rev.status = "published"
            elif decision == "reject":
                rev.note = request.POST.get("note", "").strip()[:500] or "Changes requested"
                rev.status = "rejected"
                if not event.approved_by_id:
                    event.review_note = rev.note
            else:
                raise PermissionDenied
            event.save()
            rev.save()
        messages.success(request, "Review recorded.")
        return redirect(event)
    if (not event.approved_by_id or event.published_id != pk) and not (
            request.user.is_superuser or request.user.pk == event.organizer_id):
        raise PermissionDenied
    return render_board(request, event, rev.data, rev=rev)


def live(request, public_id):
    events = Event.objects.select_related("live")
    if "check" in request.GET:
        events = events.defer("live__data")
    event = get_object_or_404(events, public_id=public_id.upper(),
                              approved_by__isnull=False)
    if event.published_id:
        return redirect("results", event.published_id)
    if not hasattr(event, "live"):
        return redirect(event)
    if "check" in request.GET:
        return JsonResponse(dict(sequence=str(event.live.sequence), delayed=event.live.delayed))
    return render_board(request, event, event.live.data, live=event.live)


def render_board(request, event, data, rev=None, live=None):
    static = Path(__file__).parent / "static"
    version = max((static / name).stat().st_mtime_ns for name in ("display.js", "display.css"))
    robots = [dict(names, id=rid, profile=data["profiles"].get(rid))
              for rid, names in zip(data["robots"], data["names"])]
    alliances = [dict(seed=i, members=[robots[n-1] for n in pair])
                 for i, pair in enumerate(data["alliances"], 1)]
    if data.get("captain"):
        alliances.append(dict(seed=len(alliances)+1, members=[robots[data["captain"]-1]], picking=True))
    podium = [(place, alliances[i-1]) for place, seeds in enumerate(data["podium"], 1)
              for i in seeds]
    def lineup(numbers, surrogates):
        return [data["robots"][n-1] + ("*" if n in surrogates else "") for n in numbers]

    matches = [(lineup(m["red"], m["surrogates"]), lineup(m["blue"], m["surrogates"]), m["totals"])
               for m in data["qualifications"]]
    on_field = data.get("on_field") if live else None
    on_deck = None
    if live and not data.get("selection"):
        on_deck = next((n for n, (_, _, totals) in enumerate(matches, 1)
                        if not totals and n != on_field), None)
    playoffs = [(m, score) for m in data["eliminations"] for score in m["history"]]
    display = (dict(game=event.game, robots=robots, playoff=data.get("diagram"))
               if live else display_snapshot(event, data))
    return render(request, "results.html", dict(event=event, rev=rev, data=data, podium=podium,
                  live=live, ranked=any(m[2] for m in matches),
                  on_field=on_field, on_deck=on_deck,
                  table=standings(data), alliances=alliances, matches=matches, playoffs=playoffs,
                  display_version=version, display=display))

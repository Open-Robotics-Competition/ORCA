"""Public tournament bundle for both venue and hosted publication."""
from .events import backup, require


def submission(event, *, live=False):
    require(live or event and event.get("playoff", {}).get("locked") and not event["active"],
            "Finalize results before publishing.")
    bundle = backup(event)
    # The platform needs eligibility to reconstruct selection, never checklist details.
    bundle["event"]["robots"] = [
        dict(id=r["id"], name=r["name"], team=r["team"],
             status="Passed" if r["status"] == "Passed" else "Not started")
        for r in event["robots"]]
    if live:
        bundle["event"].pop("recent", None)
        # Share the qualification queue position without exposing active scores.
        active = event.get("active") or {}
        if type(active.get("number")) is int and not active.get("editing"):
            bundle["on_field"] = active["number"]
    return bundle

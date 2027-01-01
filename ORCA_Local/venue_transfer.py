"""Venue transfer client. Network calls always run outside the match loop."""
import asyncio
import http.client
import json
from urllib.parse import urlsplit
from uuid import UUID

from orca_shared.events import backup, require, restore
from orca_shared.projection import submission
from orca_shared.venue_code import normalize_code


def origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username
            or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or (parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "localhost", "::1"))):
        raise ValueError("Use an HTTPS platform origin or loopback HTTP.")
    return value.rstrip("/")


def platform_choices(configured):
    local = ("http://127.0.0.1:8100", "http://127.0.0.1:8101")
    return local if configured in local else (configured,)


def request(platform, code, payload):
    parsed = urlsplit(origin(platform))
    client = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    conn = client(parsed.hostname, parsed.port, timeout=12)
    try:
        conn.request("POST", "/api/v1/venue/", json.dumps(dict(payload, version=1)).encode(),
                     {"Content-Type":"application/json", "Authorization":"Bearer "+code})
        response = conn.getresponse()
        if response.status not in (200, 400, 401, 403):
            raise ValueError(f"Platform returned HTTP {response.status}. Check status before retrying.")
        data = json.loads(response.read(4_000_000))
        if response.status == 401:
            raise ValueError(f"Code not recognized by {platform}. Check the selected platform or generate a new event code.")
        if response.status != 200:
            raise ValueError(data.get("error", "Transfer refused."))
        return data
    except (OSError, http.client.HTTPException, json.JSONDecodeError) as exc:
        raise ValueError("Platform unavailable. Local data is safe. Retry with the same results.") from exc
    finally:
        conn.close()


async def transfer(t, cmd, platform):
    selected = cmd.get("platform", platform)
    require(selected in platform_choices(platform), "Unknown venue platform.")
    platform = selected
    code = normalize_code(cmd["code"])
    action = cmd["operation"]
    require(t.match.stage == "idle" and not t.generation)
    payload = dict(action=action)
    event = t.event
    if action in ("list", "download"):
        require(not event, "Close the current event first.")
        if action == "download":
            payload["target"] = str(UUID(cmd["target"]))
    else:
        require(event and action in ("status", "publish"))
        link = event.get("platform", {})
        require(link.get("origin", platform) == platform, "Use the original platform server.")
        payload.update(source=event["uid"], target=link.get("target"), revision=link.get("revision", 0))
        if action == "publish":
            payload["bundle"] = submission(event)
        else:
            require(link.get("revision"), "No submission yet.")
    data = await asyncio.to_thread(request, platform, code, payload)
    if action == "list":
        return data
    if action == "download":
        raw = data["event"]
        require(raw["eventId"] == payload["target"])
        raw["eventId"] = raw.get("publicId", raw["eventId"])
        imported = restore(dict(version=1, event=dict(raw, schedule=[])))
        updated = dict(imported, platform=dict(origin=platform, target=payload["target"]))
    else:
        target = str(UUID(data["target"]))
        require(not payload["target"] or payload["target"] == target)
        require(type(data["revision"]) is int and data["revision"] >= 1)
        require(data["status"] in ("published", "pending", "rejected"))
        updated = dict(event, eventId=data.get("publicId", event["eventId"]),
                       platform=dict(origin=platform, target=target, revision=data["revision"],
                                            status=data["status"], note=data["note"]))
    credential = (code, data["expires"]) if action == "download" and "expires" in data else None
    t.store.save(updated, credential=credential)
    t.event = updated
    t.saved = t.store.list()
    if action == "download":
        t.match.reset("idle")
    else:
        t.match.revision += 1
    return None

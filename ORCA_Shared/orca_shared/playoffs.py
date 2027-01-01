"""Derive alliance selection, bracket progression and placements from saved decisions."""
from copy import deepcopy
from orca_shared.events import require, validate_result
from orca_shared.qualification import rankings

MAX_ALLIANCES = 8
# A bracket format owns its tie policy, independent of qualification scoring.
TIE_RULE = {"single": "replay", "double": "replay"}


def eligible(e):
    return [r["number"] for r in rankings(e["robots"], e["schedule"])
            if r["matches_played"] and e["robots"][r["number"]-1]["status"] == "Passed"]


def begin(e, count=None):
    require(e["schedule"] and all(m["result"] for m in e["schedule"]), "Complete qualifications first.")
    limit = min(MAX_ALLIANCES, (len(eligible(e)) + 1) // 2)
    if count is None:
        count = limit
    require(type(count) is int and 2 <= count <= limit,
            "At least three qualified robots must pass inspection for two alliances.")
    return dict(count=count, actions=[], finalized=False, kind="single", extended=True,
                bronze=False, started=False, history={}, locked=False)


def selection(e, p):
    pool = eligible(e)
    count = p.get("initial_count", p["count"])
    pairs, declined, dropped = [], set(), []
    auto_seeds = []
    actions = p["actions"]
    for index, (action, n) in enumerate(actions):
        require(pool and n in pool and len(pairs) < count)
        if action == "drop":
            pool.remove(n)
            dropped.append(n)
            count = min(count, len(pairs) + (len(pool) + 1) // 2)
            require(count >= 2, "At least two alliances are required.")
        elif action == "solo":
            require(len(pool) == 1 and len(pairs) == count - 1)
            pairs.append([pool.pop()])
        else:
            require(n != pool[0] and n not in declined)
            if action == "accept":
                pairs.append([pool.pop(0), n])
                pool.remove(n)
            else:
                require(action == "decline")
                declined.add(n)

        # Older drafts could resolve a blocked selection by dropping a robot.
        # Honor that recorded withdrawal before deriving the remaining pairs.
        if index + 1 < len(actions) and actions[index + 1][0] == "drop":
            continue
        # Derive forced pairs so Undo reverses the entire placement.
        if len(pool) >= 2 and all(robot in declined for robot in pool[1:]):
            while len(pool) >= 2 and len(pairs) < count:
                pairs.append(pool[:2])
                del pool[:2]
                auto_seeds.append(len(pairs))
    captain = pool[0] if pool and len(pairs) < count else None
    return dict(count=count, pairs=pairs, captain=captain, dropped=dropped, declined=sorted(declined),
                autoSeeds=auto_seeds, soloAvailable=len(pool) == 1 and len(pairs) == count - 1,
                available=[n for n in pool[1:] if n not in declined] if captain else [],
                full=len(pairs) == count, undo=bool(p["actions"]))


def topology(p):
    """References are seed numbers or W/L followed by a previous match key."""
    n = p["count"]
    double = p["kind"] == "double"
    nodes = []
    def add(key, red, blue):
        nodes.append((key, red, blue))
    if double:
        if n > 4:
            for i, (a,b) in enumerate([(1,8),(4,5),(2,7),(3,6)],1):
                add(f"M{i}",a,b)
            add("M5","LM1","LM2")
            add("M6","LM3","LM4")
            add("M7","WM1","WM2")
            add("M8","WM3","WM4")
            add("M9","WM5","LM8")
            add("M10","WM6","LM7")
            add("M11","WM9","WM10")
            add("M12","WM7","WM8")
            add("M13","WM11","LM12")
            final = ("WM12","WM13")
        elif n > 2:
            add("M1",1,4)
            add("M2",2,3)
            add("M3","LM1","LM2")
            add("M4","WM1","WM2")
            add("M5","WM3","LM4")
            final = ("WM4","WM5")
        else:
            add("M1",1,2)
            final = ("WM1","LM1")
    elif n > 2:
        if n > 4:
            for i, (a,b) in enumerate([(1,8),(4,5),(2,7),(3,6)],1):
                add(f"QF{i}",a,b)
            add("SF1","WQF1","WQF2")
            add("SF2","WQF3","WQF4")
        else:
            add("SF1",1,4)
            add("SF2",2,3)
        if p["bronze"]:
            add("P3","LSF1","LSF2")
        final = ("WSF1","WSF2")
    else:
        final = (1,2)
    add("F1",*final)
    if p["extended"]:
        add("F2",*final)
        if not double:
            add("F3",*final)
    return nodes


def bracket(p):
    rows, places = _resolve(p)
    return rows, places if places[0][0] and all(places[2]) else None


def _resolve(p):
    """None is unresolved. Zero is a bye, including a missing lower bracket entrant."""
    rows, resolved, blocked = [], {}, set()
    ancestors = {}
    # Saved scores and layout use stable topology keys. Only playable matches
    # get a public number, including references from later rounds.
    sources, counters = {}, {}
    series = [0,0]
    champion = runner = None
    def slot(ref):
        if isinstance(ref,int):
            return ref if ref <= p["count"] else 0
        return resolved[ref]
    for key, a, b in topology(p):
        final = key.startswith("F")
        red, blue = slot(a), slot(b)
        history = p["history"].get(key, [])
        latest = history[-1] if history else None
        deps = [x[1:] for x in (a,b) if isinstance(x,str)]
        if final and key != "F1":
            deps.append("F"+str(int(key[1])-1))
        bye = 0 in (red,blue)
        skipped = final and champion is not None
        ready = bool(red and blue and not skipped and
                     (not final or sum(series) == int(key[1])-1))
        require(not history or ready, "Invalid playoff sequence.")
        ancestors[key] = set(deps).union(*(ancestors[d] for d in deps))
        if history:
            blocked.update(ancestors[key])
        if bye:
            entrant = b if red == 0 else a
            resolved["W"+key], resolved["L"+key] = slot(entrant), 0
            sources["W"+key], sources["L"+key] = sources.get(entrant, entrant), 0
            continue
        winner = loser = None
        base = key
        if key.startswith(("M", "QF", "SF")):
            prefix = key.rstrip("0123456789")
            counters[prefix] = counters.get(prefix, 0) + 1
            base = f"{prefix}{counters[prefix]}"
        sources["W"+key], sources["L"+key] = "W"+base, "L"+base
        replay = bool(latest and latest["red"] == latest["blue"] and TIE_RULE[p["kind"]] == "replay")
        if latest and not replay:
            winner, loser = (red,blue) if latest["red"] > latest["blue"] else (blue,red)
        resolved["W"+key], resolved["L"+key] = winner, loser
        suffix = replay or len(history) > 1
        scores = [dict(label=f"{base}-{i}" if suffix else base, red=r["red"], blue=r["blue"])
                  for i,r in enumerate(history,1)]
        label = scores[-1]["label"] if scores else base
        rows.append(dict(key=key, base=base, label=label, next=f"{base}-{len(history)+1}" if replay else label,
                         red=red, blue=blue, sources=[sources.get(x, x) for x in (a,b)],
                         skipped=skipped, replay=replay,
                         ready=ready and not winner, history=scores, series=series.copy() if final and p["extended"] else None))
        if final and winner:
            series[int(winner == blue)] += 1
            if (not p["extended"] or max(series) == 2 or
                    (p["kind"] == "double" and (winner == red or key == "F2"))):
                champion, runner = winner, loser
    for row in rows:
        row["editable"] = bool(row["history"] and row["key"] not in blocked and not p["locked"])
    third = []
    if p["count"] > 2:
        if p["kind"] == "double":
            third = [resolved["LM13" if p["count"] > 4 else "LM5"]]
        elif p["bronze"]:
            third = [resolved["WP3"]]
        else:
            third = [v for v in (resolved["LSF1"],resolved["LSF2"]) if v != 0]
    return rows, [[champion],[runner],third]


def next_steps(p, key, outcome, editing):
    """Project posted scores without committing them to match history."""
    history = p["history"].copy()
    history[key] = list(history.get(key, []))
    projected = dict(p, history=history)
    save(projected, key, outcome, editing)
    rows, places = _resolve(projected)
    index = next(i for i, row in enumerate(rows) if row["key"] == key)

    def status(seed):
        for label, seeds in zip(("1ST", "2ND", "3RD"), places):
            if seed in seeds:
                return label
        for row in rows[index:]:
            if row["skipped"] or (row["history"] and not row["replay"]):
                continue
            if seed in (row["red"], row["blue"]):
                return "MATCH " + row["next"].removeprefix("M")
        return "ELIMINATED"

    return {side: status(rows[index][side]) for side in ("red", "blue")}


def progression(p, node, editing):
    """Preview the two decisive outcomes using the same routes as posted scores."""
    key = node["key"]
    red_win = next_steps(p, key, dict(red=1, blue=0), editing)
    if key.startswith("F") and p["extended"]:
        blue_win = next_steps(p, key, dict(red=0, blue=1), editing)
        if red_win["red"] != blue_win["blue"]:
            return [(f"A{node[side]} WINS", "CHAMPION" if steps[side] == "1ST" else steps[side])
                    for side, steps in (("red", red_win), ("blue", blue_win))]
    return [("WINNER", red_win["red"]), ("LOSER", red_win["blue"])]


def view(e):
    p = e["playoff"]
    info = selection(e,p)
    rows, podium = bracket(p) if p["finalized"] else ([],None)
    return dict(info, **{k:p[k] for k in ("finalized","kind","extended","bronze","started","locked")},
                rows=rows, podium=podium)


def configure(p, cmd):
    require(cmd["kind"] in TIE_RULE and type(cmd["extended"]) is bool and type(cmd["bronze"]) is bool)
    p.update(kind=cmd["kind"], extended=cmd["extended"],
             bronze=cmd["bronze"] and cmd["kind"]=="single" and p["count"]>=4)


def change(e, cmd):
    action = cmd["action"]
    p = deepcopy(e.get("playoff"))
    if not p:
        require(action == "select_alliances")
        return begin(e)
    if p["locked"]:
        require(action == "reopen")
        p["locked"] = False
    elif not p["finalized"]:
        if action == "cancel_selection":
            return None
        if action == "undo":
            require(p["actions"])
            p["actions"].pop()
        elif action == "finalize_alliances":
            require(selection(e,p)["full"])
            p["finalized"] = True
        else:
            require(action in ("accept","decline","drop","solo") and type(cmd["robot"]) is int)
            p["actions"].append([action,cmd["robot"]])
        if not p["finalized"]:
            info = selection(e,p)
            if info["dropped"]:
                p.setdefault("initial_count", p["count"])
            else:
                p.pop("initial_count", None)
            p["count"] = info["count"]
            if p["count"] < 4:
                p["bronze"] = False
    elif not p["started"]:
        if action == "cancel_bracket":
            p["finalized"] = False
        elif action == "configure":
            configure(p, cmd)
        else:
            require(action=="start_bracket")
            p["started"] = True
    else:
        require(action=="lock" and bracket(p)[1])
        p["locked"] = True
    return p


def save(p, key, outcome, editing):
    history = p["history"].setdefault(key, [])
    if editing:
        history[-1] = outcome
    else:
        history.append(outcome)


def restore_playoff(e, raw):
    """Rebuild through the same validated transitions as live control."""
    p = e["playoff"] = begin(e, raw.get("initial_count", raw["count"]))
    for action,n in raw["actions"]:
        require(action in ("accept","decline","drop","solo"))
        p = e["playoff"] = change(e,dict(action=action,robot=n))
    configure(p, raw)
    if raw["finalized"]:
        p = e["playoff"] = change(e,dict(action="finalize_alliances"))
    if raw["started"]:
        p = e["playoff"] = change(e,dict(action="start_bracket"))
    for key, _, _ in topology(p):
        for outcome in raw["history"].get(key,[]):
            row = next(m for m in bracket(p)[0] if m["key"] == key)
            require(p["started"] and row["ready"] and outcome["scores"])
            save(p,key,validate_result(e["game"],outcome),False)
    require(set(raw["history"]) == set(p["history"]))
    if raw["locked"]:
        e["playoff"] = change(e,dict(action="lock"))


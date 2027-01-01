"""One active local event, with independent practice and qualification runs."""
import random
from orca_shared import playoffs
from copy import copy, deepcopy

from orca_shared.events import Store, create, legacy, metadata, require, restore, roster, samples, STATUSES
from orca_shared.events import CHECK_COUNT, inspection_checks
from orca_shared.games import simulate, summarize
from orca_shared.qualification.ratings import offensive_ratings
from orca_shared.match import Practice
from orca_shared.qualification import rankings, result


class Tournament:
    def __init__(self, path=None, *, store=None):
        self.store = store if store is not None else Store(path)
        self.event = self.store.load()
        self.saved = self.store.list()
        self.match = Practice()
        self.number = None
        self.editing = False
        self.generation = None
        if self.event and self.event["active"]:
            active = self.event["active"]
            self.number = active["number"]
            self.editing = active["editing"]
            self.match.game = self.event["game"]
            self.match.scores = active["scores"]
            # Interrupted runs require operator review before anything is published.
            self.match.stage = active["stage"] if active["stage"] in ("preview","results") else "calculating"

    def advance(self, now):
        return self.match.advance(now)

    def check(self, cmd):
        require(self.generation is None, "Schedule generation is in progress.")
        require(cmd.get("run") == self.match.run and cmd.get("stage") == self.match.stage and
                (cmd.get("action") == "adjust" or cmd.get("revision") == self.match.revision),
                "The event changed. Check the current display and try again.")

    def apply(self, cmd, now, generated=None):
        self.advance(now)
        self.check(cmd)
        # Commit before publishing. A rejected command cannot leave partial edits.
        previous = self.event, self.match, self.number, self.editing
        self.match = deepcopy(self.match)
        try:
            self.dispatch(cmd, now, generated)
            if self.match.revision == previous[1].revision:
                self.match.revision += 1
            if self.event is not previous[0] or self.number or previous[2]:
                if self.event:
                    self.event = dict(self.event, active=dict(number=self.number, editing=self.editing,
                        scores=self.match.scores, stage=self.match.stage) if self.number else None)
                self.store.save(self.event)
                self.saved = self.store.list()
        except Exception:
            self.event, self.match, self.number, self.editing = previous
            raise

    def dispatch(self, cmd, now, generated):
        action, m, e = cmd["action"], self.match, self.event
        if action == "finish_inspection":
            require(e and not e["schedule"] and not e["draft"])
            checks = inspection_checks(cmd["checks"])
            require(cmd["status"] in ("Passed", "Incomplete"))
            require(cmd["status"] != "Passed" or len(checks) == CHECK_COUNT, "Complete every check to pass.")
            self.update_inspections(cmd["id"], cmd["status"], checks)
            return
        if m.stage != "idle":
            if self.number:
                require(action != "simulate" or e["test"], "Simulation is restricted to test events.")
                require(action != "end" or e["test"], "Official matches run to time.")
                require(not self.editing or action not in ("start", "reset"))
                if action in ("save", "exit"):
                    require(m.stage in ("preview","calculating","results"))
                    if action == "save":
                        require(m.stage != "preview")
                        outcome = result(m.game, m.scores)
                        if isinstance(self.number, str):
                            p = deepcopy(e["playoff"])
                            playoffs.save(p, self.number, outcome, self.editing)
                            self.event = dict(e, playoff=p)
                        else:
                            rows = e["schedule"].copy()
                            rows[self.number-1] = dict(rows[self.number-1], result=outcome)
                            self.event = dict(e, schedule=rows)
                        self.remember(self.number)
                    m.reset("idle")
                    self.number, self.editing = None, False
                    return
            m.apply(cmd, now)
            return

        if action == "create":
            m.apply(cmd, now)
            self.practice_robots = samples(4)
            return
        if not e:
            if action == "delete":
                require(isinstance(cmd["uid"], str) and cmd.get("confirmed") is True,
                        "Confirm deletion first.")
                self.store.delete(cmd["uid"])
                self.saved = self.store.list()
            elif action == "archive":
                require(isinstance(cmd["uid"], str) and type(cmd["archived"]) is bool)
                self.store.archive(cmd["uid"], cmd["archived"])
                self.saved = self.store.list()
            elif action == "new":
                self.event = create(cmd)
            elif action == "open":
                require(isinstance(cmd["uid"], str))
                self.event = self.store.load(cmd["uid"])
            elif action == "import":
                self.event = restore(cmd["bundle"]) if "bundle" in cmd else legacy(cmd)
            else:
                raise ValueError("Open an event first.")
            m.reset("idle")
            return
        rows, robots = e["schedule"], e["robots"]
        if action == "close":
            self.event = None
            m.reset("idle")
        elif action == "select_alliances" or (e.get("playoff") and action not in ("run","correct","simulate_bracket")):
            self.event = dict(e, playoff=playoffs.change(e,cmd))
            if action == "start_bracket":
                self.event["recent"] = []
        elif action == "simulate_bracket":
            p = deepcopy(e["playoff"])
            require(e["test"] and p["started"] and not p["locked"])
            stop_before_finals = cmd.get("stopBeforeFinals", False)
            require(type(stop_before_finals) is bool)
            self.event = dict(e, playoff=p)
            for _ in range(100):
                matches, podium = playoffs.bracket(p)
                if podium:
                    break
                match = next((x for x in matches if x["ready"]),None)
                require(match)
                if stop_before_finals and match["key"].startswith("F"):
                    break
                playoffs.save(p,match["key"],result(e["game"],simulate(e["game"],random)),False)
                self.remember(match["key"])
            else:
                raise ValueError("Too many replays. Try simulating again.")
        elif action == "details":
            updated = metadata(cmd)
            require(not rows or updated["game"] == e["game"])
            self.event = dict(e, **updated)
        elif action == "inspect":
            require(cmd["status"] in STATUSES and isinstance(cmd["id"], str))
            self.update_inspections(cmd["id"], cmd["status"])
        elif action == "pass_all":
            require(not rows)
            self.update_inspections(None, "Passed")
        elif action == "roster":
            require(not rows, "The finalized schedule locks robot assignments.")
            self.event = dict(e, robots=roster(cmd["robots"]), draft=None, metrics=None)
        elif action == "generate":
            require(not rows and generated)
            self.event = dict(e, draft=generated[0], metrics=generated[1])
        elif action == "finalize":
            require(not rows and e["draft"])
            require({i for m in e["draft"] for i in m["red"] + m["blue"]} ==
                    {i for i, r in enumerate(robots, 1) if r["status"] == "Passed"},
                    "Inspection changed. Regenerate the schedule.")
            self.event = dict(e, schedule=e["draft"], draft=None)
        elif action in ("run", "correct"):
            number = cmd["number"]
            p = e.get("playoff")
            if p:
                require(p["started"] and not p["locked"])
                node = next((r for r in playoffs.bracket(p)[0] if r["key"] == number),None)
                require(node and node["editable" if action=="correct" else "ready"],
                        "Match unavailable or a dependent match has already been played.")
                old = p["history"][number][-1] if action == "correct" else None
            else:
                require(type(number) == int and 1 <= number <= len(rows))
                old = rows[number-1]["result"]
            self.number, self.editing = number, action == "correct"
            m.game = e["game"]
            m.reset("calculating" if self.editing else "preview")
            if self.editing:
                require(old and old["scores"], "No saved score breakdown for this match.")
                m.scores = old["scores"]
        elif action == "remaining":
            require(rows and e["test"], "Only test events support simulation.")
            self.event = dict(e, schedule=[r if r["result"] else
                dict(r, result=result(e["game"], simulate(e["game"], random))) for r in rows])
            for i, row in enumerate(rows, 1):
                if not row["result"]:
                    self.remember(i)
        else:
            raise ValueError("Unknown event action.")

    def update_inspections(self, identity, status, checks=None):
        e = self.event
        require(identity is None or any(r["id"] == identity for r in e["robots"]), "Robot unavailable.")
        robots = []
        for robot in e["robots"]:
            if identity is None or robot["id"] == identity:
                robot = dict(robot, status=status)
                if status == "Incomplete" and checks is not None:
                    robot["checks"] = checks
                elif status != "Incomplete":
                    robot.pop("checks", None)
            robots.append(robot)
        self.event = dict(e, robots=robots, draft=None, metrics=e["metrics"] if e["schedule"] else None)

    def remember(self, number):
        # Store references only. A replay has its own history index, while
        # correcting a score replaces the existing entry.
        attempt = len(self.event["playoff"]["history"][number]) if isinstance(number, str) else 1
        ref = [number, attempt]
        self.event["recent"] = [ref] + [x for x in self.event.get("recent", []) if x != ref][:3]

    def results(self, public):
        e = self.event
        p = public["playoff"]
        available = {}
        if p and p["started"]:
            for row in p["rows"]:
                for i, score in enumerate(row["history"], 1):
                    stored = e["playoff"]["history"][row["key"]][i-1]
                    available[row["key"], i] = (row["key"], score["label"], stored,
                        {side:p["pairs"][row[side]-1] for side in ("red","blue")})
        elif not p:
            for i, row in enumerate(e["schedule"], 1):
                if row["result"]:
                    available[i, 1] = (i, f"Q{i}", row["result"], row)
        ordered = [available.pop(tuple(ref)) for ref in e.get("recent", []) if tuple(ref) in available]
        return (ordered + list(reversed(available.values())))[:4]

    def display_snapshot(self, now, view):
        state = self.snapshot(now, view == "control")
        public = state["event"]
        if not public or view not in ("field", "queue"):
            return state
        p = public["playoff"]
        if view == "queue":
            def card(number, label, lineup, details, totals):
                return dict(number=number, label=label, **{
                    side:dict(teams=lineup[side], total=totals[side],
                              points=[[r[0], r[-1]] for r in details.get(side, {}).get("breakdown", [])])
                    for side in ("red", "blue")})

            state["recent"] = []
            for number, label, outcome, lineup in self.results(public):
                details = summarize(public["game"], outcome["scores"]) if outcome["scores"] else {}
                state["recent"].append(card(number, label, lineup, details, outcome))
            if self.number and self.match.stage == "results":
                if p:
                    label = state["elim"]["label"]
                    lineup = {side:p["pairs"][state["elim"][side]-1] for side in ("red","blue")}
                else:
                    label = f"Q{self.number}"
                    lineup = public["schedule"][self.number-1]
                details = state["scores"]
                totals = {side:details[side]["total"] for side in ("red","blue")}
                state["posted"] = card(self.number, label, lineup, details, totals)
            return state
        if self.match.stage != "idle" or not public["schedule"] or (p and not p["started"]):
            return state
        # Reconstruct the display from saved results, including after a reload.
        # This never queues a match on the operator's console.
        recent = self.results(public)
        display = copy(self)
        display.match = copy(self.match)
        display.match.game = public["game"]
        if recent and recent[0][2]["scores"]:
            display.number, _, stored, _ = recent[0]
            display.match.scores = stored["scores"]
            display.match.stage = "results"
            display.editing = True
            if not p:
                schedule = self.event["schedule"].copy()
                schedule[display.number-1] = dict(schedule[display.number-1], result=None)
                display.event = dict(self.event, schedule=schedule)
        else:
            display.number = (next((m["key"] for m in p["rows"] if m["ready"]), None) if p else
                              next((i for i,m in enumerate(public["schedule"], 1) if not m["result"]), None))
            if not display.number:
                return state
            display.match.stage = "preview"
        projected = display.snapshot(now, False)
        projected["event"] = public
        projected["projected"] = True
        projected["held"] = bool(display.editing)
        return projected

    def snapshot(self, now, control):
        state = self.match.snapshot(now, control)
        state.update(number=self.number, editing=self.editing, event=None, busy=self.generation is not None)
        if control:
            state["generation"] = self.generation
            state["saved"] = self.saved
        e = self.event
        if e:
            robots = e["robots"]
            schedule = e["schedule"]
            table = rankings(robots, schedule)
            if not control or (e.get("playoff") and e["playoff"]["started"]):
                ratings = offensive_ratings(tuple((*row[side], row["result"][side])
                    for row in schedule if row["result"] for side in ("red", "blue")))
                for entry in table:
                    n = entry["number"]
                    entry["opr"] = ratings[n] if n < len(ratings) else 0
            # Never expose draft assignments or unpublished scores in event views.
            public = {k:e[k] for k in ("uid","game","name","test","date")}
            public["robots"] = robots if control else [
                {k:r[k] for k in ("id","team","name","status")} for r in robots]
            public["schedule"] = [dict(red=r["red"], blue=r["blue"], surrogates=r["surrogates"],
                result=dict(red=r["result"]["red"],blue=r["result"]["blue"],
                            editable=bool(r["result"]["scores"])) if r["result"] else None)
                for r in schedule]
            public["rankings"] = table
            if control:
                public.update({k:e[k] for k in ("location","description","eventId","metrics")})
            public["playoff"] = playoffs.view(e) if e.get("playoff") else None
            state["event"] = public
        if self.match.stage != "idle":
            if isinstance(self.number, str):
                info = public["playoff"]
                node = next(x for x in info["rows"] if x["key"] == self.number)
                row = {side:info["pairs"][node[side]-1] for side in ("red","blue")}
                row["surrogates"] = []
                label = node["label"] if self.editing else node["next"]
                series = node["series"]
                steps = None
                if self.match.stage == "results":
                    outcome = result(self.match.game, self.match.scores)
                    steps = playoffs.next_steps(e["playoff"], self.number, outcome, self.editing)
                    if outcome["red"] == outcome["blue"]:
                        if label == node["base"]:
                            label += "-1"
                    elif series:
                        series = series.copy()
                        series[int(outcome["blue"] > outcome["red"])] += 1
                state["elim"] = dict(label=label, red=node["red"], blue=node["blue"], series=series,
                                     steps=steps, progression=playoffs.progression(e["playoff"], node, self.editing))
            elif self.number:
                row = schedule[self.number-1]
            else:
                robots = self.practice_robots
                row = dict(red=[1,2],blue=[3,4],surrogates=[],result=None)
                schedule = [row]
                table = rankings(robots, schedule)
            before = {r["number"]:r["rank"] for r in table}
            after = before
            if self.match.stage == "results" and not isinstance(self.number,str):
                outcome = result(self.match.game, self.match.scores)
                after = {r["number"]:r["rank"] for r in rankings(robots, schedule, self.number or 1, outcome)}
            state["lineup"] = {side:[dict(id=robots[i-1]["id"],team=robots[i-1]["team"],
                name=robots[i-1]["name"],rank=before[i],newRank=after[i],surrogate=i in row["surrogates"])
                for i in row[side]] for side in ("red","blue")}
        return state

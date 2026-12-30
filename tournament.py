"""One active local event, with independent practice and qualification runs."""
import random
import playoffs
from copy import deepcopy

from events import Store, create, legacy, metadata, require, restore, roster, samples, STATUSES
from games import simulate
from match import Practice
from qualification import rankings, result


class Tournament:
    def __init__(self, path):
        self.store = Store(path)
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
        elif action == "simulate_bracket":
            p = deepcopy(e["playoff"])
            require(e["test"] and p["started"] and not p["locked"])
            stop_before_finals = cmd.get("stopBeforeFinals", False)
            require(type(stop_before_finals) is bool)
            for _ in range(100):
                matches, podium = playoffs.bracket(p)
                if podium:
                    break
                match = next((x for x in matches if x["ready"]),None)
                require(match)
                if stop_before_finals and match["key"].startswith("F"):
                    break
                playoffs.save(p,match["key"],result(e["game"],simulate(e["game"],random)),False)
            else:
                raise ValueError("Too many replays. Try simulating again.")
            self.event = dict(e, playoff=p)
        elif action == "details":
            updated = metadata(cmd)
            require(not rows or updated["game"] == e["game"])
            self.event = dict(e, **updated)
        elif action == "inspect":
            require(cmd["status"] in STATUSES and any(r["id"] == cmd["id"] for r in robots))
            self.event = dict(e, draft=None, metrics=e["metrics"] if rows else None,
                              robots=[dict(r,status=cmd["status"]) if r["id"] == cmd["id"] else r
                                         for r in robots])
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
        else:
            raise ValueError("Unknown event action.")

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

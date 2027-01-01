import json
from pathlib import Path

from . import liftoff, overload

RULES = {"LIFTOFF": liftoff, "OVERLOAD": overload}
CURRENT_GAME = json.loads(Path(__file__).with_name("seasons.json").read_text(encoding="utf-8"))[0]
FOULS = {"major_foul": None, "minor_foul": None}
LIMITS = {
    "LIFTOFF": {"goal": None, "exc": None, "p1": 2, "p2": 2, **FOULS},
    "OVERLOAD": {
        **{f"{scale}_blocks": None for scale in overload.SCALES},
        "ground": None, "walls": 4, **FOULS,
        **{f"{scale}_owned": 1 for scale in overload.SCALES},
    },
}


def blank(game):
    return {side: dict.fromkeys(LIMITS[game], 0) for side in ("red", "blue")}


def summarize(game, scores):
    rules = RULES[game]
    totals = {side: rules.calc_match_score(row) for side, row in scores.items()}
    return {
        side: dict(values=row.copy(), total=totals[side],
                   rp=rules.calc_match_rp(row, totals[side], totals[other]),
                   indicators=rules.rp_indicators(row),
                   breakdown=rules.breakdown_rows(row))
        for side, other in (("red", "blue"), ("blue", "red"))
        for row in [scores[side]]
    }


def simulate(game, rng):
    scores = blank(game)
    if game == "OVERLOAD":
        overload.distribute_scores(scores, rng)
    else:
        for row in scores.values():
            for key, limit in LIMITS[game].items():
                row[key] = rng.randint(0, limit or (2 if key in FOULS else 40))
    return scores

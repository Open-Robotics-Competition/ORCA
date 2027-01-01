"""Adapters between the desktop competition algorithms and event snapshots."""
import random
from .Match import Match
from .Team import Team
from .generator_standard import generate_standard
from .generator_round_robin import generate_round_robin
from .calculate_rankings import calculate_rankings
from .analyze_schedule import analyze_schedule
from orca_shared.games import summarize


def teams(robots):
    result = []
    for number, robot in enumerate(robots, 1):
        team = Team()
        team.eventID, team.name = number, robot["id"]
        result.append(team)
    return result


def generate(robots, mode, batches, iterations, seed=None, *, progress=None):
    roster = [t for t in teams(robots) if robots[t.eventID-1]["status"] == "Passed"]
    if len(roster) < 4:
        raise ValueError("At least four robots must pass inspection.")
    generator = {"Standard": generate_standard, "Round-robin": generate_round_robin}.get(mode)
    if not generator or type(batches) != int or type(iterations) != int or min(batches, iterations) < 1:
        raise ValueError("Choose a format and positive batch and iteration counts.")
    rng = random.Random(seed)
    best = None
    for completed in range(iterations):
        # Count every attempt, including candidates rejected by the generator.
        if progress and completed:
            progress(completed)
        try:
            schedule = generator(roster, batches, rng)
        except ValueError:
            continue
        metrics = analyze_schedule(schedule, roster)
        cost = (metrics["back_to_back_cases"] * .25 + metrics["repeat_partner_cases"] * 2
                + metrics["repeat_opponent_cases"] * 1.5)
        if best is None or cost < best:
            best = cost
            counts = metrics.pop("non_surrogate_matches").values()
            metrics.update(mode=mode, batches=batches, iterations=iterations,
                           minimum=min(counts), maximum=max(counts))
            winner = [dict(red=[m.red_team_1, m.red_team_2], blue=[m.blue_team_1, m.blue_team_2],
                           surrogates=m.surrogate_team_ids, batch=m.batch, result=None) for m in schedule]
            stats = metrics
    if progress:
        progress(iterations)
    if best is None:
        raise ValueError("Unable to generate this schedule. Check the roster and try again.")
    return winner, stats


def result(game, scores):
    summary = summarize(game, scores)
    return dict(scores=scores, **{side: summary[side]["total"] for side in summary},
                rp={side: summary[side]["rp"] for side in summary})


def rankings(robots, schedule, number=None, replacement=None):
    played = []
    for i, row in enumerate(schedule, 1):
        outcome = replacement if i == number else row["result"]
        if outcome:
            m = Match()
            m.played = True
            m.red_team_1, m.red_team_2 = row["red"]
            m.blue_team_1, m.blue_team_2 = row["blue"]
            m.surrogate_team_ids = row["surrogates"]
            m.red_score, m.blue_score = outcome["red"], outcome["blue"]
            m.red_rp, m.blue_rp = outcome["rp"]["red"], outcome["rp"]["blue"]
            played.append(m)
    assigned = {i for row in schedule for i in row["red"] + row["blue"]}
    rows = calculate_rankings(played, [t for t in teams(robots) if not schedule or t.eventID in assigned])
    for row in rows:
        row["number"] = row.pop("team").eventID
    return rows

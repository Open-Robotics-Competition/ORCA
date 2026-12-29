SCALES = ("scale1", "scale2", "scale3")


def calc_match_score(scores):
	return (
		sum(scores[f"{scale}_owned"] * 15 + scores[f"{scale}_blocks"] * 4 for scale in SCALES)
		+ scores["ground"] + min(4, max(0, scores["walls"])) * 8
		- scores.get("major_foul", 0) * 15 - scores.get("minor_foul", 0) * 5
	)


def calc_solo_score(scores):
	return calc_match_score(scores)


def rp_indicators(scores):
	blocks = [scores[f"{scale}_blocks"] for scale in SCALES]
	return (("SCALE RP", any(count >= 8 for count in blocks)), ("BALANCE RP", all(count >= 4 for count in blocks)))


def calc_match_rp(scores, own_total, opponent_total):
	result = 3 if own_total > opponent_total else 2 if own_total == opponent_total else 0
	return result + sum(met for _name, met in rp_indicators(scores))


def breakdown_rows(scores):
	rows = [
		(f"SCALE {index}", bool(scores[f"{scale}_owned"]), scores[f"{scale}_blocks"],
		 scores[f"{scale}_owned"] * 15 + scores[f"{scale}_blocks"] * 4)
		for index, scale in enumerate(SCALES, start=1)
	]
	fouls = scores.get("major_foul", 0) * 15 + scores.get("minor_foul", 0) * 5
	return rows + [("GROUND", None, scores["ground"], scores["ground"]),
		("WALL", None, scores["walls"], min(4, max(0, scores["walls"])) * 8), ("FOUL", None, fouls, -fouls)]


def match_subscores(scores):
	fouls = scores.get("major_foul", 0) * 15 + scores.get("minor_foul", 0) * 5
	return [(f"SCALE {index}", scores[f"{scale}_blocks"]) for index, scale in enumerate(SCALES, start=1)] + [("GROUND", scores["ground"]), ("WALL", scores["walls"]), ("FOUL", fouls)]


def solo_subscores(scores):
	return match_subscores(scores)


def distribute_scores(scores, rng):
    """Populate a fresh score sheet from a single field-wide block supply."""
    destinations = [(row, key) for row in scores.values()
                    for key in ("scale1_blocks", "scale2_blocks", "scale3_blocks", "ground")]
    for _ in range(rng.randint(36, 56)):
        row, key = rng.choice(destinations)
        row[key] += 1

    for scale in SCALES:
        key = scale + "_blocks"
        red, blue = scores["red"], scores["blue"]
        if red[key] == blue[key]:
            continue  # Equal loads leave the scale neutral.
        leader, trailer = (red, blue) if red[key] > blue[key] else (blue, red)
        owner = trailer if rng.random() < 0.20 else leader
        owner[scale + "_owned"] = 1

    for row in scores.values():
        row["walls"] = rng.randint(0, 4)
        if rng.random() < 0.15:
            foul = "minor_foul" if rng.random() < 0.80 else "major_foul"
            row[foul] = 1

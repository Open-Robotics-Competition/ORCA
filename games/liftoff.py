GOAL_RP_THRESHOLD = 90
PARK_RP_THRESHOLD = 40


def goal_points(scores: dict[str, int]) -> int:
	return scores["goal"] * 3


def parking_points(scores: dict[str, int]) -> int:
	return sum(15 if scores[key] == 1 else 25 if scores[key] == 2 else 0 for key in ("p1", "p2"))


def calc_match_score(scores: dict[str, int]) -> int:
	return (
		goal_points(scores) + scores["exc"] + parking_points(scores)
		- scores.get("major_foul", 0) * 15 - scores.get("minor_foul", 0) * 5
	)


def calc_match_rp(own_scores: dict[str, int], own_total: int, opponent_total: int) -> int:
	if own_total > opponent_total:
		rp = 3
	elif own_total == opponent_total:
		rp = 2
	else:
		rp = 0
	if goal_points(own_scores) >= GOAL_RP_THRESHOLD:
		rp += 1
	if parking_points(own_scores) >= PARK_RP_THRESHOLD:
		rp += 1
	return rp


def calc_solo_score(scores: dict[str, int]) -> int:
	parking_points_value = 15 if scores["p1"] == 1 else 25 if scores["p1"] == 2 else 0
	return (
		scores["goal"] * 3 + scores["exc"] + parking_points_value
		- scores.get("major_foul", 0) * 15 - scores.get("minor_foul", 0) * 5
	)

def rp_indicators(scores):
	return (
		("GOAL RP", goal_points(scores) >= GOAL_RP_THRESHOLD),
		("PARK RP", parking_points(scores) >= PARK_RP_THRESHOLD),
	)


def breakdown_rows(scores):
	park_names = ("NONE", "PARTIAL", "FULL")
	rows = [("GOAL", scores["goal"], goal_points(scores)), ("ZONE", scores["exc"], scores["exc"])]
	for key, title in (("p1", "PARK1"), ("p2", "PARK2")):
		park = scores[key]
		rows.append((title, park_names[park] if 0 <= park < 3 else str(park), 15 if park == 1 else 25 if park == 2 else 0))
	fouls = scores["major_foul"] * 15 + scores["minor_foul"] * 5
	rows.append(("FOUL", fouls, -fouls))
	return rows


def match_subscores(scores):
	return [("GOAL", scores["goal"]), ("EXCL", scores["exc"]), ("PRK1", scores["p1"]),
		("PRK2", scores["p2"]), ("FOUL", scores["major_foul"] * 15 + scores["minor_foul"] * 5)]


def solo_subscores(scores):
	return [("GOAL", scores["goal"]), ("EXCL", scores["exc"]), ("PARK", scores["p1"])]

"""Estimate robot contributions from completed qualification alliance scores."""
from functools import lru_cache


@lru_cache(maxsize=4)
def offensive_ratings(alliances):
    # Each row of A has two ones. Apply AᵀA directly from pairs, keeping
    # surrogate partners in the scoring model even for uncounted appearances.
    size = 1 + max((max(a, b) for a, b, _ in alliances), default=0)
    residual = [0.0] * size
    for a, b, points in alliances:
        residual[a] += points
        residual[b] += points
    # Conjugate gradients from zero give the minimum-norm least-squares
    # estimate when partners cannot yet be distinguished.
    rating = [0.0] * size
    direction = residual.copy()
    norm = sum(x*x for x in residual)
    tolerance = norm * 1e-22
    for _ in range(2 * size):
        if norm <= tolerance:
            break
        product = [0.0] * size
        denominator = 0.0
        for a, b, _ in alliances:
            total = direction[a] + direction[b]
            denominator += total * total
            product[a] += total
            product[b] += total
        if not denominator:
            break
        step = norm / denominator
        for i in range(size):
            rating[i] += step * direction[i]
            residual[i] -= step * product[i]
        next_norm = sum(x*x for x in residual)
        direction = [r + next_norm / norm * d for r, d in zip(residual, direction)]
        norm = next_norm
    return tuple(round(x, 6) for x in rating)

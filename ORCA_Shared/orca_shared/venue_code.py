"""Shared format for the operator's short-lived venue credential."""
import re
import secrets
import string


def normalize_code(value):
    value = value.strip()
    if not re.fullmatch(r"(?:[A-Za-z0-9]{4}-){2}[A-Za-z0-9]{4}|[A-Za-z0-9]{12}", value):
        raise ValueError("Enter a venue code like 1A7N-BHY6-154C.")
    compact = value.replace("-", "").upper()
    return "-".join(compact[i:i+4] for i in range(0, 12, 4))


def generate_code():
    return normalize_code("".join(secrets.choice(string.ascii_uppercase + string.digits)
                                  for _ in range(12)))

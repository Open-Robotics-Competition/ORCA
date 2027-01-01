"""Import the shared engine without entering the Windows launcher."""
import sys
from pathlib import Path

source = Path(__file__).resolve().parent
if not getattr(sys, "frozen", False):
    source = source.parent / "ORCA_Shared"
    if not (source / "orca_shared" / "tournament.py").is_file():
        raise RuntimeError("Missing ORCA_Shared/orca_shared in this checkout.")
    sys.path.insert(0, str(source))

from orca_shared import events
from orca_shared import playoffs
from orca_shared.inspection import Inspections
from orca_shared.qualification import generate, rankings
from orca_shared.tournament import Tournament
from orca_shared.venue_code import generate_code, normalize_code

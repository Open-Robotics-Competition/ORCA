import os
import sys

from django.core.management import execute_from_command_line


def main(argv):
    if "--dev" in argv:
        argv.remove("--dev")
        os.environ["ORCA_DEV"] = "1"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "registry.settings")
    execute_from_command_line(argv)
    if argv[1:2] == ["migrate"] and os.environ.get("ORCA_DEV") == "1" and len(argv) == 2:
        from registry.transfer import simulation_roster
        print(f"Dev mode · 16 simulated teams with {len(simulation_roster())} robots ready.")


if __name__ == "__main__":
    main(sys.argv)

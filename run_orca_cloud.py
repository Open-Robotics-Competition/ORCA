"""Run the ORCA registry and hosted tournaments from source or a Windows release."""
import argparse
from ipaddress import IPv4Address
import os
from pathlib import Path
import socket
import sys


def lan_addresses():
    try:
        addresses = socket.gethostbyname_ex(socket.gethostname())[2]
    except socket.gaierror:
        return []
    return sorted({ip for ip in map(IPv4Address, addresses)
                   if not (ip.is_loopback or ip.is_unspecified or ip.is_multicast)})


def main():
    parser = argparse.ArgumentParser(description="ORCA Cloud tournament server")
    parser.add_argument("--dev", action="store_true", default=os.environ.get("ORCA_DEV") == "1",
                        help="Use the separate simulation database")
    binding = parser.add_mutually_exclusive_group()
    binding.add_argument("--host", default="127.0.0.1", help="IPv4 bind address (default 127.0.0.1)")
    binding.add_argument("--lan", action="store_true",
                         help="Listen on all IPv4 interfaces and print URLs for trusted LAN testing")
    parser.add_argument("--port", type=int, help="Default 8100 or 8101 in dev mode")
    parser.add_argument("--data-dir", type=Path, help="Directory for the registry and simulation databases")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--migrate", action="store_true", help="Initialize or upgrade the selected database and exit")
    actions.add_argument("--createsuperuser", action="store_true", help="Create an administrator and exit")
    actions.add_argument("--check", action="store_true", help="Run Django system checks and exit")
    args = parser.parse_args()
    if args.port is None:
        args.port = 8101 if args.dev else 8100
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port between 1 and 65535.")
    root = Path(__file__).resolve().parent
    if getattr(sys, "frozen", False):
        default_data = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ORCA_Cloud"
    else:
        default_data = root / "ORCA_Cloud"
        sys.path.insert(0, str(default_data))
    data = args.data_dir or Path(os.environ.get("ORCA_CLOUD_DATA", default_data))
    data = data.expanduser().resolve()
    data.mkdir(parents=True, exist_ok=True)
    os.environ["ORCA_CLOUD_DATA"] = str(data)
    os.environ["ORCA_DEV"] = "1" if args.dev else "0"
    from manage import main as manage
    from engine import source
    db = data / ("dev.sqlite3" if args.dev else "registry.sqlite3")
    print(f"ORCA Cloud database  {db}", flush=True)
    for command in ("migrate", "createsuperuser", "check"):
        if getattr(args, command):
            manage([sys.argv[0], command])
            return
    if not db.is_file():
        parser.error("Initialize this database first with --migrate and the same mode and data directory.")
    if not (source / "dist" / "index.html").is_file():
        parser.error("Run npm run build in ORCA_Shared first.")
    if args.lan:
        addresses = [str(ip) for ip in lan_addresses()]
        if not addresses:
            parser.error("No LAN IPv4 address found. Check your network connection or use --host and ORCA_HOSTS.")
        # Django validates HTTP hosts and Channels validates WebSocket origins against this list.
        os.environ["ORCA_HOSTS"] = " ".join(os.environ.get("ORCA_HOSTS", "").split() + addresses)
        print("LAN testing enabled on all IPv4 interfaces. Use only on trusted networks.")
        for ip in addresses:
            print(f"LAN         http://{ip}:{args.port}/")
    print(f"ORCA Cloud  http://{args.host}:{args.port}/", flush=True)
    address = f"{'0.0.0.0' if args.lan else args.host}:{args.port}"
    manage([sys.argv[0], "runserver", address, "--noreload"])


if __name__ == "__main__":
    main()

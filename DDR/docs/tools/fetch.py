"""Fetch pinned public inputs for the offline A733 DDR checks."""

import argparse
import csv
import hashlib
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
INPUTS = ROOT / ".inputs"
MANIFEST = ROOT / "references/inputs.csv"


def inputs(group):
    with MANIFEST.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["group"] == group or (group == "history" and row["group"] == "replay"):
                path = INPUTS / row["file"]
                if not path.resolve().is_relative_to(INPUTS.resolve()):
                    raise ValueError(row["file"])
                yield path, row


def verify(data, row):
    if len(data) != int(row["bytes"]) or hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise ValueError(f"length or SHA-256 mismatch for {row['file']}")


def check(group, download=False):
    for path, row in inputs(group):
        if path.exists():
            verify(path.read_bytes(), row)
        elif download:
            print("Fetching", row["file"], flush=True)
            req = Request(row["url"], headers={"User-Agent": "A733-DDR-replay/1.0"})
            with urlopen(req, timeout=60) as reply:
                data = reply.read(int(row["bytes"]) + 1)
            verify(data, row)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        else:
            raise FileNotFoundError(f"{row['file']} missing. Run python docs/tools/fetch.py {group}")
        print("OK", row["file"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("group", choices=["replay", "history", "manual"])
    cli.add_argument("--check", action="store_true", help="verify local inputs offline")
    args = cli.parse_args()
    check(args.group, download=not args.check)

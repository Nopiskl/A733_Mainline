#!/usr/bin/env python3
"""Stage Cubie A7A Edge patches or replay one source series."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EDGE = ROOT / "integration/edge"
KDIR = Path("kernel/archive/sun60iw2-7.3")
CONFIG = "linux-sun60iw2-edge.config"
SYMBOL = re.compile(r"^(?:# )?(CONFIG_\w+)(?:=| is not set$)")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def series(target):
    paths = [ROOT / name for name in (EDGE / (target + ".series")).read_text().splitlines()]
    if not paths or len(set(paths)) != len(paths):
        raise SystemExit("Empty or duplicate series: " + target)
    return paths


def merge_config(base):
    overrides = {}
    for module in ("GPU", "Cedrus", "NPU"):
        for line in (ROOT / module / "config/edge.fragment").read_text().splitlines():
            match = SYMBOL.match(line)
            if not match:
                raise SystemExit("Invalid fragment line: " + line)
            key = match[1]
            if overrides.setdefault(key, line) != line:
                raise SystemExit("Conflicting settings for " + key)
    lines = []
    for line in base.read_text().splitlines():
        match = SYMBOL.match(line)
        if not match or match[1] not in overrides:
            lines.append(line)
    return ("\n".join(lines + list(overrides.values())) + "\n").encode()


def stage(armbian, dest):
    base = armbian / "config/kernel" / CONFIG
    archive = armbian / "patch" / KDIR
    index = "".join(f"{digest(p)}  {p.name}\n" for p in sorted(archive.glob("*.patch")))
    if digest(base) != "b34f609bb81910dd1648e9d68e66b644eb984197e2cd28d07b428f0934690f79" or \
            hashlib.sha256(index.encode()).hexdigest() != "3e95b57538cdfd1fa03dca150c6b08b178b2ba7e5fa03a7964fd5e0401f9136f":
        raise SystemExit("Armbian Edge inputs changed. Check the base in README.md.")
    if (dest / "config/kernel" / CONFIG).exists():
        raise SystemExit("Existing kernel config under config/kernel. Use a separate directory.")
    outputs = {dest / CONFIG: merge_config(base)}
    for patch in series("linux"):
        folder = dest / KDIR
        for peer in folder.glob(patch.name[:4] + "-*.patch"):
            if peer.name != patch.name:
                raise SystemExit(f"Conflicting patch number: {peer}")
        outputs[folder / patch.name] = patch.read_bytes()
    for file, data in outputs.items():
        if file.is_symlink() or (file.exists() and file.read_bytes() != data):
            raise SystemExit(f"Refusing to overwrite {file}")
    for file, data in outputs.items():
        file.parent.mkdir(parents=True, exist_ok=True)
        if not file.exists():
            with file.open("xb") as stream:
                stream.write(data)
    print(f"{len(outputs)-1} kernel patches and {CONFIG} in {dest}")


def replay(tree, patches):
    # Avoid a parent repository changing the meaning of paths in a source tarball.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tree.parent))
    for patch in patches:
        subprocess.run(["git", "apply", "--whitespace=nowarn", str(patch)],
                       check=True, cwd=tree, env=env)


def check(tree, patches):
    # Each patch sees all earlier changes, including newly created files.
    with tempfile.TemporaryDirectory(prefix="a733-series-") as tmp:
        files = set()
        for patch in patches:
            files.update(re.findall(r"^(?:--- a|\+\+\+ b)/([^\s]+)", patch.read_text(), re.M))
        for name in files:
            src, dst = tree / name, Path(tmp) / name
            if src.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, dst)
        replay(Path(tmp), patches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    install = commands.add_parser("stage", help="write an Armbian USERPATCHES_PATH")
    install.add_argument("dest", type=Path)
    install.add_argument("--armbian", type=Path, default=ROOT.parent.parent / "armbian-build")
    for action in ("check", "apply"):
        command = commands.add_parser(action)
        command.add_argument("target", choices=("linux", "mesa", "ffmpeg"))
        command.add_argument("source", type=Path)
    args = parser.parse_args()
    subprocess.run(["sha256sum", "--quiet", "-c", "integration/edge/sha256sums"],
                   check=True, cwd=ROOT)
    if args.cmd == "stage":
        stage(args.armbian.resolve(), args.dest.resolve())
        return
    patches = series(args.target)
    tree = args.source.resolve(strict=True)
    check(tree, patches)
    if args.cmd == "apply":
        replay(tree, patches)
    print(f"{args.cmd} {args.target}: {len(patches)} patches")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))

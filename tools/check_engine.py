"""Verify the packed engine against Git without importing or unpacking it."""

import argparse
import ast
import codecs
import io
import subprocess
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args, data=None):
    result = subprocess.run(
        ["git", *args], cwd=ROOT, input=data, capture_output=True, check=False
    )
    if result.returncode:
        raise ValueError(
            result.stderr.decode(errors="replace").strip() or "Git lookup failed"
        )
    return result.stdout.decode("ascii").strip()


def check(limit, staged):
    target = ":main.py" if staged else "HEAD:main.py"
    oid = git("rev-parse", "--verify", target)
    if git("cat-file", "-t", oid) != "blob":
        raise ValueError(f"{target} must be a file")
    size = int(git("cat-file", "-s", oid))
    print(f"{target}  {oid}  {size}/{limit} bytes")
    if size > limit:
        raise ValueError(f"engine exceeds budget by {size - limit} bytes")

    path = ROOT / "main.py"
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular working-tree main.py")
    if path.stat().st_size != size:
        raise ValueError(f"working-tree size differs from {target}")
    raw = path.read_bytes()
    if git("hash-object", "--stdin", data=raw) != oid:
        raise ValueError(f"working-tree bytes differ from {target}")

    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    if codecs.lookup(encoding).name != "iso8859-1":
        raise ValueError("expected a Latin-1 source declaration")
    ast.parse(raw.decode(encoding), filename="main.py")
    print(f"OK  Latin-1 source, matching bytes, {limit - size} bytes remaining")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limit", type=int, default=4096, help="maximum bytes (default 4096)"
    )
    parser.add_argument(
        "--staged", action="store_true", help="compare with the index instead of HEAD"
    )
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    try:
        check(args.limit, args.staged)
    except (OSError, ValueError, LookupError, SyntaxError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

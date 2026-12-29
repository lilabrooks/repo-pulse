"""Check Repo Pulse's documented Python pins without importing any packages."""

import argparse
import re
import stat
import subprocess
import sys
from pathlib import Path

CORE = "requirements.txt"
BROWSER = "requirements-browser.txt"
INVENTORIES = {
    CORE: "docs/adr/0001-python-web-stack.md",
    BROWSER: "docs/adr/0010-guided-recovery.md",
}
RELATED = ("docs/adr/0016-testclient-httpx2.md", "docs/adr/0023-validate-openapi.md")
NUMBER = r"(?:0|[1-9][0-9]*)"
PIN = re.compile(rf"([a-z0-9]+(?:[-_.][a-z0-9]+)*)==({NUMBER}\.{NUMBER}\.{NUMBER})")


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def read_file(name):
    path = Path(name)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"{name} must be a regular file")
    return path.read_bytes().decode("utf-8")


def package_key(name):
    return re.sub("[-_.]+", "-", name.lower())


def pins(name, text):
    """Only the repository's exact pin syntax is supported, never pip options."""
    packages = {}
    for number, line in enumerate(text.split("\n"), 1):
        if not line or line.startswith("#"):
            continue
        match = PIN.fullmatch(line)
        if not match:
            raise ValueError(f"{name}:{number} expected package==X.Y.Z")
        package, version = match.groups()
        key = package_key(package)
        if key in packages:
            raise ValueError(f"{name}:{number} duplicate package")
        packages[key] = tuple(map(int, version.split(".")))
    if not packages:
        raise ValueError(f"{name} has no packages")
    return packages


def inventory():
    seen = set()
    for name, adr in INVENTORIES.items():
        packages = pins(name, read_file(name))
        if seen.intersection(packages):
            raise ValueError("A package occurs in both requirements files")
        seen.update(packages)
        target = re.escape("../../" + name)
        role = rf"^- \*\*\[([\w.-]+)\]\({target}\)\*\* [A-Za-z]"
        documented = re.findall(role, read_file(adr), re.M)
        if sorted(map(package_key, documented)) != sorted(packages):
            raise ValueError(f"Match the linked package roles in {adr} to {name}")
    for adr in RELATED:
        if "](../../requirements.txt)" not in read_file(adr):
            raise ValueError(f"Link {adr} to the core requirements")
    # These four decisions describe roles. Exact releases belong in the log.
    for adr in (*INVENTORIES.values(), *RELATED):
        if re.search(r"\b[vV]?[0-9]+\.[0-9]+\.[0-9]+\b", read_file(adr)):
            raise ValueError(f"Keep exact versions in the requirements files, not {adr}")


def layout(text):
    # Mask version fields only. Preserve comments, order and final newlines.
    return [line.split("==")[0] if PIN.fullmatch(line) else line
            for line in text.split("\n")]


def routine(name, before, after):
    old = pins(name, before)
    new = pins(name, after)
    if old.keys() != new.keys():
        return False
    if any(old[k][0] != new[k][0] or old[k] > new[k] for k in old):
        return False
    return old != new and layout(before) == layout(after)


def check_changes(base):
    pairs = set(sys.stdin.read().splitlines())
    commit = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").decode().strip()
    for name, adr in INVENTORIES.items():
        for doc in (adr, *RELATED) if name == CORE else (adr,):
            if f"{name}\t{doc}" not in pairs:
                raise ValueError(f"Missing mapping from {name} to {doc}")
        before = git("show", f"{commit}:{name}").decode()
        after = read_file(name)
        mode = git("ls-tree", commit, "--", name).split()[0]
        current = b"100755" if Path(name).stat().st_mode & stat.S_IXUSR else b"100644"
        if mode == current and (before == after or routine(name, before, after)):
            continue
        if git("show", f"{commit}:{adr}").decode().split() == read_file(adr).split():
            raise ValueError(f"Document the nonroutine change to {name} in {adr}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory", action="store_true")
    mode.add_argument("--base")
    args = parser.parse_args()
    try:
        inventory()
        if args.base is not None:
            check_changes(args.base)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Dependency documentation: {exc}")

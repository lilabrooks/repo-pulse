"""Load the optional token as data before starting the local dashboard."""

import os
from pathlib import Path
import re

import uvicorn


_ASSIGNMENT = re.compile(r"""(?:export )?GITHUB_TOKEN=(['"]?)([A-Za-z0-9_./+=-]*)\1""")
_REPAIR = (
    "Cannot load .env. Check that the file is readable and contains only comments, "
    "blank lines and one optional GITHUB_TOKEN=value line with no spaces around =. "
    "Correct the file and restart with make run."
)


def _read_token(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if path.is_symlink():
            raise
        return None

    token = None
    for line in text.split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _ASSIGNMENT.fullmatch(line)
        if not match or token is not None:
            raise ValueError
        token = match[2]
    return token


def main(path: Path = Path(".env")) -> None:
    try:
        token = _read_token(path)
    except (OSError, ValueError):
        raise SystemExit(_REPAIR) from None
    if token is not None:
        os.environ["GITHUB_TOKEN"] = token
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()

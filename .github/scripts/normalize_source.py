# .github/scripts/normalize_source.py
# ============================================================
# Usage:
# ============================================================

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
RULE = "# ============================================================"
EXTENSIONS = {".py", ".sh"}
EXCLUDED = {".git", ".venv", "__pycache__", ".pytest_cache"}


def normalize(path: Path) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    prefix = []
    if lines and lines[0].startswith("#!"):
        prefix.append(lines.pop(0))
    if lines and re.match(r"#.*coding[:=]", lines[0]):
        prefix.append(lines.pop(0))
    if len(lines) >= 4 and lines[1:4] == [RULE, "# Usage:", RULE]:
        lines = lines[4:]
    body = []
    blank = False
    for line in lines:
        if not line.strip():
            if not blank:
                body.append("")
            blank = True
        else:
            body.append(line.rstrip())
            blank = False
    while body and not body[0]:
        body.pop(0)
    while body and not body[-1]:
        body.pop()
    header = [f"# {path.relative_to(ROOT).as_posix()}", RULE, "# Usage:", RULE, ""]
    path.write_text("\n".join(prefix + header + body) + "\n", encoding="utf-8")


def main() -> None:
    for path in sorted(ROOT.rglob("*")):
        if path.is_file() and path.suffix in EXTENSIONS and not EXCLUDED.intersection(path.parts):
            normalize(path)


if __name__ == "__main__":
    main()

# Keep normalization deterministic across repeated runs.

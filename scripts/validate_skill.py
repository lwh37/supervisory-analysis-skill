#!/usr/bin/env python3
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
if not match:
    raise SystemExit("SKILL.md frontmatter missing")
frontmatter = match.group(1)
for key in ("name:", "description:"):
    if key not in frontmatter:
        raise SystemExit(f"SKILL.md frontmatter missing {key}")
if "supervision_upload.py" not in text:
    raise SystemExit("SKILL.md must declare the stable wrapper")
print("skill validation passed")

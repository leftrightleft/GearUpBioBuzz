"""Link the priority table to the matching findings after the review passes validation."""

from collections import defaultdict
from html import escape
import re
import sys


def link_findings(markdown):
    lines = markdown.split("\n")
    headings = defaultdict(list)
    for i, line in enumerate(lines):
        match = re.fullmatch(r"### (?:High|Medium|Low|Fixed) · (.+)", line)
        if match:
            headings[match[1].strip().casefold()].append(i)

    # Rows are ordered by priority, but the detailed sections are grouped by subsystem.
    in_table = False
    number = 0
    for i, line in enumerate(lines):
        cells = [cell.strip() for cell in line.split("|")]
        if not in_table:
            in_table = cells == ["", "Priority", "Area", "Finding", "Status", ""]
            continue
        if not line.startswith("|"):
            break
        if len(cells) != 6 or "[" in cells[3] or "]" in cells[3]:
            continue
        title = cells[3]
        matches = headings.pop(title.casefold(), [])
        if len(matches) != 1:
            continue  # Leave an ambiguous or missing destination as plain text.
        number += 1
        anchor = f"gearup-finding-{number}"
        # GitHub prefixes HTML IDs with "user-content-" when it renders issue bodies.
        cells[3] = f"[{title}](#user-content-{anchor})"
        lines[i] = " | ".join(cells).strip()
        target = matches[0]
        lines[target] = f'<h3 id="{anchor}">{escape(lines[target][4:])}</h3>'
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.write(link_findings(sys.stdin.read()))

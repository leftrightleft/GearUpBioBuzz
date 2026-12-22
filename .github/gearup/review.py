"""Gear Up weekly review. Python 3.11+, standard library only."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

ENV = os.environ
FORK = "leftrightleft/gearupbiobuzz"
TEAM = "gearup12499-org/gearupbiobuzz"
HERE = Path(__file__).parent
SCOPE = [":(glob)TeamCode/**/*.java", ":(glob)TeamCode/**/*.kt",
         "TeamCode/build.gradle", "TeamCode/build.gradle.kts", "build.gradle",
         "build.common.gradle", "build.dependencies.gradle", "settings.gradle"]
# Keep the previous issue format readable, including reviews students have closed.
MARK = re.compile(r"^<!-- gearup-weekly:v(?:1|2) run=(\d+) head=([0-9a-f]{40})"
                  r"(?: delivery=(?:pending|sent|rejected))? -->\r?\n")
SCHEMA = json.loads((HERE / "report.schema.json").read_text())
ICONS = {
    "Auto": "🧭", "TeleOp": "🎮", "Drive & localization": "📍", "Vision": "📷",
    "Intake & transfer": "⚙️", "Shooter & turret": "🎯", "Endgame": "🏁",
    "Controls & sensors": "🎛️", "Build & testing": "🧰", "Shared code": "🧩",
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def summary(message):
    with open(ENV["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
        print(message, file=stream)


def github(suffix="", payload=None, method="GET"):
    url = "https://api.github.com/repos/" + ENV["GITHUB_REPOSITORY"] + "/issues" + suffix
    headers = {"Content-Type": "application/json", "User-Agent": "gearup-weekly",
               "Authorization": "Bearer " + ENV["GH_TOKEN"]}
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def history():
    """Only our tagged issues, newest first. Never ingest comments or PRs."""
    result = []
    page = 1
    while len(result) < 7:
        batch = github(f"?state=all&sort=created&direction=desc&per_page=100&page={page}")
        for issue in batch:
            if "pull_request" in issue or (issue.get("user") or {}).get("login") != "github-actions[bot]":
                continue
            body = issue.get("body") or ""
            match = MARK.match(body)
            if match:
                run, head = match.groups()
                result.append(dict(number=issue["number"], head=head, run=run,
                                   body=body[match.end():][:12000]))
        if len(batch) < 100:
            break
        page += 1
    return result[:7]


def weekly_base(head):
    # A first-parent boundary captures merged work, including older side branches.
    return (git("rev-list", "--first-parent", "-1", "--before=7 days ago", head)
            or git("hash-object", "-t", "tree", "/dev/null"))


def changes(base, head):
    return git("diff", "--name-only", "--no-renames", base, head, "--", *SCOPE)


def force_requested():
    return ENV.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and ENV.get("FORCE_REVIEW") == "true"


def prepare():
    head = ENV["GITHUB_SHA"]
    fork = ENV["GITHUB_REPOSITORY"].lower() == FORK
    preview = fork and ENV.get("PUBLISH_REQUESTED") != "true"
    try:
        prior = history()
    except urllib.error.HTTPError as exc:
        if not preview or exc.code != 410:
            raise
        prior = []
        summary("Issues disabled. Using the seven-day diff for this preview.")
    if preview:
        summary("Personal fork preview only. No issue will be created.")
    week = weekly_base(head)
    base = prior[0]["head"] if prior else week
    # Refuse to silently lose history after a force push.
    if prior:
        check(subprocess.run(["git", "merge-base", "--is-ancestor", base, head]).returncode == 0,
              "The previous review is outside this history. Inspect the branch before publishing.")
    changed = changes(base, head)
    run_review = bool(changed) or force_requested()
    day = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    with open(ENV["GITHUB_OUTPUT"], "a") as out:
        print(f"day={day}\nbase={base}\nrun_review={str(run_review).lower()}", file=out)
    if not run_review:
        summary("No net robot source or build changes. Skipped the review and issue.")
        return
    if not changed:
        summary("Forced review of current robot code. No net source or build changes.")
    context = dict(mode="changes" if changed else "snapshot",
                   weekly_base=week, since_last_review=base, head=head,
                   scope=SCOPE, changed_paths=changed.splitlines(), reviews=prior[:6])
    prompt = (HERE / "weekly-review.md").read_text()
    (HERE / "run-prompt.md").write_text(prompt + "\n\n## Read-only review context\n" +
                                        json.dumps(context, ensure_ascii=False) + "\n")
    (HERE / "history.json").write_text(json.dumps(prior[:6]))


def validate(obj, schema=SCHEMA):
    kind = schema["type"]
    check(type(obj) is {"object": dict, "array": list, "string": str, "integer": int}[kind],
          "Unexpected report field type.")
    if kind == "object":
        check(set(obj) == set(schema["required"]), "Unexpected or missing report fields.")
        for k, sub in schema["properties"].items():
            validate(obj[k], sub)
    elif kind == "array":
        for item in obj:
            validate(item, schema["items"])
    elif kind == "string":
        check(len(obj) <= 2400 and not re.search(
            r'https?://|www\.|@|<[a-z!/?]|\]\(|\[|[\x00\r\n]|```|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_', obj, re.I),
            "Unexpected link, mention, credential-like text or oversized field.")
        check(obj.count("`") % 2 == 0, "Unbalanced inline code.")
        if "enum" in schema:
            check(obj in schema["enum"], "Unknown area or finding status.")


def root():
    return "https://github.com/" + ENV["GITHUB_REPOSITORY"]


def footer():
    flow = root() + "/actions/workflows/weekly-review.yml"
    run = root() + "/actions/runs/" + ENV["GITHUB_RUN_ID"]
    return (f"**Stop weekly reviews** · Open [the workflow]({flow}) → three dots → **Disable workflow**.  \n"
            f"**Stop this run** · Open [this run]({run}) → **Cancel workflow** if still running.")


PRIORITIES = {"High": "🔴", "Medium": "🟡", "Low": "🔵"}
FIXED = "Fixed in code"


def cell(text):
    # An inline operator such as || must not create extra table columns.
    return text.replace("|", r"\|")


def rank(f):
    return len(PRIORITIES) if f["status"] == FIXED else list(PRIORITIES).index(f["priority"])


def label(f):
    if f["status"] == FIXED:
        return "🟢 Fixed"
    return f'{PRIORITIES[f["priority"]]} {f["priority"]}'


def finding_blocks(f, prior, sha, area):
    key, path, line, n = f["key"], f["path"], f["line"], f["prior_issue"]
    check(re.fullmatch(r"[a-z0-9-]{2,60}", key), "Invalid key.")
    check(re.fullmatch(r"(?:TeamCode/[A-Za-z0-9_./-]+\.(?:java|kt|gradle|kts)|[a-z.]+\.gradle)", path)
          and ".." not in path and "//" not in path, "Invalid source path.")
    raw = subprocess.check_output(["git", "show", sha + ":" + path])
    check(1 <= line <= len(raw.splitlines()), "Missing source line.")
    check(all(f[k].strip() for k in ("title", "evidence", "suggestion", "test")), "Incomplete finding.")
    anchor = f'[`{Path(path).name} L{line}`]({root()}/blob/{sha}/{path}#L{line})'
    prev = next((x for x in prior if f"Key `{key}`" in x["body"]), None)
    check((n == 0 and f["status"] == "New" and prev is None) or
          (prev and n == prev["number"] and f["status"] != "New"), "Invalid prior finding link.")
    if n:
        anchor += f" · [Earlier review #{n}]({root()}/issues/{n})"
    check(len(f["snippet"]) <= 6 and all(len(line) <= 120 for line in f["snippet"]),
          "Keep code examples to six short lines.")
    if f["status"] == FIXED:
        blocks = [f'### {area} · {f["title"]}', anchor, f["suggestion"]]
    else:
        blocks = [f'### {label(f)} · {f["title"]}', f'**{f["status"]}** · {anchor}',
                  f["evidence"], f'**Suggested fix** · {f["suggestion"]}']
        if f["snippet"]:
            language = {".kt": "kotlin", ".kts": "kotlin", ".java": "java"}.get(Path(path).suffix, "")
            blocks.append(f"Illustrative example\n\n```{language}\n" + "\n".join(f["snippet"]) + "\n```")
    blocks.append(f'- [ ] **Check** · {f["test"]}')
    if f["detail"].strip():
        blocks.append(f'<details>\n<summary>A closer look</summary>\n\n{f["detail"]}\n\n</details>')
    # Retain the stable key for follow-ups without showing bookkeeping to students.
    blocks.append(f'<!-- Key `{key}` -->')
    return blocks


def render(report, prior):
    validate(report)
    if not any(report.values()):
        return None
    check(report["week"].strip(), "Missing summary.")
    sha, base, day = ENV["GITHUB_SHA"], ENV["BASE"], ENV["DAY"]
    check(re.fullmatch(r"[a-f0-9]{40}", base), "Invalid base commit.")
    title = "Gear Up 12499 | Software review · " + day
    if ENV["GITHUB_REPOSITORY"].lower() == FORK:
        title = "[Test] " + title

    snapshot = force_requested() and not changes(base, sha)
    if snapshot:
        title += " (snapshot)"
    body = [report["week"]]
    areas = report["areas"]
    check(len({a["name"] for a in areas}) == len(areas), "Repeated area.")
    rows = [(a["name"], f) for a in areas for f in a["findings"]]
    keys = [f["key"] for _, f in rows]
    check(len(keys) <= 4, "More than four findings across the review.")
    check(len(keys) == len(set(keys)), "Repeated finding key.")
    # A single sorted list drives the summary and the grouped sections.
    rows.sort(key=lambda row: rank(row[1]))
    if rows:
        table = ["| Priority | Area | What to watch |", "| --- | --- | --- |"]
        table += [f'| {label(f)} | {name} | {cell(f["title"])} |' for name, f in rows]
        body.append("\n".join(table))

    groups = {}
    fixed = []
    for name, finding in rows:
        if finding["status"] == FIXED:
            fixed.append((name, finding))
        else:
            groups.setdefault(name, []).append(finding)
    for name, findings in groups.items():
        body.append(f"## {ICONS[name]} {name}")
        for finding in findings:
            body.extend(finding_blocks(finding, prior, sha, name))
    for area in areas:
        if not area["findings"] and area["change"].strip():
            name = area["name"]
            body.extend([f"## {ICONS[name]} {name}", area["change"]])

    if fixed:
        body.append("## 🎉 Fixed since the last review")
        for name, finding in fixed:
            body.extend(finding_blocks(finding, prior, sha, name))

    if report["practice"]:
        check(len(report["practice"]) <= 4, "Keep practice to four rows.")
        table = ["| Test | Target |", "| --- | --- |"]
        for item in report["practice"]:
            check(item["measure"].strip() and item["target"].strip(), "Incomplete practice check.")
            table.append(f'| {cell(item["measure"])} | {cell(item["target"])} |')
        body += ["## 🧪 Practice challenge", "\n".join(table)]
    if report["idea"].strip():
        body.append("💡 **Worth trying** · " + report["idea"])

    links = [f"[Reviewed commit]({root()}/commit/{sha})"]
    if not snapshot and base != "4b825dc642cb6eb9a060e54bf8d69288fbee4904":
        links.append(f"[Changes reviewed]({root()}/compare/{base}...{sha})")
    if prior:
        links.append(f'[Previous review]({root()}/issues/{prior[0]["number"]})')
    body += ["---", " · ".join(links), "Static review. Verify behavior on the robot.",
             "<details>\n<summary>How to stop reviews</summary>\n\n" + footer() + "\n\n</details>"]
    issue = "\n\n".join(body)
    check(len(issue) < 12000, "Review too long to use as memory.")
    return title, issue


def publish(report):
    repo = ENV["GITHUB_REPOSITORY"].lower()
    manual_test = (repo == FORK and ENV.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                   and ENV.get("PUBLISH_REQUESTED") == "true"
                   and ENV.get("GITHUB_REF") in ("refs/heads/master", "refs/heads/weekly-software-review"))
    check(repo == TEAM or manual_test, "Publishing requires an authorized repository and run.")
    if not force_requested() and not changes(ENV["BASE"], ENV["GITHUB_SHA"]):
        summary("No net changes. Nothing published.")
        return
    recent = history()
    run, head = ENV["GITHUB_RUN_ID"], ENV["GITHUB_SHA"]
    existing = next((x for x in recent if x["run"] == run), None)
    if existing:
        number = existing["number"]
        summary(f"[Review #{number}]({root()}/issues/{number}) already exists.")
        return
    prior = recent[:6]
    check(not prior or prior[0]["head"] == ENV["BASE"], "A newer review exists. Start a fresh run.")
    result = render(report, prior)
    if not result:
        summary("No in-scope changes reported. Nothing published.")
        return
    title, body = result
    marker = f"<!-- gearup-weekly:v2 run={run} head={head} -->\n"
    number = github("", {"title": title, "body": marker + body}, "POST")["number"]
    summary(f"[Review #{number}]({root()}/issues/{number})")


def main(mode):
    if mode == "prepare":
        prepare()
        return
    report = json.loads(ENV["REPORT"])
    if mode == "preview":
        result = render(report, json.loads((HERE / "history.json").read_text()))
        if result:
            title, body = result
            summary("# " + title + "\n\n" + body)
        else:
            summary("Nothing to publish.")
    elif mode == "publish":
        publish(report)
    else:
        raise ValueError("Expected prepare, preview or publish.")


if __name__ == "__main__":
    main(sys.argv[1])

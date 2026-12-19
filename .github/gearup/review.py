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
MARK = re.compile(r"^<!-- gearup-weekly:v1 run=(\d+) head=([0-9a-f]{40}) delivery=(pending|sent|rejected) -->\n")
SCHEMA = json.loads((HERE / "report.schema.json").read_text())
DISCORD_LIMIT = 4000
MAX_ISSUE_NUMBER = 10**20 - 1


def check(ok, message):
    if not ok:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def summary(message):
    with open(ENV["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
        print(message, file=stream)


def request(url, payload=None, method="GET", token=None):
    headers = {"Content-Type": "application/json", "User-Agent": "gearup-weekly"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def github(suffix="", data=None, method="GET"):
    url = "https://api.github.com/repos/" + ENV["GITHUB_REPOSITORY"] + "/issues"
    return request(url + suffix, data, method, ENV["GH_TOKEN"])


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
                run, head, delivery = match.groups()
                result.append(dict(number=issue["number"], head=head, run=run,
                                   delivery=delivery, body=body[match.end():][:12000]))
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
        summary("Personal fork preview only. No issue will be created and nothing will be sent to Discord.")
    week = weekly_base(head)
    base = prior[0]["head"] if prior else week
    # Refuse to silently lose history after a force push.
    if prior:
        check(subprocess.run(["git", "merge-base", "--is-ancestor", base, head]).returncode == 0,
              "The previous review is outside this history. Inspect the branch before publishing.")
    changed = changes(base, head)
    day = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    with open(ENV["GITHUB_OUTPUT"], "a") as out:
        print(f"day={day}\nbase={base}\nchanged={str(bool(changed)).lower()}", file=out)
    if not changed:
        summary("No net robot source or build changes. Skipped Codex, GitHub Issues and Discord.")
        return
    context = dict(weekly_base=week, since_last_review=base, head=head,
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
        check(len(obj) <= 4, "More than four findings.")
        for item in obj:
            validate(item, schema["items"])
    elif kind == "string":
        check(len(obj) <= 2400 and not re.search(
            r'https?://|www\.|@|<[a-z!/?]|\]\(|\[|\x00|```|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_', obj, re.I),
            "Unexpected link, mention, credential-like text or oversized field.")
        check(obj.count("`") % 2 == 0, "Unbalanced inline code.")
        if "enum" in schema:
            check(obj in schema["enum"], "Unknown finding status.")


def root():
    return "https://github.com/" + ENV["GITHUB_REPOSITORY"]


def footer():
    flow = root() + "/actions/workflows/weekly-review.yml"
    run = root() + "/actions/runs/" + ENV["GITHUB_RUN_ID"]
    return (f"**Stop weekly reviews** · Open [the workflow]({flow}) → three dots → **Disable workflow**.\n"
            f"**Stop this run** · Open [this run]({run}) → **Cancel workflow** if still running.")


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
    body = [f"[Reviewed commit]({root()}/commit/{sha})"]
    if base != "4b825dc642cb6eb9a060e54bf8d69288fbee4904":
        body[0] += f" · [Changes reviewed]({root()}/compare/{base}...{sha})"
    if prior:
        body[0] += f' · [Previous review]({root()}/issues/{prior[0]["number"]})'
    body += ["## This week in software", report["week"]]
    seen = set()
    for f in report["findings"]:
        key, path, line, n = f["key"], f["path"], f["line"], f["prior_issue"]
        check(re.fullmatch(r"[a-z0-9-]{2,60}", key) and key not in seen, "Invalid or repeated key.")
        seen.add(key)
        check(re.fullmatch(r"(?:TeamCode/[A-Za-z0-9_./-]+\.(?:java|kt|gradle|kts)|[a-z.]+\.gradle)", path)
              and ".." not in path and "//" not in path, "Invalid source path.")
        # Count exact lines as well, including leading/trailing whitespace.
        raw = subprocess.check_output(["git", "show", sha + ":" + path])
        check(1 <= line <= len(raw.splitlines()), "Missing source line.")
        check(all(f[k].strip() for k in ("title", "evidence", "suggestion", "test", "detail")), "Incomplete finding.")
        anchor = f'[`{Path(path).name} L{line}`]({root()}/blob/{sha}/{path}#L{line})'
        prev = next((x for x in prior if f"Key `{key}`" in x["body"]), None)
        check((n == 0 and f["status"] == "New" and prev is None) or
              (prev and n == prev["number"] and f["status"] != "New"), "Invalid prior finding link.")
        if n:
            anchor += f" · [Earlier review #{n}]({root()}/issues/{n})"
        body += [f'### {f["title"]}', f'**{f["status"]}** · {anchor} · Key `{key}`',
                 f["evidence"], f["suggestion"], "**Check it** · " + f["test"],
                 "**A closer look**", f["detail"]]
    for field, heading in [("idea", "Something worth trying"), ("practice", "Try this at practice"),
                           ("concept", "Something to learn")]:
        if report[field].strip():
            body += ["## " + heading, report[field]]
    body += ["---", "Static review. Verify behavior on the robot.", footer()]
    issue = "\n\n".join(body)
    check(len(issue) < 12000, "Review too long to use as memory.")
    # Budget for the archive URL before writing anything to GitHub.
    discord_message(title, report, None)
    return title, issue, report


def units(value):
    return len(value.encode("utf-16-le")) // 2


def text_block(content):
    return {"type": 10, "content": content}


def card(content, color):
    return {"type": 17, "accent_color": color, "components": [text_block(content)]}


def discord_message(title, report, number):
    # Size all variants against the same long issue link, even in the preview.
    # Never trim a fix, test, inline code or the controls to meet the budget.
    optional = ["concept", "idea", "practice"]
    if report["findings"]:
        optional.extend(["links", "week", "evidence"])
    for count in range(len(optional) + 1):
        omitted = optional[:count]
        candidate = build_message(title, report, MAX_ISSUE_NUMBER, omitted)
        if units(preview_text(candidate)) <= DISCORD_LIMIT:
            return build_message(title, report, number, omitted)
    raise ValueError("Required review content exceeds one Discord post. "
                     "Shorten the summary, fixes or tests before publishing.")


def build_message(title, report, number, omitted):
    content = f'**{title}**'
    if "week" not in omitted:
        content += "\n" + report["week"]
    blocks = [text_block(content)]
    for f in report["findings"]:
        source = f'{root()}/blob/{ENV["GITHUB_SHA"]}/{f["path"]}#L{f["line"]}'
        filename = Path(f["path"]).name
        status = f["status"]
        color = {"Fixed in code": 0x43B581, "Needs testing": 0xF4B544,
                 "Returned": 0xEF6D71, "Still open": 0xF4B544}.get(status, 0x8194FF)
        action = "Changed" if status == "Fixed in code" else "Try"
        location = f'{filename} · L{f["line"]}'
        if "links" not in omitted:
            location = f'[{location}]({source})'
        desc = f'{location}  ·  {status}\n'
        if "evidence" not in omitted:
            desc += f'{f["evidence"]}\n\n'
        desc += f'**{action}** · {f["suggestion"]}\n**Check** · {f["test"]}'
        blocks.append(card(f'**{f["title"]}**\n{desc}', color))
    sections = [f"**{label}** · {report[key]}" for key, label in
                [("practice", "At practice"), ("idea", "One idea"), ("concept", "Why it works")]
                if key not in omitted and report[key].strip()]
    if sections:
        blocks.append(card("\n\n".join(sections), 0x4CBDA8))
    link = (f"[Read the full write-up in GitHub issue #{number}]({root()}/issues/{number})"
            if number else "The full write-up link appears here when published.")
    blocks.append({"type": 14, "divider": True, "spacing": 1})
    # A top-level text block keeps both controls and the issue link outside every card.
    blocks.append(text_block(link + "\n" + footer()))
    payload = {"username": "Gear Up Software Review", "flags": 1 << 15,
               "components": blocks, "allowed_mentions": {"parse": []}}
    return payload


def preview_text(payload):
    return "\n\n".join(block["components"][0]["content"] if block["type"] == 17
                       else block.get("content", "---") for block in payload["components"])


def publish(report):
    repo = ENV["GITHUB_REPOSITORY"].lower()
    manual_test = (repo == FORK and ENV.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                   and ENV.get("PUBLISH_REQUESTED") == "true"
                   and ENV.get("GITHUB_REF") in ("refs/heads/master", "refs/heads/weekly-software-review"))
    check(repo == TEAM or manual_test, "Publishing requires an authorized repository and run.")
    if not changes(ENV["BASE"], ENV["GITHUB_SHA"]):
        summary("No net changes. Nothing published.")
        return
    hook = ENV.get("DISCORD_WEBHOOK_URL", "").strip()
    check(re.fullmatch(r"https://discord\.com/api/(?:v\d+/)?webhooks/\d+/[\w.-]+", hook),
          "Set DISCORD_WEBHOOK_URL to the Discord channel webhook URL.")
    recent = history()
    run, head = ENV["GITHUB_RUN_ID"], ENV["GITHUB_SHA"]
    existing = next((x for x in recent if x["run"] == run), None)
    if existing and existing["delivery"] != "rejected":
        summary(f'Issue #{existing["number"]} already exists. Check Discord before any manual resend.')
        return
    prior = [x for x in recent if x["run"] != run][:6]
    check(not prior or prior[0]["head"] == ENV["BASE"], "A newer review exists. Start a fresh run.")
    result = render(report, prior)
    if not result:
        summary("No in-scope changes reported. Nothing published.")
        return
    title, body, review = result
    def marked(state):
        return f"<!-- gearup-weekly:v1 run={run} head={head} delivery={state} -->\n" + body
    if existing:
        number = existing["number"]
        check(existing["body"] == body, "The issue was edited. Inspect it before retrying.")
        github(f"/{number}", {"body": marked("pending")}, "PATCH")
    else:
        number = github("", {"title": title, "body": marked("pending")}, "POST")["number"]
    summary(f"[Review #{number}]({root()}/issues/{number})")
    message = discord_message(title, review, number)
    try:
        response = request(hook + "?wait=true&with_components=true", message, "POST")
        check(response.get("id"), "Discord did not confirm delivery.")
    except urllib.error.HTTPError as exc:
        if 400 <= exc.code < 500:
            github(f"/{number}", {"body": marked("rejected")}, "PATCH")
        raise RuntimeError(f"Discord HTTP {exc.code}. Inspect the run summary.") from None
    except Exception:
        raise RuntimeError("Discord delivery uncertain. Check the channel. No automatic resend.") from None
    github(f"/{number}", {"body": marked("sent")}, "PATCH")
    summary("Discord confirmed delivery of the review.")


def main(mode):
    if mode == "prepare":
        prepare()
        return
    report = json.loads(ENV["REPORT"])
    if mode == "preview":
        result = render(report, json.loads((HERE / "history.json").read_text()))
        if result:
            title, body, review = result
            summary("## Discord preview\n\n" + preview_text(discord_message(title, review, None)) +
                    "\n\n---\n\n# " + title + "\n\n" + body)
        else:
            summary("Nothing to publish.")
    elif mode == "publish":
        publish(report)
    else:
        raise ValueError("Expected prepare, preview or publish.")


if __name__ == "__main__":
    main(sys.argv[1])

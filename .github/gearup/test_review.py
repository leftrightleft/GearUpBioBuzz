"""Offline tests. Real temporary Git history, in-memory GitHub Issues."""
import copy
from contextlib import ExitStack, chdir
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import review as bot

PATH = "TeamCode/src/main/java/org/firstinspires/ftc/teamcode/subsystems/Turret.kt"
FINDING = dict(
    priority="Medium", snippet=[],
    key="turret-derivative", title="Save the previous error", path=PATH, line=1,
    evidence="The previous error stays at zero.", suggestion="Update it once per loop.",
    detail="The numerator remains equal to the full error on every loop.",
    test="Log a steady error. The derivative should settle to zero.", status="New", prior_issue=0)
REPORT = dict(
    week="You changed turret timing. Check the derivative before tuning the gains again.",
    idea="Try one shared position calculation for aiming and shooter speed.",
    practice=[dict(measure="Loop intervals", target="10 ms and 20 ms")],
    areas=[dict(name="Shooter & turret", change="The tuning controls now run in the driver loop.",
                findings=[FINDING])])


def commit(path, text, old=False):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text)
    bot.git("add", path)
    env = dict(bot.ENV)
    if old:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = "2020-01-01T09:00:00Z"
    subprocess.run(["git", "commit", "-qm", "test"], env=env, check=True)
    bot.ENV["GITHUB_SHA"] = bot.git("rev-parse", "HEAD")
    return bot.ENV["GITHUB_SHA"]


class Weekly(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        work = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(chdir(work))
        stack.enter_context(patch.dict(bot.ENV, dict(
            GITHUB_REPOSITORY="GearUp12499-org/GearUpBioBuzz", GITHUB_RUN_ID="5",
            GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/master",
            PUBLISH_REQUESTED="false", FORCE_REVIEW="false",
            GITHUB_OUTPUT="out", GITHUB_STEP_SUMMARY="summary", GH_TOKEN="fake",
            REPORT=json.dumps(REPORT))))
        (work / "weekly-review.md").write_text((bot.HERE / "weekly-review.md").read_text())
        stack.enter_context(patch.object(bot, "HERE", work))
        stack.enter_context(patch.object(bot, "github", side_effect=self.mock_github))
        self.issues = []
        bot.git("init", "-q")
        bot.git("config", "user.name", "Test")
        bot.git("config", "user.email", "test@example.invalid")
        self.base = commit(PATH, "old", old=True)

    def mock_github(self, suffix="", payload=None, method="GET"):
        if method == "GET":
            self.assertIn("state=all", suffix)
            return copy.deepcopy(self.issues)
        self.assertEqual(method, "POST")
        self.assertEqual(suffix, "")
        self.issues.insert(0, dict(payload, number=11+len(self.issues),
                                   user={"login": "github-actions[bot]"}, state="open"))
        return self.issues[0]

    def prepare(self):
        Path("out").write_text("")
        bot.prepare()
        vals = dict(line.split("=",1) for line in Path("out").read_text().splitlines())
        bot.ENV.update(BASE=vals["base"], DAY=vals["day"])
        return vals["run_review"] == "true"

    def test_personal_preview_without_issues(self):
        bot.ENV["GITHUB_REPOSITORY"] = "leftrightleft/GearUpBioBuzz"
        commit(PATH, "new")
        with patch.object(bot, "history", side_effect=HTTPError("url", 410, "disabled", None, None)):
            self.assertTrue(self.prepare())
        bot.main("preview")
        self.assertEqual(json.loads(Path("history.json").read_text()), [])
        output = Path("summary").read_text()
        self.assertIn("Personal fork preview only", output)
        self.assertIn("# [Test] Gear Up", output)
        self.assertIn("https://github.com/leftrightleft/GearUpBioBuzz/blob/", output)
        bot.github.assert_not_called()

    def test_personal_publish_guards(self):
        commit(PATH, "new")
        for repo, event, publish, branch in [
            (bot.FORK, "workflow_dispatch", "false", "master"),
            (bot.FORK, "schedule", "true", "master"),
            (bot.FORK, "workflow_dispatch", "true", "other"),
            ("someone/gearupbiobuzz", "workflow_dispatch", "true", "master"),
        ]:
            with self.subTest(repo=repo, event=event, branch=branch):
                bot.ENV.update(GITHUB_REPOSITORY=repo, GITHUB_EVENT_NAME=event,
                               PUBLISH_REQUESTED=publish, GITHUB_REF="refs/heads/" + branch)
                with self.assertRaisesRegex(ValueError, "Publishing requires"):
                    bot.publish(REPORT)
                bot.github.assert_not_called()

    def test_personal_issue_only(self):
        bot.ENV.update(GITHUB_REPOSITORY="leftrightleft/GearUpBioBuzz", PUBLISH_REQUESTED="true")
        sha = commit(PATH, "new")
        self.assertTrue(self.prepare())
        bot.publish(REPORT)
        self.assertEqual(len(self.issues), 1)
        self.assertTrue(self.issues[0]["title"].startswith("[Test]"))
        text = self.issues[0]["body"]
        self.assertIn("https://github.com/leftrightleft/GearUpBioBuzz/issues/11", Path("summary").read_text())
        self.assertIn(bot.footer(), text)
        self.assertNotIn("GearUp12499-org", text)
        self.assertEqual([call.args[2] for call in bot.github.call_args_list if len(call.args) > 2], ["POST"])
        bot.ENV["GITHUB_RUN_ID"] = "6"
        self.assertFalse(self.prepare())
        commit(PATH, "updated")
        self.assertTrue(self.prepare())
        self.assertEqual(bot.ENV["BASE"], sha)
        self.assertEqual(json.loads(Path("history.json").read_text())[0]["number"], 11)
        self.assertEqual(len(self.issues), 1)

    def test_no_change(self):
        self.assertFalse(self.prepare())
        bot.publish(REPORT)
        self.assertFalse(self.issues or Path("run-prompt.md").exists())

    def test_forced_preview_does_not_publish(self):
        bot.ENV.update(GITHUB_REPOSITORY=bot.FORK, FORCE_REVIEW="true")
        self.assertTrue(self.prepare())
        context = json.loads(Path("run-prompt.md").read_text().splitlines()[-1])
        self.assertEqual(context["mode"], "snapshot")
        self.assertEqual(context["changed_paths"], [])
        bot.main("preview")
        preview = Path("summary").read_text()
        self.assertIn("(snapshot)", preview)
        self.assertNotIn("Changes reviewed", preview)
        with self.assertRaisesRegex(ValueError, "Publishing requires"):
            bot.publish(REPORT)
        self.assertFalse(self.issues)

    def test_force_with_previous_review_and_no_robot_changes(self):
        bot.ENV.update(GITHUB_REPOSITORY=bot.FORK, PUBLISH_REQUESTED="true")
        commit(PATH, "new")
        self.assertTrue(self.prepare())
        bot.publish(REPORT)
        commit(".github/workflows/weekly-review.yml", "workflow update")
        bot.ENV.update(GITHUB_RUN_ID="6", FORCE_REVIEW="true")
        self.assertTrue(self.prepare())
        follow = copy.deepcopy(REPORT)
        follow["week"] = "Check turret timing at practice."
        follow["areas"][0]["findings"][0].update(status="Still open", prior_issue=11)
        bot.ENV["REPORT"] = json.dumps(follow)
        bot.main("preview")
        bot.main("publish")
        bot.main("publish")
        self.assertEqual(len(self.issues), 2)
        issue = self.issues[0]
        self.assertIn("(snapshot)", issue["title"])
        self.assertIn("Earlier review #11", issue["body"])
        self.assertNotIn("Changes reviewed", issue["body"])
        bot.ENV.update(GITHUB_RUN_ID="7", FORCE_REVIEW="false")
        self.assertFalse(self.prepare())

    def test_schedule_ignores_force(self):
        bot.ENV.update(GITHUB_EVENT_NAME="schedule", FORCE_REVIEW="true")
        self.assertFalse(self.prepare())
        bot.publish(REPORT)
        self.assertFalse(self.issues or Path("run-prompt.md").exists())

    def test_force_keeps_real_changes(self):
        bot.ENV.update(GITHUB_REPOSITORY=bot.FORK, FORCE_REVIEW="true", PUBLISH_REQUESTED="true")
        commit(PATH, "new")
        self.assertTrue(self.prepare())
        context = json.loads(Path("run-prompt.md").read_text().splitlines()[-1])
        self.assertEqual(context["mode"], "changes")
        self.assertEqual(context["changed_paths"], [PATH])
        bot.publish(REPORT)
        self.assertNotIn("(snapshot)", self.issues[0]["title"])
        self.assertIn("Changes reviewed", self.issues[0]["body"])

    def test_docs_and_revert(self):
        commit("README.md", "readme")
        self.assertFalse(self.prepare())
        commit(PATH, "different")
        commit(PATH, "old")
        self.assertFalse(self.prepare())

    def test_java_gradle_and_deletion(self):
        commit("TeamCode/X.java", "class X {}")
        self.assertTrue(self.prepare())
        bot.publish(REPORT)
        bot.ENV["GITHUB_RUN_ID"] = "6"
        Path("TeamCode/X.java").unlink()
        bot.git("add", "-u")
        commit("README.md", "deletion")
        self.assertTrue(self.prepare())
        self.assertIn("TeamCode/X.java", Path("run-prompt.md").read_text())
        self.assertIn("build.dependencies.gradle", bot.SCOPE)

    def test_shared_build_config(self):
        commit("build.dependencies.gradle", "dependencies {}")
        self.assertTrue(self.prepare())

    def test_first_week_in_new_repo(self):
        subprocess.run(["git", "commit", "--amend", "--no-edit", "--reset-author", "-q"], check=True)
        bot.ENV["GITHUB_SHA"] = bot.git("rev-parse", "HEAD")
        self.assertTrue(self.prepare())
        bot.main("preview")
        self.assertNotIn("Changes reviewed", Path("summary").read_text())

    def test_preview(self):
        commit(PATH, "new")
        self.assertTrue(self.prepare())
        bot.main("preview")
        self.assertIn("Disable workflow", Path("summary").read_text())
        self.assertFalse(self.issues)

    def test_history_and_replay(self):
        first = commit(PATH, "new")
        self.assertTrue(self.prepare())
        bot.publish(REPORT)
        bot.publish(REPORT)
        self.assertEqual(len(self.issues), 1)
        self.assertIn("already exists", Path("summary").read_text())
        for phrase in ["Disable workflow", "Cancel workflow", "/actions/runs/5",
                       "/actions/workflows/weekly-review.yml"]:
            self.assertIn(phrase, self.issues[0]["body"])
        self.issues[0]["state"] = "closed"
        bot.ENV["GITHUB_RUN_ID"] = "6"
        self.assertFalse(self.prepare())
        commit(PATH, "corrected")
        self.assertTrue(self.prepare())
        self.assertEqual(bot.ENV["BASE"], first)
        self.assertIn("turret-derivative", Path("run-prompt.md").read_text())
        follow = copy.deepcopy(REPORT)
        follow["areas"][0]["findings"][0].update(status="Fixed in code", prior_issue=11)
        bot.publish(follow)
        self.assertIn("Earlier review #11", self.issues[0]["body"])
        self.assertEqual(len(self.issues), 2)

    def test_untrusted_issue(self):
        self.issues.append(dict(number=7,user={"login":"someone"},body=
            f"<!-- gearup-weekly:v1 run=1 head={self.base} delivery=sent -->\nFAKE"))
        self.assertEqual(bot.history(), [])

    def test_empty_result(self):
        commit(PATH, "new")
        self.prepare()
        bot.publish({k: [] if k in ("areas", "practice") else "" for k in REPORT})
        self.assertFalse(self.issues)

    def test_bad_line_reference_and_mention(self):
        commit(PATH, "new")
        self.prepare()
        for bad in [dict(line=234), dict(prior_issue=8), dict(title="@everyone")]:
            invalid = copy.deepcopy(REPORT)
            invalid["areas"][0]["findings"][0].update(bad)
            with self.assertRaises(ValueError):
                bot.publish(invalid)
        self.assertFalse(self.issues)

    def test_area_layout_and_preview_match(self):
        sha = commit(PATH, "new")
        self.prepare()
        data = copy.deepcopy(REPORT)
        area = data["areas"][0]
        first = area["findings"][0]
        auto = dict(first, priority="High", key="mirror", title="Mirror the route", detail="",
                    evidence="Both sides turn left.", suggestion="Flip the heading.",
                    test="Check for opposite turns on blue and red.")
        data["areas"] = [dict(name="Auto", change="Parking is selectable.", findings=[auto]),
                         dict(name="Vision", change="", findings=[]),
                         dict(name="TeleOp", change="The trigger now slows the drive.", findings=[]),
                         area]
        bot.ENV["REPORT"] = json.dumps(data)
        bot.main("preview")
        self.assertFalse(self.issues)
        bot.main("publish")
        issue = self.issues[0]
        body = bot.history()[0]["body"]
        self.assertEqual(Path("summary").read_text().split("\n[Review #")[0], "# " + issue["title"] + "\n\n" + body)
        self.assertNotIn("## 📷 Vision", body)
        self.assertEqual(body.count("## 🧭 Auto"), 1)
        self.assertEqual(body.count("- [ ] **Check**"), 2)
        self.assertEqual(body.count("<details>"), 2)
        self.assertIn(f"/blob/{sha}/{PATH}#L1", body)
        self.assertIn("<!-- Key `turret-derivative` -->", body)
        order = [data["week"], "| Priority |", "| 🔴 High | Auto |", "| 🟡 Medium | Shooter & turret |",
                 "## 🧭 Auto", "### 🔴 High · Mirror the route", "## 🎯 Shooter & turret",
                 "### 🟡 Medium · " + first["title"], first["evidence"], first["suggestion"],
                 first["test"], "<details>", first["detail"], "</details>", "## 🎮 TeleOp",
                 "The trigger now slows the drive.", "## 🧪 Practice challenge",
                 "| Loop intervals | 10 ms and 20 ms |", data["idea"], "How to stop reviews", bot.footer()]
        positions = [body.index(label) for label in order]
        self.assertEqual(positions, sorted(positions))

    def test_priority_wins_over_input_order_and_fixed_is_separate(self):
        commit(PATH, "new")
        self.prepare()
        low = dict(FINDING, key="slow", priority="Low", title="A | B", detail="")
        high = dict(FINDING, key="skip", priority="High", snippet=["if (tip || timeout) {", "    nextState()", "}"])
        fixed = dict(FINDING, key="done", status="Fixed in code", prior_issue=9, priority="High")
        areas = [dict(name="TeleOp", change="", findings=[low, fixed]),
                 dict(name="Auto", change="", findings=[high])]
        _, body = bot.render(dict(REPORT, areas=areas), [dict(number=9, body="Key `done`")])
        self.assertLess(body.index("🔴 High"), body.index("🔵 Low"))
        self.assertLess(body.index("🔵 Low"), body.index("🟢 Fixed"))
        self.assertLess(body.index("## 🧭 Auto"), body.index("## 🎮 TeleOp"))
        self.assertIn(r"| 🔵 Low | TeleOp | A \| B |", body)
        self.assertIn("```kotlin\nif (tip || timeout) {\n    nextState()\n}\n```", body)
        before, after = body.split("## 🎉 Fixed since the last review")
        self.assertNotIn("Key `done`", before)
        self.assertIn("Key `done`", after)
        self.assertIn("Earlier review #9", after)
        self.assertEqual(body.count("- [ ] **Check**"), 3)

    def test_reject_unsafe_formatting(self):
        commit(PATH, "new")
        self.prepare()
        for fields in [dict(priority="Critical"), dict(snippet=["```"]), dict(snippet=["a"]*7),
                       dict(snippet=["@everyone"]), dict(snippet=["a" * 121])]:
            bad = copy.deepcopy(REPORT)
            bad["areas"][0]["findings"][0].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                bot.publish(bad)
        self.assertFalse(self.issues)

    def test_no_defects(self):
        commit(PATH, "new")
        self.prepare()
        bot.publish(dict(REPORT, areas=[dict(name="Auto", change="You added parking.", findings=[])],
                         idea="", practice=[]))
        body = self.issues[0]["body"]
        self.assertIn("## 🧭 Auto", body)
        self.assertIn("You added parking.", body)
        for unused in ("### ", "- [ ]", "A closer look", "Practice challenge", "Worth trying", "| Priority |"):
            self.assertNotIn(unused, body)

    def test_all_area_names_render(self):
        commit(PATH, "new")
        self.prepare()
        names = bot.SCHEMA["properties"]["areas"]["items"]["properties"]["name"]["enum"]
        self.assertEqual(set(names), set(bot.ICONS))
        areas = [dict(name=name, change="Updated.", findings=[]) for name in names]
        _, body = bot.render(dict(REPORT, areas=areas), [])
        for name in names:
            self.assertIn(f"## {bot.ICONS[name]} {name}", body)

    def test_reject_invalid_groups(self):
        commit(PATH, "new")
        self.prepare()
        area = REPORT["areas"][0]
        item = area["findings"][0]
        for areas in [[dict(area, name="Invalid")], [area, area], [area, dict(area, name="Auto")],
                      [area, dict(area, name="Auto", findings=[dict(item, key=f"key-{i}") for i in range(4)])]]:
            with self.subTest(names=[a["name"] for a in areas]), self.assertRaises(ValueError):
                bot.publish(dict(REPORT, areas=areas))
        self.assertFalse(self.issues)

    def test_previous_issue_format(self):
        self.issues.append(dict(number=7, user={"login": "github-actions[bot]"}, state="closed", body=
            f"<!-- gearup-weekly:v1 run=1 head={self.base} delivery=sent -->\r\nKey `turret-derivative`"))
        commit(PATH, "new")
        self.assertTrue(self.prepare())
        self.assertEqual(bot.ENV["BASE"], self.base)
        data = copy.deepcopy(REPORT)
        data["areas"][0]["findings"][0].update(status="Fixed in code", prior_issue=7)
        bot.publish(data)
        body = self.issues[0]["body"]
        self.assertIn("[Previous review]", body)
        self.assertIn("Earlier review #7", body)
        self.assertIn("## 🎉 Fixed since the last review", body)
        self.assertNotIn("**Suggested fix**", body)

    def test_complete_issue_with_long_details(self):
        commit(PATH, "new")
        self.prepare()
        area = REPORT["areas"][0]
        items = [dict(area["findings"][0], key=f"change-{i}", detail=f"Example {i} " + "A" * 1030)
                 for i in range(4)]
        bot.publish(dict(REPORT, areas=[dict(area, findings=items)]))
        body = self.issues[0]["body"]
        self.assertGreater(len(body), 4000)
        for finding in items:
            self.assertIn(finding["detail"], body)
        self.assertTrue(body.endswith(bot.footer() + "\n\n</details>"))


if __name__ == "__main__":
    unittest.main()

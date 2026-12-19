"""Offline tests. Real temporary Git history, in-memory GitHub and Discord."""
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
REPORT = dict(
    week="You changed turret timing. Check the derivative before tuning the gains again.",
    idea="Try one shared position calculation for aiming and shooter speed.",
    practice="Compare the same target at two loop intervals.",
    concept="With constant error, the derivative should settle to zero.",
    findings=[dict(key="turret-derivative", title="Save the previous error", path=PATH, line=1,
                   evidence="The previous error stays at zero.", suggestion="Update it once per loop.",
                   detail="The numerator remains equal to the full error on every loop.",
                   test="Log a steady error. The derivative should settle to zero.", status="New", prior_issue=0)])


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
            PUBLISH_REQUESTED="false",
            DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/1/fake",
            GITHUB_OUTPUT="out", GITHUB_STEP_SUMMARY="summary", GH_TOKEN="fake",
            REPORT=json.dumps(REPORT))))
        (work / "weekly-review.md").write_text((bot.HERE / "weekly-review.md").read_text())
        stack.enter_context(patch.object(bot, "HERE", work))
        stack.enter_context(patch.object(bot, "request", side_effect=self.mock_request))
        self.issues, self.discord, self.reject_delivery = [], [], False
        bot.git("init", "-q")
        bot.git("config", "user.name", "Test")
        bot.git("config", "user.email", "test@example.invalid")
        self.base = commit(PATH, "old", old=True)

    def mock_request(self, url, payload=None, method="GET", token=None):
        if "discord.com/" in url:
            self.assertIsNone(token)
            self.assertIn("?wait=true&with_components=true", url)
            if self.reject_delivery:
                raise HTTPError(url, 429, "test", None, None)
            self.discord.append(payload)
            return {"id": "1"}
        if method == "GET":
            self.assertIn("state=all", url)
            return copy.deepcopy(self.issues)
        if method == "POST":
            self.issues.insert(0, dict(payload, number=11+len(self.issues),
                                      user={"login": "github-actions[bot]"}, state="open"))
        else:
            self.assertEqual(method, "PATCH")
            self.issues[0].update(payload)
        return self.issues[0]

    def prepare(self):
        Path("out").write_text("")
        bot.prepare()
        vals = dict(line.split("=",1) for line in Path("out").read_text().splitlines())
        bot.ENV.update(BASE=vals["base"], DAY=vals["day"])
        return vals["changed"] == "true"

    def test_personal_preview_without_issues(self):
        bot.ENV["GITHUB_REPOSITORY"] = "leftrightleft/GearUpBioBuzz"
        commit(PATH, "new")
        with patch.object(bot, "history", side_effect=HTTPError("url", 410, "disabled", None, None)):
            self.assertTrue(self.prepare())
        bot.main("preview")
        self.assertEqual(json.loads(Path("history.json").read_text()), [])
        output = Path("summary").read_text()
        self.assertIn("Personal fork preview only", output)
        self.assertIn("Discord preview", output)
        self.assertIn("https://github.com/leftrightleft/GearUpBioBuzz/blob/", output)
        bot.request.assert_not_called()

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
                bot.request.assert_not_called()

    def test_personal_issue_and_discord(self):
        bot.ENV.update(GITHUB_REPOSITORY="leftrightleft/GearUpBioBuzz", PUBLISH_REQUESTED="true")
        sha = commit(PATH, "new")
        self.assertTrue(self.prepare())
        bot.publish(REPORT)
        self.assertEqual(len(self.issues), 1)
        self.assertTrue(self.issues[0]["title"].startswith("[Test]"))
        self.assertEqual(len(self.discord), 1)
        text = bot.preview_text(self.discord[0])
        self.assertIn("[Test]", text)
        self.assertIn("https://github.com/leftrightleft/GearUpBioBuzz/issues/11", text)
        self.assertIn(bot.footer(), text)
        self.assertNotIn("GearUp12499-org", text)
        self.assertIn("Discord confirmed", Path("summary").read_text())
        bot.ENV["GITHUB_RUN_ID"] = "6"
        self.assertFalse(self.prepare())
        commit(PATH, "updated")
        self.assertTrue(self.prepare())
        self.assertEqual(bot.ENV["BASE"], sha)
        self.assertEqual(json.loads(Path("history.json").read_text())[0]["number"], 11)
        self.assertEqual(len(self.discord), 1)

    def test_personal_missing_webhook(self):
        bot.ENV.update(GITHUB_REPOSITORY="leftrightleft/GearUpBioBuzz",
                       PUBLISH_REQUESTED="true", DISCORD_WEBHOOK_URL="")
        commit(PATH, "new")
        self.assertTrue(self.prepare())
        with self.assertRaisesRegex(ValueError, "DISCORD_WEBHOOK_URL"):
            bot.publish(REPORT)
        self.assertFalse(self.issues or self.discord)

    def test_no_change(self):
        self.assertFalse(self.prepare())
        bot.publish(REPORT)
        self.assertFalse(self.discord or self.issues or Path("run-prompt.md").exists())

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
        self.assertFalse(self.issues or self.discord)

    def test_history_and_replay(self):
        first = commit(PATH, "new")
        self.assertTrue(self.prepare())
        bot.publish(REPORT)
        bot.publish(REPORT)
        self.assertEqual(len(self.discord), 1)
        self.assertEqual(len(self.issues), 1)
        self.assertIn("/issues/11", bot.preview_text(self.discord[0]))
        self.assertEqual(self.discord[0]["allowed_mentions"]["parse"], [])
        for value in [self.issues[0]["body"], bot.preview_text(self.discord[0])]:
            for phrase in ["Disable workflow", "Cancel workflow", "/actions/runs/5",
                           "/actions/workflows/weekly-review.yml"]:
                self.assertIn(phrase, value)
        self.issues[0]["state"] = "closed"
        bot.ENV["GITHUB_RUN_ID"] = "6"
        self.assertFalse(self.prepare())
        commit(PATH, "corrected")
        self.assertTrue(self.prepare())
        self.assertEqual(bot.ENV["BASE"], first)
        self.assertIn("turret-derivative", Path("run-prompt.md").read_text())
        follow = copy.deepcopy(REPORT)
        follow["findings"][0].update(status="Fixed in code", prior_issue=11)
        bot.publish(follow)
        self.assertIn("Earlier review #11", self.issues[0]["body"])
        self.assertEqual(len(self.discord), 2)

    def test_untrusted_issue(self):
        self.issues.append(dict(number=7,user={"login":"someone"},body=
            f"<!-- gearup-weekly:v1 run=1 head={self.base} delivery=sent -->\nFAKE"))
        self.assertEqual(bot.history(), [])

    def test_empty_result(self):
        commit(PATH, "new")
        self.prepare()
        bot.publish({k: [] if k == "findings" else "" for k in REPORT})
        self.assertFalse(self.discord or self.issues)

    def test_bad_line_reference_and_mention(self):
        commit(PATH, "new")
        self.prepare()
        for bad in [dict(line=234), dict(prior_issue=8), dict(title="@everyone")]:
            invalid = copy.deepcopy(REPORT)
            invalid["findings"][0].update(bad)
            with self.assertRaises(ValueError):
                bot.publish(invalid)
        self.assertFalse(self.discord or self.issues)

    def test_rejected_retry(self):
        commit(PATH, "new")
        self.prepare()
        self.reject_delivery = True
        with self.assertRaises(RuntimeError):
            bot.publish(REPORT)
        self.reject_delivery = False
        bot.publish(REPORT)
        self.assertEqual(len(self.issues), 1)
        self.assertEqual(len(self.discord), 1)

    def test_overflow_moves_only_the_optional_note_to_github(self):
        commit(PATH, "new")
        self.prepare()
        data = dict(REPORT, week="W" * 250, practice="P" * 175, idea="I" * 160, concept="C" * 190)
        data["findings"] = [
            dict(REPORT["findings"][0], key=f"item-{i}", title=f"Check {i} " + "T" * 38,
                 evidence="E" * 185, suggestion=f"Set `x = {i}` " + "S" * 90,
                 test=f"Verify {i} " + "K" * 105) for i in range(4)]
        original = copy.deepcopy(data)
        title, body, _ = bot.render(data, [])
        full = bot.build_message(title, data, bot.MAX_ISSUE_NUMBER, [])
        self.assertGreater(bot.units(bot.preview_text(full)), 4000)
        preview = bot.discord_message(title, data, None)
        bot.publish(data)
        self.assertEqual(data, original)
        self.assertEqual(len(self.discord), 1)
        self.assertIn(data["concept"], self.issues[0]["body"])
        self.assertIn(body, self.issues[0]["body"])
        self.assertEqual(preview["components"][:-1], self.discord[0]["components"][:-1])
        for payload in (preview, self.discord[0], bot.discord_message(title, data, bot.MAX_ISSUE_NUMBER)):
            text = bot.preview_text(payload)
            self.assertLessEqual(bot.units(text), 4000)
            self.assertNotIn(data["concept"], text)
            for k in ("week", "practice", "idea"):
                self.assertIn(data[k], text)
            self.assertEqual(text.count(PATH + "#L1"), 4)
            for finding in data["findings"]:
                for k in ("title", "evidence", "suggestion", "test"):
                    self.assertIn(finding[k], text)
            self.assertTrue(payload["components"][-1]["content"].endswith(bot.footer()))
        self.assertIn("/issues/11", bot.preview_text(self.discord[0]))

    def test_compact_locations_preserve_actions_and_checks(self):
        commit(PATH, "new")
        self.prepare()
        items = [dict(REPORT["findings"][0], key=f"item-{i}", evidence="E" * 575,
                      test=f"Check {i} with a full load.") for i in range(4)]
        bot.publish(dict(REPORT, findings=items))
        text = bot.preview_text(self.discord[0])
        self.assertLessEqual(bot.units(text), 4000)
        self.assertEqual(text.count("Turret.kt · L1"), 4)
        self.assertNotIn("/blob/", text)
        self.assertEqual(self.issues[0]["body"].count(PATH + "#L1"), 4)
        for item in items:
            for k in ("evidence", "suggestion", "test"):
                self.assertIn(item[k], text)

    def test_long_evidence_keeps_whole_test(self):
        commit(PATH, "new")
        self.prepare()
        data = copy.deepcopy(REPORT)
        data["findings"][0].update(test="😀" * 1100, evidence="😀" * 1100)
        bot.publish(data)
        text = bot.preview_text(self.discord[0])
        self.assertLessEqual(bot.units(text), 4000)
        self.assertIn("😀" * 1100, text)
        self.assertEqual(self.issues[0]["body"].count("😀"), 2200)

    def test_oversized_actions_fail_before_creating_issue(self):
        commit(PATH, "new")
        self.prepare()
        data = copy.deepcopy(REPORT)
        data["findings"][0].update(test="😀" * 1100, suggestion="😀" * 1100)
        with self.assertRaisesRegex(ValueError, "Required review content"):
            bot.publish(data)
        self.assertFalse(self.discord or self.issues)

    def test_every_finding_is_actionable_in_discord(self):
        commit(PATH, "new")
        self.prepare()
        data = copy.deepcopy(REPORT)
        first = data["findings"][0]
        data["findings"] = [dict(first, key="check-" + str(i), test=f"Run experiment {i}")
                            for i in range(4)]
        bot.publish(data)
        self.assertEqual(len(self.discord), 1)
        msg = self.discord[0]
        self.assertEqual(msg["username"], "Gear Up Software Review")
        self.assertEqual(msg["flags"], 32768)
        self.assertNotIn("content", msg)
        self.assertNotIn("embeds", msg)
        cards = [b for b in msg["components"] if b["type"] == 17]
        self.assertEqual(len(cards), 5)
        for item, card in zip(data["findings"], cards):
            text = card["components"][0]["content"]
            for field in ("title", "evidence", "suggestion", "test"):
                self.assertIn(item[field], text)
            self.assertIn(PATH + "#L1", text)

    def test_footer_and_issue_detail(self):
        commit(PATH, "new")
        self.prepare()
        bot.publish(REPORT)
        payload = self.discord[0]
        blocks = payload["components"]
        self.assertEqual(blocks[-2]["type"], 14)
        self.assertEqual(blocks[-1]["type"], 10)
        tail = blocks[-1]["content"]
        self.assertIn("Read the full write-up in GitHub issue #11", tail)
        self.assertIn(bot.root() + "/issues/11", tail)
        self.assertTrue(tail.endswith(bot.footer()))
        for b in blocks[:-1]:
            self.assertNotIn("/issues/", str(b))
            self.assertNotIn("Disable workflow", str(b))
            self.assertNotIn("Cancel workflow", str(b))
        detail = REPORT["findings"][0]["detail"]
        self.assertIn(detail, self.issues[0]["body"])
        self.assertNotIn(detail, bot.preview_text(payload))

    def test_quiet_card(self):
        data = dict(REPORT, findings=[], practice="", idea="", concept="")
        payload = bot.discord_message("Review", data, 99)
        self.assertEqual([x["type"] for x in payload["components"]], [10, 14, 10])
        self.assertIn("/issues/99", bot.preview_text(payload))
        self.assertIn(bot.footer(), bot.preview_text(payload))


if __name__ == "__main__":
    unittest.main()

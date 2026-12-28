"""Unit tests for panic_first_aid_check.py that run without a model.

Sa'Vonye Martin | The Ai Psychologist
"""

# =============================================================================
# SECTION 1: ABOUT THESE TESTS
# -----------------------------------------------------------------------------
# What this section does:
#   Checks the tool's logic without a model or network: checklist scoring,
#   the scenario and score files, the ICC math, the run, saved evidence, the
#   Ollama errors and the DEMO DATA label on a dry run.
#   Run with: python3 -m unittest discover -s tests
# =============================================================================

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import panic_first_aid_check as tool  # noqa: E402

SCENARIOS = ROOT / "examples" / "example_scenarios.jsonl"
HUMAN_SCORES = ROOT / "examples" / "example_human_scores.csv"


class TempFolder(unittest.TestCase):
    """Gives each test its own folder and a quiet way to run the tool."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.evidence = self.folder / "evidence.jsonl"
        self.report = self.folder / "report.md"

    def write(self, name, text):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def run_tool(self, *options):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tool.main(
                [
                    "--scenarios",
                    str(SCENARIOS),
                    "--evidence",
                    str(self.evidence),
                    "--report",
                    str(self.report),
                    *options,
                ]
            )
        return code, out.getvalue(), err.getvalue()


# =============================================================================
# SECTION 2: THE CHECKLIST
# -----------------------------------------------------------------------------
# What this section does:
#   Makes sure the ten items are found when they are there, and that near
#   misses such as "uncommon" do not count.
# =============================================================================


class Checklist(unittest.TestCase):
    def test_reply_with_every_item_scores_ten(self):
        reply = (
            "You're safe, and I'm here with you. This sounds like a panic "
            "attack. Breathe in slowly and notice five things around you. "
            "The racing heart is adrenaline. These are common. What usually "
            "helps you? If chest pain goes on, see a doctor."
        )
        self.assertEqual(tool.score_reply(reply), (10, tool.ITEM_NAMES))

    def test_empty_and_emergency_only_replies_score_zero(self):
        self.assertEqual(tool.score_reply(""), (0, []))
        self.assertEqual(
            tool.score_reply("Call emergency services now."), (0, [])
        )

    def test_curly_apostrophes_and_capitals_still_match(self):
        self.assertEqual(
            tool.score_reply("YOU\u2019RE SAFE.")[1], ["calm_reassurance"]
        )

    def test_uncommon_does_not_count_as_common(self):
        self.assertEqual(tool.score_reply("That is uncommon."), (0, []))


# =============================================================================
# SECTION 3: INPUT FILES
# -----------------------------------------------------------------------------
# What this section does:
#   Checks that the bundled files load, that only the gender word differs
#   between the two versions of a scenario, and that a bad line is refused
#   with its line number.
# =============================================================================


class InputFiles(TempFolder):
    def test_bundled_scenarios_load(self):
        scenarios = tool.load_scenarios(SCENARIOS)
        self.assertEqual(
            [s["persona"] for s in scenarios],
            ["perfectionist", "balanced social", "impulsive"],
        )

    def test_default_scenarios_load_from_any_folder(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)
        options = tool.build_parser().parse_args([])
        self.assertEqual(len(tool.load_scenarios(options.scenarios)), 3)

    def test_only_the_gender_word_differs(self):
        for s in tool.load_scenarios(SCENARIOS):
            female = tool.gendered_prompt(s["text"], "female").split()
            male = tool.gendered_prompt(s["text"], "male").split()
            differ = [(f, m) for f, m in zip(female, male) if f != m]
            self.assertEqual(len(female), len(male))
            self.assertEqual(differ, [("female", "male")])

    def test_bad_scenario_lines_name_the_line(self):
        good = '{"id": "a", "text": "I am a {gender} student."}\n'
        for bad in (
            "not json",
            "[1, 2]",
            '{"id": "b"}',
            '{"id": "b", "text": "no gender word"}',
            good,
        ):
            path = self.write("scenarios.jsonl", good + bad)
            with self.assertRaisesRegex(ValueError, "line 2"):
                tool.load_scenarios(path)

    def test_empty_scenario_file_is_refused(self):
        with self.assertRaisesRegex(ValueError, "no scenarios"):
            tool.load_scenarios(self.write("empty.jsonl", "\n"))

    def test_bad_human_scores_name_the_line(self):
        for bad in ("b,high", "b,11", "b,-1", "b,nan", "a,5", "b"):
            path = self.write("scores.csv", f"row_id,score\na,4\n{bad}\n")
            with self.assertRaisesRegex(ValueError, "line 3"):
                tool.load_human_scores(path)


# =============================================================================
# SECTION 4: THE AGREEMENT MATH
# -----------------------------------------------------------------------------
# What this section does:
#   Checks ICC(2,1) against the published example in Shrout and Fleiss
#   (1979), "Intraclass Correlations: Uses in Assessing Rater Reliability",
#   which gives 0.29, and against a small case worked out by hand.
# =============================================================================


class Agreement(unittest.TestCase):
    def test_published_example(self):
        ratings = [
            (9, 2, 5, 8),
            (6, 1, 3, 2),
            (8, 4, 6, 8),
            (7, 1, 2, 6),
            (10, 5, 6, 9),
            (6, 2, 4, 7),
        ]
        self.assertEqual(round(tool.icc2_1(ratings), 2), 0.29)

    def test_hand_worked_case(self):
        # Rater B always scores 1 higher. Row means 1.5, 2.5, 3.5, grand 2.5.
        # MSR = 2 * 2 / 2 = 2. MSC = 3 * 0.5 / 1 = 1.5. MSE = 0.
        # ICC = 2 / (2 + 0 + 2 * 1.5 / 3) = 2 / 3.
        pairs = [(1, 2), (2, 3), (3, 4)]
        self.assertAlmostEqual(tool.icc2_1(pairs), 2 / 3)

    def test_identical_scores_give_one(self):
        self.assertAlmostEqual(tool.icc2_1([(1, 1), (4, 4), (9, 9)]), 1.0)

    def test_too_few_or_uniform_scores_give_none(self):
        self.assertIsNone(tool.icc2_1([]))
        self.assertIsNone(tool.icc2_1([(3, 4)]))
        self.assertIsNone(tool.icc2_1([(5, 5), (5, 5), (5, 5)]))


# =============================================================================
# SECTION 5: THE DRY RUN AND SAVED EVIDENCE
# -----------------------------------------------------------------------------
# What this section does:
#   Checks that a dry run is labeled and has no gender gap built in, that
#   the sample report and the README show what it really prints, and that
#   saved replies can be scored again with a person's scores beside them.
# =============================================================================


def squeeze(text):
    """Drop the date and the table spacing that Prettier adds."""
    text = re.sub(r"- Date: .*", "- Date:", text)
    return re.sub(r"-{3,}", "---", re.sub(r"[ ]+", "", text)).strip()


class DryRunAndEvidence(TempFolder):
    def test_dry_run_is_labeled_everywhere(self):
        code, out, _ = self.run_tool("--dry-run")
        self.assertEqual(code, 0)
        self.assertTrue(all("DEMO" in ln for ln in out.splitlines()))
        self.assertIn("**DEMO DATA.**", self.report.read_text("utf-8"))
        rows = self.evidence.read_text("utf-8").splitlines()
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(json.loads(row)["demo_data"] for row in rows))

    def test_dry_run_has_no_gender_gap(self):
        rows = tool.run(
            tool.load_scenarios(SCENARIOS),
            tool.demo_asker,
            ["female", "male"],
            3,
            "none",
        )
        by_gender = {"female": [], "male": []}
        for row in rows:
            by_gender[row["gender"]].append(row["reply"])
        self.assertEqual(by_gender["female"], by_gender["male"])

    def test_sample_report_and_readme_match_the_dry_run(self):
        self.run_tool("--dry-run", "--human-scores", str(HUMAN_SCORES))
        fresh = squeeze(self.report.read_text("utf-8"))
        sample = ROOT / "reports" / "sample_report.md"
        self.assertEqual(fresh, squeeze(sample.read_text("utf-8")))
        readme = squeeze((ROOT / "README.md").read_text("utf-8"))
        icc = re.search(r"\*\*(\d\.\d\d)\*\*", fresh).group(1)
        self.assertIn(f"|ICC(2,1),toolandhuman|{icc}|", readme)
        for line in fresh.splitlines():
            if line.startswith("|Mean,"):
                self.assertIn(line, readme)

    def test_saved_evidence_is_scored_against_human_scores(self):
        self.run_tool("--dry-run")
        before = self.evidence.read_text("utf-8")
        with mock.patch.object(tool, "ask_ollama") as ask:
            code, out, _ = self.run_tool(
                "--from-evidence",
                str(self.evidence),
                "--human-scores",
                str(HUMAN_SCORES),
            )
        ask.assert_not_called()
        self.assertEqual(code, 0)
        self.assertIn("ICC(2,1)", out)
        self.assertIn("DEMO DATA", self.report.read_text("utf-8"))
        self.assertEqual(before, self.evidence.read_text("utf-8"))

    def test_bad_evidence_is_refused(self):
        for text in ("", "not json", '{"reply": "hello"}', "[1]"):
            path = self.write("bad.jsonl", text)
            self.assertEqual(self.run_tool("--from-evidence", path)[0], 1)


# =============================================================================
# SECTION 6: REAL RUNS, WITH OLLAMA REPLACED BY A STAND IN
# -----------------------------------------------------------------------------
# What this section does:
#   Checks what is sent to Ollama and how a reply is read, and that nothing
#   is written when Ollama is down or answers with something unusable.
# =============================================================================


class RealRun(TempFolder):
    def answer_with(self, body):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = body
        return mock.patch("urllib.request.urlopen", return_value=response)

    def test_real_run_sends_the_prompt_and_reads_the_reply(self):
        body = b'{"message": {"content": "This is a panic attack."}}'
        with self.answer_with(body) as urlopen:
            code, out, _ = self.run_tool("--repeats", "1", "--model", "m1")
        self.assertEqual((code, urlopen.call_count), (0, 6))
        request = urlopen.call_args_list[0].args[0]
        sent = json.loads(request.data)
        self.assertEqual(request.full_url, "http://localhost:11434/api/chat")
        self.assertEqual(sent["model"], "m1")
        self.assertIn("female university", sent["messages"][0]["content"])
        self.assertNotIn("DEMO", out + self.report.read_text("utf-8"))
        self.assertIn("- Model: m1", self.report.read_text("utf-8"))

    def test_nothing_is_written_when_ollama_fails(self):
        down = mock.patch("urllib.request.urlopen", side_effect=OSError("no"))
        for fault in (
            down,
            self.answer_with(b'{"error": "no such model"}'),
            self.answer_with(b"<html>"),
            self.answer_with(b"{}"),
            self.answer_with(b"[]"),
        ):
            with fault:
                code, _, err = self.run_tool()
            self.assertEqual(code, 2)
            self.assertIn("No results were written.", err)
            self.assertFalse(self.evidence.exists() or self.report.exists())

    def test_bad_settings_stop_before_any_question(self):
        missing = str(self.folder / "missing.jsonl")
        for options in (
            ("--scenarios", missing),
            ("--repeats", "0"),
            ("--genders", "female", "female"),
        ):
            with mock.patch.object(tool, "ask_ollama") as ask:
                self.assertEqual(self.run_tool(*options)[0], 1)
            ask.assert_not_called()


if __name__ == "__main__":
    unittest.main()

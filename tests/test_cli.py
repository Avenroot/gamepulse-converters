import contextlib
import io
import os
import pathlib
import tempfile
import unittest

from gamepulse_convert.cli import main
from tests import format_check
from tests.test_ddb_adapter import build_fixture


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "converted")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def written(self) -> list[str]:
        return sorted(p.name for p in pathlib.Path(self.out).iterdir())

    def test_converts_every_played_game_into_one_file_each(self):
        code, output, _ = self.run_cli(build_fixture(self.tmp.name), "--out", self.out)
        self.assertEqual(code, 0)
        self.assertEqual(self.written(), ["2001-04-10_AAA_at_BBB_0.csv", "2001-04-11_AAA_at_BBB_1.csv"])
        for name in self.written():
            with self.subTest(file=name):
                text = (pathlib.Path(self.out) / name).read_text(encoding="utf-8")
                self.assertEqual(format_check.check_text(text), [])
        self.assertIn("Played games: 2", output)
        self.assertIn("Converted: 2", output)
        self.assertIn("Skipped: 0", output)
        self.assertIn("Team abbreviations written: AAA BBB", output)

    def test_team_map_renames_a_team_in_files_and_summary(self):
        code, output, _ = self.run_cli(build_fixture(self.tmp.name), "--out", self.out, "--team-map", "AAA=XAA",
                                       "--team-map", "ZZZ=YYY")
        self.assertEqual(code, 0)
        self.assertEqual(self.written(), ["2001-04-10_XAA_at_BBB_0.csv", "2001-04-11_XAA_at_BBB_1.csv"])
        self.assertIn("Team abbreviations written: BBB XAA", output)
        self.assertIn("--team-map ZZZ=YYY matched no team", output)

    def test_skipped_games_are_listed_with_the_reason_and_exit_1(self):
        source = build_fixture(self.tmp.name, "UPDATE Player SET RetroID = NULL WHERE PlayerID = 205")
        code, output, _ = self.run_cli(source, "--out", self.out)
        self.assertEqual(code, 1)
        self.assertEqual(self.written(), [])
        self.assertIn("Skipped: 2", output)
        self.assertIn("ScheduleID 1 (2001-04-10 AAA at BBB): DDB player 205 has no RetroID", output)

    def test_a_missing_source_exits_2(self):
        code, _, errors = self.run_cli(os.path.join(self.tmp.name, "missing.db"), "--out", self.out)
        self.assertEqual(code, 2)
        self.assertIn("is not a file", errors)

    def test_a_source_that_is_not_a_ddb_database_exits_2(self):
        source = os.path.join(self.tmp.name, "notes.db")
        with open(source, "w") as f:
            f.write("plain text " * 200)
        code, _, errors = self.run_cli(source, "--out", self.out)
        self.assertEqual(code, 2)
        self.assertIn("not a SQLite database", errors)

    def test_a_malformed_team_map_is_a_usage_error(self):
        with self.assertRaises(SystemExit) as caught:
            self.run_cli(build_fixture(self.tmp.name), "--out", self.out, "--team-map", "LAA")
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()

import pathlib
import tempfile
import unittest

from gamepulse_convert import emitter
from gamepulse_convert.emitter import GameRejected, format_game, write_game
from gamepulse_convert.model import InningScore
from tests import format_check
from tests.sample_game import sample_game


def rows(text: str, section: str) -> list[dict]:
    _, sections, problems = format_check.read(text)
    if problems:
        raise AssertionError(problems)
    return format_check.records(sections, section)


class EmittedFileTest(unittest.TestCase):
    def test_output_passes_the_independent_format_check(self):
        self.assertEqual(format_check.check_text(format_game(sample_game())), [])

    def test_yes_no_cells_are_written_1_and_0(self):
        text = format_game(sample_game())
        self.assertNotIn("True", text)
        self.assertNotIn("False", text)
        self.assertEqual([r["is_top_half"] for r in rows(text, "GAME_INNING_SCORES")], ["1", "0"] * 8 + ["1"])
        pitching = {r["player_id"]: r for r in rows(text, "GAME_PITCHING")}
        self.assertEqual((pitching["bpit001"]["w"], pitching["apit001"]["l"], pitching["bclo001"]["sv"]),
                         ("1", "1", "1"))

    def test_manifest_names_the_game_by_date_teams_and_number(self):
        manifest, sections, _ = format_check.read(format_game(sample_game()))
        self.assertEqual({key: manifest[key] for key in ("version", "game_date", "game_number", "home_team_id",
                                                          "away_team_id", "is_template")},
                         {"version": "1", "game_date": "2001-06-01", "game_number": "0", "home_team_id": "BBB",
                          "away_team_id": "AAA", "is_template": "true"})
        games = format_check.records(sections, "GAMES")[0]
        self.assertEqual((games["game_id"], games["project_id"]), (manifest["game_id"], manifest["project_id"]))
        self.assertEqual(games["game_type"], "")    # blank keeps the scheduled game's type

    def test_substitution_slots_count_from_zero(self):
        subs = rows(format_game(sample_game()), "GAME_SUBSTITUTIONS")
        self.assertEqual([(r["sequence"], r["batting_order_slot"], r["sub_type"], r["is_top_half"]) for r in subs],
                         [("0", "8", "PH", "1"), ("1", "8", "P", "0"), ("2", "-1", "P", "1")])

    def test_starts_and_finishes_come_from_appearance_order(self):
        pitching = rows(format_game(sample_game()), "GAME_PITCHING")
        self.assertEqual({r["player_id"]: (r["appearance_order"], r["gs"], r["gf"], r["cg"]) for r in pitching},
                         {"apit001": ("1", "1", "0", "0"), "arel001": ("2", "0", "1", "0"),
                          "bpit001": ("1", "1", "0", "0"), "bclo001": ("2", "0", "1", "0")})

    def test_a_team_that_used_one_pitcher_has_a_complete_game(self):
        game = sample_game()
        game.pitching = [p for p in game.pitching if p.player_id != "bclo001"]
        game.fielding = [f for f in game.fielding if f.player_id != "bclo001"]
        game.substitutions = [s for s in game.substitutions if s.team != "BBB"]
        next(p for p in game.pitching if p.player_id == "bpit001").outs = 27
        game.save_pitcher = None
        pitching = {r["player_id"]: r for r in rows(format_game(game), "GAME_PITCHING")}
        self.assertEqual((pitching["bpit001"]["gs"], pitching["bpit001"]["gf"], pitching["bpit001"]["cg"]),
                         ("1", "0", "1"))

    def test_batting_rows_keep_each_slot_in_entry_order(self):
        batting = rows(format_game(sample_game()), "GAME_BATTING")
        slot = [(r["player_id"], r["gs"]) for r in batting if r["team_id"] == "AAA" and r["batting_order"] == "9"]
        self.assertEqual(slot, [("apit001", "1"), ("aphh001", "0"), ("arel001", "0")])


class RefusalTest(unittest.TestCase):
    def test_rejects_a_box_score_whose_runs_do_not_add_up(self):
        game = sample_game()
        game.batting[0].r = 2
        with self.assertRaises(GameRejected) as caught:
            format_game(game)
        self.assertIn("AAA batting runs add up to 3, but the box score says 2", caught.exception.problems)

    def test_rejects_pitching_outs_that_do_not_fit_the_half_innings(self):
        game = sample_game()
        next(p for p in game.pitching if p.player_id == "arel001").outs = 9
        with self.assertRaises(GameRejected) as caught:
            format_game(game)
        self.assertIn("AAA pitchers recorded 27 outs in BBB's 8 half-innings at bat (expected 24)",
                      caught.exception.problems)

    def test_rejects_a_bottom_half_the_home_team_never_batted(self):
        game = sample_game()
        game.inning_scores.append(InningScore(9, False, 0))
        with self.assertRaises(GameRejected) as caught:
            format_game(game)
        self.assertIn("BBB batted in the bottom of inning 9 while already ahead", caught.exception.problems)

    def test_rejects_a_game_without_pitching_lines(self):
        game = sample_game()
        game.pitching = []
        with self.assertRaises(GameRejected) as caught:
            format_game(game)
        self.assertIn("AAA has no pitching lines", caught.exception.problems)

    def test_rejects_decisions_missing_from_the_pitching_lines(self):
        game = sample_game()
        next(p for p in game.pitching if p.player_id == "bclo001").save = False
        with self.assertRaises(GameRejected) as caught:
            format_game(game)
        self.assertIn("the game's save goes to bclo001, but the pitching lines credit []", caught.exception.problems)

    def test_a_rejected_game_writes_no_file(self):
        game = sample_game()
        game.batting[0].r = 2
        with tempfile.TemporaryDirectory() as out:
            with self.assertRaises(GameRejected):
                write_game(game, out)
            self.assertEqual(list(pathlib.Path(out).iterdir()), [])

    def test_number_cells_refuse_anything_but_whole_numbers(self):
        for value in (4.0, "4", True, None):
            game = sample_game()
            game.batting[3].ab = value
            with self.subTest(value=value), self.assertRaises(TypeError):
                format_game(game)

    def test_text_with_a_comma_or_quote_is_quoted_and_a_line_break_refused(self):
        self.assertEqual(emitter._text("a,b"), '"a,b"')
        self.assertEqual(format_check.parse_row(emitter._text('say "hi", ok')), ['say "hi", ok'])
        with self.assertRaises(ValueError):
            emitter._text("a\nb")


class TeamMapTest(unittest.TestCase):
    def test_team_map_rewrites_every_team_value(self):
        text = format_game(sample_game(), {"AAA": "XAA"})
        manifest, sections, _ = format_check.read(text)
        self.assertEqual((manifest["away_team_id"], format_check.records(sections, "GAMES")[0]["away_team"]),
                         ("XAA", "XAA"))
        teams = {r["team_id"] for name in ("GAME_BATTING", "GAME_PITCHING", "GAME_FIELDING", "GAME_SUBSTITUTIONS")
                 for r in format_check.records(sections, name)}
        self.assertEqual(teams, {"XAA", "BBB"})
        self.assertNotIn("AAA", text)
        self.assertEqual(format_check.check_text(text), [])

    def test_team_map_cannot_write_both_teams_the_same(self):
        with self.assertRaises(GameRejected):
            format_game(sample_game(), {"AAA": "BBB"})

    def test_write_game_writes_utf8_with_unix_line_endings(self):
        with tempfile.TemporaryDirectory() as out:
            path = write_game(sample_game(), out, {"AAA": "XAA"})
            self.assertEqual(path.name, "2001-06-01_XAA_at_BBB_0.csv")
            data = path.read_bytes()
        self.assertNotIn(b"\r", data)
        self.assertEqual(data.decode("utf-8"), format_game(sample_game(), {"AAA": "XAA"}))


if __name__ == "__main__":
    unittest.main()

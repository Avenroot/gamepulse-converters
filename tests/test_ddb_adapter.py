import datetime
import hashlib
import os
import sqlite3
import tempfile
import unittest

from gamepulse_convert.adapters import ddb
from gamepulse_convert.emitter import format_game
from gamepulse_convert.model import Game, Skipped, check_game
from tests import ddb_fixture, format_check


def build_fixture(directory: str, *updates: str, blown_saves: bool = True) -> str:
    """The synthetic database, with `updates` (SQL) applied to break it in one specific way."""
    path = os.path.join(directory, "fixture.db")
    ddb_fixture.build(path, blown_saves=blown_saves)
    if updates:
        con = sqlite3.connect(path)
        for update in updates:
            con.execute(update)
        con.commit()
        con.close()
    return path


def substitutions(game: Game) -> list[tuple]:
    return [(s.team, s.sub_type, s.original_player_id, s.new_player_id, s.batting_order, s.inning, s.is_top_half,
             s.entered_position) for s in game.substitutions]


class FixtureGamesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = build_fixture(cls.tmp.name)
        cls.games = ddb.read_games(cls.path)
        cls.one, cls.two = cls.games

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def line(self, game: Game, kind: str, player_id: str):
        return next(line for line in getattr(game, kind) if line.player_id == player_id)

    def test_only_played_games_in_schedule_order(self):
        self.assertEqual([type(g) for g in self.games], [Game, Game])
        self.assertEqual([g.source_ref for g in self.games],
                         ["ScheduleID 1 (2001-04-10 AAA at BBB)", "ScheduleID 2 (2001-04-11 AAA at BBB)"])

    def test_every_game_is_a_consistent_box_score_and_a_clean_file(self):
        for game in self.games:
            with self.subTest(game=game.source_ref):
                self.assertEqual(check_game(game), [])
                self.assertEqual(format_check.check_text(format_game(game)), [])

    def test_month_counts_from_zero(self):
        self.assertEqual([g.date for g in self.games], [datetime.date(2001, 4, 10), datetime.date(2001, 4, 11)])

    def test_doubleheader_numbers_count_the_unplayed_second_game(self):
        self.assertEqual([g.game_number for g in self.games], [0, 1])

    def test_reads_only_the_full_game_line(self):
        aone = self.line(self.one, "batting", "aone001")
        self.assertEqual((aone.ab, aone.r, aone.h, aone.doubles), (4, 1, 1, 1))
        zbst = self.line(self.one, "pitching", "zbst001")
        self.assertEqual((zbst.outs, zbst.h, zbst.r, zbst.er), (24, 4, 1, 1))
        self.assertEqual(sum(b.r for b in self.one.batting if b.team == "BBB"), 2)

    def test_players_are_matched_through_retro_id(self):
        trad = self.line(self.one, "batting", "trad001")
        self.assertEqual((trad.team, trad.batting_order, trad.position, trad.hbp), ("AAA", 8, "C", 1))

    def test_pitchers_are_ordered_by_when_they_entered_not_by_row_id(self):
        self.assertEqual([(p.team, p.player_id, p.appearance_order) for p in self.one.pitching],
                         [("AAA", "zsta001", 1), ("AAA", "arel001", 2), ("BBB", "zbst001", 1), ("BBB", "bclo001", 2)])

    def test_pitching_stats_and_decisions(self):
        zsta, arel = self.line(self.one, "pitching", "zsta001"), self.line(self.one, "pitching", "arel001")
        zbst, bclo = self.line(self.one, "pitching", "zbst001"), self.line(self.one, "pitching", "bclo001")
        self.assertEqual((zsta.pk, zsta.hr, zsta.bfp, zsta.loss), (1, 1, 23, True))
        self.assertEqual((zbst.wp, zbst.hbp, zbst.ibb, zbst.win), (1, 1, 1, True))
        self.assertEqual((bclo.save, arel.hold), (True, True))
        self.assertEqual((self.one.winning_pitcher, self.one.losing_pitcher, self.one.save_pitcher,
                          self.one.player_of_game), ("zbst001", "zsta001", "bclo001", "bfou001"))
        self.assertIsNone(self.two.save_pitcher)
        self.assertTrue(self.line(self.two, "pitching", "arel001").blown_save)

    def test_game_one_substitutions_follow_each_batting_slot(self):
        self.assertEqual(substitutions(self.one), [
            ("AAA", "PH", "zsta001", "aphh001", 9, 7, True, "PH"),
            ("AAA", "P", "aphh001", "arel001", 9, 7, False, "P"),
            ("AAA", "PR", "athr001", "aprr001", 3, 8, True, "1B"),
            ("BBB", "P", "zbst001", "bclo001", 9, 9, True, "P"),
        ])
        self.assertEqual(self.one.warnings, [])

    def test_shared_slots_list_the_starter_then_substitutes_in_entry_order(self):
        def slot(number):
            return [(b.player_id, b.started, b.position) for b in self.one.batting
                    if b.team == "AAA" and b.batting_order == number]
        self.assertEqual(slot(9), [("zsta001", True, "P"), ("aphh001", False, "PH"), ("arel001", False, "P")])
        self.assertEqual(slot(3), [("athr001", True, "1B"), ("aprr001", False, "1B")])

    def test_pinch_hitter_who_stays_in_as_dh(self):
        self.assertEqual(substitutions(self.two), [("AAA", "PH", "adhh001", "aphd001", 4, 9, True, "DH")])
        aphd = self.line(self.two, "batting", "aphd001")
        self.assertEqual((aphd.batting_order, aphd.position, aphd.started), (4, "DH", False))

    def test_dh_game_pitchers_have_no_batting_lines(self):
        batters = {b.player_id for b in self.two.batting}
        self.assertEqual(batters & {"zsta001", "arel001", "zbst001", "bclo001"}, set())
        self.assertEqual(len(self.two.pitching), 4)

    def test_position_changes_are_not_substitutions(self):
        self.assertEqual((self.line(self.two, "batting", "btwo001").position,
                          self.line(self.two, "batting", "bfiv001").position), ("SS", "2B"))
        moved = sorted((f.player_id, f.position) for f in self.two.fielding if f.player_id in ("btwo001", "bfiv001"))
        self.assertEqual(moved, [("bfiv001", "2B"), ("bfiv001", "SS"), ("btwo001", "2B"), ("btwo001", "SS")])

    def test_unplayed_bottom_half_is_left_out_and_a_walk_off_half_kept(self):
        self.assertEqual(len(self.one.inning_scores), 17)
        self.assertNotIn((9, False), [(s.inning, s.is_top_half) for s in self.one.inning_scores])
        self.assertEqual(len(self.two.inning_scores), 20)
        self.assertIn((10, False, 1), [(s.inning, s.is_top_half, s.runs) for s in self.two.inning_scores])

    def test_database_is_opened_read_only(self):
        with open(self.path, "rb") as f:
            before = hashlib.sha256(f.read()).hexdigest()
        con = ddb.connect_read_only(self.path)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("CREATE TABLE written (x)")
        finally:
            con.close()
        ddb.read_games(self.path)
        with open(self.path, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), before)


class ProblemGamesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, *updates: str, blown_saves: bool = True) -> list:
        return ddb.read_games(build_fixture(self.tmp.name, *updates, blown_saves=blown_saves))

    def test_every_stat_column_reaches_its_own_field(self):
        """A distinct value in every mapped column, so reading one column into another field shows. The
        mapping is written out here again on purpose: taken from the adapter, a swap would pass. Runs,
        hits, outs and errors are left alone - the box-score totals already check those."""
        batting = {"ab": "AB", "doubles": "Doubles", "triples": "Triples", "hr": "HR", "rbi": "RBI", "sb": "SB",
                   "cs": "CS", "bb": "BB", "ibb": "IBB", "so": "SO", "hbp": "HBP", "sf": "SF", "sh": "SH",
                   "gdp": "GIDP", "ab_risp": "AB_RISP", "h_risp": "H_RISP"}
        pitching = {"er": "ER", "bb": "BB", "ibb": "IBB", "so": "SO", "hr": "HR", "hbp": "HBP", "wp": "WP",
                    "bk": "Balk", "bfp": "BF", "pk": "PO"}
        fielding = {"po": "PO", "a": "A", "dp": "DP", "pb": "PB"}

        def assignments(fields, first):
            return ", ".join(f"{column} = {first + i}" for i, column in enumerate(fields.values()))

        one, _ = self.read(
            f"UPDATE DailyBatStats SET {assignments(batting, 21)} "
            "WHERE ScheduleLineID = 1 AND PlayerID = 106 AND VSLEFT = 0",
            f"UPDATE DailyPitStats SET {assignments(pitching, 41)} "
            "WHERE ScheduleLineID = 1 AND PlayerID = 111 AND VSLEFT = 0",
            f"UPDATE DailyFielderStats SET {assignments(fielding, 61)} WHERE ScheduleLineID = 1 AND PlayerID = 151")
        self.assertIsInstance(one, Game)
        for kind, player, fields, first in (("batting", "asix001", batting, 21), ("pitching", "arel001", pitching, 41),
                                            ("fielding", "trad001", fielding, 61)):
            line = next(line for line in getattr(one, kind) if line.player_id == player)
            self.assertEqual({field: getattr(line, field) for field in fields},
                             {field: first + i for i, field in enumerate(fields)}, kind)

    def test_blown_saves_are_optional(self):
        one, two = self.read(blown_saves=False)
        self.assertFalse(next(p for p in two.pitching if p.player_id == "arel001").blown_save)
        self.assertEqual(check_game(two), [])

    def test_a_player_without_a_retro_id_skips_his_games(self):
        games = self.read("UPDATE Player SET RetroID = '' WHERE PlayerID = 205")
        self.assertEqual([type(g) for g in games], [Skipped, Skipped])
        self.assertIn("DDB player 205 has no RetroID", games[0].reason)

    def test_batting_stats_without_a_batting_slot_skip_the_game(self):
        one, two = self.read(
            "UPDATE DailyBatStats SET AB = 1 WHERE ScheduleLineID = 2 AND PlayerID = 109 AND VSLEFT = 0")
        self.assertIsInstance(one, Game)
        self.assertIsInstance(two, Skipped)
        self.assertIn("DDB player 109 (zsta001) has batting stats but no batting slot", two.reason)

    def test_pitchers_entering_at_the_same_moment_skip_the_game(self):
        _, two = self.read("UPDATE LineupChange SET Outs = 0, PA = 0 WHERE ScheduleLineID = 2 AND PlayerID = 210")
        self.assertIsInstance(two, Skipped)
        self.assertIn("two BBB pitchers entered at the same moment", two.reason)

    def test_substitutions_at_the_same_moment_in_one_slot_are_left_out_with_a_warning(self):
        one, _ = self.read("UPDATE LineupChange SET Outs = 39, PA = 48 WHERE ScheduleLineID = 1 AND PlayerID = 110")
        self.assertIsInstance(one, Game)
        self.assertEqual([(s.team, s.batting_order) for s in one.substitutions], [("AAA", 3), ("BBB", 9)])
        self.assertEqual(len(one.warnings), 1)
        self.assertIn("AAA batting slot 9: two players entered at the same moment", one.warnings[0])

    def test_a_file_that_is_not_a_ddb_database_is_refused(self):
        other = os.path.join(self.tmp.name, "other.db")
        con = sqlite3.connect(other)
        con.execute("CREATE TABLE Something (x)")
        con.close()
        text = os.path.join(self.tmp.name, "notes.db")
        with open(text, "w") as f:
            f.write("not a database at all, just some text that is long enough to be read as a header" * 4)
        for path in (other, text):
            with self.subTest(path=os.path.basename(path)), self.assertRaises(ddb.NotADdbDatabase):
                ddb.read_games(path)


if __name__ == "__main__":
    unittest.main()

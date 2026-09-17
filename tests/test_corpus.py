"""Converts real Digital Diamond Baseball databases and reconciles every game with DDB's own data.

Real sim databases are never committed, so this test runs only when GAMEPULSE_CONVERTER_CORPUS
names one or more of them (separated by ';' on Windows, ':' elsewhere):

    set GAMEPULSE_CONVERTER_CORPUS=C:\\sims\\2001 Replay.db;C:\\sims\\1981 Replay.db
    python -m unittest tests.test_corpus

Every played game must convert, pass the format check, and agree line by line with the
database. The reconciliation reads the database with its own queries instead of the adapter's,
so an adapter mistake shows up here as a named mismatch instead of passing twice.
"""
import os
import sqlite3
import unittest

from gamepulse_convert.adapters import ddb
from gamepulse_convert.emitter import GameRejected, format_game
from gamepulse_convert.model import Skipped
from tests import format_check

CORPUS = [path for path in os.environ.get("GAMEPULSE_CONVERTER_CORPUS", "").split(os.pathsep) if path.strip()]
POSITION = {1: "P", 2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF"}
BATTING = {"ab": "AB", "r": "R", "h": "H", "2b": "Doubles", "3b": "Triples", "hr": "HR", "rbi": "RBI", "sb": "SB",
           "cs": "CS", "bb": "BB", "ibb": "IBB", "so": "SO", "hbp": "HBP", "sf": "SF", "sh": "SH", "gdp": "GIDP",
           "ab_risp": "AB_RISP", "h_risp": "H_RISP"}
PITCHING = {"ip_outs": "OUTS", "h": "H", "r": "R", "er": "ER", "bb": "BB", "ibb": "IBB", "so": "SO", "hr": "HR",
            "hbp": "HBP", "wp": "WP", "bk": "Balk", "bfp": "BF", "pk": "PO", "w": "W", "l": "L", "sv": "SV",
            "hld": "Hold"}
FIELDING = {"po": "PO", "a": "A", "e": "E", "dp": "DP", "pb": "PB"}
YES_NO = {"w", "l", "sv", "hld", "bs"}


@unittest.skipUnless(CORPUS, "GAMEPULSE_CONVERTER_CORPUS names no Digital Diamond Baseball databases")
class CorpusTest(unittest.TestCase):
    def test_every_played_game_converts_and_reconciles_with_the_database(self):
        for path in CORPUS:
            with self.subTest(database=path):
                failures, reconciled = convert_and_reconcile(path)
                print(f"\n{path}: {reconciled} games converted and reconciled, {len(failures)} failures")
                self.assertEqual(failures, [])


def convert_and_reconcile(path: str) -> tuple[list[str], int]:
    items = ddb.read_games(path)
    con = ddb.connect_read_only(path)
    con.row_factory = sqlite3.Row
    try:
        failures, reconciled = [], 0
        played = con.execute("SELECT COUNT(*) FROM Schedule WHERE Played = 1").fetchone()[0]
        if len(items) != played:
            failures.append(f"the database has {played} played games but {len(items)} were read")
        for item in items:
            if isinstance(item, Skipped):
                failures.append(f"{item.source_ref}: skipped: {item.reason}")
                continue
            try:
                text = format_game(item)
            except GameRejected as rejected:
                failures.append(f"{item.source_ref}: rejected: {rejected}")
                continue
            problems = format_check.check_text(text) or reconcile(con, text)
            failures += [f"{item.source_ref}: {problem}" for problem in problems]
            reconciled += not problems
        return failures, reconciled
    finally:
        con.close()


def reconcile(con: sqlite3.Connection, text: str) -> list[str]:
    manifest, sections, _ = format_check.read(text)
    schedule, problems = find_schedule_row(con, manifest)
    if schedule is None:
        return problems
    sid = schedule["ScheduleID"]
    retro = {row[0]: row[1] for row in con.execute("SELECT PlayerID, RetroID FROM Player")}
    tags = {row[0]: row[1] for row in con.execute("SELECT TeamID, TeamTag FROM Team")}
    game = format_check.records(sections, "GAMES")[0]
    for column, ddb_column in (("home_score", "HomeTeamScore"), ("away_score", "AwayTeamScore"),
                               ("home_hits", "HomeHits"), ("away_hits", "AwayHits"), ("home_errors", "HomeErrors"),
                               ("away_errors", "AwayErrors"), ("home_lob", "HomeLOB"), ("away_lob", "AwayLOB")):
        if int(game[column]) != schedule[ddb_column]:
            problems.append(f"GAMES {column} {game[column]} != DDB {ddb_column} {schedule[ddb_column]}")
    for column, ddb_column in (("winning_pitcher_id", "winningPitcherID"), ("losing_pitcher_id", "losingPitcherID"),
                               ("save_pitcher_id", "savePitcherID"), ("player_of_game_id", "PlayerOfGameID")):
        expected = retro[schedule[ddb_column]] if schedule[ddb_column] > 0 else ""
        if game[column] != expected:
            problems.append(f"GAMES {column} {game[column]!r} != DDB {expected!r}")
    problems += reconcile_linescore(schedule, format_check.records(sections, "GAME_INNING_SCORES"))
    problems += reconcile_batting(con, sid, format_check.records(sections, "GAME_BATTING"), retro, tags)
    problems += reconcile_pitching(con, schedule, format_check.records(sections, "GAME_PITCHING"), retro, tags)
    fielding = keyed(format_check.records(sections, "GAME_FIELDING"), "team_id", "player_id", "position")
    for row in con.execute("SELECT * FROM DailyFielderStats WHERE ScheduleLineID = ?", (sid,)):
        key = (tags[row["TeamID"]], retro[row["PlayerID"]], POSITION[row["POS"]])
        line = fielding.pop(key, None)
        problems += [f"DDB fielding line {key} is not in the file"] if line is None else \
            compare(line, row, FIELDING, f"fielding {key}")
    return problems + [f"file fielding line {key} is not in DDB" for key in fielding]


def find_schedule_row(con: sqlite3.Connection, manifest: dict):
    year, month, day = (int(part) for part in manifest["game_date"].split("-"))
    rows = con.execute(     # DDB months count from 0
        "SELECT s.* FROM Schedule s JOIN Team h ON h.TeamID = s.HomeTeamID JOIN Team a ON a.TeamID = s.AwayTeamID "
        "WHERE s.Year = ? AND s.Month = ? AND s.Day = ? AND h.TeamTag = ? AND a.TeamTag = ? ORDER BY s.ScheduleID",
        (year, month - 1, day, manifest["home_team_id"], manifest["away_team_id"])).fetchall()
    number = int(manifest["game_number"])
    if (number == 0 and len(rows) != 1) or (number > 0 and len(rows) < 2):
        return None, [f"manifest {manifest['game_date']} {manifest['away_team_id']} at {manifest['home_team_id']} "
                      f"game_number {number} does not fit DDB's schedule, which has {len(rows)} such games"]
    row = rows[max(number - 1, 0)]
    if row["Played"] != 1:
        return None, [f"the manifest names DDB ScheduleID {row['ScheduleID']}, which was not played"]
    return row, []


def reconcile_linescore(schedule: sqlite3.Row, innings: list[dict]) -> list[str]:
    away = [int(runs) for runs in schedule["AwayLine"].split(",")]
    home = [int(runs) for runs in schedule["HomeLine"].split(",")]
    expected = {(inning, "1"): runs for inning, runs in enumerate(away, 1)}
    expected.update({(inning, "0"): runs for inning, runs in enumerate(home, 1)})
    if sum(home[:-1]) > sum(away):
        del expected[(len(home), "0")]      # the home team led, so the bottom of the last inning wasn't played
    written = {(int(r["inning"]), r["is_top_half"]): int(r["runs"]) for r in innings}
    return [] if written == expected else [f"inning runs {sorted(written.items())} != DDB {sorted(expected.items())}"]


def reconcile_batting(con: sqlite3.Connection, sid: int, rows: list[dict], retro: dict, tags: dict) -> list[str]:
    problems, batting = [], keyed(rows, "team_id", "player_id")
    for row in con.execute("SELECT * FROM DailyBatStats WHERE ScheduleLineID = ? AND VSLEFT = 0", (sid,)):
        key = (tags[row["TeamID"]], retro[row["PlayerID"]])
        line = batting.pop(key, None)
        if line is not None:
            problems += compare(line, row, BATTING, f"batting {key}")
        elif any(row[column] for column in BATTING.values()):
            problems.append(f"DDB batting line {key} has stats but is not in the file")
    problems += [f"file batting line {key} is not in DDB" for key in batting]
    starters = {(tags[row["TeamID"]], retro[row["PlayerID"]]) for row in con.execute(
        "SELECT DISTINCT b.TeamID, l.PlayerID FROM LineupChange l JOIN DailyBatStats b "
        "ON b.ScheduleLineID = l.ScheduleLineID AND b.PlayerID = l.PlayerID AND b.VSLEFT = 0 "
        "WHERE l.ScheduleLineID = ? AND l.Outs = 0 AND l.PA = 0 AND l.Spot BETWEEN 1 AND 9", (sid,))}
    written = {(r["team_id"], r["player_id"]) for r in rows if r["gs"] == "1"}
    if written != starters:
        problems.append(f"batting gs=1 players differ from LineupChange's starters: {sorted(written ^ starters)}")
    return problems


def reconcile_pitching(con: sqlite3.Connection, schedule: sqlite3.Row, rows: list[dict], retro: dict,
                       tags: dict) -> list[str]:
    problems, pitching = [], keyed(rows, "team_id", "player_id")
    query = "SELECT * FROM DailyPitStats WHERE ScheduleLineID = ? AND VSLEFT = 0"
    for row in con.execute(query, (schedule["ScheduleID"],)):
        key = (tags[row["TeamID"]], retro[row["PlayerID"]])
        line = pitching.pop(key, None)
        if line is None:
            problems.append(f"DDB pitching line {key} is not in the file")
            continue
        columns = dict(PITCHING, **({"bs": "BS"} if "BS" in row.keys() else {}))
        problems += compare(line, row, columns, f"pitching {key}")
        # DDB's own record of each team's starting pitcher, independent of LineupChange
        home = row["TeamID"] == schedule["HomeTeamID"]
        starter = retro[schedule["hActualPitcherObj" if home else "vActualPitcherObj"]]
        if (line["appearance_order"] == "1") != (key[1] == starter):
            problems.append(f"pitching {key} has appearance_order {line['appearance_order']}, "
                            f"but DDB's starting pitcher is {starter}")
    return problems + [f"file pitching line {key} is not in DDB" for key in pitching]


def compare(line: dict, row: sqlite3.Row, columns: dict, label: str) -> list[str]:
    problems = []
    for column, ddb_column in columns.items():
        expected = int(row[ddb_column] > 0) if column in YES_NO else int(row[ddb_column])
        if int(line[column]) != expected:
            problems.append(f"{label} {column} is {line[column]}, DDB {ddb_column} is {row[ddb_column]}")
    return problems


def keyed(rows: list[dict], *columns: str) -> dict:
    return {tuple(row[c] for c in columns): row for row in rows}


if __name__ == "__main__":
    unittest.main()

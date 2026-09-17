"""Builds a small synthetic Digital Diamond Baseball database for the adapter and CLI tests.

Made-up teams (AAA, BBB) and players only. It reproduces each DDB trait the adapter depends on:
VSLEFT=1 subset rows beside the full lines, 0-based months, DailyPitStats ids that are not the
order pitchers entered, the LineupChange entry log, DH-game pitchers with all-zero batting rows
and Spot -99 or 10, a traded player with two PlayerIDs, and a doubleheader.

ScheduleID 1 - 2001-04-10, AAA 1 at BBB 2, no DH. BBB leads after 8 1/2, so no bottom of the 9th.
    AAA: pinch hitter for the pitcher in the top 7th, reliever into that slot in the bottom 7th,
    pinch runner for the first baseman in the top 8th who stays in at first base.
    BBB: closer into the pitcher's slot in the top 9th.
ScheduleID 2 - 2001-04-11 game 1 of a doubleheader, AAA 1 at BBB 2 in 10 innings, DH game, walk-off
    home run with nobody out. AAA pinch-hits for its DH in the top 9th and the pinch hitter stays
    in as DH. BBB's second baseman and shortstop trade positions in the top 10th.
ScheduleID 3 - 2001-04-11 game 2 of the doubleheader, not played.
"""
from __future__ import annotations

import sqlite3

SCHEMA = """
CREATE TABLE Version (vnum Number);
CREATE TABLE Team (TeamID INTEGER PRIMARY KEY, TeamTag TEXT, TeamName TEXT, Year NUMERIC);
CREATE TABLE Player (PlayerID INTEGER PRIMARY KEY, TeamID NUMERIC, FirstName TEXT, LastName TEXT, Active NUMERIC,
    RetroID TEXT, BaseballRefID TEXT);
CREATE TABLE Schedule (ScheduleID INTEGER PRIMARY KEY, Year INTEGER, Month INTEGER, Day INTEGER, AwayTeamID INTEGER,
    HomeTeamID INTEGER, Played INTEGER, AwayTeamScore INTEGER, HomeTeamScore INTEGER, AwayUseDH NUMBER,
    HomeUseDH NUMBER, AwayLOB NUMBER, HomeLOB NUMBER, AwayHits NUMBER, HomeHits NUMBER, AwayErrors NUMBER,
    HomeErrors NUMBER, AwayLine TEXT, HomeLine TEXT, winningPitcherID NUMBER, losingPitcherID NUMBER,
    savePitcherID NUMBER, PlayerOfGameID NUMBER, vActualPitcherObj NUMBER, hActualPitcherObj NUMBER);
CREATE TABLE DailyBatStats (DailyBatStatsID INTEGER PRIMARY KEY, ScheduleLineID NUMERIC, PlayerID NUMERIC,
    TeamID NUMERIC, VSLEFT NUMERIC, AB NUMERIC, BB NUMERIC, SO NUMERIC, H NUMERIC, Doubles NUMERIC, Triples NUMERIC,
    HR NUMERIC, RBI NUMERIC, R NUMERIC, SH NUMERIC, SF NUMERIC, SB NUMERIC, CS NUMERIC, E NUMERIC, G NUMERIC,
    HBP NUMERIC, PB NUMERIC, IBB NUMERIC, GIDP NUMBER, AB_RISP NUMBER, H_RISP NUMBER);
CREATE TABLE DailyPitStats (DailyPitStatsID INTEGER PRIMARY KEY, ScheduleLineID NUMERIC, PlayerID NUMERIC,
    TeamID NUMERIC, VSLEFT NUMERIC, OUTS NUMERIC, BB NUMERIC, SO NUMERIC, H NUMERIC, HR NUMERIC, R NUMERIC,
    ER NUMERIC, W NUMERIC, L NUMERIC, SV NUMERIC, G NUMERIC, GS NUMERIC, HBP NUMERIC, WP NUMERIC, IBB NUMERIC,
    CG NUMERIC, Pitches NUMBER, PO NUMBER, Balk NUMERIC, Hold NUMERIC, BF NUMERIC{blown_saves});
CREATE TABLE DailyFielderStats (DailyFielderStatsID INTEGER PRIMARY KEY, ScheduleLineID NUMERIC, PlayerID NUMERIC,
    TeamID NUMERIC, POS NUMERIC, G NUMERIC, PO NUMERIC, A NUMERIC, E NUMERIC, OutsPlayed NUMERIC, DP NUMERIC,
    PB NUMERIC);
CREATE TABLE LineupChange (LineupChangeID INTEGER PRIMARY KEY, ScheduleLineID NUMERIC, PlayerID NUMERIC,
    Pos NUMERIC, Spot NUMERIC, Outs NUMERIC, PA NUMERIC);
"""

AAA, BBB = 1, 2
PLAYERS = {     # PlayerID: (TeamID, RetroID)
    101: (AAA, "aone001"), 102: (AAA, "atwo001"), 103: (AAA, "athr001"), 104: (AAA, "afou001"),
    105: (AAA, "afiv001"), 106: (AAA, "asix001"), 107: (AAA, "asev001"), 109: (AAA, "zsta001"),
    110: (AAA, "aphh001"), 111: (AAA, "arel001"), 112: (AAA, "aprr001"), 113: (AAA, "adhh001"),
    114: (AAA, "aphd001"),
    150: (3, "trad001"), 151: (AAA, "trad001"),     # traded: one PlayerID per team, same RetroID
    201: (BBB, "bone001"), 202: (BBB, "btwo001"), 203: (BBB, "bthr001"), 204: (BBB, "bfou001"),
    205: (BBB, "bfiv001"), 206: (BBB, "bsix001"), 207: (BBB, "bsev001"), 208: (BBB, "beig001"),
    209: (BBB, "zbst001"), 210: (BBB, "bclo001"), 211: (BBB, "bdhh001"),
}

BAT_COLUMNS = ("AB", "R", "H", "Doubles", "Triples", "HR", "RBI", "SB", "CS", "BB", "IBB", "SO", "HBP", "SF", "SH",
               "GIDP", "AB_RISP", "H_RISP")
PIT_COLUMNS = ("OUTS", "H", "R", "ER", "BB", "IBB", "SO", "HR", "HBP", "WP", "Balk", "BF", "PO", "W", "L", "SV",
               "Hold", "GS", "CG")


def build(path: str, blown_saves: bool = True) -> None:
    con = sqlite3.connect(path)
    con.executescript(SCHEMA.format(blown_saves=", BS NUMERIC" if blown_saves else ""))
    con.execute("INSERT INTO Version VALUES (88)")
    con.executemany("INSERT INTO Team VALUES (?, ?, ?, 2001)",
                    [(1, "AAA", "AAA"), (2, "BBB", "BBB"), (3, "CCC", "CCC")])
    con.executemany("INSERT INTO Player (PlayerID, TeamID, RetroID, Active) VALUES (?, ?, ?, 1)",
                    [(pid, team, retro) for pid, (team, retro) in PLAYERS.items()])
    _game_one(con, blown_saves)
    _game_two(con, blown_saves)
    _schedule(con, 3, month=3, day=11, played=0)
    con.commit()
    con.close()


def _schedule(con, schedule_id, month, day, played=1, **values) -> None:
    row = {"ScheduleID": schedule_id, "Year": 2001, "Month": month, "Day": day, "AwayTeamID": AAA,
           "HomeTeamID": BBB, "Played": played, **values}
    con.execute(f"INSERT INTO Schedule ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))


def _bat(con, game, player, vs_left=None, **stats) -> None:
    """The full line, then the versus-left subset row DDB keeps beside it."""
    for vsleft, line in ((0, stats), (1, vs_left or {})):
        values = [line.get(column, 0) for column in BAT_COLUMNS]
        con.execute(f"INSERT INTO DailyBatStats (ScheduleLineID, PlayerID, TeamID, VSLEFT, G, "
                    f"{', '.join(BAT_COLUMNS)}) VALUES (?, ?, ?, ?, 1, {', '.join('?' * len(BAT_COLUMNS))})",
                    [game, player, PLAYERS[player][0], vsleft] + values)


def _pit(con, game, player, blown_saves, vs_left=None, BS=0, **stats) -> None:
    columns = PIT_COLUMNS + (("BS",) if blown_saves else ())
    for vsleft, line in ((0, {**stats, "BS": BS}), (1, vs_left or {})):
        values = [line.get(column, 0) for column in columns]
        con.execute(f"INSERT INTO DailyPitStats (ScheduleLineID, PlayerID, TeamID, VSLEFT, G, {', '.join(columns)}) "
                    f"VALUES (?, ?, ?, ?, 1, {', '.join('?' * len(columns))})",
                    [game, player, PLAYERS[player][0], vsleft] + values)


def _field(con, game, player, pos, **stats) -> None:
    con.execute("INSERT INTO DailyFielderStats (ScheduleLineID, PlayerID, TeamID, POS, G, PO, A, E, DP, PB) "
                "VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?)",
                [game, player, PLAYERS[player][0], pos] + [stats.get(c, 0) for c in ("PO", "A", "E", "DP", "PB")])


def _changes(con, game, rows) -> None:
    con.executemany("INSERT INTO LineupChange (ScheduleLineID, PlayerID, Pos, Spot, Outs, PA) "
                    "VALUES (?, ?, ?, ?, ?, ?)", [(game, *row) for row in rows])


def _game_one(con, blown_saves) -> None:
    _schedule(con, 1, month=3, day=10, AwayTeamScore=1, HomeTeamScore=2, AwayUseDH=0, HomeUseDH=0,
              AwayHits=4, HomeHits=5, AwayErrors=1, HomeErrors=0, AwayLOB=7, HomeLOB=5,
              AwayLine="1,0,0,0,0,0,0,0,0", HomeLine="0,2,0,0,0,0,0,0,0",
              winningPitcherID=209, losingPitcherID=109, savePitcherID=210, PlayerOfGameID=204,
              vActualPitcherObj=109, hActualPitcherObj=209)
    # Entered in a deliberately scrambled order: LineupChange ids must not decide anything.
    _changes(con, 1, [
        (112, 3, 3, 45, 53), (110, 11, 9, 36, 44), (101, 8, 1, 0, 0), (102, 4, 2, 0, 0), (103, 3, 3, 0, 0),
        (104, 7, 4, 0, 0), (105, 6, 5, 0, 0), (106, 5, 6, 0, 0), (107, 9, 7, 0, 0), (151, 2, 8, 0, 0),
        (111, 1, 9, 39, 48), (112, 10, 3, 42, 50), (109, 1, 9, 0, 0),
        (201, 8, 1, 0, 0), (202, 4, 2, 0, 0), (203, 3, 3, 0, 0), (204, 7, 4, 0, 0), (205, 6, 5, 0, 0),
        (206, 5, 6, 0, 0), (207, 9, 7, 0, 0), (208, 2, 8, 0, 0), (210, 1, 9, 48, 58), (209, 1, 9, 0, 0)])
    _bat(con, 1, 101, AB=4, R=1, H=1, Doubles=1, vs_left={"AB": 2, "R": 1, "H": 1, "Doubles": 1})
    _bat(con, 1, 102, AB=4, AB_RISP=2)
    _bat(con, 1, 103, AB=3, H=1, vs_left={"AB": 1, "H": 1})
    _bat(con, 1, 104, AB=3, H=1, RBI=1, BB=1, IBB=1, H_RISP=1, AB_RISP=1)
    _bat(con, 1, 105, AB=3, SO=1, GIDP=1)
    _bat(con, 1, 106, AB=3)
    _bat(con, 1, 107, AB=3, SO=2, SB=1, CS=1)
    _bat(con, 1, 151, AB=3, HBP=1)
    _bat(con, 1, 109, AB=2, SH=1)
    _bat(con, 1, 110, AB=1, H=1, vs_left={"AB": 1, "H": 1})
    _bat(con, 1, 111)
    _bat(con, 1, 112)
    _bat(con, 1, 201, AB=4, H=1)
    _bat(con, 1, 202, AB=4, H=1, SF=0)
    _bat(con, 1, 203, AB=3)
    _bat(con, 1, 204, AB=3, R=1, H=1, HR=1, RBI=2, vs_left={"AB": 1, "R": 1, "H": 1, "HR": 1, "RBI": 2})
    _bat(con, 1, 205, AB=3, R=1, H=1, Triples=1)
    _bat(con, 1, 206, AB=3)
    _bat(con, 1, 207, AB=3)
    _bat(con, 1, 208, AB=3, H=1)
    _bat(con, 1, 209, AB=2)
    _bat(con, 1, 210)
    # Relievers first, so DailyPitStats ids don't follow the order the pitchers entered.
    _pit(con, 1, 111, blown_saves, OUTS=6, BF=6, Hold=1)
    _pit(con, 1, 109, blown_saves, OUTS=18, H=5, R=2, ER=2, SO=3, HR=1, BF=23, L=1, PO=1, GS=1,
         vs_left={"OUTS": 6, "H": 2, "R": 1, "ER": 1})
    _pit(con, 1, 210, blown_saves, OUTS=3, SO=1, BF=3, SV=1)
    _pit(con, 1, 209, blown_saves, OUTS=24, H=4, R=1, ER=1, BB=1, IBB=1, SO=4, HBP=1, WP=1, BF=30, W=1, GS=1,
         vs_left={"OUTS": 9, "H": 2, "R": 1, "ER": 1})
    for player, pos, stats in ((101, 8, {"PO": 3}), (102, 4, {"PO": 2, "A": 3}), (103, 3, {"PO": 8}),
                               (104, 7, {"PO": 2}), (105, 6, {"A": 4, "DP": 1}), (106, 5, {"A": 1, "E": 1}),
                               (107, 9, {"PO": 1}), (151, 2, {"PO": 5, "PB": 1}), (109, 1, {"A": 1}), (111, 1, {}),
                               (112, 3, {"PO": 2}), (201, 8, {"PO": 4}), (202, 4, {"PO": 2, "A": 3, "DP": 1}),
                               (203, 3, {"PO": 9}), (204, 7, {"PO": 1}), (205, 6, {"A": 5, "DP": 1}),
                               (206, 5, {"A": 2}), (207, 9, {"PO": 2}), (208, 2, {"PO": 6}), (209, 1, {"A": 2}),
                               (210, 1, {})):
        _field(con, 1, player, pos, **stats)


def _game_two(con, blown_saves) -> None:
    _schedule(con, 2, month=3, day=11, AwayTeamScore=1, HomeTeamScore=2, AwayUseDH=1, HomeUseDH=1,
              AwayHits=3, HomeHits=4, AwayErrors=0, HomeErrors=0, AwayLOB=4, HomeLOB=6,
              AwayLine="0,0,0,0,0,0,0,0,1,0", HomeLine="0,0,0,0,0,0,0,0,1,1",
              winningPitcherID=210, losingPitcherID=111, savePitcherID=-1, PlayerOfGameID=203,
              vActualPitcherObj=109, hActualPitcherObj=209)
    _changes(con, 2, [
        (101, 8, 1, 0, 0), (102, 4, 2, 0, 0), (103, 3, 3, 0, 0), (113, 12, 4, 0, 0), (105, 6, 5, 0, 0),
        (106, 5, 6, 0, 0), (107, 9, 7, 0, 0), (151, 2, 8, 0, 0), (104, 7, 9, 0, 0), (109, 1, -99, 0, 0),
        (111, 1, 10, 51, 64),
        # The pinch hitter's DH row comes first by id; he still entered as a pinch hitter.
        (114, 12, 4, 48, 60), (114, 11, 4, 48, 60),
        (201, 8, 1, 0, 0), (202, 4, 2, 0, 0), (203, 3, 3, 0, 0), (204, 7, 4, 0, 0), (205, 6, 5, 0, 0),
        (211, 12, 6, 0, 0), (206, 5, 7, 0, 0), (207, 9, 8, 0, 0), (208, 2, 9, 0, 0), (209, 1, -99, 0, 0),
        (210, 1, 10, 54, 68), (202, 6, 2, 54, 68), (205, 4, 5, 54, 68)])
    for player in (102, 103, 113, 105, 106, 104, 151):
        _bat(con, 2, player, AB=4)
    _bat(con, 2, 101, AB=4, H=1)
    _bat(con, 2, 107, AB=4, H=1, vs_left={"AB": 2, "H": 1})
    _bat(con, 2, 114, AB=1, R=1, H=1, HR=1, RBI=1)
    _bat(con, 2, 109)       # DH-game pitchers: all-zero batting rows that are not batting lines
    _bat(con, 2, 111)
    for player in (201, 202, 205, 206, 207):
        _bat(con, 2, player, AB=4)
    _bat(con, 2, 203, AB=4, R=1, H=1, HR=1, RBI=1)
    _bat(con, 2, 204, AB=4, R=1, H=1, Doubles=1)
    _bat(con, 2, 211, AB=4, H=1, RBI=1, vs_left={"AB": 1, "H": 1, "RBI": 1})
    _bat(con, 2, 208, AB=3, H=1)
    _bat(con, 2, 209)
    _bat(con, 2, 210)
    _pit(con, 2, 111, blown_saves, OUTS=3, H=3, R=2, ER=2, HR=1, BF=5, L=1, BS=1)
    _pit(con, 2, 109, blown_saves, OUTS=24, H=1, BF=27, GS=1)
    _pit(con, 2, 210, blown_saves, OUTS=3, BF=3, W=1)
    _pit(con, 2, 209, blown_saves, OUTS=27, H=3, R=1, ER=1, HR=1, BF=31, GS=1)
    for player, pos in ((101, 8), (102, 4), (103, 3), (105, 6), (106, 5), (107, 9), (151, 2), (104, 7), (109, 1),
                        (111, 1), (201, 8), (202, 4), (202, 6), (203, 3), (204, 7), (205, 6), (205, 4), (206, 5),
                        (207, 9), (208, 2), (209, 1), (210, 1)):
        _field(con, 2, player, pos)

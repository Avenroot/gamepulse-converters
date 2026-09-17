"""Digital Diamond Baseball (DDB) adapter: a DDB project database -> intermediate games.

DDB keeps each project in one SQLite database. Every rule below was proven against two real
project databases - schema version 85 (a 1981 replay, 62 played games) and 88 (a 2001 replay,
213 played games) - and breaking any one of them silently corrupts a converted season:

- DailyBatStats and DailyPitStats hold two rows per player per game. VSLEFT=0 is the full game
  line; VSLEFT=1 is the versus-left-handers SUBSET of that same line. Read VSLEFT=0 only, and
  never add the two together.
- Schedule.Month counts from 0 (3 is April).
- Stat row ids are not the order players entered: DailyPitStats ids run alphabetically, so the
  lowest id is often a reliever. LineupChange is the game's entry log - one row each time a
  player takes a position, with the batting Spot and the game's total Outs and plate appearances
  (PA) at that moment. Starters enter at Outs=0 and PA=0; Outs // 3 is the half-inning of an entry.
- LineupChange.Pos is 1-9 for the fielding positions, 10 pinch runner, 11 pinch hitter, 12 DH.
  Spot 1-9 is a batting slot; a pitcher who doesn't bat (a DH game) has Spot -99 or 10.
- The schedule's own lineup columns (vb1..hb9) can name players who never played ("Manual"
  lineups). LineupChange and the stat rows record what actually happened.
- Players are matched through Player.RetroID: a traded player has one PlayerID per team.
- Linescores list every inning, writing 0 for a bottom half that was never played.
- DailyPitStats.PO is pickoffs, not putouts. DailyPitStats.BS exists from schema 88 on.
- A pitcher in a DH game still has an all-zero DailyBatStats row; it is not a batting line.
"""
from __future__ import annotations

import datetime
import pathlib
import sqlite3
from collections import defaultdict

from ..model import BattingLine, FieldingLine, Game, InningScore, PitchingLine, Skipped, Substitution

# The single place the full game line is chosen. VSLEFT=1 rows repeat part of the same line.
FULL_GAME_LINE = "VSLEFT = 0"

POSITIONS = {1: "P", 2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS", 7: "LF", 8: "CF", 9: "RF",
             10: "PR", 11: "PH", 12: "DH"}
PITCHER, PINCH_RUNNER, PINCH_HITTER = 1, 10, 11
SUB_TYPES = {PITCHER: "P", PINCH_RUNNER: "PR", PINCH_HITTER: "PH"}     # every other entry is DEF

# Intermediate field -> DDB column
BATTING_STATS = {
    "ab": "AB", "r": "R", "h": "H", "doubles": "Doubles", "triples": "Triples", "hr": "HR", "rbi": "RBI",
    "sb": "SB", "cs": "CS", "bb": "BB", "ibb": "IBB", "so": "SO", "hbp": "HBP", "sf": "SF", "sh": "SH",
    "gdp": "GIDP", "ab_risp": "AB_RISP", "h_risp": "H_RISP"}
PITCHING_STATS = {
    "outs": "OUTS", "h": "H", "r": "R", "er": "ER", "bb": "BB", "ibb": "IBB", "so": "SO", "hr": "HR",
    "hbp": "HBP", "wp": "WP", "bk": "Balk", "bfp": "BF", "pk": "PO"}
PITCHING_DECISIONS = {"win": "W", "loss": "L", "save": "SV", "hold": "Hold"}
FIELDING_STATS = {"po": "PO", "a": "A", "e": "E", "dp": "DP", "pb": "PB"}

REQUIRED_COLUMNS = {
    "Schedule": (
        "ScheduleID", "Year", "Month", "Day", "AwayTeamID", "HomeTeamID", "Played", "AwayTeamScore",
        "HomeTeamScore", "AwayHits", "HomeHits", "AwayErrors", "HomeErrors", "AwayLOB", "HomeLOB",
        "AwayLine", "HomeLine", "winningPitcherID", "losingPitcherID", "savePitcherID", "PlayerOfGameID"),
    "Team": ("TeamID", "TeamTag"),
    "Player": ("PlayerID", "RetroID"),
    "DailyBatStats": ("ScheduleLineID", "PlayerID", "TeamID", "VSLEFT") + tuple(BATTING_STATS.values()),
    "DailyPitStats": ("ScheduleLineID", "PlayerID", "TeamID", "VSLEFT")
                     + tuple(PITCHING_STATS.values()) + tuple(PITCHING_DECISIONS.values()),
    "DailyFielderStats": ("ScheduleLineID", "PlayerID", "TeamID", "POS") + tuple(FIELDING_STATS.values()),
    "LineupChange": ("LineupChangeID", "ScheduleLineID", "PlayerID", "Pos", "Spot", "Outs", "PA"),
}


class NotADdbDatabase(Exception):
    """The file is not a Digital Diamond Baseball project database this adapter can read."""


class _Problem(Exception):
    """This game cannot be converted faithfully; the message says why."""


def connect_read_only(path) -> sqlite3.Connection:
    """Open a database read-only: SQLite refuses every write made through this connection."""
    uri = pathlib.Path(path).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def schema_version(path) -> int | None:
    """DDB's own schema number (Version.vnum), or None if the database doesn't record one."""
    con = connect_read_only(path)
    try:
        row = con.execute("SELECT vnum FROM Version").fetchone()
        return int(row[0]) if row and row[0] is not None else None
    except sqlite3.DatabaseError:
        return None
    finally:
        con.close()


def read_games(path) -> list[Game | Skipped]:
    """Every played game in the database, in schedule order: a Game, or the reason it was skipped.
    Raises NotADdbDatabase if the file is not a DDB project database."""
    con = connect_read_only(path)
    try:
        con.row_factory = sqlite3.Row
        _check_schema(con)
        source = _Source(con)
    finally:
        con.close()
    return [source.game(row) for row in source.schedule if row["Played"] == 1]


def _check_schema(con: sqlite3.Connection) -> None:
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.DatabaseError as error:
        raise NotADdbDatabase(f"not a SQLite database ({error})") from None
    missing = []
    for table, columns in REQUIRED_COLUMNS.items():
        if table not in tables:
            missing.append(f"table {table}")
        else:
            present = _columns(con, table)
            missing += [f"{table}.{column}" for column in columns if column not in present]
    if missing:
        raise NotADdbDatabase("not a Digital Diamond Baseball project database this converter can read "
                              "(missing " + ", ".join(missing) + ")")


def _columns(con: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in con.execute(f"PRAGMA table_info({table})")}


class _Source:
    """The whole database, loaded once."""

    def __init__(self, con: sqlite3.Connection):
        self.teams = {r["TeamID"]: (r["TeamTag"] or "").strip()
                      for r in con.execute("SELECT TeamID, TeamTag FROM Team")}
        self.players = {r["PlayerID"]: (r["RetroID"] or "").strip()
                        for r in con.execute("SELECT PlayerID, RetroID FROM Player")}
        self.schedule = con.execute("SELECT * FROM Schedule ORDER BY ScheduleID").fetchall()
        self.game_numbers = _game_numbers(self.schedule)
        self.batting = _by_game(con, f"SELECT * FROM DailyBatStats WHERE {FULL_GAME_LINE}")
        self.pitching = _by_game(con, f"SELECT * FROM DailyPitStats WHERE {FULL_GAME_LINE}")
        self.fielding = _by_game(con, "SELECT * FROM DailyFielderStats")
        self.changes = _by_game(con, "SELECT * FROM LineupChange")
        self.has_blown_saves = "BS" in _columns(con, "DailyPitStats")

    def game(self, row: sqlite3.Row) -> Game | Skipped:
        ref = self._describe(row)
        try:
            return self._build(row, ref)
        except _Problem as problem:
            return Skipped(ref, str(problem))

    def _describe(self, row: sqlite3.Row) -> str:
        try:
            date = _game_date(row).isoformat()
        except _Problem:
            date = "invalid date"
        away, home = self.teams.get(row["AwayTeamID"]) or "?", self.teams.get(row["HomeTeamID"]) or "?"
        return f"ScheduleID {row['ScheduleID']} ({date} {away} at {home})"

    def _build(self, row: sqlite3.Row, ref: str) -> Game:
        schedule_id = row["ScheduleID"]
        game = Game(
            source_ref=ref, date=_game_date(row), game_number=self.game_numbers[schedule_id],
            home_team=self._team(row["HomeTeamID"]), away_team=self._team(row["AwayTeamID"]),
            home_score=_int(row["HomeTeamScore"]), away_score=_int(row["AwayTeamScore"]),
            home_hits=_int(row["HomeHits"]), away_hits=_int(row["AwayHits"]),
            home_errors=_int(row["HomeErrors"]), away_errors=_int(row["AwayErrors"]),
            home_lob=_int(row["HomeLOB"]), away_lob=_int(row["AwayLOB"]),
            winning_pitcher=self._optional_player(row["winningPitcherID"]),
            losing_pitcher=self._optional_player(row["losingPitcherID"]),
            save_pitcher=self._optional_player(row["savePitcherID"]),
            player_of_game=self._optional_player(row["PlayerOfGameID"]),
            inning_scores=_inning_scores(row))
        rows = _GameRows(*(rows.get(schedule_id, []) for rows in
                           (self.batting, self.pitching, self.fielding, self.changes)))
        team_of = self._team_of_players(row, rows)
        timed_substitutions = []
        for team_id in (row["AwayTeamID"], row["HomeTeamID"]):
            is_home = team_id == row["HomeTeamID"]
            changes = sorted((c for c in rows.changes if team_of[c["PlayerID"]] == team_id), key=_entry_order)
            lineup = self._lineup(team_id, changes)
            self._add_batting(game, team_id, rows.batting, lineup)
            self._add_pitching(game, team_id, rows.pitching, changes)
            self._add_fielding(game, team_id, rows.fielding)
            timed_substitutions += self._substitutions(game, lineup, is_home)
        game.substitutions = [sub for _, sub in sorted(timed_substitutions, key=lambda timed: timed[0])]
        return game

    def _team_of_players(self, row: sqlite3.Row, rows: _GameRows) -> dict:
        playing = (row["HomeTeamID"], row["AwayTeamID"])
        team_of = {}
        for stat in rows.batting + rows.pitching + rows.fielding:
            if stat["TeamID"] not in playing:
                raise _Problem(f"{self._who(stat['PlayerID'])} has a stat line for DDB team {stat['TeamID']}, "
                               "which is not playing")
            if team_of.setdefault(stat["PlayerID"], stat["TeamID"]) != stat["TeamID"]:
                raise _Problem(f"{self._who(stat['PlayerID'])} has stat lines for both teams")
        for change in rows.changes:
            if change["PlayerID"] not in team_of:
                raise _Problem(f"LineupChange names {self._who(change['PlayerID'])}, who has no stat line")
        return team_of

    def _lineup(self, team_id: int, changes: list) -> _Lineup:
        lineup = _Lineup(team=self._team(team_id))
        for change in changes:
            player = change["PlayerID"]
            entry = lineup.entries.setdefault(player, change)
            lineup.last_position[player] = self._position(change["Pos"])
            if _int(change["Spot"]) != _int(entry["Spot"]):
                raise _Problem(f"{self._who(player)} moves from batting slot {entry['Spot']} to {change['Spot']}")
        for player, entry in lineup.entries.items():
            if _batting_slot(entry):
                lineup.slots[_batting_slot(entry)].append(player)
        for slot in range(1, 10):
            starters = [p for p in lineup.slots[slot] if _is_starter(lineup.entries[p])]
            if len(starters) != 1:
                raise _Problem(f"{lineup.team} batting slot {slot} has {len(starters)} starters in LineupChange")
        return lineup

    def _add_batting(self, game: Game, team_id: int, stats: list, lineup: _Lineup) -> None:
        lines = _one_row_per_player(stats, team_id, "batting")
        for player, entry in lineup.entries.items():    # in the order the players entered
            slot = _batting_slot(entry)
            if slot is None:
                continue
            if player not in lines:
                raise _Problem(f"{self._who(player)} entered batting slot {slot} but has no batting line")
            game.batting.append(BattingLine(
                player_id=self._player(player), team=lineup.team, batting_order=slot,
                position=lineup.last_position[player], started=_is_starter(entry),
                **{field: _int(lines[player][column]) for field, column in BATTING_STATS.items()}))
        for player, stat in lines.items():
            entry = lineup.entries.get(player)
            # A pitcher in a DH game has no slot and an all-zero batting row; anything else is lost stats.
            if (entry is None or _batting_slot(entry) is None) and any(
                    _int(stat[column]) for column in BATTING_STATS.values()):
                raise _Problem(f"{self._who(player)} has batting stats but no batting slot")

    def _add_pitching(self, game: Game, team_id: int, stats: list, changes: list) -> None:
        mound = {}      # DDB PlayerID -> the change that first put him on the mound, in entry order
        for change in changes:
            if change["Pos"] == PITCHER:
                mound.setdefault(change["PlayerID"], change)
        moments = [_moment(change) for change in mound.values()]
        team = self._team(team_id)
        if len(set(moments)) != len(moments):
            raise _Problem(f"two {team} pitchers entered at the same moment, so their order is unknown")
        lines = _one_row_per_player(stats, team_id, "pitching")
        if set(lines) != set(mound):
            raise _Problem(f"{team} pitching lines and LineupChange disagree on who pitched")
        for order, player in enumerate(mound, 1):
            stat = lines[player]
            decisions = {field: _int(stat[column]) > 0 for field, column in PITCHING_DECISIONS.items()}
            game.pitching.append(PitchingLine(
                player_id=self._player(player), team=team, appearance_order=order,
                blown_save=self.has_blown_saves and _int(stat["BS"]) > 0,
                **{field: _int(stat[column]) for field, column in PITCHING_STATS.items()}, **decisions))

    def _add_fielding(self, game: Game, team_id: int, stats: list) -> None:
        for stat in stats:
            if stat["TeamID"] != team_id:
                continue
            if not 1 <= _int(stat["POS"]) <= 9:
                raise _Problem(f"{self._who(stat['PlayerID'])} has fielding position code {stat['POS']}")
            game.fielding.append(FieldingLine(
                player_id=self._player(stat["PlayerID"]), team=self._team(team_id),
                position=POSITIONS[_int(stat["POS"])],
                **{field: _int(stat[column]) for field, column in FIELDING_STATS.items()}))

    def _substitutions(self, game: Game, lineup: _Lineup, is_home: bool) -> list:
        """Each player who entered a batting slot after the first pitch replaced the slot's previous
        occupant - Game Pulse records pitching changes the same way, and only for a pitcher who bats.
        Returned with their entry order, for sorting both teams' substitutions together."""
        timed = []
        for slot, occupants in sorted(lineup.slots.items()):
            moments = [_moment(lineup.entries[p]) for p in occupants]
            if len(set(moments)) != len(moments):
                game.warnings.append(f"{lineup.team} batting slot {slot}: two players entered at the same moment, "
                                     "so the order is unknown; that slot's substitutions were left out")
                continue
            for previous, player in zip(occupants, occupants[1:]):
                entry = lineup.entries[player]
                sub_type = SUB_TYPES.get(entry["Pos"], "DEF")
                inning, is_top_half = _half_inning(_int(entry["Outs"]))
                batting = is_top_half != is_home        # the visitors bat in the top half
                if batting != (sub_type in ("PH", "PR")):
                    game.warnings.append(
                        f"{lineup.team} {sub_type} substitution of {self._player(player)} for "
                        f"{self._player(previous)} left out: it falls in a half-inning when {lineup.team} was "
                        f"{'batting' if batting else 'in the field'}")
                    continue
                timed.append((_entry_order(entry), Substitution(
                    team=lineup.team, sub_type=sub_type, original_player_id=self._player(previous),
                    new_player_id=self._player(player), batting_order=slot, inning=inning,
                    is_top_half=is_top_half, entered_position=lineup.last_position[player])))
        return timed

    def _team(self, team_id) -> str:
        tag = self.teams.get(team_id)
        if not tag:
            raise _Problem(f"DDB team {team_id} has no TeamTag")
        return tag

    def _player(self, player_id) -> str:
        retro_id = self.players.get(player_id)
        if not retro_id:
            raise _Problem(f"{self._who(player_id)} has no RetroID")
        return retro_id

    def _optional_player(self, player_id) -> str | None:
        if player_id is None or player_id == "" or _int(player_id) <= 0:
            return None
        return self._player(player_id)

    def _who(self, player_id) -> str:
        retro_id = self.players.get(player_id)
        return f"DDB player {player_id} ({retro_id})" if retro_id else f"DDB player {player_id}"

    @staticmethod
    def _position(code) -> str:
        position = POSITIONS.get(_int(code))
        if position is None:
            raise _Problem(f"LineupChange position code {code} is not one this converter knows")
        return position


class _GameRows:
    def __init__(self, batting: list, pitching: list, fielding: list, changes: list):
        self.batting, self.pitching, self.fielding, self.changes = batting, pitching, fielding, changes


class _Lineup:
    """One team's entries: how each player entered, the last position each played, and the
    players in each batting slot in the order they entered it."""

    def __init__(self, team: str):
        self.team = team
        self.entries = {}                   # DDB PlayerID -> first LineupChange row, in entry order
        self.last_position = {}             # DDB PlayerID -> last position played
        self.slots = defaultdict(list)      # batting slot 1-9 -> DDB PlayerIDs in entry order


def _by_game(con: sqlite3.Connection, query: str) -> dict[int, list]:
    rows = defaultdict(list)
    for row in con.execute(query + " ORDER BY ScheduleLineID, rowid"):
        rows[row["ScheduleLineID"]].append(row)
    return rows


def _game_numbers(schedule: list) -> dict[int, int]:
    """0 for a single game, 1 and 2 for a doubleheader. Counted over the whole schedule, played or
    not, so the first game of a doubleheader is game 1 even while the second is unplayed."""
    same_day = defaultdict(list)
    for row in schedule:    # in ScheduleID order
        key = (row["Year"], row["Month"], row["Day"], row["HomeTeamID"], row["AwayTeamID"])
        same_day[key].append(row["ScheduleID"])
    numbers = {}
    for schedule_ids in same_day.values():
        for index, schedule_id in enumerate(schedule_ids):
            numbers[schedule_id] = 0 if len(schedule_ids) == 1 else index + 1
    return numbers


def _game_date(row: sqlite3.Row) -> datetime.date:
    try:
        return datetime.date(_int(row["Year"]), _int(row["Month"]) + 1, _int(row["Day"]))    # Month counts from 0
    except ValueError:
        raise _Problem(f"schedule date {row['Year']}/{row['Month']}/{row['Day']} is not a valid date") from None


def _inning_scores(row: sqlite3.Row) -> list[InningScore]:
    away, home = _linescore(row["AwayLine"], "away"), _linescore(row["HomeLine"], "home")
    if len(away) != len(home):
        raise _Problem(f"the away linescore has {len(away)} innings but the home linescore has {len(home)}")
    # The home team doesn't bat in the last inning when it already leads; DDB still writes a 0 there.
    home_batted_last = sum(home[:-1]) <= sum(away)
    if not home_batted_last and home[-1] != 0:
        raise _Problem("the home linescore has runs in a bottom half that was never played")
    scores = []
    for inning, (away_runs, home_runs) in enumerate(zip(away, home), 1):
        scores.append(InningScore(inning, True, away_runs))
        if inning < len(home) or home_batted_last:
            scores.append(InningScore(inning, False, home_runs))
    return scores


def _linescore(text, side: str) -> list[int]:
    try:
        return [int(runs) for runs in (text or "").split(",")]
    except ValueError:
        raise _Problem(f"the {side} linescore {text!r} is not a list of runs per inning") from None


def _one_row_per_player(stats: list, team_id: int, kind: str) -> dict:
    by_player = {}
    for stat in stats:
        if stat["TeamID"] == team_id:
            if stat["PlayerID"] in by_player:
                raise _Problem(f"DDB player {stat['PlayerID']} has two full-game {kind} lines")
            by_player[stat["PlayerID"]] = stat
    return by_player


def _entry_order(change: sqlite3.Row) -> tuple:
    # A pinch hitter or runner who takes a position at the same moment entered as the pinch hitter or runner.
    return _moment(change) + (0 if change["Pos"] in (PINCH_RUNNER, PINCH_HITTER) else 1, change["LineupChangeID"])


def _moment(change: sqlite3.Row) -> tuple:
    return _int(change["Outs"]), _int(change["PA"])


def _is_starter(entry: sqlite3.Row) -> bool:
    return _moment(entry) == (0, 0)


def _batting_slot(entry: sqlite3.Row) -> int | None:
    spot = _int(entry["Spot"])
    return spot if 1 <= spot <= 9 else None


def _half_inning(outs: int) -> tuple[int, bool]:
    """(inning, is_top_half) of the half-inning being played once the game has `outs` outs."""
    half = outs // 3
    return half // 2 + 1, half % 2 == 0


def _int(value) -> int:
    if isinstance(value, bool):
        raise _Problem(f"expected a whole number, found {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    raise _Problem(f"expected a whole number, found {value!r}")

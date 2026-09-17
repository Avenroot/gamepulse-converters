"""An independent check of Game Pulse single-game CSV files.

Shares no code with the emitter on purpose. read() parses a file the way Game Pulse's
GameCsvReader does, and check_text() tests it against the rules of the "Single-Game CSV Import
Format" page, transcribed here separately - so a mistake in the emitter can't hide behind the
same mistake in its own check.
"""
from __future__ import annotations

import datetime
import re
from collections import Counter

# The columns the format page documents for each section.
KNOWN_COLUMNS = {
    "GAMES": {
        "game_id", "project_id", "game_date", "home_team", "away_team", "home_score", "away_score",
        "completed", "home_hits", "home_errors", "away_hits", "away_errors", "winning_pitcher_id",
        "losing_pitcher_id", "save_pitcher_id", "player_of_game_id", "game_number", "ballpark", "game_type",
        "home_starter_id", "away_starter_id", "home_starter_name", "away_starter_name", "home_lob", "away_lob",
        "home_risp_lob", "away_risp_lob", "schedule_source", "game_date_sort", "completion_method",
        "home_ai_manager_name", "away_ai_manager_name", "series_id", "series_game_number"},
    "GAME_INNING_SCORES": {"game_id", "inning", "is_top_half", "runs", "hits", "errors"},
    "GAME_BATTING": {
        "game_id", "project_id", "player_id", "team_id", "game_date", "batting_order", "fielding_position",
        "ab", "r", "h", "2b", "3b", "hr", "rbi", "sb", "cs", "bb", "so", "hbp", "sf", "sh", "ibb",
        "ab_risp", "h_risp", "gdp", "gs"},
    "GAME_PITCHING": {
        "game_id", "project_id", "player_id", "team_id", "game_date", "appearance_order", "ip_outs",
        "h", "r", "er", "bb", "so", "hr", "w", "l", "sv", "bs", "hld", "ibb", "wp", "hbp", "bk", "bfp",
        "gf", "gs", "cg", "sh", "sf", "ir", "irs", "pk", "gdp"},
    "GAME_FIELDING": {
        "game_id", "project_id", "player_id", "team_id", "position", "game_date", "po", "a", "e", "dp", "pb",
        "tc", "fpct"},
    "GAME_SUBSTITUTIONS": {
        "game_id", "sequence", "team_id", "batting_order_slot", "sub_type", "original_player_id",
        "new_player_id", "inning", "is_top_half", "entered_position", "play_sequence", "is_ai"},
}
# Columns a converted file must carry for Game Pulse to record the game fully.
REQUIRED_COLUMNS = {
    "GAMES": {"game_id", "project_id", "home_team", "away_team", "home_score", "away_score", "home_hits",
              "away_hits", "home_errors", "away_errors"},
    "GAME_INNING_SCORES": {"game_id", "inning", "is_top_half", "runs"},
    "GAME_BATTING": {"game_id", "project_id", "player_id", "team_id", "game_date", "batting_order",
                     "fielding_position", "ab", "r", "h", "gs"},
    "GAME_PITCHING": {"game_id", "project_id", "player_id", "team_id", "game_date", "appearance_order",
                      "ip_outs", "h", "r", "er", "w", "l", "sv", "gs"},
    "GAME_FIELDING": {"game_id", "project_id", "player_id", "team_id", "game_date", "position", "po", "a", "e"},
    "GAME_SUBSTITUTIONS": {"game_id", "sequence", "team_id", "batting_order_slot", "sub_type",
                           "original_player_id", "new_player_id", "inning", "is_top_half", "entered_position"},
}
TEXT_COLUMNS = {
    "game_id", "project_id", "game_date", "home_team", "away_team", "team_id", "player_id", "winning_pitcher_id",
    "losing_pitcher_id", "save_pitcher_id", "player_of_game_id", "game_type", "fielding_position", "position",
    "sub_type", "original_player_id", "new_player_id", "entered_position", "ballpark", "home_starter_id",
    "away_starter_id", "home_starter_name", "away_starter_name", "schedule_source", "completion_method",
    "home_ai_manager_name", "away_ai_manager_name", "series_id", "fpct"}
YES_NO_COLUMNS = {"is_top_half", "is_ai", "gs", "w", "l", "sv", "bs", "hld", "gf", "cg", "completed"}
FIELD_POSITIONS = {"P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"}
BATTING_POSITIONS = FIELD_POSITIONS | {"DH", "PH", "PR"}
WHOLE_NUMBER = re.compile(r"-?[0-9]+")


def read(text: str) -> tuple[dict, dict, list[str]]:
    """(manifest, sections, problems), reading the way GameCsvReader does. Each section is
    {"columns": [...], "rows": [(line_number, [cells])]}."""
    manifest, sections, problems = {}, {}, []
    name, columns, rows, in_manifest = None, None, [], True
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            key, equals, value = stripped[1:].strip().partition("=")
            if in_manifest and equals and key.strip():
                manifest[key.strip()] = value.strip()
            continue
        if not stripped:
            if name is not None:
                _finish(sections, problems, name, columns, rows)
                name = None
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_manifest = False
            if name is not None:
                _finish(sections, problems, name, columns, rows)
            name, columns, rows = stripped[1:-1], None, []
            continue
        if name is None:
            problems.append(f"line {number}: data outside any section (Game Pulse rejects the file): {line!r}")
            continue
        cells = parse_row(line)
        if columns is None:
            columns = cells
        else:
            rows.append((number, cells))
    if name is not None:
        _finish(sections, problems, name, columns, rows)
    return manifest, sections, problems


def parse_row(line: str) -> list[str]:
    cells, current, quoted, i = [], "", False, 0
    while i < len(line):
        c = line[i]
        if quoted:
            if c == '"' and line[i + 1:i + 2] == '"':
                current, i = current + '"', i + 2
                continue
            if c == '"':
                quoted = False
            else:
                current += c
        elif c == ",":
            cells.append(current)
            current = ""
        elif c == '"' and current == "":
            quoted = True
        else:
            current += c
        i += 1
    cells.append(current)
    return cells


def _finish(sections: dict, problems: list, name: str, columns, rows) -> None:
    if name in sections:
        problems.append(f"[{name}] appears twice; Game Pulse keeps only the second")
    sections[name] = {"columns": columns or [], "rows": rows}


def records(sections: dict, name: str) -> list[dict]:
    section = sections.get(name, {"columns": [], "rows": []})
    return [dict(zip(section["columns"], cells)) for _, cells in section["rows"]]


def check_text(text: str) -> list[str]:
    """Every format rule the file breaks; an empty list for a good file."""
    manifest, sections, problems = read(text)
    problems += _check_manifest(manifest)
    for name in ("GAMES", "GAME_BATTING", "GAME_PITCHING"):
        if name not in sections:
            problems.append(f"[{name}] is missing")
        elif not sections[name]["rows"]:
            problems.append(f"[{name}] has no data rows")
    for name, section in sections.items():
        problems += _check_section_cells(name, section)
    if problems:
        return problems     # the checks below read cells by column name
    teams = {manifest["home_team_id"], manifest["away_team_id"]}
    games = records(sections, "GAMES")
    if len(games) != 1:
        return problems + [f"[GAMES] has {len(games)} data rows; Game Pulse reads only the first"]
    game = games[0]
    for key, column in (("game_id", "game_id"), ("project_id", "project_id"),
                        ("home_team_id", "home_team"), ("away_team_id", "away_team")):
        if game[column] != manifest[key]:
            problems.append(f"[GAMES] {column} {game[column]!r} does not match the manifest {key} {manifest[key]!r}")
    for name in ("GAME_BATTING", "GAME_PITCHING", "GAME_FIELDING"):
        for row in records(sections, name):
            for key in ("game_id", "project_id", "game_date"):
                if row[key] != manifest[key]:
                    problems.append(f"[{name}] {key} {row[key]!r} does not match the manifest")
            if row["team_id"] not in teams:
                problems.append(f"[{name}] team_id {row['team_id']!r} is neither manifest team")
            if not row["player_id"]:
                problems.append(f"[{name}] has a blank player_id")
    problems += _check_innings(records(sections, "GAME_INNING_SCORES"), manifest)
    problems += _check_batting(records(sections, "GAME_BATTING"))
    problems += _check_pitching(records(sections, "GAME_PITCHING"))
    problems += _check_fielding(records(sections, "GAME_FIELDING"))
    problems += _check_substitutions(records(sections, "GAME_SUBSTITUTIONS"), manifest, teams)
    problems += _check_totals(game, sections)
    return problems


def _check_manifest(manifest: dict) -> list[str]:
    problems = []
    if manifest.get("version") != "1":
        problems.append(f"manifest version is {manifest.get('version')!r}, not '1'")
    for key in ("project_id", "game_id", "home_team_id", "away_team_id"):
        if not manifest.get(key):
            problems.append(f"manifest {key} is missing or blank")
    date = manifest.get("game_date", "")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
            raise ValueError
        datetime.date.fromisoformat(date)
    except ValueError:
        problems.append(f"manifest game_date {date!r} is not a YYYY-MM-DD date")
    if manifest.get("game_number") not in ("0", "1", "2"):
        problems.append(f"manifest game_number {manifest.get('game_number')!r} is not 0, 1 or 2")
    if manifest.get("home_team_id") and manifest.get("home_team_id") == manifest.get("away_team_id"):
        problems.append("manifest home_team_id and away_team_id are the same")
    return problems


def _check_section_cells(name: str, section: dict) -> list[str]:
    if name not in KNOWN_COLUMNS:
        return [f"[{name}] is not a section a converted file should carry"]
    columns, problems = section["columns"], []
    for column in columns:
        if column != column.strip():
            problems.append(f"[{name}] header {column!r} has spaces; Game Pulse treats it as a different column")
        elif column not in KNOWN_COLUMNS[name]:
            problems.append(f"[{name}] header {column!r} is not a column of this section")
    problems += [f"[{name}] header {c!r} appears twice" for c, n in Counter(columns).items() if n > 1]
    problems += [f"[{name}] is missing column {c!r}" for c in sorted(REQUIRED_COLUMNS[name] - set(columns))]
    for number, cells in section["rows"]:
        if len(cells) != len(columns):
            problems.append(f"line {number}: [{name}] row has {len(cells)} cells for {len(columns)} columns")
            continue
        for column, cell in zip(columns, cells):
            if column in YES_NO_COLUMNS:
                if cell not in ("0", "1"):
                    problems.append(f"line {number}: [{name}] {column} is {cell!r}, not 1 or 0")
            elif column in TEXT_COLUMNS:
                if cell != cell.strip():
                    problems.append(f"line {number}: [{name}] {column} {cell!r} has spaces around it")
            elif not WHOLE_NUMBER.fullmatch(cell):
                problems.append(f"line {number}: [{name}] {column} is {cell!r}, not a whole number")
    return problems


def _check_innings(rows: list[dict], manifest: dict) -> list[str]:
    problems = [f"[GAME_INNING_SCORES] game_id {r['game_id']!r} does not match the manifest"
                for r in rows if r["game_id"] != manifest["game_id"]]
    keys = [(int(r["inning"]), r["is_top_half"]) for r in rows]
    problems += [f"[GAME_INNING_SCORES] half-inning {k} appears twice" for k, n in Counter(keys).items() if n > 1]
    tops = sorted(inning for inning, top in keys if top == "1")
    bottoms = sorted(inning for inning, top in keys if top == "0")
    if tops != list(range(1, len(tops) + 1)) or bottoms != list(range(1, len(bottoms) + 1)) \
            or len(bottoms) not in (len(tops), len(tops) - 1) or not tops:
        problems.append(f"[GAME_INNING_SCORES] top halves {tops} and bottom halves {bottoms} are not a game")
    return problems


def _check_batting(rows: list[dict]) -> list[str]:
    problems = []
    for r in rows:
        if not 1 <= int(r["batting_order"]) <= 9:
            problems.append(f"[GAME_BATTING] {r['player_id']} batting_order {r['batting_order']} is outside 1-9")
        if r["fielding_position"] not in BATTING_POSITIONS:
            problems.append(f"[GAME_BATTING] {r['player_id']} fielding_position {r['fielding_position']!r}")
    keys = Counter((r["team_id"], r["player_id"]) for r in rows)
    problems += [f"[GAME_BATTING] {k} appears twice" for k, n in keys.items() if n > 1]
    for team in {r["team_id"] for r in rows}:
        starts = Counter(int(r["batting_order"]) for r in rows if r["team_id"] == team and r["gs"] == "1")
        if sorted(starts.items()) != [(slot, 1) for slot in range(1, 10)]:
            problems.append(f"[GAME_BATTING] {team} starters by slot {sorted(starts.items())} are not one per slot")
    return problems


def _check_pitching(rows: list[dict]) -> list[str]:
    problems = []
    keys = Counter((r["team_id"], r["player_id"]) for r in rows)
    problems += [f"[GAME_PITCHING] {k} appears twice" for k, n in keys.items() if n > 1]
    for team in {r["team_id"] for r in rows}:
        mine = sorted((r for r in rows if r["team_id"] == team), key=lambda r: int(r["appearance_order"]))
        if [int(r["appearance_order"]) for r in mine] != list(range(1, len(mine) + 1)):
            problems.append(f"[GAME_PITCHING] {team} appearance_order does not restart at 1 and count up")
        if [r["gs"] for r in mine] != ["1"] + ["0"] * (len(mine) - 1):
            problems.append(f"[GAME_PITCHING] {team} gs is not 1 for appearance_order 1 only")
        if [r["cg"] for r in mine] != (["1"] if len(mine) == 1 else ["0"] * len(mine)):
            problems.append(f"[GAME_PITCHING] {team} cg is not 1 exactly when one pitcher was used")
        if [r["gf"] for r in mine] != (["0"] if len(mine) == 1 else ["0"] * (len(mine) - 1) + ["1"]):
            problems.append(f"[GAME_PITCHING] {team} gf is not 1 for the last relief pitcher only")
    return problems


def _check_fielding(rows: list[dict]) -> list[str]:
    problems = [f"[GAME_FIELDING] {r['player_id']} position {r['position']!r}"
                for r in rows if r["position"] not in FIELD_POSITIONS]
    keys = Counter((r["team_id"], r["player_id"], r["position"]) for r in rows)
    return problems + [f"[GAME_FIELDING] {k} appears twice" for k, n in keys.items() if n > 1]


def _check_substitutions(rows: list[dict], manifest: dict, teams: set) -> list[str]:
    problems = []
    if [r["sequence"] for r in rows] != [str(n) for n in range(len(rows))]:
        problems.append("[GAME_SUBSTITUTIONS] sequence does not run 0, 1, 2... in file order")
    for r in rows:
        where = f"[GAME_SUBSTITUTIONS] sequence {r['sequence']}"
        if r["game_id"] != manifest["game_id"]:
            problems.append(f"{where} game_id does not match the manifest")
        if r["team_id"] not in teams:
            problems.append(f"{where} team_id {r['team_id']!r} is neither manifest team")
        if not -1 <= int(r["batting_order_slot"]) <= 8:
            problems.append(f"{where} batting_order_slot {r['batting_order_slot']} is outside -1..8 (counts from 0)")
        if r["sub_type"] not in ("PH", "PR", "DEF", "P"):
            problems.append(f"{where} sub_type {r['sub_type']!r}")
        if not r["original_player_id"] or not r["new_player_id"]:
            problems.append(f"{where} has a blank player id")
        if r["entered_position"] not in BATTING_POSITIONS:
            problems.append(f"{where} entered_position {r['entered_position']!r}")
    return problems


def _check_totals(game: dict, sections: dict) -> list[str]:
    problems = []
    batting, pitching = records(sections, "GAME_BATTING"), records(sections, "GAME_PITCHING")
    for side, other in (("home", "away"), ("away", "home")):
        team, opponent = game[f"{side}_team"], game[f"{other}_team"]
        for label, total, expected in (
                ("batting r", sum(int(r["r"]) for r in batting if r["team_id"] == team), game[f"{side}_score"]),
                ("batting h", sum(int(r["h"]) for r in batting if r["team_id"] == team), game[f"{side}_hits"]),
                ("opposing pitching r", sum(int(r["r"]) for r in pitching if r["team_id"] == opponent),
                 game[f"{side}_score"])):
            if total != int(expected):
                problems.append(f"{team} {label} totals {total}, but [GAMES] says {expected}")
    for column, flag in (("winning_pitcher_id", "w"), ("losing_pitcher_id", "l"), ("save_pitcher_id", "sv")):
        flagged = sorted(r["player_id"] for r in pitching if r[flag] == "1")
        if flagged != ([game[column]] if game[column] else []):
            problems.append(f"[GAMES] {column} {game[column]!r} disagrees with [GAME_PITCHING] {flag}: {flagged}")
    return problems

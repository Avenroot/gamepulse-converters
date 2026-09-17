"""Intermediate games -> Game Pulse single-game CSV files. The only code that writes them.

The format is Game Pulse's "Single-Game CSV Import Format" developer reference (in the Game
Pulse repository: Godot/docs/user_guides/game_csv_import_format.md). Every rule a file can break
without Game Pulse noticing is enforced here, so an adapter never has to know them:

- A converted file carries no Game Pulse ids. The importer finds the scheduled game from the
  manifest's game_date, game_number, home_team_id and away_team_id. project_id and game_id are
  placeholders, and they must match between the manifest and the [GAMES] row.
- Number cells are whole numbers, never blank. Yes/no cells are 1 or 0: Game Pulse reads "True"
  as 0, which lands both halves of every inning on one line-score row.
- No spaces after commas. A header cell " project_id" names a different column.
- A blank line ends a section: one between sections, none inside a section.
- batting_order counts slots from 1; [GAME_SUBSTITUTIONS] batting_order_slot counts from 0.
- appearance_order restarts at 1 for each team, and Game Pulse rests appearance_order 1 as the
  starter, so gs, gf and cg are derived from it here rather than taken from the adapter.
"""
from __future__ import annotations

import pathlib
import re

from .model import Game, check_game

FORMAT_VERSION = 1
PROJECT_ID = "gamepulse_convert"

GAMES_COLUMNS = (
    "game_id", "project_id", "game_date", "game_number", "home_team", "away_team",
    "home_score", "away_score", "home_hits", "home_errors", "away_hits", "away_errors",
    "winning_pitcher_id", "losing_pitcher_id", "save_pitcher_id", "player_of_game_id", "game_type",
    "home_lob", "away_lob", "home_risp_lob", "away_risp_lob")
INNING_COLUMNS = ("game_id", "inning", "is_top_half", "runs", "hits", "errors")
BATTING_COLUMNS = (
    "game_id", "project_id", "player_id", "team_id", "game_date", "batting_order", "fielding_position",
    "ab", "r", "h", "2b", "3b", "hr", "rbi", "sb", "cs", "bb", "so", "hbp", "sf", "sh", "ibb",
    "ab_risp", "h_risp", "gdp", "gs")
PITCHING_COLUMNS = (
    "game_id", "project_id", "player_id", "team_id", "game_date", "appearance_order", "ip_outs",
    "h", "r", "er", "bb", "so", "hr", "w", "l", "sv", "bs", "hld", "ibb", "wp", "hbp", "bk", "bfp",
    "gf", "gs", "cg", "sh", "sf", "ir", "irs", "pk", "gdp")
FIELDING_COLUMNS = (
    "game_id", "project_id", "player_id", "team_id", "position", "game_date", "po", "a", "e", "dp", "pb")
SUBSTITUTION_COLUMNS = (
    "game_id", "sequence", "team_id", "batting_order_slot", "sub_type", "original_player_id",
    "new_player_id", "inning", "is_top_half", "entered_position", "play_sequence", "is_ai")


class GameRejected(Exception):
    """The game is not a consistent box score, so no file is written for it."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def write_game(game: Game, out_dir, team_map: dict[str, str] | None = None) -> pathlib.Path:
    """Write `game` into `out_dir` and return the file's path. Raises GameRejected."""
    text = format_game(game, team_map)
    path = pathlib.Path(out_dir) / (file_stem(game, team_map) + ".csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


def file_stem(game: Game, team_map: dict[str, str] | None = None) -> str:
    team = _team_namer(team_map)
    stem = f"{game.date.isoformat()}_{team(game.away_team)}_at_{team(game.home_team)}_{game.game_number}"
    return re.sub(r"[^A-Za-z0-9_-]", "_", stem)


def format_game(game: Game, team_map: dict[str, str] | None = None) -> str:
    """The Game Pulse CSV text for `game`. `team_map` rewrites team abbreviations, for a sim whose
    abbreviations differ from the Game Pulse project's. Raises GameRejected."""
    team = _team_namer(team_map)
    problems = check_game(game)
    if not problems and team(game.home_team) == team(game.away_team):
        problems = [f"the team map writes both teams as {team(game.home_team)!r}"]
    if problems:
        raise GameRejected(problems)
    game_id = f"{PROJECT_ID}_{file_stem(game, team_map)}"
    manifest = (
        ("version", FORMAT_VERSION), ("project_id", PROJECT_ID), ("game_id", game_id),
        ("game_date", game.date.isoformat()), ("game_number", game.game_number),
        ("home_team_id", team(game.home_team)), ("away_team_id", team(game.away_team)),
        ("is_template", "true"), ("has_dice_log", "false"))
    lines = [f"# GAME_PULSE_GAME_EXPORT v{FORMAT_VERSION}"]
    lines += [f"# {key}={_manifest_value(value)}" for key, value in manifest]
    ids = {"game_id": _text(game_id), "project_id": _text(PROJECT_ID), "game_date": game.date.isoformat()}
    sections = (
        ("GAMES", GAMES_COLUMNS, [_games_row(game, ids, team)]),
        ("GAME_INNING_SCORES", INNING_COLUMNS, _inning_rows(game, ids)),
        ("GAME_BATTING", BATTING_COLUMNS, _batting_rows(game, ids, team)),
        ("GAME_PITCHING", PITCHING_COLUMNS, _pitching_rows(game, ids, team)),
        ("GAME_FIELDING", FIELDING_COLUMNS, _fielding_rows(game, ids, team)),
        ("GAME_SUBSTITUTIONS", SUBSTITUTION_COLUMNS, _substitution_rows(game, ids, team)))
    for name, columns, rows in sections:
        lines += ["", f"[{name}]", ",".join(columns)]
        for row in rows:
            if tuple(row) != columns:
                raise AssertionError(f"[{name}] row columns {tuple(row)} do not match the header")
            lines.append(",".join(row.values()))
    return "\n".join(lines) + "\n"


def _games_row(game: Game, ids: dict[str, str], team) -> dict[str, str]:
    return {
        "game_id": ids["game_id"], "project_id": ids["project_id"], "game_date": ids["game_date"],
        "game_number": _number(game.game_number),
        "home_team": _text(team(game.home_team)), "away_team": _text(team(game.away_team)),
        "home_score": _number(game.home_score), "away_score": _number(game.away_score),
        "home_hits": _number(game.home_hits), "home_errors": _number(game.home_errors),
        "away_hits": _number(game.away_hits), "away_errors": _number(game.away_errors),
        "winning_pitcher_id": _text(game.winning_pitcher), "losing_pitcher_id": _text(game.losing_pitcher),
        "save_pitcher_id": _text(game.save_pitcher), "player_of_game_id": _text(game.player_of_game),
        "game_type": "",    # blank keeps the scheduled game's type
        "home_lob": _number(game.home_lob), "away_lob": _number(game.away_lob),
        "home_risp_lob": _number(game.home_risp_lob), "away_risp_lob": _number(game.away_risp_lob),
    }


def _inning_rows(game: Game, ids: dict[str, str]) -> list[dict[str, str]]:
    ordered = sorted(game.inning_scores, key=lambda s: (s.inning, not s.is_top_half))
    return [{"game_id": ids["game_id"], "inning": _number(s.inning), "is_top_half": _flag(s.is_top_half),
             "runs": _number(s.runs), "hits": _number(s.hits), "errors": _number(s.errors)} for s in ordered]


def _batting_rows(game: Game, ids: dict[str, str], team) -> list[dict[str, str]]:
    ordered = sorted(game.batting, key=lambda b: (b.team == game.home_team, b.batting_order, not b.started))
    return [{
        **_player_cells(b, ids, team),
        "batting_order": _number(b.batting_order), "fielding_position": _text(b.position),
        "ab": _number(b.ab), "r": _number(b.r), "h": _number(b.h), "2b": _number(b.doubles),
        "3b": _number(b.triples), "hr": _number(b.hr), "rbi": _number(b.rbi), "sb": _number(b.sb),
        "cs": _number(b.cs), "bb": _number(b.bb), "so": _number(b.so), "hbp": _number(b.hbp),
        "sf": _number(b.sf), "sh": _number(b.sh), "ibb": _number(b.ibb), "ab_risp": _number(b.ab_risp),
        "h_risp": _number(b.h_risp), "gdp": _number(b.gdp), "gs": _flag(b.started),
    } for b in ordered]


def _pitching_rows(game: Game, ids: dict[str, str], team) -> list[dict[str, str]]:
    ordered = sorted(game.pitching, key=lambda p: (p.team == game.home_team, p.appearance_order))
    used = {t: sum(1 for p in game.pitching if p.team == t) for t in (game.home_team, game.away_team)}
    return [{
        **_player_cells(p, ids, team),
        "appearance_order": _number(p.appearance_order), "ip_outs": _number(p.outs),
        "h": _number(p.h), "r": _number(p.r), "er": _number(p.er), "bb": _number(p.bb), "so": _number(p.so),
        "hr": _number(p.hr), "w": _flag(p.win), "l": _flag(p.loss), "sv": _flag(p.save),
        "bs": _flag(p.blown_save), "hld": _flag(p.hold), "ibb": _number(p.ibb), "wp": _number(p.wp),
        "hbp": _number(p.hbp), "bk": _number(p.bk), "bfp": _number(p.bfp),
        "gf": _flag(used[p.team] > 1 and p.appearance_order == used[p.team]),
        "gs": _flag(p.appearance_order == 1),
        "cg": _flag(used[p.team] == 1),
        "sh": _number(p.sh), "sf": _number(p.sf), "ir": _number(p.ir), "irs": _number(p.irs),
        "pk": _number(p.pk), "gdp": _number(p.gdp),
    } for p in ordered]


def _fielding_rows(game: Game, ids: dict[str, str], team) -> list[dict[str, str]]:
    ordered = sorted(game.fielding, key=lambda f: f.team == game.home_team)
    return [{
        "game_id": ids["game_id"], "project_id": ids["project_id"], "player_id": _text(f.player_id),
        "team_id": _text(team(f.team)), "position": _text(f.position), "game_date": ids["game_date"],
        "po": _number(f.po), "a": _number(f.a), "e": _number(f.e), "dp": _number(f.dp), "pb": _number(f.pb),
    } for f in ordered]


def _substitution_rows(game: Game, ids: dict[str, str], team) -> list[dict[str, str]]:
    return [{
        "game_id": ids["game_id"], "sequence": _number(sequence), "team_id": _text(team(s.team)),
        "batting_order_slot": _number(-1 if s.batting_order is None else s.batting_order - 1),
        "sub_type": _text(s.sub_type), "original_player_id": _text(s.original_player_id),
        "new_player_id": _text(s.new_player_id), "inning": _number(s.inning),
        "is_top_half": _flag(s.is_top_half), "entered_position": _text(s.entered_position),
        "play_sequence": _number(-1),   # place among the half-inning's plays; needs play-by-play
        "is_ai": _flag(False),
    } for sequence, s in enumerate(game.substitutions)]


def _player_cells(line, ids: dict[str, str], team) -> dict[str, str]:
    return {"game_id": ids["game_id"], "project_id": ids["project_id"], "player_id": _text(line.player_id),
            "team_id": _text(team(line.team)), "game_date": ids["game_date"]}


def _number(value) -> str:
    # bool is a subclass of int in Python: True would be written "True" and read by Game Pulse as 0.
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"expected a whole number, got {value!r}")
    return str(value)


def _flag(value) -> str:
    if not isinstance(value, bool):
        raise TypeError(f"expected True or False, got {value!r}")
    return "1" if value else "0"


def _text(value) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError(f"expected text, got {value!r}")
    if "\n" in value or "\r" in value:
        raise ValueError(f"a CSV value cannot contain a line break: {value!r}")
    if "," in value or '"' in value:
        return '"' + value.replace('"', '""') + '"'
    return value


def _manifest_value(value) -> str:
    text = str(value)
    if "\n" in text or "\r" in text:
        raise ValueError(f"a manifest value cannot contain a line break: {text!r}")
    return text


def _team_namer(team_map: dict[str, str] | None):
    mapping = dict(team_map or {})
    return lambda team: mapping.get(team, team)

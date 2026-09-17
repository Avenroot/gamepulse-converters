"""The neutral intermediate shape: what every adapter produces and the emitter consumes.

Nothing here knows about any particular sim or about the Game Pulse file format. Players are
Retrosheet ids, teams are abbreviations, pitching is counted in outs, yes/no values are bools,
and batting slots count from 1. The emitter turns this into Game Pulse's conventions.

check_game() holds the rules every correctly kept box score obeys, whatever sim it came from.
The emitter refuses to write a game that breaks one, because Game Pulse imports such a file
"successfully" and the season's statistics are silently wrong from then on.
"""
from __future__ import annotations

import datetime
from collections import Counter
from dataclasses import dataclass, field

FIELDING_POSITIONS = ("P", "C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")
BATTING_POSITIONS = FIELDING_POSITIONS + ("DH", "PH", "PR")
SUB_TYPES = ("PH", "PR", "DEF", "P")


@dataclass
class BattingLine:
    player_id: str
    team: str
    batting_order: int      # lineup slot 1-9; a substitute takes the slot of the player replaced
    position: str           # last position played; PH or PR for a substitute who never fielded
    started: bool
    ab: int = 0
    r: int = 0
    h: int = 0
    doubles: int = 0
    triples: int = 0
    hr: int = 0
    rbi: int = 0
    sb: int = 0
    cs: int = 0
    bb: int = 0             # includes intentional walks
    ibb: int = 0
    so: int = 0
    hbp: int = 0
    sf: int = 0
    sh: int = 0
    gdp: int = 0
    ab_risp: int = 0
    h_risp: int = 0


@dataclass
class PitchingLine:
    """One pitcher's line. The emitter derives starts, finishes and complete games from
    appearance_order, so those can never disagree with the order."""
    player_id: str
    team: str
    appearance_order: int   # 1 is the starting pitcher; counts from 1 separately for each team
    outs: int               # outs recorded, never innings-pitched notation such as 6.1
    h: int = 0
    r: int = 0
    er: int = 0
    bb: int = 0             # includes intentional walks
    ibb: int = 0
    so: int = 0
    hr: int = 0
    hbp: int = 0
    wp: int = 0
    bk: int = 0
    bfp: int = 0            # batters faced
    pk: int = 0             # pickoffs
    sh: int = 0
    sf: int = 0
    gdp: int = 0
    ir: int = 0             # inherited runners
    irs: int = 0            # inherited runners who scored
    win: bool = False
    loss: bool = False
    save: bool = False
    blown_save: bool = False
    hold: bool = False


@dataclass
class FieldingLine:
    player_id: str
    team: str
    position: str           # one of FIELDING_POSITIONS; one line per player per position played
    po: int = 0
    a: int = 0
    e: int = 0
    dp: int = 0
    pb: int = 0


@dataclass
class InningScore:
    """One half-inning that was actually played."""
    inning: int
    is_top_half: bool
    runs: int
    hits: int = 0
    errors: int = 0


@dataclass
class Substitution:
    team: str
    sub_type: str                   # PH, PR, DEF or P
    original_player_id: str         # the player leaving
    new_player_id: str              # the player entering
    batting_order: int | None       # the 1-9 slot taken, or None when no batting slot is involved
    inning: int
    is_top_half: bool
    entered_position: str           # position played; PH or PR for one who never fielded


@dataclass
class Game:
    source_ref: str                 # where the game came from, for messages
    date: datetime.date
    game_number: int                # 0 single game; 1 and 2 for the games of a doubleheader
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    home_hits: int
    away_hits: int
    home_errors: int
    away_errors: int
    home_lob: int = 0
    away_lob: int = 0
    home_risp_lob: int = 0
    away_risp_lob: int = 0
    winning_pitcher: str | None = None
    losing_pitcher: str | None = None
    save_pitcher: str | None = None
    player_of_game: str | None = None
    inning_scores: list[InningScore] = field(default_factory=list)
    batting: list[BattingLine] = field(default_factory=list)
    pitching: list[PitchingLine] = field(default_factory=list)
    fielding: list[FieldingLine] = field(default_factory=list)
    substitutions: list[Substitution] = field(default_factory=list)     # in the order they happened
    warnings: list[str] = field(default_factory=list)                   # kept for the summary


@dataclass
class Skipped:
    """A played game an adapter or the emitter could not convert, and why."""
    source_ref: str
    reason: str


def check_game(game: Game) -> list[str]:
    """Every way `game` is not a consistent box score; an empty list when it is."""
    problems = _check_structure(game)
    if problems:
        return problems     # the totals below assume the structure is sound
    for team, opponent in ((game.away_team, game.home_team), (game.home_team, game.away_team)):
        problems += _check_team_totals(game, team, opponent)
    return problems


def _check_structure(game: Game) -> list[str]:
    teams = (game.home_team, game.away_team)
    problems = []
    for label, value in (("home team", game.home_team), ("away team", game.away_team)):
        if not _is_id(value):
            problems.append(f"{label} {value!r} is blank or padded with spaces")
    if game.home_team == game.away_team:
        problems.append(f"home and away team are both {game.home_team!r}")
    if game.game_number not in (0, 1, 2):
        problems.append(f"game number {game.game_number} is not 0, 1 or 2")
    lines = game.batting + game.pitching + game.fielding
    for line in lines:
        if line.team not in teams:
            problems.append(f"{line.player_id} is on team {line.team!r}, which is not playing")
        if not _is_id(line.player_id):
            problems.append(f"player id {line.player_id!r} is blank or padded with spaces")
    for team in teams:
        if not any(b.team == team for b in game.batting):
            problems.append(f"{team} has no batting lines")
        if not any(p.team == team for p in game.pitching):
            problems.append(f"{team} has no pitching lines")
    problems += _duplicates("batting line", [(b.team, b.player_id) for b in game.batting])
    problems += _duplicates("pitching line", [(p.team, p.player_id) for p in game.pitching])
    problems += _duplicates("fielding line", [(f.team, f.player_id, f.position) for f in game.fielding])
    problems += _check_batting_order(game)
    problems += _check_pitching_order(game)
    problems += _check_decisions(game)
    problems += _check_innings(game)
    problems += _check_substitutions(game)
    for f in game.fielding:
        if f.position not in FIELDING_POSITIONS:
            problems.append(f"{f.player_id} has fielding position {f.position!r}")
    return problems


def _check_batting_order(game: Game) -> list[str]:
    problems = []
    for b in game.batting:
        if not 1 <= b.batting_order <= 9:
            problems.append(f"{b.player_id} bats in slot {b.batting_order}, outside 1-9")
        if b.position not in BATTING_POSITIONS:
            problems.append(f"{b.player_id} has batting position {b.position!r}")
    for team in (game.away_team, game.home_team):
        starters = Counter(b.batting_order for b in game.batting if b.team == team and b.started)
        for slot in range(1, 10):
            if starters[slot] != 1:
                problems.append(f"{team} has {starters[slot]} starters in batting slot {slot}")
    return problems


def _check_pitching_order(game: Game) -> list[str]:
    problems = []
    for team in (game.away_team, game.home_team):
        orders = sorted(p.appearance_order for p in game.pitching if p.team == team)
        if orders != list(range(1, len(orders) + 1)):
            problems.append(f"{team} pitcher appearance orders {orders} do not run 1, 2, 3...")
    return problems


def _check_decisions(game: Game) -> list[str]:
    problems = []
    for label, pitcher, flag in (("win", game.winning_pitcher, "win"), ("loss", game.losing_pitcher, "loss"),
                                 ("save", game.save_pitcher, "save")):
        flagged = sorted(p.player_id for p in game.pitching if getattr(p, flag))
        expected = [pitcher] if pitcher else []
        if flagged != expected:
            problems.append(f"the game's {label} goes to {pitcher}, but the pitching lines credit {flagged}")
    players = {line.player_id for line in game.batting + game.pitching}
    if game.player_of_game and game.player_of_game not in players:
        problems.append(f"player of the game {game.player_of_game} did not play")
    return problems


def _check_innings(game: Game) -> list[str]:
    problems = _duplicates("half-inning", [(s.inning, s.is_top_half) for s in game.inning_scores])
    tops = sorted(s.inning for s in game.inning_scores if s.is_top_half)
    bottoms = sorted(s.inning for s in game.inning_scores if not s.is_top_half)
    if not tops or tops != list(range(1, len(tops) + 1)):
        problems.append(f"top halves {tops} do not run 1, 2, 3...")
    elif bottoms != list(range(1, len(bottoms) + 1)) or len(bottoms) not in (len(tops) - 1, len(tops)):
        problems.append(f"bottom halves {bottoms} do not match the {len(tops)} top halves")
    elif len(bottoms) == len(tops):
        # Pitching outs can't tell this apart from a walk-off with nobody out; the score can.
        last = next(s for s in game.inning_scores if not s.is_top_half and s.inning == len(tops))
        if game.home_score - last.runs > game.away_score:
            problems.append(f"{game.home_team} batted in the bottom of inning {last.inning} while already ahead")
    elif game.home_score <= game.away_score:
        problems.append(f"{game.home_team} did not bat in the bottom of inning {len(tops)} and did not win")
    return problems


def _check_substitutions(game: Game) -> list[str]:
    problems = []
    for s in game.substitutions:
        on_team = {line.player_id for line in game.batting + game.pitching + game.fielding if line.team == s.team}
        where = f"substitution {s.original_player_id} -> {s.new_player_id}"
        if s.team not in (game.home_team, game.away_team):
            problems.append(f"{where} is for team {s.team!r}, which is not playing")
        if s.sub_type not in SUB_TYPES:
            problems.append(f"{where} has type {s.sub_type!r}")
        if s.batting_order is not None and not 1 <= s.batting_order <= 9:
            problems.append(f"{where} is in batting slot {s.batting_order}, outside 1-9")
        if s.inning < 1:
            problems.append(f"{where} is in inning {s.inning}")
        if s.entered_position not in BATTING_POSITIONS:
            problems.append(f"{where} enters at position {s.entered_position!r}")
        for player in (s.original_player_id, s.new_player_id):
            if player not in on_team:
                problems.append(f"{where}: {player!r} has no line for {s.team}")
    return problems


def _check_team_totals(game: Game, team: str, opponent: str) -> list[str]:
    is_home = team == game.home_team
    score = game.home_score if is_home else game.away_score
    hits = game.home_hits if is_home else game.away_hits
    errors = game.home_errors if is_home else game.away_errors
    batting = [b for b in game.batting if b.team == team]
    opposing = [p for p in game.pitching if p.team == opponent]
    halves = [s for s in game.inning_scores if s.is_top_half != is_home]
    problems = []
    for label, actual, expected in (
            ("batting runs", sum(b.r for b in batting), score),
            ("batting hits", sum(b.h for b in batting), hits),
            (f"runs allowed by {opponent} pitchers", sum(p.r for p in opposing), score),
            (f"hits allowed by {opponent} pitchers", sum(p.h for p in opposing), hits),
            ("line score runs", sum(s.runs for s in halves), score)):
        if actual != expected:
            problems.append(f"{team} {label} add up to {actual}, but the box score says {expected}")
    fielding = [f for f in game.fielding if f.team == team]
    if fielding and sum(f.e for f in fielding) != errors:
        problems.append(f"{team} fielding errors add up to {sum(f.e for f in fielding)}, "
                        f"but the box score says {errors}")
    problems += _check_outs(game, team, opponent, len(halves))
    return problems


def _check_outs(game: Game, team: str, opponent: str, batting_halves: int) -> list[str]:
    """The opponent's pitchers record three outs in every half-inning this team bats, except a
    walk-off: the home team's final half ends when the winning run scores."""
    outs = sum(p.outs for p in game.pitching if p.team == opponent)
    full = 3 * batting_halves
    walk_off = (team == game.home_team and game.home_score > game.away_score
                and batting_halves == sum(1 for s in game.inning_scores if s.is_top_half))
    if (full - 3 <= outs < full) if walk_off else outs == full:
        return []
    expected = f"{full - 3} to {full - 1}" if walk_off else str(full)
    return [f"{opponent} pitchers recorded {outs} outs in {team}'s {batting_halves} half-innings at bat "
            f"(expected {expected})"]


def _duplicates(label: str, keys: list) -> list[str]:
    return [f"duplicate {label} {key}" for key, count in Counter(keys).items() if count > 1]


def _is_id(value: str) -> bool:
    return isinstance(value, str) and value != "" and value == value.strip()

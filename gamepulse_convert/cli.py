"""Command line: python -m gamepulse_convert "path\\to\\project.db" --out converted"""
from __future__ import annotations

import argparse
import pathlib
import sqlite3
import sys

from . import emitter
from .adapters import ddb
from .model import Game, Skipped


def main(argv: list[str] | None = None) -> int:
    """Convert every played game. Returns 0 when all converted, 1 when any was skipped, 2 on a
    problem that stopped the run."""
    parser = argparse.ArgumentParser(
        prog="python -m gamepulse_convert",
        description="Convert the played games of a Digital Diamond Baseball project database into "
                    "Game Pulse single-game CSV import files, one file per game.")
    parser.add_argument("source", help="the Digital Diamond Baseball project database (.db); read only")
    parser.add_argument("--out", required=True, help="the folder to write the CSV files into")
    parser.add_argument("--team-map", action="append", default=[], metavar="FROM=TO",
                        help="write team abbreviation FROM as TO, for a team whose abbreviation differs "
                             "from the Game Pulse project's (for example LAA=ANA); repeat for more teams")
    args = parser.parse_args(argv)

    team_map = {}
    for pair in args.team_map:
        source_team, _, target_team = pair.partition("=")
        if not source_team.strip() or not target_team.strip():
            parser.error(f"--team-map {pair!r} is not FROM=TO")
        team_map[source_team.strip()] = target_team.strip()
    source = pathlib.Path(args.source)
    if not source.is_file():
        print(f"error: {source} is not a file", file=sys.stderr)
        return 2
    try:
        items = ddb.read_games(source)
    except (ddb.NotADdbDatabase, sqlite3.DatabaseError) as error:
        print(f"error: {source}: {error}", file=sys.stderr)
        return 2
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    return _convert(items, out_dir, team_map, source)


def _convert(items: list[Game | Skipped], out_dir: pathlib.Path, team_map: dict[str, str],
             source: pathlib.Path) -> int:
    converted, skipped, warnings, teams = 0, [], [], set()
    for item in items:
        if isinstance(item, Skipped):
            skipped.append(item)
            continue
        try:
            emitter.write_game(item, out_dir, team_map)
        except emitter.GameRejected as rejected:
            skipped.append(Skipped(item.source_ref, str(rejected)))
            continue
        converted += 1
        teams.update((item.home_team, item.away_team))
        warnings += [f"{item.source_ref}: {warning}" for warning in item.warnings]

    print(f"Digital Diamond Baseball database: {source} (schema version {ddb.schema_version(source)})")
    print(f"Played games: {len(items)}")
    print(f"Converted: {converted}, written to {out_dir}")
    print(f"Skipped: {len(skipped)}")
    for item in skipped:
        print(f"  {item.source_ref}: {item.reason}")
    if warnings:
        print(f"Warnings: {len(warnings)}")
        for warning in warnings:
            print(f"  {warning}")
    for unused in sorted(set(team_map) - teams):
        print(f"Note: --team-map {unused}={team_map[unused]} matched no team in the converted games")
    if teams:
        written = sorted(team_map.get(team, team) for team in teams)
        print("Team abbreviations written: " + " ".join(written))
        print("  Each must be the abbreviation of a team in the Game Pulse project; "
              "use --team-map FROM=TO for any that is not.")
    return 1 if skipped else 0

# gamepulse-converters

Convert seasons from other baseball sims into [Game Pulse](https://firesidexp.com) import files.

**Digital Diamond players:** follow the [step-by-step guide](docs/digital-diamond-guide.md).
No programming needed.

## What this is

Game Pulse can import a completed game from a CSV file (see *Single-Game CSV Import Format*
in the Game Pulse user guides). This repository holds command-line tools that read a season
played in **another baseball sim** and write those CSV files, so the season's box-score
history can be brought into a matching Game Pulse project.

The first supported source is **Digital Diamond Baseball**, which stores each of its
projects as a SQLite database. Other sims store their data differently — that's fine:
each sim gets its own small *adapter* that reads whatever that sim has, and every adapter
feeds the same shared *emitter* that writes the Game Pulse files. Supporting a new sim
means adding one adapter file, not changing the converter. See
[docs/writing-a-converter.md](docs/writing-a-converter.md).

## Usage

Requires Python 3.9 or newer; nothing else to install.

```
python -m gamepulse_convert "C:\path\to\2001 Season Replay.db" --out converted
```

- Reads the Digital Diamond database **read-only**; never touches a Game Pulse database
- Writes one Game Pulse CSV per played game, named `2001-04-03_NYN_at_ATL_0.csv`
  (date, visitors, home team, game number)
- Prints a summary: games converted, games skipped and why, and the team abbreviations
  written
- Exits `0` when every played game converted, `1` when any was skipped, `2` when the
  database couldn't be read

The files carry no Game Pulse ids. Game Pulse 1.1.3 and later match each file to its
scheduled game by date, teams and game number.

### Team abbreviations

Each team abbreviation written must be the abbreviation of a team in the Game Pulse
project. Game Pulse's historical teams follow the Lahman convention (`ML4` for the 1981
Brewers, `CAL` for the California Angels), and Digital Diamond's usually match. When one
doesn't, map it:

```
python -m gamepulse_convert "2001 Season Replay.db" --out converted --team-map LAA=ANA
```

Repeat `--team-map` for more teams. A 2001 Digital Diamond database, for example, calls the
Anaheim Angels `LAA`, where the Lahman convention uses `ANA`.

## Scope

- Targets Game Pulse **Historical Replay** and **BGC** projects of the **same season** as
  the source — both sides describe the same real players and schedule
- Converts **box-score history**: line scores, batting, pitching, fielding, substitutions,
  decisions and player of the game. Rosters, rotations, injuries, and transactions do not
  come across
- Player identity travels as Retrosheet IDs; Game Pulse resolves them on import
- Not carried, because Digital Diamond's per-game stat tables don't hold them: hits and
  errors per inning, runners left in scoring position, inherited runners, and the sacrifices
  and double plays each pitcher allowed. Play-by-play is not converted

## Layout

```
gamepulse_convert/
    model.py           the neutral intermediate shape, and the box-score rules every game must pass
    emitter.py         intermediate -> Game Pulse CSV (the only writer)
    cli.py             command-line entry point
    adapters/
        ddb.py         Digital Diamond Baseball (SQLite)
docs/
    writing-a-converter.md
tests/
```

## Development

```
python -m unittest
```

Tests use synthetic data only. To also convert and reconcile real Digital Diamond databases
on your own machine, name them in `GAMEPULSE_CONVERTER_CORPUS` (separated by `;` on Windows,
`:` elsewhere) and run `python -m unittest tests.test_corpus`.

## Contributing

Adapters for other sims are welcome. Ground rules:

- **Code only.** Never commit another sim's data files, card sets, or any user's
  database — synthetic test fixtures only.
- One adapter file per sim under `gamepulse_convert/adapters/`, producing the
  intermediate shape documented in [docs/writing-a-converter.md](docs/writing-a-converter.md).
- The emitter is shared. If your sim seems to need an emitter change, open an issue first.

## License

[MIT](LICENSE)

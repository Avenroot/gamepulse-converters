# gamepulse-converters

Convert seasons from other baseball sims into [Game Pulse](https://firesidexp.com) import files.

> **Status: early scaffold.** The repository layout and documentation are in place; the
> first converter (Digital Diamond Baseball) is in development. Nothing here is runnable yet.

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

## How it will be used

```
python -m gamepulse_convert "C:\path\to\2001 Season Replay.db" --out converted\
```

- Python standard library only — install Python, run one command
- Reads the source sim's data **read-only**; never touches a Game Pulse database
- Writes one Game Pulse CSV per played game, plus a summary of anything skipped and why

## Scope

- Targets Game Pulse **Historical Replay** and **BGC** projects of the **same season** as
  the source — both sides describe the same real players and schedule
- Converts **box-score history**: linescores, batting, pitching, fielding, substitutions,
  decisions. Rosters, rotations, injuries, and transactions do not come across
- Player identity travels as Retrosheet IDs; Game Pulse resolves them on import

## Planned layout

```
gamepulse_convert/
    model.py           the neutral intermediate shape adapters produce
    emitter.py         intermediate -> Game Pulse CSV (the only writer)
    cli.py             command-line entry point
    adapters/
        ddb.py         Digital Diamond Baseball (SQLite)
docs/
    writing-a-converter.md
tests/
```

## Contributing

Adapters for other sims are welcome. Ground rules:

- **Code only.** Never commit another sim's data files, card sets, or any user's
  database — synthetic test fixtures only.
- One adapter file per sim under `gamepulse_convert/adapters/`, producing the
  intermediate shape documented in [docs/writing-a-converter.md](docs/writing-a-converter.md).
- The emitter is shared. If your sim seems to need an emitter change, open an issue first.

## License

[MIT](LICENSE)

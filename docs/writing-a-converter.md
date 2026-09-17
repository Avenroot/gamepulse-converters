# Writing a Converter for Another Sim

## The architecture in one paragraph

A converter has two halves. An **adapter** reads one sim's data — a SQLite database, CSV
exports, text files, whatever that sim produces — and returns plain Python objects in the
neutral **intermediate shape** below. The shared **emitter** turns that shape into Game
Pulse CSV files. The emitter is the only code that writes files, and it owns every rule of
the Game Pulse format — so an adapter author never needs to learn the CSV format at all,
and a converter built on the emitter cannot produce a malformed file.

The format itself is documented in the Game Pulse user guide *Single-Game CSV Import
Format*. You only need it if you're curious; the emitter is the code form of that page.

## What an adapter returns

An adapter reads a sim's data and returns one item per **played** game, in schedule order:
a `Game`, or a `Skipped` with the reason the game can't be converted faithfully. Every type
lives in [`gamepulse_convert/model.py`](../gamepulse_convert/model.py). The Digital Diamond
adapter's entry point is `read_games(path) -> list[Game | Skipped]`.

Conventions throughout: players are **Retrosheet ids** (`carls001`), teams are
**abbreviations**, pitching is counted in **outs**, yes/no values are **bools**, and batting
slots count **from 1**. The emitter converts all of these to Game Pulse's conventions.

### `Game`

| Field | Type | Notes |
|---|---|---|
| `source_ref` | `str` | Where the game came from, used in messages: `ScheduleID 16 (2001-04-03 NYN at ATL)` |
| `date` | `datetime.date` | The real calendar date |
| `game_number` | `int` | `0` for a single game; `1` and `2` for the games of a doubleheader |
| `home_team`, `away_team` | `str` | Team abbreviations |
| `home_score`, `away_score` | `int` | Final runs |
| `home_hits`, `away_hits`, `home_errors`, `away_errors` | `int` | |
| `home_lob`, `away_lob`, `home_risp_lob`, `away_risp_lob` | `int` | Runners left on base; default `0` |
| `winning_pitcher`, `losing_pitcher`, `save_pitcher` | `str` or `None` | Retrosheet ids |
| `player_of_game` | `str` or `None` | Retrosheet id |
| `inning_scores` | `list[InningScore]` | Only the half-innings actually played |
| `batting`, `pitching`, `fielding` | lists of the lines below | |
| `substitutions` | `list[Substitution]` | In the order they happened |
| `warnings` | `list[str]` | Anything the adapter left out, for the summary |

### `BattingLine`

`player_id`, `team`, `batting_order` (the slot, 1–9 — a substitute takes the slot of the
player replaced), `position` (the last position played: `P`, `C`, `1B`, `2B`, `3B`, `SS`,
`LF`, `CF`, `RF`, `DH`, or `PH`/`PR` for a substitute who never took the field), `started`,
and the counting stats `ab`, `r`, `h`, `doubles`, `triples`, `hr`, `rbi`, `sb`, `cs`, `bb`
(including intentional walks), `ibb`, `so`, `hbp`, `sf`, `sh`, `gdp`, `ab_risp`, `h_risp`.
A pitcher in a game with a designated hitter has no batting line.

### `PitchingLine`

`player_id`, `team`, `appearance_order` (1 is the starting pitcher; counts from 1 for each
team), `outs`, and `h`, `r`, `er`, `bb` (including intentional walks), `ibb`, `so`, `hr`,
`hbp`, `wp`, `bk`, `bfp` (batters faced), `pk` (pickoffs), `sh`, `sf`, `gdp`, `ir` and `irs`
(inherited runners, and how many scored), plus the flags `win`, `loss`, `save`,
`blown_save`, `hold`. Starts, games finished and complete games are **not** fields: the
emitter derives them from `appearance_order`, so they can never disagree with it.

### `FieldingLine`

`player_id`, `team`, `position` (`P` through `RF`), `po`, `a`, `e`, `dp`, `pb`. One line per
player per position played.

### `InningScore`

`inning`, `is_top_half`, `runs`, `hits`, `errors`. Leave out a half-inning that wasn't
played, such as the bottom of the 9th when the home team already led. Per-inning `hits` and
`errors` default to 0; Game Pulse's line score totals come from the `Game`.

### `Substitution`

`team`, `sub_type` (`PH`, `PR`, `DEF` or `P`), `original_player_id` (leaving),
`new_player_id` (entering), `batting_order` (the 1–9 slot taken, or `None` when no batting
slot is involved), `inning`, `is_top_half`, `entered_position`. Game Pulse's own recorder
treats each batting slot as a chain: every player entering a slot replaces the slot's
previous occupant — a new pitcher who bats replaces the pinch hitter who batted for the old
pitcher. It records pitching changes only for a pitcher who bats.

## Rules every game must satisfy

`check_game()` in `model.py` holds the rules every correctly kept box score obeys, whatever
sim it came from, and the emitter refuses to write a game that breaks one — Game Pulse would
import it "successfully" and the season's statistics would be silently wrong. The rules:

- Both teams have batting and pitching lines; every line is for one of the two teams; no
  player has two lines of the same kind (fielding: of the same position).
- Each team has exactly one starter in each batting slot 1–9.
- Pitching `appearance_order` runs 1, 2, 3… for each team.
- The winning, losing and saving pitchers match the `win`, `loss` and `save` flags.
- Each team's batting runs and hits, the runs and hits its opponent's pitchers allowed, and
  its line-score runs all equal the box score; fielding errors match when fielding lines exist.
- The opponent's pitchers record three outs in each half-inning a team bats, except a
  walk-off, which ends when the winning run scores.
- The home team bats in the last inning only when it isn't already ahead, and doesn't bat in
  it only when it wins.

## What the emitter owns (so you don't have to)

- All CSV, section and manifest mechanics, column names and ordering
- Number formatting — whole numbers only; yes/no cells written `1`/`0`
- The manifest's game description (date, game number, teams) and the placeholder ids that
  must match between the manifest and the `[GAMES]` row
- Game Pulse's substitution slot convention (the file counts slots from 0)
- Starts, games finished and complete games, from appearance order
- Refusing a game that breaks a rule above, with the reasons

## Worked example: the Digital Diamond adapter

[`adapters/ddb.py`](../gamepulse_convert/adapters/ddb.py) reads DDB's per-project SQLite
database. It was validated against two real seasons (275 games), and every one of these
lessons carries to other sims, because every sim's data has traps like them:

1. **Know your sim's stat-row semantics.** DDB stores two rows per player per game; one is
   the full line, the other a versus-left-handers subset of it. Summing them double-counts.
   The adapter filters, never sums.
2. **Verify calendar conventions.** DDB stores months 0-based. An off-by-one here
   misaligns every game of the season silently.
3. **Row ids are storage order, not game order.** DDB's pitching rows are numbered
   alphabetically, so the lowest id is often a reliever — ordering by id would rest a
   reliever as the starter. DDB's `LineupChange` table logs each entry with the game's outs
   at that moment, and that log is what orders pitchers and chains substitutions.
4. **Prefer what was recorded over what was planned.** DDB's schedule keeps the planned
   lineup, which can name a player who never appeared. The entry log and stat rows record
   what happened.
5. **Abbreviations are data, not a standard.** Game Pulse knows historical teams by
   Lahman-style abbreviations (`ML4` for the 1981 Brewers). DDB's 2001 data calls the
   Anaheim Angels `LAA`, where that convention uses `ANA`; the command line's
   `--team-map LAA=ANA` bridges such differences without changing the adapter.
6. **Reconcile against the sim's own box scores, then prove the check bites.**
   [`tests/test_corpus.py`](../tests/test_corpus.py) converts real databases and compares
   every file, line by line, with the database using its own queries. Each guard was then
   broken on purpose to confirm a named assertion fails.

## Testing an adapter

- **Synthetic fixtures only.** [`tests/ddb_fixture.py`](../tests/ddb_fixture.py) builds a
  small fake DDB database that reproduces each trait above. Never commit a sim's data.
- [`tests/format_check.py`](../tests/format_check.py) re-reads any emitted file the way Game
  Pulse does and checks it against the format rules, sharing no code with the emitter.
- Real databases stay on your machine: set `GAMEPULSE_CONVERTER_CORPUS` to their paths and
  run `python -m unittest tests.test_corpus`.
- The command line currently reads Digital Diamond databases only; a second adapter also
  teaches `cli.py` to choose between them.

## Ground rules

- Standard library only — a user should need nothing but Python
- Read the source sim's data **read-only**
- Never commit sim data, card sets, or user databases; synthetic fixtures only

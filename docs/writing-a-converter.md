# Writing a Converter for Another Sim

> **Draft.** The shapes below are the working design; they are frozen when the emitter
> lands. Until then, expect field-level adjustments.

## The architecture in one paragraph

A converter has two halves. An **adapter** reads one sim's data — a SQLite database, CSV
exports, text files, whatever that sim produces — and returns plain Python objects in the
neutral **intermediate shape** below. The shared **emitter** turns that shape into Game
Pulse CSV files. The emitter is the only code that writes files, and it owns every rule of
the Game Pulse format — so an adapter author never needs to learn the CSV format at all,
and a converter built on the emitter cannot produce a malformed file.

The format itself is documented in the Game Pulse user guide *Single-Game CSV Import
Format*. You only need it if you're curious; the emitter is the code form of that page.

## What an adapter must produce (per played game)

One `Game` record:

| Field | Notes |
|---|---|
| `date` | Real calendar date of the game (`datetime.date`) |
| `game_number` | `0` single game, `1`/`2` for a doubleheader |
| `home_abbr`, `away_abbr` | Retrosheet-style team abbreviations (`MIL`, `CHN`) |
| `home_score`, `away_score`, hits, errors, left on base | Integers |
| `home_linescore`, `away_linescore` | Runs per inning, variable length |
| `winning_pitcher`, `losing_pitcher`, `save_pitcher` | Player identity or `None` |
| `batting`, `pitching`, `fielding`, `substitutions` | Lists, below |

Per-player stat lines (`BattingLine`, `PitchingLine`, `FieldingLine`) carry the standard
counting stats as integers. Pitching innings are expressed in **outs**, never `6.1`
notation. Substitutions carry the lineup slot the player occupied.

**Player identity:** provide the Retrosheet ID (`carls001`) whenever the sim has it — Game
Pulse resolves it exactly, with no name matching. If your sim has no Retrosheet IDs, talk
to us in an issue before building; name matching is a last resort with real failure modes.

## What the emitter owns (so you don't have to)

- All CSV/section/manifest mechanics, column names, and ordering
- Number formatting — integer cells stay integers; booleans are written `1`/`0`
- Keeping the manifest and the `GAMES` row consistent (mismatch = rejected file)
- Game Pulse's substitution slot conventions
- Doubleheader numbering and date formatting (`YYYY-MM-DD`)
- Refusing to emit a game that is missing batters or pitchers (Game Pulse rejects those)

## Worked example: the Digital Diamond adapter

`adapters/ddb.py` reads DDB's per-project SQLite database. Three of its lessons carry to
any adapter, because every sim's data has traps like these:

1. **Know your sim's stat-row semantics.** DDB stores two rows per player per game; one is
   the full line, the other a versus-left subset. Summing them double-counts. The adapter
   filters, never sums.
2. **Verify calendar conventions.** DDB stores months 0-based. An off-by-one here
   misaligns every game of the season silently.
3. **Reconcile against the sim's own box scores.** The DDB adapter was validated by
   checking every converted line against the game's stored linescore and hit totals.
   Build that check into your adapter's tests.

## Ground rules

- Standard library only — a user should need nothing but Python
- Read the source sim's data **read-only**
- Never commit sim data, card sets, or user databases; synthetic fixtures only

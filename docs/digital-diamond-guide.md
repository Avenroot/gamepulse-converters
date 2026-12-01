# Bring a Digital Diamond Baseball Season into Game Pulse

This guide walks you through moving the games you played in **Digital Diamond Baseball**
into **Game Pulse**, one step at a time. You don't need to know how to program. It's a
little technical the first time, but you only set it up once.

**What comes across:** every game you played, with its line score, batting, pitching,
fielding, substitutions, winning and losing pitchers, save, and player of the game. The
season's stats in Game Pulse build from those games.

**What doesn't:** rosters, rotations, injuries, and trades. Play-by-play doesn't come
across either.

**You'll need:**

- A Windows PC with your Digital Diamond project on it
- Game Pulse
- Python, which is free. The converter runs on it, and step 1 installs it.

---

## Want an AI assistant to walk you through it?

If you use an AI chat assistant, it can take you through these steps one at a time and help
with any message you get. Click the copy button at the top right of the box below, paste it
into the assistant, and send it.

```
I want to bring my Digital Diamond Baseball season into Game Pulse with a free converter. I'm on Windows. Walk me through it one step at a time, and wait for me to tell you what happened before you give the next step.

The instructions are here: https://github.com/Avenroot/gamepulse-converters/blob/main/docs/digital-diamond-guide.md
If you can't open links, tell me and I'll paste them in.

Follow that guide exactly. Don't make up menu names, buttons, or commands that aren't in it. If what I see doesn't match the guide, say so instead of guessing. Never suggest editing the converted CSV files (in Excel or anything else), and never suggest changing Game Pulse's or Digital Diamond's files directly.
```

---

## 1. Install Python

Go to [python.org/downloads](https://www.python.org/downloads/), download the Windows
installer, run it, and take the defaults.

## 2. Download the converter

1. Go to [github.com/Avenroot/gamepulse-converters](https://github.com/Avenroot/gamepulse-converters).
2. Click the green **Code** button, then **Download ZIP**.
3. Right-click the ZIP file and choose **Extract All**.
4. Open the extracted folders until you find the one that has a folder called
   `gamepulse_convert` and a file called `README.md` in it. This is the **converter folder**.

## 3. Open a Command Prompt in the converter folder

1. In the converter folder, click the address bar at the top of File Explorer, type `cmd`,
   and press **Enter**. A black Command Prompt window opens, already in the converter folder.
2. Type `py` and press **Enter**. If you see `>>>`, Python is working. The first time, this
   can take a minute while Python finishes installing.
3. Type `exit()` and press **Enter** to get back.

If it says `py` is not recognized, close the window and open a new one the same way.

Keep this window open for step 5.

## 4. Find your Digital Diamond project file

Digital Diamond saves each project as one file ending in `.db`, named after the project.
If you're not sure where yours is, search your PC for the project's name.

**Close Digital Diamond** before you go on. The converter only reads this file. It never
changes anything in Digital Diamond.

## 5. Convert the games

1. Right-click the `.db` file and choose **Copy as path**. (On Windows 10, hold **Shift**
   while you right-click.)
2. In the Command Prompt, type the line below, with your path pasted in place of
   `PASTE-PATH-HERE` (**Ctrl+V** pastes), then press **Enter**:

   ```
   py -m gamepulse_convert PASTE-PATH-HERE --out converted
   ```

   It should end up looking something like this. Keep the quotes around the path:

   ```
   py -m gamepulse_convert "C:\Users\you\Documents\2001 Season Replay.db" --out converted
   ```

When it finishes, it prints a short summary: how many games it converted, any it skipped
and why, and the team abbreviations it wrote.

Your games are now in a new folder called `converted`, inside the converter folder. There's
one file per game, named by date and teams, such as `2001-04-01_TEX_at_TOR_0.csv`. The `0`
at the end means a single game. A doubleheader's games end in `1` and `2`.

Importing a lot of games? See [Importing a lot of games](#importing-a-lot-of-games) before
you start. It changes where the files go.

## 6. Make the Game Pulse project

1. In Game Pulse, click **+ New Project** and choose a project type:
   - **Historical Replay** if you have the digital set for that season
   - **Board Game Companion** if you don't. It needs no digital sets.
2. Pick the **same season** as your Digital Diamond replay.
3. Leave **Load the season's schedule** ticked. The games are matched to the season's real
   schedule by date and teams.
4. Create the project.

**Back it up before you import anything:** click the disk icon on the project, then
**Export Project…**. An imported game can't be undone, so this backup is your way back.

## 7. Import the games

Game Pulse imports one game at a time, in date order. It only imports games on the
**next date to be played**: the earliest date that still has an unplayed game.

1. On the **Recent Games** tile, find a game on the next date to be played. Its card has a
   **Manual ▾** button.
2. Click **Manual ▾** and choose **Import from Game Pulse CSV**.
3. Pick the file for that game from the `converted` folder. The file names start with the
   date, so they line up in schedule order.
4. Click **OK** on the **Import Complete** message. The game's card shows its final score
   and a green **Import CSV** tag.

Repeat for each game on that date. When every game on the date has been played, the next
date opens up.

**Import a date's Digital Diamond games before you sim anything on that date.**
**Sim Current Day** and **Import Today's Games** fill in every unplayed game on the date,
including the ones you meant to import, and a game that has already been played can't be
imported.

If your Digital Diamond season doesn't have every game on a date (for example, you only
played your own team's games), import that date's Digital Diamond games first. Then finish
the date's other games in Game Pulse: play them, sim them, or use **Import Today's Games**
for the real results.

---

## Importing a lot of games

Each import picks one file, so a big season means many imports. To make each one quick,
write the converted files into the folder Game Pulse's file picker opens in, so the next
game's file is right there each time:

1. In Game Pulse, click **Manual ▾ → Import from Game Pulse CSV** on any game card.
2. In the file picker, click the address bar at the top, press **Ctrl+C** to copy the
   folder's location, then click **Cancel**.
3. Run the converter with that location after `--out`, in quotes (Ctrl+V pastes it):

   ```
   py -m gamepulse_convert "C:\Users\you\Documents\2001 Season Replay.db" --out "PASTE-FOLDER-HERE"
   ```

Now each import is **Manual ▾ → Import from Game Pulse CSV**, double-click the next file,
and **OK**.

---

## If something goes wrong

**`py` is not recognized.** Close the Command Prompt and open a new one from the converter
folder (step 3). If it still isn't recognized, restart your PC and try again.

**The converter says the file "is not a file".** The path is wrong. Use **Copy as path**
again and paste it with its quotes.

**The converter lists skipped games.** Each one prints the reason. Those games aren't
written, so they can't be imported. Everything else converts as normal.

**An import says a team "is not the ID or abbreviation of exactly one team in this
project".** Digital Diamond and Game Pulse use different abbreviations for that team. Game
Pulse's historical teams use the Lahman abbreviations, such as `ANA` for the 2001 Anaheim
Angels, `ML4` for the 1981 Brewers, and `CAL` for the California Angels. Run the converter
again with `--team-map` to write the team the way Game Pulse does. Digital Diamond calls the
2001 Angels `LAA`, for example:

```
py -m gamepulse_convert "C:\Users\you\Documents\2001 Season Replay.db" --out converted --team-map LAA=ANA
```

Add another `--team-map` for each team that needs one.

**An import says "No scheduled game in this project matches the CSV".** The project is
usually a different season, or it was made without **Load the season's schedule**.

**An import says "CSV is for a different game".** The file you picked is for a different
game than the card you clicked. Pick the file whose name has that card's date and teams.

**Still stuck?** Ask in the Game Pulse Discord, and include the message you got.

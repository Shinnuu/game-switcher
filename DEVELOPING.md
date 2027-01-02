# How it works

Every game has its own BizHawk and its own Archipelago client, without a window. Each client is tied to its game
by a port of its own. The switcher notes in shared memory which game is being played. The connector script in
every BizHawk reads that and pauses or resumes its game; the clients read it and leave a frozen game alone.

## Files

| File | |
|---|---|
| `setup_window.py` | the first window: multiworlds, games, options |
| `multiworld.py` | makes a multiworld, installs worlds, keeps the settings |
| `ap_run.py` | the jobs done inside Archipelago, with its file pickers turned off |
| `finder.py` | finds BizHawk, Archipelago and games on the computer |
| `switcher.py` | the emulators, windows and keys, and the edits to Archipelago's connector script |
| `playing.py` | the rules for frozen games, shared by the two clients |
| `game_client.py`, `snes_client.py` | Archipelago's BizHawk client, and its SNES client without SNI |
| `play_window.py`, `theme.py`, `fonts/` | the window while playing, and the look of both |
| `make_ap.py`, `package.py`, `md_to_pdf.py` | build `ap/`, the download, and the guide (`SETUP.md`) |

## Tests

They use real games. Start the program first and add the worlds and originals they need, so that `settings.json`
knows them. Build the download before that: `package.py` refuses an `ap/` with games in it.

- `test_setup.py`: the first window's logic, hidden. Needs Mega Man 2, 3 and X2 to X6.
- `test_games.py ["Mega Man 2" ...]`: any games, from a cold boot, minimised and muted: found, logged in, frozen,
  shown in the window, closed and picked up again. Also stops a client, the server and a game's window, which have to come back.
- `test_live.py`: DeathLinks, items and quick switching in the first stages of X2 to X6. `boot` comes first.
- `test_windows.py`: real windows and keys. Takes over the desktop for a minute. Needs `test_live.py make`.
- `test_places.py`: the built download, without any games at first, in a folder with accents and symbols, moved, write-protected, and started
  from inside the zip.

## Worth knowing before changing it

- The stock connector stops answering while BizHawk is paused, and clients that lost their game take the first
  one that answers. With three games that connected the wrong ones. Hence a port each.
- The connector also gives up on a client it has not heard from for 5 seconds. The SNES client has nothing to ask
  while frozen, so it sends a heartbeat.
- Clients trust a reading once two in a row agree, and a game frozen halfway through a screen change would pass
  that test. Hence no reading at all while frozen.
- Whether a game is being played is read from shared memory, never asked of the emulator: a switch during the
  question killed the game switched to (`test_live.py moment`).
- A game in the background is frozen after 1500 frames, but not before its client has recognised it.
- BizHawk names saves after the disc or ROM. Every multiworld's games carry its name and the end of its seed, or a save
  from a deleted multiworld would turn up in a new one of the same name.
- BizHawk rewrites its settings as it closes. Each game gets a copy, or they would overwrite each other's.
- BizHawk compares `LastWrittenFrom` in its settings with its own version, and waits for a click if they differ. Somebody
  who updated BizHawk would get that for every game at every start, so the copies say the right version.
- BizHawk 2.9 does not take a `.luases` file as `--lua`. Only `test_live.py` uses one.
- The clients and the server are in a Windows job (`multiworld.ends_with_us`), so they end with the switcher even if it
  crashes. Clients left behind would take the games of the next session.
- A port is marked as taken by a mutex as soon as it is chosen. An emulator needs seconds to open it, and a second
  multiworld started meanwhile would get the same.
- SNES games always run in BizHawk's Snes9x core. Faust keeps save memory where the worlds do not look, and BSNES does
  not start some games without a firmware. Other settings that would get in the way are in `switcher.SETTINGS`.
- Archipelago's code runs with `-O`, as in an installed Archipelago. Without it, outdated calls in a world are errors.
- The worlds in an installation's `lib/worlds` are compiled and only work in that version. `multiworld.unusable` keeps
  them out.
- BizHawk's Lua cannot open a path with letters like é. The scripts go to a folder without them
  (`switcher.plain_folder`); the games themselves may be anywhere.
- Archipelago opens its client window unless `--nogui` is in `sys.argv`, whatever `launch` is given.
- Never use Python's `tempfile` to ask whether a folder is writable: on Windows it retries for hours.
- Mega Man X2 is told of a DeathLink at once, but its patch can take several seconds to act on it, frozen or not.

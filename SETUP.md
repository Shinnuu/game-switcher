# Game Switcher Setup Guide

Game Switcher keeps several Archipelago games open at once and lets you jump between them. The games you
are not playing are frozen exactly where you left them.

It is only the tool: games and emulator do not come with it. You do not need to install Archipelago.

## What you need

- **Windows 10 or 11.**
- **BizHawk 2.10** ([download](https://github.com/TASEmulators/BizHawk/releases/tag/2.10)). Unpack it, open
  `EmuHawk.exe` once and close it again. If it does not open, run BizHawk's
  [prerequisites installer](https://github.com/TASEmulators/BizHawk-Prereqs/releases) first. Versions 2.9 and 2.11 work
  as well.
- **The Archipelago world of each game**, a file ending in `.apworld`, from whoever made it. Games that are part
  of Archipelago itself do not need one: Game Switcher can download those.
- **Your own copies of the games**, in the version their worlds ask for.
- **For PlayStation games, a US PlayStation BIOS** (for example SCPH-5501). In BizHawk, open **Config >
  Firmware** and add it there. Without it, BizHawk does not open PlayStation games.

## Installing

1. Right-click `Game-Switcher.zip` and choose **Extract All...** Do not open it from inside the zip.
2. Put the `Game Switcher` folder wherever you like, for example in your Documents. You can move it later.
   Only Program Files does not work, because Windows protects it.
3. Open **Game Switcher.bat** in that folder. If Windows shows a blue warning, choose **More info**, then
   **Run anyway**. It appears because the program is not signed.
4. It asks whether it may look for everything. Choose **Yes**. Within about a minute it finds BizHawk, your
   Archipelago worlds and your games. It asks before it adds worlds from places like Downloads. It only looks, and
   sends nothing anywhere.

You can do this again later with **Set up automatically**, for example after downloading another world.

## Adding games by hand

Press **Choose games...**:

- **Add games (.apworld)...** adds world files you have.
- Below your games is a list of **Archipelago's own games**. Tick one, and it is downloaded.

Each game also needs your copy of the original. It is recognised by its contents, so the file's name does not matter,
but the version does:

- **Find my games in a folder...** checks a whole folder. Zip files are fine. Unpack .7z and .rar files first.
- **Choose file...** beside a game picks one file. The window's title says which version is needed.

If BizHawk was not found, press **Choose BizHawk...** and pick `EmuHawk.exe`.

## Making a multiworld

![The first window](guide/setup.png)

1. Tick the games you want in this multiworld.
2. Set the options if you like. **Options...** opens a form that explains every option. **Use my YAML...**
   takes a YAML you already have.
3. Type a name and press **Create and play**. It takes up to half a minute, and then every game opens.

Next time, press **Play** beside its name under **Continue with**.

![A game's options](guide/options.png)

## Playing

| To do this | Press |
|---|---|
| Next game | F11, or click the right stick |
| Previous game | Shift+F11 |
| A certain game | Ctrl+1, Ctrl+2 and so on, or click it |

- The other games start in the background. They run without sound until they have booted, then freeze.
- While a game is frozen, **DeathLinks are ignored** and items wait until you come back to it.
- If you close a game's window by accident, click the game in the Game Switcher window. It opens again and goes on from
  its last save.
- To stop, save in each game as usual, then close the Game Switcher window. That closes everything.

![The window while playing](guide/play.png)

The window shows what Archipelago's own client shows, for all games together. **All** has everything, each
game has its own tab, and **Hints** lists every hint. Type commands such as `!hint Heart Tank` at the bottom.
They go to the game whose tab is open, or otherwise to the one you are playing.

## If something goes wrong

- **"Game Switcher is not unpacked yet":** you opened it inside the zip. Extract it first.
- **"Windows does not let this folder be changed":** move the whole folder, for example to your Documents.
- **A game says "connecting" for more than a minute:** close the window and press Play again. If it stays
  that way, look at that game's own window: BizHawk may show a message there, for example about a missing BIOS.
- **A game says "game not found":** the version is not the one its world needs. **Choose file...** tells you which.
- **A world "could not be loaded":** the message says why, and `worlds not loaded.txt` in the Game Switcher folder has
  the details. Send that file along when you ask for help.
- **A game you have is not in the list:** it may have an Archipelago client of its own, like MegaMan Battle Network 3
  or Ocarina of Time. Those cannot be frozen, so they do not work here.
- **SNES games do not need a separate Snes9x.** They run in BizHawk, which has Snes9x built in. Game Switcher selects it
  by itself.
- **Settings changed in these BizHawk windows are gone next time:** change them in BizHawk itself. Each game
  here starts with a copy of BizHawk's own settings.
- **"Something went wrong":** the details are in `error.txt` in the Game Switcher folder. For trouble while playing they
  are in `last session.txt`. Send that file along when you ask for help.

## Updating

Close Game Switcher, then extract the new version over the old folder. Your multiworlds, games, options and settings stay.

# Game Switcher Setup Guide

Game Switcher keeps several Archipelago games open at once and lets you jump between them. The games you
are not playing are frozen exactly where you left them. You do not need to install Archipelago.

## What you need

- **Windows 10 or 11.**
- **BizHawk 2.10** ([download](https://github.com/TASEmulators/BizHawk/releases/tag/2.10)). Unpack it, open
  `EmuHawk.exe` once and close it again. If it does not open, run BizHawk's
  [prerequisites installer](https://github.com/TASEmulators/BizHawk-Prereqs/releases) first.
- **Your own copies of the games**, in the right version. See *Which version of a game* below.
- **For PlayStation games, a US PlayStation BIOS** (for example SCPH-5501). In BizHawk, open **Config >
  Firmware** and add it there. Without it, BizHawk does not open PlayStation games.

## Installing

1. Right-click `Game-Switcher.zip` and choose **Extract All...** Do not open it from inside the zip.
2. Put the `Game Switcher` folder wherever you like, for example in your Documents. You can move it later.
   Only Program Files does not work, because Windows protects it.
3. Open **Game Switcher.bat** in that folder. If Windows shows a blue warning, choose **More info**, then
   **Run anyway**. It appears because the program is not signed.
4. It asks whether it may look for everything. Choose **Yes**. Within about a minute it finds BizHawk, your
   games, and worlds you added to Archipelago, if you have it. It only looks, and sends nothing anywhere.

If something was not found:

- **BizHawk:** press **Choose BizHawk...** and pick `EmuHawk.exe`.
- **A game:** press **Find my games in a folder...** and pick the folder it is in. Zip files are fine. Unpack
  .7z and .rar files first.

## Making a multiworld

![The first window](guide/setup.png)

1. Tick the games you want. **Choose games...** shows everything that can be played and changes what is in
   your list. A few games there are downloaded from Archipelago when you tick them. To add another Archipelago
   world, use **Add a game (.apworld)...** there.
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
- To stop, save in each game as usual, then close the Game Switcher window. That closes everything.

![The window while playing](guide/play.png)

The window shows what Archipelago's own client shows, for all games together. **All** has everything, each
game has its own tab, and **Hints** lists every hint. Type commands such as `!hint Heart Tank` at the bottom.
They go to the game whose tab is open, or otherwise to the one you are playing.

## Which version of a game

Game Switcher recognises a game by its contents, so the file's name does not matter. The version does:

| Game | Version |
|---|---|
| Mega Man X | USA, the first release (not Rev 1) |
| Mega Man X2, X3 | USA |
| Mega Man X4, X5, X6 | USA, as a `.bin` disc image |

For other games, press **Choose file...** beside the game. The window's title says which version it needs.

## If something goes wrong

- **"Game Switcher is not unpacked yet":** you opened it inside the zip. Extract it first.
- **"Windows does not let this folder be changed":** move the whole folder, for example to your Documents.
- **A game says "connecting" for more than a minute:** close the window and press Play again. If it stays
  that way, check that you have BizHawk 2.10.
- **A PlayStation game does not open:** the BIOS is missing. See *What you need*.
- **Settings changed in these BizHawk windows are gone next time:** change them in BizHawk itself. Each game
  here starts with a copy of BizHawk's own settings.
- **"Something went wrong":** the details are in `error.txt` in the Game Switcher folder. Send that file along
  when you ask for help.

## Updating

Extract the new version over the old folder. Your multiworlds, options and settings stay.

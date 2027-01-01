# Game Switcher

Play several [Archipelago](https://archipelago.gg) games at once and jump between them instantly. The games you
are not playing stay open, frozen exactly where you left them: no loading, no save states, no second client.

![The window while playing](guide/play.png)

## Download

Get `Game-Switcher.zip` from the [releases](https://github.com/Shinnuu/game-switcher/releases), and follow the
**[setup guide](SETUP.md)**, which is also in the zip as a PDF. You need Windows, BizHawk 2.10 and your own
copies of the games. Archipelago itself does not have to be installed.

## What it does

- **Makes the multiworld for you.** Tick your games, set their options in a form or use your own YAMLs, and press
  one button. It generates the seed, patches the games, runs the server and opens everything logged in.
- **Switches at the press of a key:** F11, Ctrl+1 and so on, a click of the right stick, or the mouse.
- **Freezes the rest.** Items wait for you, and DeathLinks are ignored while a game is frozen.
- **One window for all games,** in the style of Archipelago's client: items, hints, chat and progress.
- **Finds** BizHawk, your games and the worlds you added to Archipelago by itself.

![Making a multiworld](guide/setup.png)

## Games

Any Archipelago world works that has a patch file and uses Archipelago's generic BizHawk client or its SNES
client. 19 are included:

A Link to the Past, EarthBound, Kirby's Dream Land 3, Mario & Luigi: Superstar Saga, Mega Man 2 and 3, Mega Man X
to X6, Pokémon Emerald, Pokémon Red and Blue, SMZ3, Super Mario Land 2, Super Metroid, Yoshi's Island, Yu-Gi-Oh!
2006.

Four more are downloaded from Archipelago when you tick them under **Choose games...**: Castlevania: Circle of the
Moon, Castlevania 64, Lufia II Ancient Cave and Super Mario World.

Tested so far: **Mega Man 2 and 3, and Mega Man X2 to X6.** Reports about the others are welcome. You can add
more with **Choose games... > Add a game (.apworld)**.

## Not supported

- Games with an Archipelago client of their own, like Ocarina of Time, and PC games: they cannot be frozen this way.
- Joining a multiworld that someone else hosts.
- Changing a hint's priority by clicking it, as in Archipelago's client.

## Running from source

With Python 3.13 and the packages of Archipelago's `requirements.txt`:

```
py -3.13 make_ap.py            downloads Archipelago and the worlds into ap/
py -3.13 setup_window.py       starts it
py -3.13 package.py            builds the download in dist/
```

[DEVELOPING.md](DEVELOPING.md) explains how it works, and what to know before changing it.

## Licence

MIT. The download contains the work of others as well: see [CREDITS.md](CREDITS.md).

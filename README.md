# Game Switcher

Play several [Archipelago](https://archipelago.gg) games at once and jump between them instantly. The games you
are not playing stay open, frozen exactly where you left them: no loading, no save states, no second client.

![The window while playing](guide/play.png)

## Download

Get `Game-Switcher.zip` from the [releases](https://github.com/Shinnuu/game-switcher/releases), and follow the
**[setup guide](SETUP.md)**, which is also in the zip as a PDF.

**It is only the tool.** No games, game worlds, emulator or BIOS come with it. You need Windows, BizHawk 2.10 (2.9 and 2.11 work too), the
Archipelago worlds (`.apworld`) of the games you want to play, and your own copies of those games. Archipelago
itself does not have to be installed.

## What it does

- **Makes the multiworld for you.** Tick your games, set their options in a form or use your own YAMLs, and press
  one button. It generates the seed, patches the games, runs the server and opens everything logged in.
- **Switches at the press of a key:** F11, Ctrl+1 and so on, a click of the right stick, or the mouse.
- **Freezes the rest.** Items wait for you, and DeathLinks are ignored while a game is frozen.
- **One window for all games,** in the style of Archipelago's client: items, hints, chat and progress.
- **Finds** BizHawk, your Archipelago worlds and your games by itself.

![Making a multiworld](guide/setup.png)

## Games

It is not made for particular games. Any Archipelago world can be added that has a patch file and uses Archipelago's
generic BizHawk client or its SNES client:

- from an `.apworld` file you have,
- from your Archipelago installation, where **Set up automatically** finds them,
- or, for the games that are part of Archipelago itself, by ticking them in **Choose games...**. They are then
  downloaded from Archipelago.

Tested so far with the worlds of Mega Man 2, 3, X2, X3, X4, X5 and X6. Reports about others are welcome.

## Not supported

- Games with an Archipelago client of their own, like MegaMan Battle Network 3, Ocarina of Time, The Legend of Zelda and
  Link's Awakening, and PC games: they cannot be frozen this way.
- Joining a multiworld that someone else hosts.
- Changing a hint's priority by clicking it, as in Archipelago's client.

## Running from source

With Python 3.13 and the packages of Archipelago's `requirements.txt`:

```
py -3.13 make_ap.py            downloads Archipelago's engine into ap/
py -3.13 setup_window.py       starts it
py -3.13 package.py            builds the download in dist/
```

[DEVELOPING.md](DEVELOPING.md) explains how it works, and what to know before changing it.

## Licence

MIT. The download contains the work of others as well: see [CREDITS.md](CREDITS.md).

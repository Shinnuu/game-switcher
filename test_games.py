"""Any games at all, from a cold boot, with the switcher's own window.

    py -3.13 test_games.py ["Mega Man 2" "Mega Man 3" ...]

Needs no knowledge of the games: does each client find its game and log in, does only one run, and does
the window show what Archipelago's client would? The emulators are minimised and muted; the window is
kept behind the others and drawn into test-states/play-*.png.
"""
import ctypes
import os
import queue
import re
import shutil
import struct
import sys
import tempfile
import threading
import time
import zlib
from ctypes import wintypes

import multiworld
import play_window
import switcher
import test_live

GAMES = sys.argv[1:] or ["Mega Man 2", "Mega Man 3", "Mega Man X2", "Mega Man X5"]
NAME, passed, failed = "Switcher games", 0, 0
switcher.WARMUP = 300


def check(good, what, detail=""):
    global passed, failed
    passed, failed = passed + bool(good), failed + (not good)
    print("PASS" if good else "FAIL", what, "  " + str(detail) if detail != "" else "", flush=True)
    return good


def picture(window, path):
    """One of our own windows as a PNG, without bringing it to the front."""
    u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for f in (u.GetParent, u.GetWindowDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap, g.SelectObject):
        f.restype = ctypes.c_void_p
    window.update()
    h, r = ctypes.c_void_p(u.GetParent(ctypes.c_void_p(window.winfo_id()))), wintypes.RECT()
    u.GetWindowRect(h, ctypes.byref(r))
    w, t = r.right - r.left, r.bottom - r.top
    dc = ctypes.c_void_p(u.GetWindowDC(h))
    memory = ctypes.c_void_p(g.CreateCompatibleDC(dc))
    bitmap = ctypes.c_void_p(g.CreateCompatibleBitmap(dc, w, t))
    g.SelectObject(memory, bitmap)
    u.PrintWindow(h, memory, 2)
    head, data = ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, w, -t, 1, 32, 0, 0, 0, 0, 0, 0)), ctypes.create_string_buffer(w * t * 4)
    g.GetDIBits(memory, bitmap, 0, t, data, head, 0)
    raw = bytearray(data.raw)
    raw[0::4], raw[2::4] = raw[2::4], raw[0::4]
    raw[3::4] = b"\xff" * (w * t)
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + bytes(raw[y * w * 4:(y + 1) * w * 4]) for y in range(t))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, t, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def main():
    test_live.quiet_config()
    os.makedirs(test_live.STATES, exist_ok=True)
    known = multiworld.load_settings()
    folder = os.path.join(known["multiworlds"], NAME)
    work = tempfile.mkdtemp(prefix="switcher-games-", dir=switcher.plain_folder())      # its drivers are Lua, too
    if os.path.isdir(folder):
        shutil.rmtree(folder)                                                   # only ever made by this test
    picks = []
    for game in GAMES:
        options = multiworld.default_yaml(game)
        options[game]["death_link"] = True
        picks.append((game, os.path.join(work, multiworld.short(game) + ".yaml")))
        multiworld.write_yaml(picks[-1][1], options)
    spec = multiworld.open_session(multiworld.create(NAME, picks, known))
    drivers, frames = {}, {}
    for game in spec["games"]:
        frames[game["label"]] = os.path.join(work, game["label"] + ".frames")
        drivers[game["label"]] = ('event.onframeend(function() if emu.framecount() %% 5 == 0 then local f = io.open("%s", "w"); f:write(emu.framecount()); f:close() end end)\n'
                                  % frames[game["label"]].replace("\\", "/"))
    events, stop = queue.Queue(), threading.Event()
    record = open(os.path.join(test_live.STATES, "games.log"), "w", encoding="utf-8")

    def heard(name, said):
        events.put((name, said))
        record.write("%.1f %s %s\n" % (time.time(), name, said))
        record.flush()
    session = switcher.Session(spec, heard, 43900, {"config": test_live.QUIET, "also": drivers})
    window = play_window.PlayWindow(session, events, stop)
    window.attributes("-disabled", True)                                        # it cannot take the focus
    window.lower()
    labels, players = [g["label"] for g in spec["games"]], [g["slot"] for g in spec["games"]]

    def frame(label):
        try:
            with open(frames[label]) as f:
                return int(f.read() or 0)
        except (OSError, ValueError):
            return 0

    def until(fn, seconds):
        end = time.time() + seconds
        while time.time() < end:
            window.update()
            got = fn()
            if got:
                return got
            time.sleep(0.02)
        return None
    shown = lambda tab: window.tabs[tab][1].get("1.0", "end")
    try:
        starting = threading.Thread(target=session.start, daemon=True)
        starting.start()
        until(lambda: not starting.is_alive(), 60)
        session.activate(0)
        for label, game in zip(labels, spec["games"]):
            check(until(lambda: any("Running handler for " + game["game"] in line for line in session.games[labels.index(label)].client.lines), 60), "%s: its client found it" % label)
        check(until(lambda: len(window.slots) == len(labels) and all(c["progress"][1] for c in window.cards), 40), "all are logged in, and their progress is shown",
              [c["count"]["text"] for c in window.cards])
        check(until(lambda: all(frame(x) >= 300 for x in labels), 60), "all have booted")
        for i, label in enumerate(labels):
            session.activate(i)
            until(lambda: False, 1)
            before = [frame(x) for x in labels]
            until(lambda: False, 1)
            ran = [frame(x) - b for x, b in zip(labels, before)]
            check(ran[i] > 30 and not any(r for k, r in enumerate(ran) if k != i), "only %s runs" % label, ran)
        observer = test_live.Observer(session.spec["server"], players[0])
        observer.kill()
        check(until(lambda: all(any("DeathLink ignored" in line for line in g.client.lines) for g in session.games[:-1]), 5), "the frozen ones ignore a DeathLink")
        check(not any("DeathLink ignored" in line for line in session.games[-1].client.lines), "and the one being played does not")

        # what the window shows
        for player in players:
            session.server.type('/hint %s %s' % (player, {"Mega Man 2": "Time Stopper", "Mega Man 3": "Needle Cannon"}.get(spec["games"][players.index(player)]["game"], "Heart Tank")))
        session.server.type("/send_location %s %s" % (players[0], "Heat Man - Defeated"))
        check(until(lambda: len(shown("Hints").strip().splitlines()) > len(players), 10), "hints of every game are in one table", "%d lines" % len(shown("Hints").strip().splitlines()))
        rows = [line for line in shown("Hints").splitlines()[1:] if line.strip()]
        check(len(rows) == len(set(rows)), "each hint once")
        everything = shown("All")
        check("\x1b" not in everything and "\x1e" not in everything, "no colour codes in the text")
        sent = re.findall(r".*(?:sent|found their).*", everything)
        check(len(sent) == len(set(sent)), "an event all clients hear is there once", sent[-1:] or "")
        text = window.tabs["All"][1]
        check(all(text.tag_ranges(c) for c in ("magenta", "green")) and (text.tag_ranges("plum") or text.tag_ranges("cyan") or text.tag_ranges("slateblue")), "players, places and items are coloured")
        window.entry.insert(0, "/received")
        window._send(None)
        check(until(lambda: "received items" in shown(labels[-1]) and "received items" not in shown(labels[0]), 5), "a command goes to the game being played")
        window.show(labels[0])
        until(lambda: False, 0.4)
        check(window.prompt["text"] == "Command (%s):" % labels[0], "or to the game whose tab is open")
        items = {"Mega Man 2": "Time Stopper", "Mega Man 3": "Needle Cannon"}
        for player, game in zip(players, spec["games"]):
            session.server.type("/send %s %s" % (player, items.get(game["game"], "Heart Tank")))
        until(lambda: False, 1.5)
        hinted = len([line for line in shown("Hints").splitlines()[1:] if line.strip()])
        for tab in ("All", "Hints"):
            window.show(tab)
            until(lambda: False, 0.3)
            picture(window, os.path.join(test_live.STATES, "play-%s.png" % tab.lower()))

        # when something stops that should not
        last, logins = session.games[-1], lambda game: sum('{"slot": ' in line for line in game.client.lines)
        last.client.p.kill()
        check(until(lambda: last.client.p.poll() is None and last.client.linked and logins(last), 40), "a client that stops is started again, finds its game and logs in")
        before = [logins(g) for g in session.games]
        session.server.type("/save")                                            # it does so by itself once a minute
        until(lambda: False, 1)
        session.server.p.kill()
        check(until(lambda: session.server.p.poll() is None and session.server.seen("server listening", 0.1), 40), "so is the server")
        check(until(lambda: all(logins(g) > b for g, b in zip(session.games, before)), 60), "and every game logs in again", [logins(g) - b for g, b in zip(session.games, before)])
        for hwnd, title in switcher.windows_of(last.emulator.pid).items():
            if "BizHawk" in title:
                switcher.user32.PostMessageW(hwnd, switcher.WM_CLOSE, 0, 0)
        check(until(lambda: last.emulator.poll() is not None, 20), "a game's window is closed")
        until(lambda: False, 1)
        check("closed" in window.cards[-1]["state"]["text"], "which the switcher shows", window.cards[-1]["state"]["text"])
        os.remove(frames[last.label])
        window._switch(len(labels) - 1)
        check(until(lambda: session.active == len(labels) - 1 and frame(last.label) > 60, 60), "a click opens it again, and it runs", frame(last.label))
        check(until(lambda: last.client.linked, 30), "its client is connected to it again")
    finally:
        stop.set()
        ending = []
        closing = threading.Thread(target=lambda: ending.append(session.stop()), daemon=True)
        closing.start()
        until(lambda: not closing.is_alive(), 40)
        check(ending == [[]], "everything closed", ending)

        # the same multiworld again, as with "Play"
        session = switcher.Session(multiworld.open_session(os.path.join(folder, "session.json")), lambda name, said: events.put((name, said)), 43900,
                                   {"config": test_live.QUIET, "also": drivers})
        window.destroy()
        window = play_window.PlayWindow(session, events, stop)
        window.attributes("-disabled", True)
        window.lower()
        starting = threading.Thread(target=session.start, daemon=True)
        starting.start()
        until(lambda: not starting.is_alive(), 60)
        session.activate(0)
        check(until(lambda: len(window.slots) == len(labels), 60), "opened again, all log in")
        check(until(lambda: len([line for line in shown("Hints").splitlines()[1:] if line.strip()]) == hinted, 10), "the hints are still there", hinted)
        for g in session.games:
            g.client.type("/received")
        check(until(lambda: all("1 received items" in shown(label) for label in labels), 10), "and so is every item sent before")
        closing = threading.Thread(target=lambda: ending.append(session.stop()), daemon=True)
        closing.start()
        until(lambda: not closing.is_alive(), 40)
        for g in session.games:
            if g.emulator and g.emulator.poll() is None:
                g.emulator.terminate()
        window.destroy()
        shutil.rmtree(folder, ignore_errors=True)
        for system in os.listdir(switcher.BIZHAWK):
            cards = os.path.join(switcher.BIZHAWK, system, "SaveRAM")
            for card in os.listdir(cards) if os.path.isdir(cards) else ():
                if card.startswith(NAME + " "):                                 # only this test's own
                    os.remove(os.path.join(cards, card))
    print("=== %d passed, %d failed" % (passed, failed))
    return failed > 0


if __name__ == "__main__":
    sys.exit(main())

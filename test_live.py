"""The switcher with the real games: X2 to X6 in minimised, muted BizHawks, a real server and real clients.

    py -3.13 test_live.py [make] [boot] [deaths] [escapes] [moment] [items] [cycling] [control]       default: all

"make" builds a multiworld of the five, if there is none yet (first run settings.json must know the ROMs).
"boot" plays each game to its first stage once and saves a state; the other parts start from those and
run side by side, each with its own server, clients and emulators. "control" has the DeathLink rule
turned off and must see the frozen games die. Everything it starts, it stops.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import multiworld
import switcher

HERE = switcher.HERE
STATES = os.path.join(HERE, "test-states")
QUIET = os.path.join(tempfile.mkdtemp(prefix="switcher-config-", dir=switcher.plain_folder()), "config.ini")
NAME, GAMES = "Switcher test", ["Mega Man X2", "Mega Man X3", "MMX4", "Mega Man X5", "Mega Man X6"]
# which games a part needs; the others take all five. The PlayStation ones take 800 MB each.
SOME = {"escapes": ("X2", "X3", "X6"), "moment": ("X2", "X3", "X5"), "control": ("X2", "X3", "X4")}
# X2 is told of a DeathLink at once, but its own patch can take 8 seconds to act on it, frozen or not.
PATIENCE = {"X2": 25}
PARTS = ["deaths", "escapes", "moment", "items", "cycling", "control"]


def quiet_config():
    """Your BizHawk's settings, muted, at normal speed, and otherwise as unsuitable as somebody's may be."""
    config = {}                                                                 # a BizHawk that was never opened has none
    if os.path.exists(os.path.join(switcher.BIZHAWK, "config.ini")):
        with open(os.path.join(switcher.BIZHAWK, "config.ini"), encoding="utf-8-sig") as f:
            config = json.load(f)
        config["PreferredCores"]["SNES"] = "BSNESv115+"
    config.update(SingleInstanceMode=True, RunInBackground=False, AcceptBackgroundInput=True, RAHardcoreMode=True, LastWrittenFrom="2.8")
    config.update(SpeedPercent=100, Unthrottled=False, SoundEnabled=False, SoundVolume=0, StartFullscreen=False, StartPaused=False)
    with open(QUIET, "w", encoding="utf-8") as f:
        json.dump(config, f)
    shutil.copy(os.path.join(switcher.BIZHAWK, "EmuHawk.exe"), os.path.dirname(QUIET))             # whose version the settings are made to fit


def slashes(path):
    return path.replace("\\", "/")


def script(folder, label, job):
    path = os.path.join(folder, "driver-%s.lua" % label)
    with open(path, "w") as f:
        f.write('GAME, JOB, STATE, LOG, COMMAND = "%s", "%s", "%s", "%s", "%s"\ndofile("%s")\n' % (
            label, job, slashes(os.path.join(STATES, label + ".State")), slashes(os.path.join(folder, label + ".log")),
            slashes(os.path.join(folder, label + ".cmd")), slashes(os.path.join(HERE, "test_driver.lua"))))
    return path


def own_cue(disc, part):
    """BizHawk names the memory card after the cue or ROM, so each part gets one of its own for the same disc."""
    return shutil.copyfile(disc, os.path.join(os.path.dirname(disc), "Switcher part %s%s" % (part, os.path.basename(disc)[len(NAME):])))


def suited(folder):
    switcher.suitable(QUIET, os.path.join(folder, "config.ini"))
    return os.path.join(folder, "config.ini")


def boot(game):
    began, folder = time.time(), tempfile.mkdtemp(prefix="switcher-boot-")
    cue = own_cue(game["disc"], "boot")
    show = subprocess.STARTUPINFO()
    show.dwFlags, show.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 7
    emulator = subprocess.Popen('"%s" --config="%s" --lua="%s" "%s"' % (
        os.path.join(switcher.BIZHAWK, "EmuHawk.exe"), suited(folder),
        script(folder, game["label"], "boot"), cue), cwd=switcher.BIZHAWK, startupinfo=show)
    try:
        emulator.wait(100)
    except subprocess.TimeoutExpired:
        emulator.terminate()
        emulator.wait(15)
    path = os.path.join(folder, game["label"] + ".log")
    said = open(path).read().strip() if os.path.exists(path) else "nothing"
    good = "BOOTED" in said and re.search(r"player=1 ", said) is not None
    print("boot     %s  %s in %.0fs: %s" % ("PASS" if good else "FAIL", game["label"], time.time() - began, said), flush=True)
    return good


class Watched:
    """What one game has reported so far."""
    def __init__(self, folder, label):
        self.path, self.command, self.at, self.kills = os.path.join(folder, label + ".log"), os.path.join(folder, label + ".cmd"), 0, 0
        self.ready, self.frame, self.screen, self.player, self.hp, self.life, self.deaths = False, 0, 0, 0, 0, 0, 0

    def read(self):
        if os.path.exists(self.path):
            with open(self.path) as f:
                f.seek(self.at)
                text = f.read()
            text = text[:text.rfind("\n") + 1]
            self.at += len(text) + text.count("\n")             # the file has \r\n
            for line in text.splitlines():
                if line == "READY":
                    self.ready = True
                elif line.startswith("HB "):
                    was = self.player
                    self.frame, self.screen, self.player, self.hp, self.life = map(int, line.split()[1:])
                    self.deaths += self.player == 2 and was != 2
        return self

    def kill(self):
        self.kills += 1
        with open(self.command, "w") as f:
            f.write(str(self.kills))


class Observer:
    """A second login that sends DeathLinks and hears everybody's."""
    def __init__(self, address, slot):
        from websockets.sync.client import connect
        self.ws, self.deaths = connect("ws://" + address, max_size=None), []
        self.ws.recv()
        self.ws.send(json.dumps([{"cmd": "Connect", "game": "", "name": slot, "password": None, "uuid": str(uuid.uuid4()),
                                  "version": {"major": 0, "minor": 6, "build": 7, "class": "Version"}, "items_handling": 0,
                                  "tags": ["TextOnly", "DeathLink"], "slot_data": False}]))
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        try:
            for raw in self.ws:
                self.deaths += [m["data"]["source"] for m in json.loads(raw) if m["cmd"] == "Bounced" and "DeathLink" in m.get("tags", ())]
        except Exception:
            pass                                                # the server was stopped at the end of the part

    def kill(self):
        self.ws.send(json.dumps([{"cmd": "Bounce", "tags": ["DeathLink"], "data": {"time": time.time(), "source": "Tester", "cause": "test"}}]))


class Part:
    def __init__(self, name, spec):
        self.name, self.folder, self.failed, self.passed, self.log = name, tempfile.mkdtemp(prefix="switcher-%s-" % name), 0, 0, []
        number = PARTS.index(name)
        spec = dict(spec, server="localhost:%d" % (38800 + number), host=shutil.copy(spec["host"], os.path.join(self.folder, "game.archipelago")),
                    games=[dict(g, disc=own_cue(g["disc"], name)) for g in spec["games"] if g["label"] in SOME.get(name, g["label"])])
        self.slots, self.players, self.handlers = ([g[k] for g in spec["games"]] for k in ("label", "slot", "game"))
        self.count = len(self.slots)
        self.watched = [Watched(self.folder, slot) for slot in self.slots]
        self.session = switcher.Session(spec, lambda who, text: self.log.append("%.2f %s %s" % (time.time(), who, text)), 43800 + 10 * number, {
            "config": QUIET, "driver": {slot: script(self.folder, slot, "play") for slot in self.slots},
            "client": ["--deaths-reach-frozen"] if name == "control" else []})

    def check(self, good, what, detail=""):
        self.passed, self.failed = self.passed + bool(good), self.failed + (not good)
        print("%-8s %s  %s%s" % (self.name, "PASS" if good else "FAIL", what, "   " + str(detail) if detail != "" else ""), flush=True)
        return good

    def until(self, fn, seconds):
        end = time.time() + seconds
        while time.time() < end:
            for w in self.watched:
                w.read()
            if fn():
                return True
            time.sleep(0.01)
        return False

    def said(self, slot, words):
        return [line for line in self.session.games[self.slots.index(slot)].client.lines if words in line]

    def wake(self, i):
        """Switch, and return how long it took until the game ran."""
        self.until(lambda: False, 0.02)
        frame, began = self.watched[i].frame, time.time()
        self.session.activate(i)
        return time.time() - began if self.until(lambda: self.watched[i].frame > frame, 5) else None

    def alive(self, i):
        w = self.watched[i]
        return w.player == 1 and w.hp & 0x7F > 0

    def run(self):
        began = time.time()
        try:
            self.session.start()
            if self.check(self.until(lambda: all(w.ready for w in self.watched), 40), "all games are in their stages") and \
               self.check(self.until(lambda: all(self.said(s, "Running handler for " + h) for s, h in zip(self.slots, self.handlers)), 40), "each client has its own game"):
                here = lambda: all(any("%s (Team #1) playing" % p in line for line in self.session.server.lines) for p in self.players)
                self.check(self.until(here, 30), "everybody is logged in")
                self.until(lambda: False, 4)
                self.observer = Observer(self.session.spec["server"], self.players[0])
                getattr(self, self.name)()
                lost = [line for g in self.session.games for line in g.client.lines if re.search("ROM changed|Traceback|Exception|No handler", line)]
                self.check(not lost, "no client changed games or failed", lost[:3] or "")
                opened = [title for g in self.session.games for title in switcher.windows_of(g.client.p.pid).values() if title]
                self.check(not opened, "no client opened a window of its own", opened or "")
        except Exception as error:
            self.check(False, "the test itself: %r" % error)
        finally:
            left = self.session.stop()
            for g in self.session.games:
                if g.emulator and g.emulator.poll() is None:
                    g.emulator.terminate()
            self.check(not left, "the emulators closed normally", left or "")
        with open(os.path.join(HERE, "test-%s.log" % self.name), "w", encoding="utf-8") as f:
            f.write("\n".join(self.log))
        print("%-8s === %d passed, %d failed, %.0fs" % (self.name, self.passed, self.failed, time.time() - began), flush=True)
        return not self.failed

    # ---- the parts ------------------------------------------------------------
    def frozen_check(self):
        """The games that are not being played stand still."""
        self.until(lambda: False, 0.3)
        i, before = self.session.active, [w.frame for w in self.watched]
        self.until(lambda: False, 1.5)
        ran = [w.frame - b for w, b in zip(self.watched, before)]
        self.check(ran[i] > 60 and all(r == 0 for k, r in enumerate(ran) if k != i), "only %s runs" % self.slots[i], "frames in 1.5s: %s" % ran)

    def deaths(self):
        waiting = [0] * self.count
        for i in [*range(self.count), 0]:
            slot, w = self.slots[i], self.watched[i]
            self.wake(i)
            before = w.deaths
            self.until(lambda: False, 4)
            self.check(w.deaths == before and self.alive(i), "%s comes back alive" % slot, "%d deaths arrived while it was frozen" % waiting[i])
            if i == 0:
                self.frozen_check()
            self.observer.kill()
            self.check(self.until(lambda: w.deaths > before, PATIENCE.get(slot, 5)), "%s does die of one while it is being played" % slot)
            waiting = [0 if k == i else n + 1 for k, n in enumerate(waiting)]
            self.until(lambda: self.alive(i), 12)
        self.check([w.deaths for w in self.watched] == [2] + [1] * (self.count - 1), "nobody died more often than that", [w.deaths for w in self.watched])

    def escapes(self):
        """A real death, and an immediate escape into another game."""
        for n, i in enumerate(range(self.count)):
            j = (i + 1) % self.count
            self.wake(i)
            self.until(lambda: self.alive(i), 12)
            self.until(lambda: False, 1.2)
            before, heard = [w.deaths for w in self.watched], self.observer.deaths.count(self.players[i])
            self.watched[i].kill()
            self.until(lambda: self.watched[i].deaths > before[i], PATIENCE.get(self.slots[i], 5))
            self.until(lambda: False, 0.09 * n)                                 # between two of the client's looks
            self.wake(j)
            self.until(lambda: False, 2.5)
            self.until(lambda: self.alive(j), 8)                                # it may still be coming back from its own
            self.check(self.watched[j].deaths == before[j] and self.alive(j), "%s dies, and %s, switched to at once, lives" % (self.slots[i], self.slots[j]))
            self.wake(i)
            self.until(lambda: self.observer.deaths.count(self.players[i]) > heard, 6)
            self.check(self.observer.deaths.count(self.players[i]) > heard, "%s's own death is still sent to the others" % self.slots[i])
        self.check([w.deaths for w in self.watched] == [1] * self.count, "nobody died more often than that", [w.deaths for w in self.watched])

    def moment(self):
        """DeathLinks that arrive just as the games are being switched."""
        self.session.activate(0)
        self.until(lambda: False, 2)
        killed, tried, left = [], 0, {}
        for n in range(20):
            i, early = (self.session.active + 1) % self.count, (0.06, 0.03, 0.015, 0.005, 0, -0.1)[(n + n // 6) % 6]       # seconds before the switch
            w = self.watched[i].read()
            standing, before = self.alive(i), w.deaths
            if early > 0:
                self.observer.kill()
                time.sleep(early)
            left[self.session.active] = time.time()
            self.session.activate(i)
            if early <= 0:
                time.sleep(-early)
                self.observer.kill()
            self.until(lambda: False, 1.8)
            tried += standing
            # X2 may only now die of one it was told of while it was still being played, and that is right
            told = [float(line.split()[0]) for line in self.log if " %s DeathLink: test" % self.slots[i] in line]
            if standing and w.deaths > before and not (told and told[-1] <= left.get(i, 0) + 0.02):
                killed.append("%s %+.0f ms" % (self.slots[i], -1000 * early))
            if len(killed) == 2:
                break                                                           # that is proof enough
            self.until(lambda: self.alive(i), 8)
        self.check(tried >= 12 and not killed, "a DeathLink around the moment of switching does not kill the game switched to",
                   "%d tried, killed: %s" % (tried, ", ".join(killed) or "none"))

    def control(self):
        self.session.activate(0)
        self.until(lambda: False, 1.5)
        for i in [*range(1, self.count), 0]:
            playing = self.session.active
            hit = self.watched[playing].deaths
            self.observer.kill()                                                # i is frozen now
            # Leave the game being played only once it has recovered: a kill does nothing to someone already dying.
            self.until(lambda: self.watched[playing].deaths > hit, PATIENCE.get(self.slots[playing], 5))
            self.check(self.until(lambda: self.alive(playing), 12), "%s has recovered before it is frozen" % self.slots[playing])
            before = self.watched[i].deaths
            self.wake(i)
            self.check(self.until(lambda: self.watched[i].deaths > before, PATIENCE.get(self.slots[i], 6)), "without the rule, %s dies when it comes back" % self.slots[i])
            self.until(lambda: self.alive(i), 12)

    def items(self):
        for i in range(self.count):
            slot, w, other = self.slots[i], self.watched[i], (i + 1) % self.count
            self.session.activate(other)
            self.until(lambda: False, 1.5)
            before = w.life
            self.session.server.type("/send %s Heart Tank" % self.players[i])
            arrived = self.session.server.seen('sending "Heart Tank" to %s' % self.players[i], 5)
            self.until(lambda: False, 2)
            self.wake(i)
            self.until(lambda: False, 0.1)
            first, began = w.life, time.time()
            got = self.until(lambda: w.life > before, 8)
            self.check(arrived and first == before and got, "a Heart Tank sent to %s while frozen arrives when it is back" % slot,
                       "max life %d, then %d after %.1fs" % (first, w.life, time.time() - began))
            self.session.games[i].client.type("/received")
            self.check(self.until(lambda: self.said(slot, "received items"), 5), "a command typed to %s's client is answered" % slot)

    def cycling(self):
        self.session.activate(0)
        self.until(lambda: False, 1.5)
        self.frozen_check()
        ids = ",".join(str(g.emulator.pid) for g in self.session.games)
        ask = ["powershell", "-NoProfile", "-Command", "Get-Process -Id %s | Sort-Object {%s.IndexOf($_.Id)} | %% { '{0} {1}' -f $_.TotalProcessorTime.TotalMilliseconds, $_.WorkingSet64 }" % (ids, "(" + ids + ")")]
        first, a = subprocess.run(ask, capture_output=True, text=True).stdout.split("\n"), time.time()
        self.until(lambda: False, 5)
        second, b = subprocess.run(ask, capture_output=True, text=True).stdout.split("\n"), time.time()
        use = ["%s %.0f%% of a core, %.0f MB" % (s, (float(y.split()[0]) - float(x.split()[0])) / (b - a) / 10, int(y.split()[1]) / 2**20)
               for s, x, y in zip(self.slots, first, second)]
        print("%-8s note  playing %s: %s" % (self.name, self.slots[0], "; ".join(use)), flush=True)
        lost = lambda: sum("Lost connection" in line for g in self.session.games for line in g.client.lines)
        rng, times, before = random.Random(4), [], lost()
        for _ in range(40):
            times.append(self.wake(rng.choice([k for k in range(self.count) if k != self.session.active])))
            self.until(lambda: False, rng.uniform(0.05, 0.8))
        self.check(None not in times, "40 quick switches, every game ran again", "slowest %.0f ms, average %.0f ms" % (
            1000 * max(t or 9 for t in times), 1000 * sum(t or 9 for t in times) / len(times)))
        self.until(lambda: False, 6)                                            # a client gives up after 5 seconds
        self.check(lost() == before, "no client lost its game while switching", "%d before, %d after" % (before, lost()))
        self.frozen_check()


def main():
    quiet_config()
    known = multiworld.load_settings()
    path = os.path.join(known["multiworlds"], NAME, "session.json")
    wanted = sys.argv[1:] or ["boot"] + PARTS
    if not os.path.exists(path):
        yamls = tempfile.mkdtemp(prefix="switcher-yamls-")
        picks = []
        for game in GAMES:
            options = multiworld.default_yaml(game)
            options[game]["death_link"] = True
            picks.append((game, os.path.join(yamls, multiworld.short(game) + ".yaml")))
            multiworld.write_yaml(picks[-1][1], options)
        multiworld.create(NAME, picks, known)
    spec = multiworld.open_session(path)
    good = True
    try:
        if "boot" in wanted:
            os.makedirs(STATES, exist_ok=True)
            with ThreadPoolExecutor(5) as pool:
                good = all(pool.map(boot, spec["games"]))
        parts = [p for p in PARTS if p in wanted]
        if good and parts:
            with ThreadPoolExecutor(2) as pool:                                 # five emulators each; twenty at once was too much
                good = all(list(pool.map(lambda name: Part(name, spec).run(), parts)))
    finally:                                                                    # only ever this script's own, by name
        for folder in (os.path.dirname(path), os.path.join(switcher.BIZHAWK, "PSX", "SaveRAM"), os.path.join(switcher.BIZHAWK, "SNES", "SaveRAM")):
            for name in os.listdir(folder) if os.path.isdir(folder) else ():
                if name.startswith("Switcher part "):
                    os.remove(os.path.join(folder, name))
    print("ALL PASSED" if good else "NOT PASSED")
    return not good


if __name__ == "__main__":
    sys.exit(main())

"""The standalone copy in places people put things. Run package.py first.

    py -3.13 test_places.py [Game-Switcher.zip]         default: dist/Game-Switcher.zip

Needs mmx2, mmx3, mmx5 and mmx6.apworld in test-worlds/, and the originals of Mega Man 2 and X2.

Uses the packaged program and its own Python throughout, in a folder with accents and symbols in its name,
and with a temporary folder like that of a player called José.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ZIP = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "dist", "Game-Switcher.zip")
sys.path.insert(0, HERE)
import multiworld                                                               # noqa: E402
KNOWN = multiworld.load_settings()
passed = failed = 0


def check(good, what, detail=""):
    global passed, failed
    passed, failed = passed + bool(good), failed + (not good)
    print("PASS" if good else "FAIL", what, "  " + str(detail) if detail != "" else "", flush=True)
    return good


work = tempfile.mkdtemp(prefix="switcher-places-")
place = os.path.join(work, "José's Spiele & (1) 100% ok! ñ")
temp = os.path.join(work, "Temp José")
program_data = os.path.join(work, "ProgramData")
for folder in (place, temp):
    os.makedirs(folder)
with zipfile.ZipFile(ZIP) as z:
    z.extractall(place)
    longest = max(len(n) for n in z.namelist())
app = os.path.join(place, "Game Switcher")
check(longest < 170, "its longest path leaves room for a deep folder", "%d characters of 259" % longest)
environment = dict(os.environ, TEMP=temp, TMP=temp, ProgramData=program_data, LOCALAPPDATA=os.path.join(work, "Local"), PYTHONPATH="C:\\nonsense", PYTHONIOENCODING="utf-8")


def run(code, *args, folder=None, seconds=110):
    folder = folder or app
    done = subprocess.run([os.path.join(folder, "python", "python.exe"), "-c", "import sys, json; sys.path.insert(0, '.'); sys.dont_write_bytecode = True\n" + code, *args], cwd=folder,
                          env={k: v for k, v in environment.items() if k != "PYTHONPATH"}, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds)
    answers = [line[7:] for line in done.stdout.splitlines() if line.startswith("RESULT ")]
    return json.loads(answers[-1]) if answers else print(done.stdout[-700:], done.stderr[-1500:])


# ---- an Archipelago installation to find things in ----------------------------
archipelago = os.path.join(program_data, "Archipelago")
os.makedirs(os.path.join(archipelago, "custom_worlds"))
roms = os.path.join(work, "my roms")
os.makedirs(roms)
shutil.copy(KNOWN["roms"]["Mega Man X2"]["rom_file"], os.path.join(roms, "zwei é.sfc"))         # found by contents, not by name
zipped = os.path.join(work, "zipped")
os.makedirs(zipped)
with zipfile.ZipFile(os.path.join(zipped, "a game.zip"), "w") as z:
    z.write(KNOWN["roms"]["Mega Man 2"]["rom_file"], "Mega Man 2.nes")
bizhawk = KNOWN["bizhawk"]
with open(os.path.join(archipelago, "host.yaml"), "w", encoding="utf-8") as f:
    f.write("bizhawkclient_options:\n  emuhawk_path: '%s\\EmuHawk.exe'\nmmx2_options:\n  rom_file: '%s\\zwei é.sfc'\n" % (bizhawk, roms))


def world(source, target, code="", **changes):
    """A copy of a world with a changed manifest, and more code at its end."""
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name.count("/") == 1 and name.endswith("/archipelago.json"):
                data = json.dumps({**json.loads(data.decode("utf-8-sig")), **changes}).encode()
            if code and name.count("/") == 1 and name.endswith("/__init__.py"):
                data += code.encode()
            new.writestr(name, data)


worlds = os.path.join(HERE, "test-worlds")
for name in ("mmx2", "mmx5"):
    shutil.copy(os.path.join(worlds, name + ".apworld"), os.path.join(archipelago, "custom_worlds"))
world(os.path.join(worlds, "mmx6.apworld"), os.path.join(archipelago, "custom_worlds", "mmx6.apworld"), world_version="99.0.0")
downloads = os.path.join(work, "Downloads", "deeper")
os.makedirs(downloads)
shutil.copy(os.path.join(worlds, "mmx6.apworld"), downloads)
world(os.path.join(worlds, "mmx6.apworld"), os.path.join(downloads, "old.apworld"), world_version="0.0.1")

found = run("""
import finder, multiworld as m
empty = m.worlds()
loose, _ = m.other_worlds(finder.loose_apworlds([sys.argv[1]]))
six, why6 = m.add_worlds(loose)
new, newer = m.other_worlds(finder.apworlds())
games, why = m.add_worlds(new)
known = m.load_settings(); known["bizhawk"] = finder.bizhawks()[0]
files, sure, packed = finder.games(known["bizhawk"], [], 1)
roms, _ = m.find_roms(sure, known, 30, sure)
m.save_settings(known)
print("RESULT " + json.dumps(dict(empty=[len(empty["games"]), list(empty["failed"])], own=len(m.obtainable()), loose=[m.about_world(p)[1] for p in loose], six=six, why6=why6, places=finder.archipelagos(), bizhawk=known["bizhawk"], games=games, why=why, newer=[n[1:] for n in newer], roms=roms, x2=known["roms"].get("Mega Man X2"))))
""", os.path.join(work, "Downloads"))
if check(found, "it runs in %s" % os.path.basename(place)):
    check(found["empty"] == [0, []] and found["own"] == 17, "it comes without any games", "%d, and %d of Archipelago's to choose from" % (found["empty"][0], found["own"]))
    check(found["loose"] == ["0.5.0"] and found["six"] == ["Mega Man X6"] and not found["why6"], "a world in Downloads is found, the newest of two", found["loose"])
    check(found["places"] == [archipelago], "Archipelago is found")
    check(os.path.normcase(found["bizhawk"]) == os.path.normcase(bizhawk), "BizHawk is found", found["bizhawk"][-20:])
    check(sorted(found["games"]) == ["Mega Man X2", "Mega Man X5"] and not found["why"], "the worlds in Archipelago are added", found["games"])
    check([n[0] for n in found["newer"]] == ["Mega Man X6"], "a newer world is noticed, not taken without asking", found["newer"])
    check("Mega Man X2" in found["roms"] and "zwei" in found["x2"]["rom_file"], "a game Archipelago knows is found, whatever its name")

# ---- worlds count on the packages an installed Archipelago has ------------------------------
lacking = run("""
import importlib
bad = []
for name in "bsdiff4 certifi colorama cymem docutils.io filetype jellyfish jinja2 markupsafe orjson pathspec PIL.Image platformdirs pygments pymem requests schema typing_extensions websockets win32api yaml maseya xxtea".split():
    try: importlib.import_module(name)
    except Exception as error: bad.append("%s: %r" % (name, error))
print("RESULT " + json.dumps(bad))
""")
check(lacking == [], "its Python has the packages of an installed Archipelago", lacking or "")

# ---- playing there, with real emulators -----------------------------------------
for name in ("test_games.py", "test_live.py", "test_driver.lua"):
    shutil.copy(os.path.join(HERE, name), app)
os.makedirs(os.path.join(app, "test-states"), exist_ok=True)
nes = run("""
import multiworld as m
m.obtain(["Mega Man 2"])
known = m.load_settings()
print("RESULT " + json.dumps(m.find_roms([sys.argv[1]], known)[0])); m.save_settings(known)
""", zipped)
check(nes and "Mega Man 2" in nes, "zipped games are found", nes)
played = subprocess.run([os.path.join(app, "python", "python.exe"), "-s", "test_games.py", "Mega Man X2", "Mega Man 2"], cwd=app, env={k: v for k, v in environment.items() if k != "PYTHONPATH"},
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=150)
last = [line for line in played.stdout.splitlines() if line.startswith("===")]
check(last and last[0].endswith(" 0 failed"), "two games are made, opened, frozen and picked up again there", (last or [played.stdout[-900:] + played.stderr[-900:]])[0])
for line in played.stdout.splitlines():
    if line.startswith("FAIL"):
        print("     ", line)

# ---- an older world, which still uses what Archipelago has given up ------------------------
outdated = os.path.join(work, "outdated.apworld")
world(os.path.join(worlds, "mmx3.apworld"), outdated, code="\n\nimport Utils\nUtils.get_options()\n")
shutil.copy(outdated, os.path.join(work, "mmx3.apworld"))                       # the file has to be called like the world
old = run("""
import multiworld as m
print("RESULT " + json.dumps(m.add_worlds([sys.argv[1]])))
""", os.path.join(work, "mmx3.apworld"))
check(old == [["Mega Man X3"], []], "an older world with outdated calls works, as in an installed Archipelago", old)

# ---- an installation in an unusual place, with its own games in it ------------------------
stream = os.path.join(work, "Stream", "Stream", "Archipelago")
os.makedirs(os.path.join(stream, "lib", "worlds"))
os.makedirs(os.path.join(stream, "custom_worlds"))
open(os.path.join(stream, "ArchipelagoLauncher.exe"), "wb").close()
for number in range(80):                                                        # compiled, and tied to that version
    with zipfile.ZipFile(os.path.join(stream, "lib", "worlds", "w%d.apworld" % number), "w") as z:
        z.writestr("w%d/__init__.pyc" % number, b"compiled")
        z.writestr("w%d/archipelago.json" % number, json.dumps({"game": "Game %d" % number, "maximum_ap_version": "0.6.7", "world_version": "1.0.0"}))
world(os.path.join(worlds, "mmx6.apworld"), os.path.join(stream, "custom_worlds", "mmx6.apworld"), world_version="98.0.0")
with open(os.path.join(work, "damaged.apworld"), "wb") as f:
    f.write(b"PK not really")
odd = run("""
import glob, os, shutil, time, finder, multiworld as m
began, games = time.time(), sorted(m.worlds()["games"])
loose = finder.loose_apworlds([sys.argv[1]])
theirs = [p for p in finder.apworlds() if "Stream" in p]
by_hand, why = m.add_worlds(glob.glob(os.path.join(sys.argv[1], "**", "lib", "worlds", "*.apworld"), recursive=True))
broken = m.add_worlds([sys.argv[2]])
took = time.time() - began
# stopped halfway: one world copied, the one it replaces put aside
folder = os.path.join(m.AP, "custom_worlds")
os.makedirs(m.ASIDE); shutil.move(os.path.join(folder, "mmx5.apworld"), m.ASIDE)
shutil.copy(sys.argv[2], os.path.join(folder, "mmx5.apworld")); shutil.copy(sys.argv[2], os.path.join(folder, "half.apworld"))
with open(os.path.join(m.ASIDE, "journal.json"), "w") as f: json.dump({"mmx5.apworld": "mmx5.apworld", "half.apworld": None}, f)
shutil.copy(glob.glob(os.path.join(sys.argv[1], "**", "w1.apworld"), recursive=True)[0], folder)        # and one that 0.1.0 left behind
put_aside = m.tidy()
print("RESULT " + json.dumps(dict(loose=loose, theirs=len(theirs), by_hand=by_hand, why=len(why), first=why[0], broken=broken, took=took, aside=put_aside,
      same=sorted(m.worlds()["games"]) == games, failed=m.worlds()["failed"])))
""", os.path.join(work, "Stream"), os.path.join(work, "damaged.apworld"))
check(odd and odd["loose"] == [] and odd["theirs"] == 1, "an Archipelago in an unusual place is found, and its built-in games are not offered")
check(odd and odd["by_hand"] == [] and odd["why"] == 80 and odd["took"] < 20, "picking all of those by hand is refused at once, with the reason", odd and "%.1fs: %s" % (odd["took"], odd["first"]))
check(odd and "damaged" in odd["broken"][1][0], "a damaged world is refused")
check(odd and odd["same"] and not odd["failed"] and odd["aside"] == ["w1.apworld"], "an interrupted adding is undone, and old leftovers are put aside")

# ---- Archipelago's own games ------------------------------------------------------------
own = run("""
import multiworld as m
before = list(m.worlds()["games"])
m.obtain(m.obtainable())
w = m.worlds()
print("RESULT " + json.dumps(dict(before=before, after=len(w["games"]), left=m.obtainable(), failed=w["failed"])))
""")
check(own and own["after"] == 21 and not own["left"] and not own["failed"], "all 17 of Archipelago's own games can be downloaded", own)

# ---- moving it --------------------------------------------------------------------
made = run("""
import multiworld as m
known = m.load_settings()
print("RESULT " + json.dumps(m.create("Before moving", [("Mega Man 2", None)], known, say=lambda t: None)))
""")
moved = os.path.join(work, "elsewhere")
os.rename(app, moved)
after = run("""
import os, multiworld as m
known = m.load_settings(); there = m.existing(known); spec = m.open_session(there[0][1])
print("RESULT " + json.dumps(dict(names=[t[0] for t in there], discs=[os.path.exists(g["disc"]) for g in spec["games"]], host=os.path.exists(spec["host"]),
      mm2=m.have(known, "Mega Man 2"), x2=m.have(known, "Mega Man X2"), ok=m.writable())))
""", folder=moved)
check(made and after and after["names"] == ["Before moving"] and all(after["discs"]) and after["host"], "moved elsewhere, its multiworlds are still there", after)
check(after and after["mm2"] and after["x2"], "and so are the games it knows")

# ---- where it cannot work -----------------------------------------------------------
subprocess.run(["icacls", moved, "/deny", "%s:(WD,AD)" % os.environ["USERNAME"]], capture_output=True)
denied = run("import multiworld as m\nprint('RESULT ' + json.dumps(m.writable()))", folder=moved)
subprocess.run(["icacls", moved, "/remove:d", os.environ["USERNAME"]], capture_output=True)
check(denied is False, "it notices a folder Windows protects")
alone = os.path.join(work, "opened inside the zip")
os.makedirs(alone)
shutil.copy(os.path.join(moved, "Game Switcher.bat"), alone)
bat = subprocess.run(["cmd", "/c", os.path.join(alone, "Game Switcher.bat")], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
check("Extract All" in bat.stdout and bat.returncode == 1, "started from inside the zip, it says to unpack it first")
shutil.rmtree(work, ignore_errors=True)
print("=== %d passed, %d failed" % (passed, failed))
sys.exit(failed > 0)

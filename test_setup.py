"""The setup window's logic, without showing it on the desktop and without an emulator.

Needs the worlds and originals of Mega Man 2, 3 and X2 to X6 in this copy.

    py -3.13 test_setup.py
"""
import os
import tempfile
import time

import finder
import multiworld
import setup_window as w

passed = failed = 0


def check(good, what, detail=""):
    global passed, failed
    passed, failed = passed + bool(good), failed + (not good)
    print("PASS" if good else "FAIL", what, "  " + str(detail) if detail != "" else "", flush=True)


def refused(fn):
    try:
        fn()
        return ""
    except multiworld.Problem as problem:
        return str(problem)


work = tempfile.mkdtemp(prefix="switcher-setup-")
plain_load = multiworld.load_settings
before_settings = plain_load()
multiworld.SETTINGS = os.path.join(work, "settings.json")     # yours is not touched
known = dict(plain_load(), multiworlds=os.path.join(work, "Multiworlds"))
known["bizhawk"] = finder.bizhawks()[0]
mine = before_settings["roms"]                                  # the originals you have: Mega Man 2 and 3, X2 to X6 are needed
known["roms"] = dict(mine)
X = ["Mega Man X", "Mega Man X2", "Mega Man X3", "MMX4", "Mega Man X5", "Mega Man X6"]
known["shown"] = X
multiworld.save_settings(known)
w.OPTIONS = os.path.join(work, "options")
os.makedirs(known["multiworlds"])

s = w.Setup()
s.withdraw()
for box in ("showerror", "showwarning", "showinfo", "askyesno", "askokcancel"):             # a real one would wait for a click for ever
    setattr(w.messagebox, box, lambda title, text="", box=box, **more: print("FAIL an unexpected %s: %s" % (box, text), flush=True))


def wait(seconds=60):
    end = time.time() + seconds
    s.update()
    while s.busy and not s.chosen and time.time() < end:
        s.update()
        time.sleep(0.02)
    s.update()


wait()
check([w.short(g) for g in s.rows] == ["X1", "X2", "X3", "X4", "X5", "X6"], "only the games chosen for the list are in it, in order")
check(str(s.rows["Mega Man X"]["tick"]["state"]) == "disabled" and str(s.rows["MMX4"]["tick"]["state"]) == "normal", "a game without its original cannot be ticked")

# every option of every game: standard value -> text -> value -> the same text
wrong = [(g, o["key"], w.to_text(o, o["default"])) for g, a in s.about.items() for group in a["groups"] for o in group["options"]
         if o["kind"] != "yaml" and w.to_text(o, w.from_text(o, w.to_text(o, o["default"]))) != w.to_text(o, o["default"])]
check(not wrong, "every standard option survives the form", wrong or "%d options" % sum(len(x["options"]) for a in s.about.values() for x in a["groups"]))

# the first start, and looking for everything
asked, told = [], []
yes, info, look = w.messagebox.askyesno, w.messagebox.showinfo, finder.games
w.messagebox.askyesno, w.messagebox.showinfo = lambda title, text: asked.append(text) or True, lambda title, text: told.append(text)
nes = [mine[g]["rom_file"] for g in ("Mega Man 2", "Mega Man 3")]
finder.games, finder.apworlds, finder.loose_apworlds = lambda *_: (nes, [], []), lambda: [], lambda: []
settings, multiworld.SETTINGS, s.known = multiworld.SETTINGS, os.path.join(work, "none yet.json"), dict(known, bizhawk="", roms={}, shown=[])
s._show_games(multiworld.worlds())
check("No games yet" in s.status["text"], "without games it says how to get some", s.status["text"])
s._first(multiworld.worlds())
wait()
check(asked and asked[0].startswith("Welcome"), "the first start offers to look for everything")
check(told and "BizHawk 2.10" in told[0] and "Mega Man 2, Mega Man 3" in told[0], "and says what it found", told[0].replace("\n\n", " | ") if told else "")
check([w.short(g) for g in s.rows] == ["Mega Man 2", "Mega Man 3"] and os.path.exists(multiworld.SETTINGS), "which goes into the list")
asked.clear()
s._first(multiworld.worlds())
check(not asked, "it asks only once")
finder.games = lambda *_: ([], [], ["C:/Games/Mega Man 2 (USA).7z", "C:/Games/Holiday photos.rar"])
s.known["roms"] = {}
s._auto()
wait()
check("Not found: Mega Man 2, Mega Man 3" in told[-1] and "Mega Man 2 (USA).7z" in told[-1] and "Holiday" not in told[-1], "finding nothing, it says what to do", told[-1].replace("\n\n", " | "))
w.messagebox.askyesno, w.messagebox.showinfo, finder.games, multiworld.SETTINGS = yes, info, look, settings
s.known = dict(known, shown=list(X))
s._show_games(multiworld.worlds())

# an original that is not the one the world knows
other, questions, choose = os.path.join(work, "another version.sfc"), [], w.filedialog.askopenfilename
with open(other, "wb") as f:
    f.write(b"not it" * 9999)
w.filedialog.askopenfilename = lambda **_: other
for answer in (False, True):
    w.messagebox.askyesno = lambda title, text, **_: questions.append(text) or answer
    s._choose("Mega Man X")
    wait()
    check(s._have("Mega Man X") == answer and len(questions) == 1 + answer and "Use it anyway?" in questions[-1], "a file that does not fit is %s" % ("used if that is wanted" if answer else "not used without asking"))
s.known["roms"].pop("Mega Man X", None)
w.filedialog.askopenfilename = choose
s._show_games(multiworld.worlds())

# the list of games
p = s._pick()
p.withdraw()
check(set(p.ticks) == set(multiworld.worlds()["games"]) and set(p.wanted) == set(multiworld.OWN_GAMES) - set(p.ticks) and sum(t.get() for t in p.ticks.values()) == 6,
      "the games that are here, and Archipelago's own, can be chosen", "%d here, %d to download" % (len(p.ticks), len(p.wanted)))
w.messagebox.askyesno = lambda *a, **k: False
p.ticks["Mega Man 2"].set(True), p.ticks["Mega Man X"].set(False)
p._done()
check([w.short(g) for g in s.rows] == ["X2", "X3", "X4", "X5", "X6", "Mega Man 2"] and s.known["shown"] == sorted(s.rows), "and the list follows", [w.short(g) for g in s.rows])
before = sorted(os.listdir(os.path.join(multiworld.AP, "custom_worlds")))
import zipfile
bad = os.path.join(work, "broken.apworld")
with zipfile.ZipFile(bad, "w") as z:
    z.writestr("broken/__init__.py", "import a_package_nobody_has\nclass Client(BizHawkClient): pass\n")
why = multiworld.add_worlds([bad])
check(why[0] == [] and "No module named 'a_package_nobody_has'" in why[1][0], "a broken .apworld is refused, and it says why", why[1])
own_client = os.path.join(work, "otherclient.apworld")
with zipfile.ZipFile(own_client, "w") as z:
    z.writestr("otherclient/__init__.py", "from worlds.AutoWorld import World, WebWorld\nfrom BaseClasses import Region\nclass W(World):\n    game = 'Other Client'\n    item_name_to_id = {'a': 1}\n    location_name_to_id = {'b': 1}\n")
check("client program of its own" in str(multiworld.add_worlds([own_client])), "a game with its own client is refused, and it says why")
check(sorted(os.listdir(os.path.join(multiworld.AP, "custom_worlds"))) == before, "and neither stays behind")

e = s._edit("MMX4")
e.withdraw()
check(e.result() == {"name": "X4", "game": "MMX4", "MMX4": {}}, "an untouched form changes nothing")
fields = {o["key"]: (o, t) for o, t in e.fields}
fields["character"][1].set("Zero")
fields["death_link"][1].set("On")
fields["starting_hp"][1].set("40")
e.name.delete(0, "end"), e.name.insert(0, "Zero4")
check(e.result() == {"name": "Zero4", "game": "MMX4", "MMX4": {"character": "zero", "death_link": True, "starting_hp": 40}}, "changed options are written as in any YAML", e.result())
fields["starting_hp"][1].set("9000")
check("goes from" in refused(e.result), "a number out of range is refused", refused(e.result).replace("\n", " "))
fields["starting_hp"][1].set("40")
e._save()
check(s.known["yamls"]["MMX4"] == os.path.join(w.OPTIONS, "X4.yaml") and s.rows["MMX4"]["options"]["text"] == "options set here", "saving uses them")

# a YAML from elsewhere, with weights, a comment, a trigger and somebody's name
own = os.path.join(work, "mine.yaml")
open(own, "w").write("name: Robin\ngame: Mega Man X6 # mine\ndescription: hello\nrequires:\n  version: 0.6.0\nMega Man X6:\n  death_link:\n    'true': 50\n    'false': 0\n  progression_balancing:\n    random: 10\n    30: 20\n")
s._use("Mega Man X6", own)
check(s.rows["Mega Man X6"]["options"]["text"] == "from mine.yaml", "a YAML of your own is used where it is")
e = s._edit("Mega Man X6")
e.withdraw()
shown = {o["key"]: t.get() for o, t in e.fields}
check(shown["death_link"] in ("On", "Yes") and shown["progression_balancing"].startswith("{"), "its weights are shown", (shown["death_link"], shown["progression_balancing"]))
after = e.result()
check(after["description"] == "hello" and after["requires"] == {"version": "0.6.0"} and after["Mega Man X6"]["progression_balancing"] == {"random": 10, 30: 20}, "and nothing in it is lost")
e.destroy()
check("no options for" in refused(lambda: multiworld.read_yaml(own, "MMX4")), "a YAML for another game is refused")

# the button
for game, row in s.rows.items():
    row["ticked"].set(game in ("Mega Man X2", "MMX4", "Mega Man X6", "Mega Man 2"))
open(os.path.join(work, "x2.yaml"), "w").write("name: Robin\ngame: Mega Man X2\nMega Man X2: {}\n")
s._use("Mega Man X2", os.path.join(work, "x2.yaml"))
s.name.delete(0, "end"), s.name.insert(0, "Setup test")
s._bizhawk_there = lambda: True
closed, s.destroy = s.destroy, lambda: None
at = time.time()
s._create()
wait(100)
check(s.chosen and os.path.exists(s.chosen), "one click makes the multiworld", "%.0fs" % (time.time() - at))
if s.chosen:
    spec = multiworld.open_session(s.chosen)
    check([(g["label"], g["slot"], g["client"]) for g in spec["games"]] == [("X2", "Robin", "snes"), ("X4", "Zero4", "bizhawk"), ("X6", "Robin-X6", "bizhawk"), ("Mega Man 2", "Mega Man 2", "bizhawk")],
          "with your names, and two of the same told apart", [(g["label"], g["slot"]) for g in spec["games"]])
    check(all(os.path.exists(g["disc"]) for g in spec["games"]) and os.path.exists(spec["host"]), "and every game patched")
    check([m[0] for m in multiworld.existing(s.known)] == ["Setup test"], "it is offered to continue with")
    check("already is" in refused(lambda: multiworld.create("Setup test", [("MMX4", None)], s.known)), "its name cannot be used twice")
closed()
__import__("shutil").rmtree(work, ignore_errors=True)
print("=== %d passed, %d failed" % (passed, failed))

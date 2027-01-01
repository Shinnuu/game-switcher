"""From picked games and their options to a multiworld the switcher can open.

Everything is made by Archipelago itself, in the copy in ap/, through ap_run.py. A multiworld is a
folder: the YAMLs it was made from, the seed, the patched games and session.json. Every multiworld
has its own name in its games' file names, because BizHawk names saves after them: a save from an
earlier seed must not turn up in a new one.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

import finder

HERE = os.path.dirname(os.path.abspath(__file__))
AP = os.path.join(HERE, "ap")
SETTINGS, MULTIWORLDS = os.path.join(HERE, "settings.json"), os.path.join(HERE, "Multiworlds")
NO_WINDOW = subprocess.CREATE_NO_WINDOW
ARCHIPELAGO = "18c3b19cfa513717f3fc4e1583e5e2bc75e3c670"      # the commit ap/ is made from
# The games that are part of Archipelago and can be played here, and where they are in it. None of them comes with this
# program: the ones the player picks are downloaded from Archipelago itself, at the same commit.
ALTTP, SM = ["worlds/alttp", "data/basepatch.bsdiff4", "data/default.apsprite", "data/tiles"], ["worlds/sm"]
OWN_GAMES = {
    "A Link to the Past": ALTTP, "Castlevania - Circle of the Moon": ["worlds/cvcotm"], "Castlevania 64": ["worlds/cv64"], "EarthBound": ["worlds/earthbound"],
    "Kirby's Dream Land 3": ["worlds/kdl3"], "Lufia II Ancient Cave": ["worlds/lufia2ac"], "Mario & Luigi Superstar Saga": ["worlds/mlss"],
    "Mega Man 2": ["worlds/mm2"], "Mega Man 3": ["worlds/mm3", "worlds/mm2"], "Pokemon Emerald": ["worlds/pokemon_emerald"],
    "Pokemon Red and Blue": ["worlds/pokemon_rb"], "SMZ3": ["worlds/smz3", *SM, *ALTTP], "Super Mario Land 2": ["worlds/marioland2"],
    "Super Mario World": ["worlds/smw"], "Super Metroid": SM, "Yoshi's Island": ["worlds/yoshisisland"], "Yu-Gi-Oh! 2006": ["worlds/yugioh06"],
}


class Problem(Exception):
    """Something to tell the player."""


def load_settings():
    """What the player chose. Files inside this folder are noted relative to it, so that it can be moved."""
    known = {"bizhawk": "", "multiworlds": MULTIWORLDS, "roms": {}, "yamls": {}, "picked": [], "shown": []}
    if os.path.exists(SETTINGS):
        try:
            with open(SETTINGS, encoding="utf-8") as f:
                known.update(json.load(f))
        except ValueError:
            os.replace(SETTINGS, SETTINGS + ".broken")                          # start afresh rather than not at all
    here = lambda path: os.path.normpath(os.path.join(HERE, path)) if path else path
    known["bizhawk"], known["multiworlds"] = here(known["bizhawk"]), here(known["multiworlds"])
    known["roms"] = {game: {name: here(path) for name, path in ({"rom_file": files} if isinstance(files, str) else files).items()} for game, files in known["roms"].items()}
    known["yamls"] = {game: here(path) for game, path in known["yamls"].items()}
    known["shown"] = known["shown"] or sorted(known["roms"])                    # from before there was a list
    return known


def save_settings(known):
    def there(path):
        inside = os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(HERE) + os.sep) if path else False
        return os.path.relpath(path, HERE) if inside else path
    kept = dict(known, bizhawk=there(known["bizhawk"]), multiworlds=there(known["multiworlds"]))
    kept["roms"] = {game: {name: there(path) for name, path in files.items()} for game, files in known["roms"].items()}
    kept["yamls"] = {game: there(path) for game, path in known["yamls"].items()}
    with open(SETTINGS + ".new", "w", encoding="utf-8") as f:
        json.dump(kept, f, indent=2)
    os.replace(SETTINGS + ".new", SETTINGS)


def writable(folder=HERE):
    """Whether a file can be made there. Not in Program Files. (Python's tempfile tries for hours before it says so.)"""
    path = os.path.join(folder, "write-test-%d.tmp" % os.getpid())
    try:
        with open(path, "x"):
            pass
        os.remove(path)
        return True
    except OSError:
        return False


def archipelago(*args, seconds=300):
    done = subprocess.run([sys.executable, os.path.join(HERE, "ap_run.py"), *args], cwd=AP, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=seconds, creationflags=NO_WINDOW,
                          env=dict(os.environ, SKIP_REQUIREMENTS_UPDATE="1", PYTHONIOENCODING="utf-8"))
    answers = [line for line in done.stdout.splitlines() if line.startswith("ANSWER ")]
    if done.returncode or not answers:
        text = done.stdout + "\n" + done.stderr
        errors = [line.strip() for line in text.splitlines() if re.match(r"\s*(\w+\.)*\w*(Error|Exception|Invalid\w*)\b.*:", line) and "EOFError" not in line]
        raise Problem("\n".join(dict.fromkeys(e.split(": ", 1)[-1] for e in errors[-4:])) or text[-800:])
    return json.loads(answers[-1][7:])


def short(game):
    """What a game is called here: its name, and the many that start alike by what tells them apart."""
    x = re.fullmatch(r"(?:Mega Man |MM)X(\d?)", game)
    return "X" + (x[1] or "1") if x else re.sub(r'[\\/:*?"<>|]', "", game).strip()


def player_name(game):
    """The same, as far as Archipelago's 16 characters go."""
    name = re.sub(r"[^\w -]", "", short(game))
    return name if len(name) <= 16 else name[:17].rsplit(" ", 1)[0][:16]


def default_yaml(game):
    return {"name": player_name(game), "game": game, game: {}}


def have(known, game):
    """Whether an original of the game is there. Some take one of several, like Red or Blue."""
    wanted = worlds()["games"][game]["roms"]
    return not wanted or any(os.path.exists(path) for name, path in known["roms"].get(game, {}).items() if name in wanted)


def read_yaml(path, game):
    """The options file as one dictionary, or a Problem if it is not one for this game."""
    import yaml
    try:
        with open(path, encoding="utf-8-sig") as f:
            documents = [d for d in yaml.safe_load_all(f) if d]
    except (OSError, yaml.YAMLError, UnicodeDecodeError) as error:
        raise Problem("%s cannot be read:\n%s" % (path, error))
    fits = [d for d in documents if isinstance(d, dict) and (d.get("game") == game or isinstance(d.get("game"), dict) and list(d["game"]) == [game])]
    if len(fits) != 1:
        raise Problem("%s has %s for %s." % (os.path.basename(path), "no options" if not fits else "more than one player", game))
    return fits[0]


def write_yaml(path, options):
    import yaml
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(options, f, sort_keys=False, allow_unicode=True)


def free_name(known):
    number = 1
    while os.path.exists(os.path.join(known["multiworlds"], "Multiworld %d" % number)):
        number += 1
    return "Multiworld %d" % number


def existing(known):
    """[(name, session file, games)], newest first."""
    found = []
    if os.path.isdir(known["multiworlds"]):
        for name in os.listdir(known["multiworlds"]):
            path = os.path.join(known["multiworlds"], name, "session.json")
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    found.append((os.path.getmtime(path), name, path, [g.get("label", g["slot"]) for g in json.load(f)["games"]]))
    return [entry[1:] for entry in sorted(found, reverse=True)]


def create(name, picks, known, say=print):
    """`picks` is [(game, YAML or None)]. Returns the new session file."""
    name = name.strip()
    if not re.fullmatch(r"[\w][\w .'()-]{0,59}", name) or name.endswith("."):
        raise Problem("Please use letters, numbers and spaces for the name.")
    folder = os.path.join(known["multiworlds"], name)
    if os.path.exists(folder):
        raise Problem("There already is a multiworld called %s." % name)
    missing = [short(game) for game, _ in picks if not have(known, game)]
    if missing:
        raise Problem("The original game is missing for: " + ", ".join(missing))
    if not picks:
        raise Problem("Pick at least one game.")

    size = sum(os.path.getsize(path) for game, _ in picks for path in known["roms"].get(game, {}).values() if os.path.exists(path))
    os.makedirs(known["multiworlds"], exist_ok=True)
    if shutil.disk_usage(known["multiworlds"]).free < size * 1.1 + 200 * 2**20:
        raise Problem("This needs %.1f GB of free space on %s." % (size * 1.1 / 2**30 + 0.2, os.path.splitdrive(known["multiworlds"])[0]))

    players = []
    for game, path in picks:
        options = read_yaml(path, game) if path else default_yaml(game)
        slot = options["name"] = str(options.get("name") or player_name(game))
        if slot.lower() in [p["name"].lower() for p in players]:                 # one player, the same name in every file
            ending = player_name(game)[:10]
            options["name"] = slot[:15 - len(ending)] + "-" + ending
        players.append(options)
    work = tempfile.mkdtemp(prefix="new-multiworld-")
    os.makedirs(folder)
    try:
        os.makedirs(os.path.join(folder, "players"))
        for number, ((game, _), options) in enumerate(zip(picks, players), 1):
            write_yaml(os.path.join(folder, "players", "%02d %s.yaml" % (number, short(game))), options)
        roms = os.path.join(work, "roms.json")
        with open(roms, "w", encoding="utf-8") as f:
            json.dump(known["roms"], f)                                         # all: some games are made from two others
        say("Generating the multiworld ...")
        archipelago("generate", roms, "--player_files_path", os.path.join(folder, "players"), "--outputpath", work)
        seeds = [f for f in os.listdir(work) if f.endswith(".zip")]
        if len(seeds) != 1:
            raise Problem("Archipelago made no multiworld.")
        with zipfile.ZipFile(os.path.join(work, seeds[0])) as z:
            z.extractall(folder)
        (host,) = [f for f in os.listdir(folder) if f.endswith(".archipelago")]
        patches = {}
        for file in os.listdir(folder):
            path = os.path.join(folder, file)
            if zipfile.is_zipfile(path) and file != host:
                with zipfile.ZipFile(path) as z:
                    if "archipelago.json" in z.namelist():
                        about = json.loads(z.read("archipelago.json"))
                        patches[about["player"]] = (about["game"], about["player_name"], path)
        if len(patches) != len(picks):
            raise Problem("Archipelago made %d of %d games." % (len(patches), len(picks)))
        say("Patching %d games ..." % len(patches))
        kinds = clients()

        def patch(entry):
            game, slot, path = entry
            label = short(game) if [g for g, _ in picks].count(game) == 1 else slot
            named = os.path.join(folder, "%s %s%s" % (name, re.sub(r'[\\/:*?"<>|]', "_", label), os.path.splitext(path)[1]))
            os.replace(path, named)
            made = archipelago("patch", roms, named)
            return {"label": label, "slot": slot, "game": game, "client": kinds[game], "disc": os.path.basename(made)}
        with ThreadPoolExecutor(4) as pool:                                     # a PlayStation disc takes 600 MB of memory
            games = list(pool.map(patch, [patches[n] for n in sorted(patches)]))
        path = os.path.join(folder, "session.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"host": host, "games": games}, f, indent=2)
        return path
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)                               # made just above
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


def worlds():
    """What ap_run.py describes. Kept until the installed worlds change."""
    folder = os.path.join(AP, "custom_worlds")
    built_in = sorted(os.listdir(os.path.join(AP, "worlds")))
    state = sorted((f, os.path.getsize(os.path.join(folder, f)), int(os.path.getmtime(os.path.join(folder, f)))) for f in os.listdir(folder))
    state, cache = json.dumps([state, built_in, os.path.getmtime(os.path.join(HERE, "ap_run.py"))]), os.path.join(HERE, "worlds.json")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            kept = json.load(f)
        if kept["state"] == state:
            return kept["worlds"]
    found = archipelago("describe")
    with open(cache, "w", encoding="utf-8") as f:
        json.dump({"state": state, "worlds": found}, f)
    return found


def clients():
    return {game: about["client"] for game, about in worlds()["games"].items()}


def find_roms(places, known, seconds=120, sure=None):
    """Looks in files and folders for every game's original, by contents. Returns (the games found, whether the time ran out).
    `sure` are the files to look at whatever they are called: those the player named, if not given."""
    files = []
    for place in places:
        files += [e.path for e in finder.walk([place], 4, time.time() + 30)] if os.path.isdir(place) else [place]
    names = {game: {game, "Mega Man " + short(game) if re.fullmatch(r"X\d", short(game)) else game, *(os.path.splitext(r["file"])[0] for r in about["roms"].values())}
             for game, about in worlds()["games"].items()}
    if "Mega Man X" in names:
        names["Mega Man X"].discard("Mega Man X1")                              # its file is called Mega Man X
    listed = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    with listed as f:
        json.dump(finder.likely([f for f in files if f.lower().endswith((*finder.ROMS, ".exe"))], names,
                                set(sure) if sure is not None else {p for p in places if os.path.isfile(p)}), f)
    try:
        answer = archipelago("find", listed.name, str(seconds), seconds=seconds + 120)
    finally:
        os.remove(listed.name)
    for game, files in answer["found"].items():
        known["roms"].setdefault(game, {}).update({name: os.path.abspath(path) for name, path in files.items()})
    return sorted(answer["found"]), answer["unfinished"]


def source(commit=ARCHIPELAGO):
    """Archipelago's source, as an opened zip."""
    try:
        with urllib.request.urlopen(urllib.request.Request("https://github.com/ArchipelagoMW/Archipelago/archive/%s.zip" % commit,
                                                           headers={"User-Agent": "game-switcher"}), timeout=60) as answer:
            return zipfile.ZipFile(io.BytesIO(answer.read()))
    except (OSError, zipfile.BadZipFile) as error:
        raise Problem("Archipelago could not be downloaded. Is there an internet connection?\n\n%s" % error)


def obtainable():
    """Archipelago's own games that are not here yet."""
    here = worlds()["games"]
    return [game for game in OWN_GAMES if game not in here]


def obtain(games):
    """Downloads these games' worlds from Archipelago."""
    with source() as z, tempfile.TemporaryDirectory(dir=HERE) as work:
        names = z.namelist()
        top = names[0].split("/")[0]
        for path in dict.fromkeys(path for game in games for path in OWN_GAMES[game]):
            target = os.path.join(AP, *path.split("/"))
            if os.path.exists(target):
                continue
            inside = "%s/%s" % (top, path)
            z.extractall(work, [name for name in names if name == inside or name.startswith(inside + "/")])
            shutil.move(os.path.join(work, *inside.split("/")), target)
    missing = [game for game in games if game not in worlds()["games"]]
    if missing:
        raise Problem("These were downloaded but could not be loaded: " + ", ".join(missing))


def about_world(path):
    """(game, version) of an .apworld, as far as it says."""
    try:
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if name.count("/") == 1 and name.endswith("/archipelago.json"):
                    about = json.loads(z.read(name).decode("utf-8-sig"))
                    return about.get("game"), str(about.get("world_version") or "0")
    except (OSError, ValueError, zipfile.BadZipFile):
        pass
    return None, "0"


def runnable(path):
    """Whether an .apworld looks like one for this, without running it: it uses one of the two clients."""
    try:
        with zipfile.ZipFile(path) as z:
            code = [z.read(name) for name in z.namelist() if name.endswith(".py")]
            return not code or any(re.search(rb"^class \w+\(.*(SNIClient|BizHawkClient)\b", text, re.M) for text in code)
    except (OSError, ValueError, zipfile.BadZipFile):
        return False


def number(text):
    return [int(part) for part in re.findall(r"\d+", text)][:3]


def other_worlds(paths):
    """Of the player's own .apworlds: ([new here], [(path, game, version here, newer version)])."""
    folder = os.path.join(AP, "custom_worlds")
    here = {about_world(os.path.join(folder, f)) for f in os.listdir(folder)}
    added, everything = dict(here), worlds()
    new, newer, seen = [], [], set()
    for path in sorted(paths, key=lambda p: number(about_world(p)[1]), reverse=True):                # the newest of several
        game, version = about_world(path)
        if game is None or game in seen or not runnable(path):
            continue
        seen.add(game)
        if game in added:
            if number(version) > number(added[game]):
                newer.append((path, game, added[game], version))
        elif game not in everything["games"]:
            new.append(path)
    return new, newer


def add_worlds(paths):
    """Installs .apworlds. Returns (their games, [why one is no use here])."""
    folder, before = os.path.join(AP, "custom_worlds"), worlds()
    aside = tempfile.mkdtemp(prefix="switcher-worlds-")
    here, put, why = {about_world(os.path.join(folder, f))[0]: f for f in os.listdir(folder)}, {}, []

    def undo(path):
        target, was = put.pop(path)
        os.remove(target)
        if was:
            shutil.move(os.path.join(aside, was), os.path.join(folder, was))
    for path in paths:
        target, was = os.path.join(folder, os.path.basename(path)), here.get(about_world(path)[0])
        was = was or (os.path.basename(path) if os.path.exists(target) else None)
        if was:
            shutil.move(os.path.join(folder, was), os.path.join(aside, was))
        shutil.copyfile(path, target)
        put[path] = target, was
    after = worlds()
    failed = [name for name in after["failed"] if name not in before["failed"]]
    if failed and len(put) > 1:                                                 # one by one, to keep the good ones
        for path in list(put):
            undo(path)
        found = []
        for path in paths:
            games, problems = add_worlds([path])
            found += games
            why += problems
        return found, why
    for path in list(put):
        game = about_world(path)[0]
        others = [g for g in after["others"] if g not in before["others"]]
        if failed:
            why.append("%s could not be loaded." % os.path.basename(path))
            undo(path)
        elif (game in others) if game else len(put) == 1 and others:
            why.append("%s has a client program of its own, so it cannot be frozen here. This works with games on Archipelago's BizHawk or SNES client." % (game or others[0]))
            undo(path)
    shutil.rmtree(aside, ignore_errors=True)
    after = worlds()
    return [g for g in after["games"] if g not in before["games"] or after["games"][g]["version"] != before["games"][g]["version"]], why


def open_session(path):
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    if spec.get("host"):
        spec["host"] = os.path.join(base, spec["host"])
    for game in spec["games"]:
        game["disc"] = os.path.join(base, game["disc"])
        game.setdefault("client", "bizhawk")
        game.setdefault("label", game["slot"])
    return dict(spec, path=os.path.abspath(path), name=spec.get("name") or os.path.basename(base))

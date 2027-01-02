"""Runs a job inside the switcher's own copy of Archipelago, where nothing may open a window.

    ap_run.py describe                                  what every game offers, as JSON
    ap_run.py find <files.json> <seconds>               which of these is which game's original, as JSON
    ap_run.py generate <roms.json> <Generate.py's arguments>
    ap_run.py patch <roms.json> <patch file>            prints the finished game

files.json is [[path, games it may be or null]]. roms.json is {game: {setting: path of the original}}. The answer is the last line, after "ANSWER ".
"""
import hashlib
import json
import os
import shutil
import sys
import time
import typing
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROMS = (".sfc", ".smc", ".bin", ".img", ".iso", ".nes", ".gb", ".gbc", ".gba", ".z64", ".n64", ".v64", ".gen", ".md", ".sms", ".pce", ".exe")
sys.path.insert(0, os.getcwd())
import settings                                                                 # noqa: E402
import Utils                                                                    # noqa: E402


def no_window(*args, **more):
    raise RuntimeError("the original game is missing or not the version this world needs")


for thing in list(vars(settings).values()):
    if isinstance(thing, type) and "browse" in vars(thing):
        thing.browse = classmethod(no_window)
Utils.open_filename = Utils.open_directory = Utils.messagebox = no_window
settings.skip_autosave = True

import Options                                                                  # noqa: E402
from worlds import failed_world_loads                                           # noqa: E402
from worlds.AutoSNIClient import AutoSNIClientRegister                          # noqa: E402
from worlds.AutoWorld import AutoWorldRegister                                  # noqa: E402
from worlds.Files import AutoPatchRegister                                      # noqa: E402
from worlds._bizhawk.client import AutoBizHawkClientRegister                    # noqa: E402

CLIENTS = {game: "snes" for game in AutoSNIClientRegister.game_handlers}
CLIENTS.update({game: "bizhawk" for games in AutoBizHawkClientRegister.game_handlers.values() for game in games})
# A game also needs a patch file: without one (Final Fantasy) there is nothing here to make it from.
WORLDS = {game: world for game, world in AutoWorldRegister.world_types.items() if game in CLIENTS and game in AutoPatchRegister.patch_types}


def originals(world):
    """{setting: its type} of the files a world asks the player for."""
    group = type(getattr(world, "settings", None))
    found = {}
    if issubclass(group, settings.Group):
        for name, kind in typing.get_type_hints(group).items():
            if isinstance(kind, type) and issubclass(kind, settings.FilePath) and not kind.is_exe:
                kind.browse = no_window                                         # some worlds bring their own
                found[name] = kind
    return found


def own_test(kind):
    return kind.validate.__func__ is not settings.FilePath.validate.__func__


def fits(kind, path, sums):
    wanted = {m.hex() if isinstance(m, bytes) else str(m).lower() for m in kind.md5s}
    if wanted & sums:
        return True
    if not own_test(kind) or wanted and os.path.getsize(path) > 64 * 2**20:
        return False
    try:                                                                        # its own test, on top of or instead of a list
        kind.validate(path)
        return True
    except Exception:
        return False


def describe_option(key, option):
    about = {"key": key, "name": getattr(option, "display_name", key.replace("_", " ").title()),
             "doc": "\n".join(line.strip() for line in (option.__doc__ or "").strip().splitlines()), "default": option.default}
    if isinstance(option.default, (set, frozenset)):
        about["default"] = sorted(option.default)
    if issubclass(option, Options.Choice):
        named = sorted((value, name) for value, name in option.name_lookup.items() if isinstance(value, int))
        about.update(kind="choice", choices=[[name, option.get_option_name(value)] for value, name in named], free=issubclass(option, Options.TextChoice))
    elif issubclass(option, Options.Toggle):
        about.update(kind="choice", choices=[["false", "Off"], ["true", "On"]], default="true" if option.default else "false")
    elif issubclass(option, Options.Range):
        about.update(kind="range", low=option.range_start, high=option.range_end, named=dict(getattr(option, "special_range_names", {})))
    elif issubclass(option, (Options.OptionSet, Options.OptionList)) and option.valid_keys:
        about.update(kind="set", keys=sorted(option.valid_keys))
    else:
        about.update(kind="yaml")
    if about["kind"] == "choice" and isinstance(option.default, int) and option.default in option.name_lookup and not issubclass(option, Options.Toggle):
        about["default"] = option.name_lookup[option.default]
    try:
        json.dumps(about["default"])
    except TypeError:
        about["default"] = None
    return about


def describe():
    games, failed = {}, {str(name): str(reason).strip() for name, reason in failed_world_loads.items()}
    for game, world in WORLDS.items():
        try:
            groups, seen = [], set()
            for level in (Options.Visibility.simple_ui, Options.Visibility.complex_ui):
                for name, options in Options.get_option_groups(world, level).items():
                    new = [describe_option(key, option) for key, option in options.items() if key not in seen]
                    seen.update(options)
                    if new:
                        there = next((g for g in groups if g["name"] == name), None)
                        there["options"].extend(new) if there else groups.append({"name": name, "options": new})
            about = {"client": CLIENTS[game], "groups": groups, "version": getattr(world.world_version, "as_simple_string", lambda: "")(),
                     "roms": {name: {"what": str(kind.description or "original game"), "file": str(kind.copy_to or ""), "checked": bool(kind.md5s) or own_test(kind)}
                              for name, kind in originals(world).items()}}
            json.dumps(about)
            games[game] = about
        except Exception as error:                                              # one odd world must not take the others with it
            failed[game] = "%s: %s" % (type(error).__name__, error)
    others = {game: "its world makes no patch file, so there is no game to prepare" if game in CLIENTS else "it has a client program of its own, so it cannot be frozen here"
              for game in AutoWorldRegister.world_types if game not in games and game not in failed and game != "Archipelago"}
    return {"games": games, "failed": failed, "others": others}


def checksums(stream, size):
    sums, start = [hashlib.md5()], stream.read(512)
    if size % 1024 == 512:                                                      # a SNES copier's header: with and without
        sums.append(hashlib.md5())
    if start.startswith(b"NES\x1a"):                                            # a NES file's header, likewise
        sums.append(hashlib.md5(start[16:]))
    sums[0].update(start)
    while block := stream.read(2**20):
        for one in sums:
            one.update(block)
    return {one.hexdigest() for one in sums}


def find(files, seconds):
    """{"found": {game: {setting: path}}, "unfinished": whether the time ran out}. Of a zip, only what fits is unpacked."""
    found, until, unpacked = {}, time.time() + seconds, os.path.join(HERE, "originals")
    wanted = [(game, name, kind) for game, world in WORLDS.items() for name, kind in originals(world).items()]

    def register(path, sums):
        hits = [(game, name) for game, name, kind in wanted if name not in found.get(game, {}) and fits(kind, path, sums)]
        for game, name in hits:
            found.setdefault(game, {})[name] = path
        return hits
    for path, hint in files:
        if time.time() > until:
            return {"found": found, "unfinished": True}
        if hint and all(game in found for game in hint):
            continue
        try:
            if not path.lower().endswith(".zip"):
                if os.path.splitext(path)[1].lower() in ROMS:
                    with open(path, "rb") as f:
                        sums = checksums(f, os.path.getsize(path))
                    register(path, sums)
                continue
            with zipfile.ZipFile(path) as z:
                for entry in z.infolist():
                    if os.path.splitext(entry.filename)[1].lower() not in ROMS or not 0 < entry.file_size < 900 * 2**20:
                        continue
                    with z.open(entry) as f:
                        sums = checksums(f, entry.file_size)
                    if any({m.hex() if isinstance(m, bytes) else str(m).lower() for m in kind.md5s} & sums or hint and game in hint and own_test(kind)
                           for game, _, kind in wanted):
                        os.makedirs(unpacked, exist_ok=True)
                        out = os.path.join(unpacked, os.path.basename(entry.filename))
                        there = os.path.exists(out)
                        if not there or os.path.getsize(out) != entry.file_size:
                            with z.open(entry) as source, open(out, "wb") as target:
                                shutil.copyfileobj(source, target)
                        if not register(out, sums) and not there:
                            os.remove(out)
        except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, ValueError):
            pass                                                                # unreadable, or with a password
    return {"found": found, "unfinished": False}


def set_roms(path):
    with open(path, encoding="utf-8") as f:
        for game, files in json.load(f).items():
            kinds = originals(WORLDS[game]) if game in WORLDS else {}
            for name, file in files.items():
                if name in kinds:
                    setattr(WORLDS[game].settings, name, kinds[name](file))


job, *args = sys.argv[1:]
if job == "describe":
    answer = describe()
elif job == "find":
    with open(args[0], encoding="utf-8") as listed:
        answer = find(json.load(listed), float(args[1]))
elif job == "generate":
    set_roms(args[0])
    sys.argv = ["Generate.py", *args[1:]]
    import Generate
    import Main
    Main.main(*Generate.main())
    answer = "generated"
elif job == "patch":
    import Patch
    set_roms(args[0])
    answer = Patch.create_rom_file(args[1])[1]
print("ANSWER " + json.dumps(answer))

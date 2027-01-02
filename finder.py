"""Finds BizHawk, Archipelago and the player's games on this computer.

It only reads, and only when asked to. The places that are sure come first: where Windows, Archipelago
and BizHawk themselves noted these files. Then the folders people use, a few levels deep, for a limited time.
"""
import ctypes
import json
import os
import re
import string
import time
import winreg

HERE = os.path.dirname(os.path.abspath(__file__))
ROMS = (".sfc", ".smc", ".nes", ".gb", ".gbc", ".gba", ".z64", ".n64", ".v64", ".bin", ".img", ".iso", ".zip")
SKIP = {"windows", "appdata", "$recycle.bin", "system volume information", "node_modules", ".git", "programdata", "__pycache__", "windowsapps", "recovery"}
NOT_HERE = 0x1000 | 0x400000 | 0x40000                  # offline or only in the cloud: reading it would download it
TESTED = (2, 10)


def known_folder(number, otherwise):
    """Desktop, Documents and Downloads, wherever the player or OneDrive moved them."""
    class Guid(ctypes.Structure):
        _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]
    guid, path = Guid(), ctypes.c_wchar_p()
    ctypes.windll.ole32.CLSIDFromString("{%s}" % number, ctypes.byref(guid))
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) == 0 and path.value:
        return path.value
    return os.path.join(os.path.expanduser("~"), otherwise)


def usual_places(programs_too=False):
    near = [HERE]
    while len(near) < 3 and os.path.dirname(near[-1]) != near[-1]:
        near.append(os.path.dirname(near[-1]))                                  # the folder this was put in, and the one around it
    drives = [d + ":\\" for d in string.ascii_uppercase if ctypes.windll.kernel32.GetDriveTypeW(d + ":\\") == 3]
    own = [known_folder("374DE290-123F-4565-9164-39C4925E467B", "Downloads"), known_folder("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "Desktop"),
           known_folder("FDD39AD0-238F-46AF-ADB4-6C85480369C7", "Documents"), os.path.expanduser("~")]
    programs = [os.environ[v] for v in ("ProgramFiles", "ProgramFiles(x86)") if v in os.environ and programs_too]
    return list(dict.fromkeys(os.path.normpath(p) for p in near + own + programs + drives if os.path.isdir(p)))


def walk(places, levels, until, skip=SKIP):
    """Files below these, the nearest first, each folder once."""
    seen, now = set(), [(p, 0) for p in places]
    while now:
        later = []
        for folder, level in now:
            key = os.path.normcase(folder)
            if key in seen:
                continue
            seen.add(key)
            if time.time() > until:
                return
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                if level < levels and entry.name.lower() not in skip and not entry.is_junction():
                                    later.append((entry.path, level + 1))
                            elif not entry.stat(follow_symlinks=False).st_file_attributes & NOT_HERE:
                                yield entry
                        except OSError:
                            pass
            except OSError:
                pass
        now = later


def registry(root, path, names=False):
    """Values of a key, or the names of the keys in it."""
    try:
        with winreg.OpenKey(root, path) as key:
            count = winreg.QueryInfoKey(key)[0 if names else 1]
            return [winreg.EnumKey(key, i) if names else winreg.EnumValue(key, i)[:2] for i in range(count)]
    except OSError:
        return []


def version(path):
    """(2, 10) of an EmuHawk.exe."""
    size = ctypes.windll.version.GetFileVersionInfoSizeW(path, None)
    data, value, length = ctypes.create_string_buffer(size or 1), ctypes.c_void_p(), ctypes.c_uint()
    if not size or not ctypes.windll.version.GetFileVersionInfoW(path, 0, size, data) or not ctypes.windll.version.VerQueryValueW(data, "\\", ctypes.byref(value), ctypes.byref(length)):
        return 0, 0
    high = ctypes.cast(value, ctypes.POINTER(ctypes.c_ulong))[2]
    return high >> 16, high & 0xFFFF


def bizhawks(seconds=12):
    """Folders with a BizHawk, the best first: the version this was made with, otherwise the newest."""
    found = []

    def add(path):
        folder = os.path.normpath(os.path.dirname(path))
        if os.path.isfile(os.path.join(folder, "EmuHawk.exe")) and os.path.normcase(folder) not in map(os.path.normcase, found):
            found.append(folder)
    for name, _ in registry(winreg.HKEY_CURRENT_USER, r"Software\Classes\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"):
        if "emuhawk.exe" in name.lower():
            add(name[:name.lower().index("emuhawk.exe") + 11])
    for folder in archipelagos():
        path = (host(folder).get("bizhawkclient_options") or {}).get("emuhawk_path")
        if path:
            add(os.path.join(folder, str(path)))
    if not found:
        for entry in walk(usual_places(True), 4, time.time() + seconds):
            if entry.name.lower() == "emuhawk.exe":
                add(entry.path)
    return sorted(found, key=lambda f: (version(os.path.join(f, "EmuHawk.exe")) == TESTED, version(os.path.join(f, "EmuHawk.exe"))), reverse=True)


INSTALLED = []                                          # installations that were come across while looking for worlds


def archipelagos():
    """Folders with Archipelago's settings or worlds: its installation, and where it puts them if it may not write there."""
    places = [os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "Archipelago"), os.path.join(os.path.expanduser("~"), "Archipelago"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Archipelago")]
    for name in registry(winreg.HKEY_CLASSES_ROOT, "", names=True):
        if name.lower().startswith("archipelago"):
            for _, command in registry(winreg.HKEY_CLASSES_ROOT, name + r"\shell\open\command"):
                place = re.match(r'"?(.+?)\\Archipelago\w*\.exe', str(command), re.I)
                if place:
                    places.append(place[1])
    return [p for p in dict.fromkeys(map(os.path.normpath, places + INSTALLED)) if os.path.isfile(os.path.join(p, "host.yaml")) or os.path.isdir(os.path.join(p, "custom_worlds"))]


def host(folder):
    import yaml
    try:
        with open(os.path.join(folder, "host.yaml"), encoding="utf-8-sig") as f:
            return yaml.safe_load(f) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return {}


def apworlds():
    """The worlds the player added to Archipelago."""
    found = []
    for folder in archipelagos():
        for where in (os.path.join(folder, "custom_worlds"), os.path.join(folder, "worlds")):
            if os.path.isdir(where):
                found += [os.path.join(where, f) for f in sorted(os.listdir(where)) if f.lower().endswith(".apworld")]
    return found


def loose_apworlds(places=None, seconds=10):
    """Worlds that lie around, as in Downloads. They are programs, so the player is asked before they are used.
    An installation of Archipelago that turns up is noted instead: its own worlds only work there, and the ones
    added to it are for apworlds()."""
    found, own = [], os.path.normcase(HERE) + os.sep
    for entry in walk(places or usual_places(), 4, time.time() + seconds):
        name = entry.name.lower()
        if name == "archipelagolauncher.exe" and os.path.dirname(entry.path) not in INSTALLED:
            INSTALLED.append(os.path.dirname(entry.path))
        elif name.endswith(".apworld") and not os.path.normcase(entry.path).startswith(own):
            found.append(entry.path)
    inside = tuple(os.path.normcase(os.path.normpath(p)) + os.sep for p in archipelagos() + INSTALLED)
    return [path for path in found if not os.path.normcase(path).startswith(inside)]


def settings_of(bizhawk):
    try:
        with open(os.path.join(bizhawk, "config.ini"), encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def games(bizhawk, skip=(), seconds=20):
    """(files that may be an original; those Archipelago or BizHawk named; how many .7z or .rar there are)."""
    found, packed = {}, 0

    def add(path):
        if path.lower().endswith(".cue") and os.path.isfile(path):              # a disc is opened by its .cue
            with open(path, encoding="utf-8", errors="replace") as f:
                track = re.search(r'FILE\s+"(.+?)"', f.read(4096))
            path = os.path.join(os.path.dirname(path), track[1]) if track else path
        if os.path.isfile(path) and path.lower().endswith(ROMS):
            found.setdefault(os.path.normcase(os.path.normpath(path)), os.path.normpath(path))
    around = []
    for folder in archipelagos():
        for options in host(folder).values():
            for name, value in options.items() if isinstance(options, dict) else ():
                if "rom" in str(name) and isinstance(value, str):
                    add(os.path.join(folder, value))
        around.append(folder)
    for recent in (settings_of(bizhawk).get("RecentRoms") or {}).get("recentlist") or []:
        path = str(recent).split("*", 1)[-1]                                    # *OpenRom*C:\\... in some versions
        path = json.loads(path).get("Path", "") if path.startswith("{") else path
        add(path)
        around.append(os.path.dirname(path))
    sure = list(found.values())
    places = [p for p in around if os.path.isdir(p)] + usual_places()
    skip = [os.path.normcase(os.path.abspath(p)) + os.sep for p in skip]
    for entry in walk(places, 4, time.time() + seconds, SKIP | {"program files", "program files (x86)", "steamapps", "xboxgames"}):
        name = entry.name.lower()
        if any(os.path.normcase(entry.path).startswith(p) for p in skip):
            continue
        if name.endswith(ROMS) and 16 * 1024 <= entry.stat().st_size < 900 * 2**20:
            add(entry.path)
        elif name.endswith((".7z", ".rar")):
            packed += 1
    return list(found.values()), sure, packed


def has_playstation_bios(bizhawk):
    """A PlayStation BIOS is 512 KB. Without one BizHawk does not open a PlayStation game."""
    known = settings_of(bizhawk)
    paths = [str(p) for p in (known.get("FirmwareUserSpecifications") or {}).values()]
    entries = known.get("PathEntries") or {}
    for entry in entries.get("Paths", []) if isinstance(entries, dict) else entries:
        if entry.get("Type") == "Firmware":
            folder = os.path.join(bizhawk, entry.get("Path") or "Firmware")
            paths += [os.path.join(folder, f) for f in os.listdir(folder)] if os.path.isdir(folder) else []
    folder = os.path.join(bizhawk, "Firmware")
    paths += [os.path.join(folder, f) for f in os.listdir(folder)] if os.path.isdir(folder) else []
    return any(os.path.isfile(p) and os.path.getsize(p) == 512 * 1024 for p in paths)


def plain(text):
    """Pokémon Émeraude (USA).gba -> pokemonemeraude"""
    import unicodedata
    text = unicodedata.normalize("NFKD", re.sub(r"[(\[].*?[)\]]", "", text))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def likely(files, names, sure=()):
    """[[path, games it may be or None for any]], the likeliest first. `names` is {game: what its file may be called}.
    Large files are only worth reading if their name or their folder's says so."""
    keys = sorted(((plain(name), game) for game, several in names.items() for name in several if len(plain(name)) > 3), key=lambda k: -len(k[0]))
    ranked = []
    for path in files:
        if path in sure:
            ranked.append((0, 0, path, None))
            continue
        stem, folder = plain(os.path.splitext(os.path.basename(path))[0]), plain(os.path.basename(os.path.dirname(path)))
        for text, place in ((stem, 1), (folder, 2)):
            fitting = [(key, game) for key, game in keys if key in text]
            if fitting:
                longest = len(fitting[0][0])                                    # "megamanx5" is X5, not X
                ranked.append((place, len(text) - longest, path, sorted({game for key, game in fitting if len(key) == longest})))
                break
        else:
            if os.path.getsize(path) <= 64 * 2**20 and not path.lower().endswith((".bin", ".img", ".iso")):     # those are mostly other things
                ranked.append((3, os.path.getsize(path), path, None))
    return [[path, games] for _, _, path, games in sorted(ranked, key=lambda r: r[:3])]

"""Makes the Game Switcher something anyone can unpack and start, without Python.

    py -3.13 package.py [folder]        default: dist

Run make_ap.py first, in a fresh clone. Writes Game Switcher/, a zip of it and the guide: the program, its
copy of Archipelago, and a Python with the packages these and Archipelago's games use. No games or worlds, no
BIOS, no BizHawk, and nothing of this computer's settings.
"""
import base64
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from make_ap import ENGINE

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "dist")
APP = os.path.join(OUT, "Game Switcher")
FILES = ["setup_window.py", "switcher.py", "multiworld.py", "ap_run.py", "playing.py", "game_client.py", "snes_client.py", "play_window.py", "theme.py", "finder.py"]
# What the jobs of ap_run.py and the clients import, asked of Python itself. Archipelago imports some things only
# when they are needed, so every import written in its files counts, not only those that happen now.
USED = """
import ast, glob, json, os, sys
sys.path.insert(0, os.getcwd())
sys.argv = ["ap_run.py", "describe"]
__file__ = %r
exec(compile(open(__file__, encoding="utf-8").read(), __file__, "exec"))
import CommonClient, Generate, Main, MultiServer, Patch, SNIClient, worlds._bizhawk.context
sources = [open(path, encoding="utf-8-sig").read() for name in (
    "CommonClient MultiServer Generate Main Patch SNIClient Utils NetUtils Options BaseClasses Fill settings worlds/**/*"
    ).split() for path in glob.glob(name + ".py", recursive=True) if "test" not in path.replace("\\\\", "/").split("/")]
with open("imports.json") as f:
    names = set(json.load(f))
for source in sources:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names.add(node.module.split(".")[0])
for name in sorted(names - set(sys.stdlib_module_names) - {"kvui", "kivy", "kivymd", "ModuleUpdate", "test"}):       # no Kivy: no client opens a window
    try:
        __import__(name)
    except Exception as error:
        print("not installed here either:", name, repr(error)[:90])
found = set()
for module in list(sys.modules.values()):
    path = (getattr(module, "__file__", None) or "").replace("\\\\", "/")
    if "/site-packages/" in path:
        found.add(path.split("/site-packages/", 1)[1].split("/", 1)[0])
print("USED " + json.dumps(sorted(found)))
"""
START = r"""@echo off
if exist "%~dp0python\pythonw.exe" if exist "%~dp0ap\Generate.py" goto start
echo.
echo   Game Switcher is not unpacked yet.
echo.
echo   Close this window, right-click the zip file, choose "Extract All...",
echo   and open "Game Switcher.bat" in the folder that appears.
echo.
pause
exit /b 1
:start
set PYTHONHOME=
set PYTHONPATH=
set PYTHONNOUSERSITE=1
start "" "%~dp0python\pythonw.exe" "%~dp0setup_window.py"
"""
READ_ME = """GAME SWITCHER

Open "Game Switcher.bat". If Windows warns about it: "More info", then "Run anyway".
Everything else is in "Setup guide.pdf", next to this file.
"""


# Archipelago's window toolkit, and what only that needs. No client opens a window here.
NO_WINDOWS = re.compile(r"kivy|kivymd|kivy-.*|asyncgui|asynckivy|materialyoucolor")


def distributions():
    """Every package an installed Archipelago has, whether we use it or not: worlds count on them."""
    found, todo = {}, ["maseya-z3pr", "xxtea"]
    with open(os.path.join(HERE, "ap", "requirements.txt"), encoding="utf-8") as f:
        todo += [line for line in f if re.match(r"\w", line)]
    todo += ["docutils", "filetype", "pillow", "pygments", "requests"]           # these come with its window toolkit
    while todo:
        name = re.sub(r"[-_.]+", "-", re.match(r"[\w.-]+", todo.pop())[0]).lower()
        if name in found or NO_WINDOWS.fullmatch(name):
            continue
        try:
            found[name] = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            print("not installed here:", name)
            continue
        todo += [need for need in found[name].requires or [] if "extra ==" not in need]
    return found


def skip(*names):
    return shutil.ignore_patterns("__pycache__", "*.pyc", *names)


def guide(path):
    """SETUP.md as a PDF, with its pictures put in."""
    import md_to_pdf
    with open(os.path.join(HERE, "SETUP.md"), encoding="utf-8") as f:
        page = md_to_pdf.convert(f.read(), "Game Switcher Setup Guide")

    def picture(found):
        with open(os.path.join(HERE, "guide", found[1]), "rb") as f:
            return '<p><img style="max-width:100%%;max-height:66mm;display:block;margin:3mm auto" src="data:image/png;base64,%s"></p>' % base64.b64encode(f.read()).decode()
    page, count = re.subn(r'<p>!<a href="guide/(\S+?)">.*?</a></p>', picture, page)
    assert count == 3
    with tempfile.TemporaryDirectory() as work:
        with open(os.path.join(work, "guide.html"), "w", encoding="utf-8") as f:
            f.write(page)
        md_to_pdf.render(os.path.join(work, "guide.html"), path)


def main():
    games = {name for name in os.listdir(os.path.join(HERE, "ap", "worlds")) if os.path.isdir(os.path.join(HERE, "ap", "worlds", name))} - ENGINE - {"__pycache__"}
    games |= set(os.listdir(os.path.join(HERE, "ap", "custom_worlds")))
    if games:
        raise SystemExit("no games belong in the download, and ap/ has: %s. Build it from a fresh clone." % ", ".join(sorted(games)))
    done = subprocess.run([sys.executable, "-c", USED % os.path.join(HERE, "ap_run.py")], cwd=os.path.join(HERE, "ap"), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=120, env=dict(os.environ, SKIP_REQUIREMENTS_UPDATE="1", PYTHONDONTWRITEBYTECODE="1"))
    used = [line for line in done.stdout.splitlines() if line.startswith("USED ")]
    if not used:
        raise SystemExit(done.stdout[-1500:] + done.stderr[-1500:])
    packages = json.loads(used[0][5:])
    print("\n".join(line for line in done.stdout.splitlines() if line.startswith("not installed")))
    print("packages:", ", ".join(packages))
    if os.path.isdir(APP):
        shutil.rmtree(APP)                                                      # only ever written by this script
    os.makedirs(APP)
    base = sys.base_prefix
    shutil.copytree(base, os.path.join(APP, "python"), ignore=lambda folder, names: set(skip(
        "site-packages", "test", "tests", "idlelib", "ensurepip", "turtledemo", "lib2to3", "__phello__")(folder, names)) | (
        {"Doc", "include", "libs", "Scripts", "Tools", "share", "etc", "man"} & set(names) if os.path.samefile(folder, base) else set()))
    site = os.path.join(APP, "python", "Lib", "site-packages")
    os.makedirs(site)
    source = os.path.join(base, "Lib", "site-packages")
    for name in packages:
        path = os.path.join(source, name)
        shutil.copytree(path, os.path.join(site, name), ignore=skip("test", "tests")) if os.path.isdir(path) else shutil.copy(path, site)
    everything = distributions()
    print("and, as in an installed Archipelago:", ", ".join(sorted(everything)))
    for found in everything.values():                                           # their licences are among the files
        for file in found.files or []:
            path = os.path.normpath(str(found.locate_file(file)))
            inside = os.path.relpath(path, source)
            if not inside.startswith("..") and not re.search(r"(^|\\)(__pycache__|tests?|demos?)\\|\.(pyc|chm)$", inside) and os.path.isfile(path):
                target = os.path.join(site, inside)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy(path, target)
    for file in [*FILES, "icon.ico"]:
        shutil.copy(os.path.join(HERE, file), APP)
    shutil.copytree(os.path.join(HERE, "fonts"), os.path.join(APP, "fonts"))
    shutil.copytree(os.path.join(HERE, "ap"), os.path.join(APP, "ap"), ignore=skip(
        "logs", "host.yaml", "test", "WebHostLib", "output", "Players", "deploy", ".github", "*.apsave", "_persistent_storage.yaml",
        "icon.*", "mcicon.png", "yatta.*", "discord-mark-blue.png"))             # the last are logos, which are not ours to use
    with open(os.path.join(APP, "Game Switcher.bat"), "w", newline="\r\n") as f:
        f.write(START)
    with open(os.path.join(APP, "Read me first.txt"), "w", newline="\r\n") as f:
        f.write(READ_ME)
    with open(os.path.join(HERE, "LICENSE"), encoding="utf-8") as own, open(os.path.join(HERE, "CREDITS.md"), encoding="utf-8") as others:
        with open(os.path.join(APP, "Licences.txt"), "w", newline="\r\n", encoding="utf-8") as f:
            f.write(own.read() + "\n\n" + others.read())
    guide(os.path.join(APP, "Setup guide.pdf"))
    shutil.copy(os.path.join(APP, "Setup guide.pdf"), os.path.join(OUT, "Game-Switcher-Setup-Guide.pdf"))
    for folder, _, files in os.walk(APP):                                       # nothing of this computer may be in it
        for file in files:
            if file.endswith((".py", ".json", ".yaml", ".txt", ".bat", ".cfg")):
                with open(os.path.join(folder, file), encoding="utf-8", errors="replace") as f:
                    if os.path.expanduser("~").replace("\\", "/").lower() in f.read().replace("\\\\", "/").replace("\\", "/").lower():
                        raise SystemExit("this names your own folders: " + os.path.join(folder, file))
    path = shutil.make_archive(os.path.join(OUT, "Game-Switcher"), "zip", OUT, "Game Switcher")
    size = sum(os.path.getsize(os.path.join(folder, f)) for folder, _, files in os.walk(APP) for f in files)
    print("%s: %.0f MB, zipped %.0f MB" % (APP, size / 2**20, os.path.getsize(path) / 2**20))


if __name__ == "__main__":
    main()

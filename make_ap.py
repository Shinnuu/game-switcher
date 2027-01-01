"""Builds ap/, Game Switcher's own copy of Archipelago: the engine, and no games.

    py -3.13 make_ap.py

Takes Archipelago at a fixed commit and keeps what makes, serves and plays a multiworld. Every game is added
by the player. An ap/ that is already there is replaced, but the worlds added to it are kept.
"""
import ast
import json
import os
import shutil
import tempfile

from multiworld import AP, OWN_GAMES, source

FILES = ["LICENSE", "requirements.txt", "_speedups.pyx", "_speedups.pyxbld", "intset.h", *(name + ".py" for name in (
    "BaseClasses CommonClient Fill Generate Launcher Main ModuleUpdate MultiServer NetUtils Options Patch SNIClient Utils entrance_rando settings").split())]
LUA = ["base64.lua", "common.lua", "connector_bizhawk_generic.lua", "json.lua", "lua_5_3_compat.lua", "socket.lua", "x64", "x86"]
ENGINE = {"_bizhawk", "generic"}                # the worlds that are no games


def imports(folder):
    """What the Python files below it import."""
    found = set()
    for where, _, names in os.walk(folder):
        for name in names:
            if name.endswith(".py"):
                with open(os.path.join(where, name), encoding="utf-8-sig") as f:
                    for node in ast.walk(ast.parse(f.read())):
                        if isinstance(node, ast.Import):
                            found |= {alias.name.split(".")[0] for alias in node.names}
                        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                            found.add(node.module.split(".")[0])
    return found


def main():
    work = tempfile.mkdtemp(prefix="switcher-ap-")
    print("downloading Archipelago ...")
    with source() as z:
        z.extractall(work)
        whole = os.path.join(work, z.namelist()[0].split("/")[0])
    new = os.path.join(work, "ap")
    os.makedirs(os.path.join(new, "custom_worlds"))
    for name in FILES:
        shutil.copy(os.path.join(whole, name), new)
    shutil.copytree(os.path.join(whole, "rule_builder"), os.path.join(new, "rule_builder"))
    for name in LUA:
        path, target = os.path.join(whole, "data", "lua", name), os.path.join(new, "data", "lua", name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copytree(path, target) if os.path.isdir(path) else shutil.copy(path, target)
    shutil.copy(os.path.join(whole, "data", "options.yaml"), os.path.join(new, "data"))
    os.makedirs(os.path.join(new, "worlds"))
    for entry in os.scandir(os.path.join(whole, "worlds")):
        if entry.is_file():
            shutil.copy(entry.path, os.path.join(new, "worlds"))
        elif entry.name in ENGINE:
            shutil.copytree(entry.path, os.path.join(new, "worlds", entry.name))
    # The download brings its own Python, and the games that may be added need packages in it: see package.py
    wanted = set().union(*(imports(os.path.join(whole, path)) for paths in OWN_GAMES.values() for path in paths))
    with open(os.path.join(new, "imports.json"), "w") as f:
        json.dump(sorted(wanted), f)
    for kind in ("worlds", "custom_worlds"):                                    # what the player added
        for entry in os.scandir(os.path.join(AP, kind)) if os.path.isdir(os.path.join(AP, kind)) else ():
            target = os.path.join(new, kind, entry.name)
            if not os.path.exists(target) and entry.name != "__pycache__" and (entry.is_dir() or entry.name.endswith(".apworld")):
                shutil.copytree(entry.path, target) if entry.is_dir() else shutil.copy(entry.path, target)
    old = AP + ".old"
    if os.path.isdir(AP):
        os.rename(AP, old)                                                      # refused while anything uses it, and then nothing is lost
    shutil.move(new, AP)
    shutil.rmtree(old, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    print("done; games in it:", ", ".join(sorted(set(os.listdir(os.path.join(AP, "worlds"))) - ENGINE - {f for f in os.listdir(os.path.join(AP, "worlds")) if f.endswith(".py")}
                                                 | set(os.listdir(os.path.join(AP, "custom_worlds"))))) or "none")


if __name__ == "__main__":
    main()

"""Builds ap/, Game Switcher's own copy of Archipelago.

    py -3.13 make_ap.py

Takes Archipelago at a fixed commit, keeps every world that is played through its generic BizHawk client
or its SNES client and whatever those need, except those in multiworld.NOT_INCLUDED, and adds the worlds
in WORLDS, which are not part of it.
Worlds that were added to an ap/ already there are kept.
"""
import ast
import hashlib
import os
import re
import shutil
import tempfile
import urllib.request

from multiworld import ARCHIPELAGO, NOT_INCLUDED, source

HERE = os.path.dirname(os.path.abspath(__file__))
AP = os.path.join(HERE, "ap")
WORLDS = {
    "https://github.com/TheLX5/Archipelago/releases/download/mmx-v1.6.2/mmx.apworld":
        "e283852d39dbf6ec7a687f872e4ce5baf7521d760b4d798fd9f08b26d90b7647",
    "https://github.com/TheLX5/Archipelago/releases/download/mmx2-v2.0.7/mmx2.apworld":
        "157c3e3020feb156d1628ade971bac8dd4dd8b2b636436bc6dcc47863f41b27f",
    "https://github.com/TheLX5/Archipelago/releases/download/mmx3-v1.5.2/mmx3.apworld":
        "76f16c88deca16e26f498541bf345aab7961b9e1a4d95e1dc178026546486bce",
    "https://github.com/Shinnuu/Archipelago/releases/download/mmx4-v0.2.0/mmx4_ap.apworld":
        "80e5a0f6a3d71c6615e4112dc54e082c54919c8a42dea8b5f0b156a5252c0e5b",
    "https://github.com/Shinnuu/Archipelago/releases/download/mmx5-v0.7.6/mmx5.apworld":
        "7a14fcb30e99d759d620d4fe3cfb9babd0cf504abca7c80091e1570cf5b5071c",
    "https://github.com/Shinnuu/Archipelago/releases/download/mmx6-v0.5.0/mmx6.apworld":
        "00187752e8ce733add34310c2c21486284c8d6015e09ac221f68fd402abde2d5",
}


def download(address):
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "game-switcher"})) as answer:
        return answer.read()


def sources(folder):
    for where, _, names in os.walk(folder):
        for name in names:
            if name.endswith(".py"):
                with open(os.path.join(where, name), encoding="utf-8-sig") as f:
                    yield f.read()


def main():
    work = tempfile.mkdtemp(prefix="switcher-ap-")
    print("downloading Archipelago ...")
    with source() as z:
        z.extractall(work)
    new = os.path.join(work, "Archipelago-" + ARCHIPELAGO)
    worlds = os.path.join(new, "worlds")
    every = {name for name in os.listdir(worlds) if os.path.isdir(os.path.join(worlds, name))}
    code = {name: list(sources(os.path.join(worlds, name))) for name in every}
    keep = {name for name in every if any(re.search(r"^class \w+\((SNIClient|BizHawkClient)\)", text, re.M) for text in code[name])} | {"_bizhawk", "generic"}
    keep -= set(NOT_INCLUDED.values())
    while True:                                                                 # and the worlds these import from
        needed = {part for name in keep for text in code[name] for node in ast.walk(ast.parse(text)) if isinstance(node, (ast.Import, ast.ImportFrom))
                  for path in ([node.module or ""] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names])
                  for part in path.split(".")[1:2] if path.startswith("worlds.")} & every
        if needed <= keep:
            break
        keep |= needed
        if needed & set(NOT_INCLUDED.values()):
            raise SystemExit("an included world needs one that is not")
    for name in every - keep:
        shutil.rmtree(os.path.join(worlds, name))
    added = os.path.join(new, "custom_worlds")
    os.makedirs(added, exist_ok=True)
    here = os.path.join(AP, "custom_worlds")
    for name in os.listdir(here) if os.path.isdir(here) else ():
        if name.endswith(".apworld"):
            shutil.copy(os.path.join(here, name), added)
    for address, wanted in WORLDS.items():
        name = address.rsplit("/", 1)[1]
        if os.path.exists(os.path.join(added, name)):
            continue
        print("downloading", name, "...")
        data = download(address)
        if hashlib.sha256(data).hexdigest() != wanted:
            raise SystemExit("%s is not the file this expects" % address)
        with open(os.path.join(added, name), "wb") as f:
            f.write(data)
    old = AP + ".old"
    if os.path.isdir(AP):
        os.rename(AP, old)                                                      # refused while anything uses it, and then nothing is lost
    shutil.move(new, AP)
    shutil.rmtree(old, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    print("worlds:", ", ".join(sorted(keep)), "| added:", ", ".join(sorted(os.listdir(os.path.join(AP, "custom_worlds")))))


if __name__ == "__main__":
    main()

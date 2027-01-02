"""The switcher as it is really used, with real windows, keys and the X button, on test_live.py's multiworld.

    py -3.13 test_windows.py [keep]         keep: leave it open at the end

Only looks at windows of the switcher it started, and presses F11 only while one of them is in front.
"""
import atexit
import ctypes
import json
import mmap
import os
import subprocess
import sys
import time

import switcher as s

passed = failed = 0


def check(good, what, detail=""):
    global passed, failed
    passed, failed = passed + bool(good), failed + (not good)
    print("%5.1fs" % (time.time() - began), "PASS" if good else "FAIL", what, "  " + str(detail) if detail != "" else "", flush=True)
    return good


class Entry(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("usage", ctypes.c_ulong), ("pid", ctypes.c_ulong), ("heap", ctypes.c_size_t), ("module", ctypes.c_ulong),
                ("threads", ctypes.c_ulong), ("parent", ctypes.c_ulong), ("priority", ctypes.c_long), ("flags", ctypes.c_ulong), ("name", ctypes.c_wchar * 260)]


def started_by(owner):
    """{pid: name} of everything the switcher started and that still runs."""
    k, found, entry = s.kernel32, {}, Entry(size=ctypes.sizeof(Entry))
    k.CreateToolhelp32Snapshot.restype = k.OpenProcess.restype = ctypes.c_void_p
    shot = ctypes.c_void_p(k.CreateToolhelp32Snapshot(2, 0))
    more = k.Process32FirstW(shot, ctypes.byref(entry))
    while more:
        if entry.parent == owner:
            found[entry.pid] = entry.name
        more = k.Process32NextW(shot, ctypes.byref(entry))
    k.CloseHandle(shot)
    return found


def seconds_used(pid):
    k, times = s.kernel32, [ctypes.c_uint64() for _ in range(4)]
    handle = ctypes.c_void_p(k.OpenProcess(0x1000, False, pid))
    k.GetProcessTimes(handle, *map(ctypes.byref, times))
    k.CloseHandle(handle)
    return (times[2].value + times[3].value) / 1e7


def until(fn, seconds):
    end = time.time() + seconds
    while time.time() < end:
        got = fn()
        if got:
            return got
        time.sleep(0.02)
    return None


def press(key, held=None):
    """Only while one of the switcher's own windows is in front."""
    if s.user32.GetForegroundWindow() not in windows + [main]:
        return False
    event = s.user32.keybd_event
    if held:
        event(held, 0, 0, 0)
    event(key, 0, 0, 0), event(key, 0, 2, 0)
    if held:
        event(held, 0, 2, 0)
    return True


ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
path = os.path.join(s.load_settings()["multiworlds"], "Switcher test", "session.json")
spec = s.open_session(path)
count, labels = len(spec["games"]), [g["label"] for g in spec["games"]]
TITLE = "Game Switcher - " + spec["name"]
s.user32.FindWindowW.restype = ctypes.c_void_p
find = lambda: s.user32.FindWindowW(None, TITLE)
if find():
    raise SystemExit("the switcher is already open")
began = time.time()
# as the program starts, but never with a sound: whatever BizHawk's settings say, or if it has none yet
MUTED = """
import json, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import switcher
class Muted:
    def __getattr__(self, name):
        return getattr(subprocess, name)
    def Popen(self, command, **more):
        if isinstance(command, str) and "EmuHawk.exe" in command:
            path, config = command.split('--config="')[1].split('"')[0], {}
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    config = json.load(f)
            config.update(SoundEnabled=False, SoundVolume=0)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(config, f)
        return subprocess.Popen(command, **more)
switcher.subprocess = Muted()
switcher.ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
switcher.play(sys.argv[2])
"""
subprocess.Popen([sys.executable.replace("python.exe", "pythonw.exe"), "-c", MUTED, s.HERE, path])
main, pid = until(find, 20), ctypes.c_ulong()
if not check(main, "the switcher opened"):
    sys.exit(1)
s.user32.GetWindowThreadProcessId(main, ctypes.byref(pid))
owner = pid.value


def close():
    """With the X button, as a player does. Also if this test stops halfway: never leave it on somebody's screen."""
    if not s.windows_of(owner):
        return None
    s.user32.PostMessageW(main, s.WM_CLOSE, 0, 0)
    asked = until(lambda: next((h for h, t in s.windows_of(owner).items() if t == "Game Switcher"), None), 5)
    if asked:
        s.user32.PostMessageW(asked, 0x111, 1, 0)                   # OK
    return asked


if "keep" not in sys.argv:
    atexit.register(lambda: close() and until(lambda: not s.windows_of(owner), 40))
emulators = until(lambda: (lambda e: len(e) == count and e)(sorted(p for p, name in started_by(owner).items() if name == "EmuHawk.exe")), 60) or []
if not check(len(emulators) == count, "%d emulators opened" % count):
    sys.exit(1)
loud = [f for f in (os.path.join(s.plain_folder(), d, str(s.FIRST_PORT + i), "config.ini") for d in os.listdir(s.plain_folder()) if d.startswith("game-switcher-") for i in range(count))
        if os.path.exists(f) and os.path.getmtime(f) > began and json.load(open(f, encoding="utf-8"))["SoundEnabled"]]
check(not loud, "none of them makes a sound", loud or "")
channel = mmap.mmap(-1, s.CHANNEL_SIZE, tagname="GameSwitcher%d_%d" % (owner, s.FIRST_PORT), access=mmap.ACCESS_READ)
playing = lambda: bytes(channel[:5]).decode()
check(until(lambda: playing() != s.NOBODY, 60), "the first game is being played", "%.0fs after starting" % (time.time() - began))
def games_windows():
    return {h: (t, p) for p in emulators for h, t in s.windows_of(p).items() if spec["name"] in t and "BizHawk" in t}


check(until(lambda: len(games_windows()) == count and not any("Lua Console" in t for p in emulators for t in s.windows_of(p).values()), 60), "every game is open", "%.0fs after starting" % (time.time() - began))
titles = games_windows()
windows = [next((h for h, (t, _) in titles.items() if "%s %s" % (spec["name"], g["label"]) in t), None) for g in spec["games"]]
check(all(windows), "each has its window")
extra = [t for p, name in started_by(owner).items() if name.startswith("python") for t in s.windows_of(p).values() if t]
check(not extra, "no client window is open", extra or "")
check(not any("Lua Console" in t for p in emulators for t in s.windows_of(p).values()), "the Lua consoles are out of the way")
front = lambda i: s.user32.GetForegroundWindow() == windows[i]
check(until(lambda: front(0), 5), "it is in front")
emulators = [titles[w][1] for w in windows]                         # in the order of the games
time.sleep(1)
ports, now = {0: playing()}, 0
for what, key, held, to in [("F11", s.VK_F11, None, 1), ("F11", s.VK_F11, None, 2), ("Shift+F11", s.VK_F11, 0x10, 1),
                            *(("Ctrl+%d" % (i + 1), ord("1") + i, 0x11, i) for i in (*range(count - 1, -1, -1),))]:
    at, before = time.time(), playing()
    got = press(key, held) and until(lambda: front(to) and (playing() != before or to == now), 3) and "%.0f ms" % (1000 * (time.time() - at))
    good = got and ports.setdefault(to, playing()) == playing() and len(set(ports.values())) == len(ports)
    check(good, "%s goes to %s" % (what, labels[to]), got)
    now = to
    time.sleep(0.3)
places = [s.rect_of(w) for w in windows]
check(len(set(places)) == 1, "all sit in the same place", places[0] if len(set(places)) == 1 else places)
s.bring_forward(windows[1])
check(until(lambda: front(1) and playing() == ports[1], 3), "choosing %s's window by hand plays it" % labels[1])
s.bring_forward(main)
time.sleep(0.5)
press(s.VK_F11)
time.sleep(0.5)
check(playing() == ports[1] and s.user32.GetForegroundWindow() == main, "in another window F11 does nothing, and the game goes on")
s.bring_forward(windows[0])
until(lambda: front(0), 3)
use, frozen_at = [], {}
while len(frozen_at) < count - 1 and time.time() - began < 100:     # each has its 1500 frames to boot first
    before, at = [seconds_used(p) for p in emulators], time.time()
    time.sleep(2)
    use = [100 * (seconds_used(p) - b) / (time.time() - at) for p, b in zip(emulators, before)]
    for label, used in list(zip(labels, use))[1:]:
        if used < 12:
            frozen_at.setdefault(label, "%s after %.0fs" % (label, time.time() - began))
check(len(frozen_at) == count - 1, "the others are frozen once they have booted", "%s; now %% of a core: %s" % (", ".join(frozen_at.values()), ["%.0f" % u for u in use]))
s.bring_forward(main)
time.sleep(0.4)
left, top, right, bottom = s.rect_of(main)                          # a picture of the switcher's own window, nothing else
subprocess.run(["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Drawing; $b = New-Object Drawing.Bitmap %d,%d; "
                "[Drawing.Graphics]::FromImage($b).CopyFromScreen(%d,%d,0,0,$b.Size); $b.Save('%s')" % (
                    right - left, bottom - top, left, top, os.path.join(s.HERE, "test-states", "switcher.png"))])
s.bring_forward(windows[0])
if "keep" not in sys.argv:
    if check(close(), "closing it asks first"):
        at = time.time()
        check(until(lambda: not s.windows_of(owner), 40), "it closes", "%.1fs" % (time.time() - at))
        check(until(lambda: not started_by(owner), 10), "everything it started is closed", list(started_by(owner).values()) or "")
        written = [any(os.path.exists(os.path.join(s.BIZHAWK, kind, "SaveRAM", os.path.splitext(os.path.basename(g["disc"]))[0] + ".SaveRAM")) for kind in ("PSX", "SNES")) 
                   or g["disc"].endswith(".sfc") and open(g["disc"], "rb").read()[0x7FD8] == 0      # X3 has nothing to save to
                   for label, g in zip(labels, spec["games"])]
        check(all(written), "the memory cards were written", written)
print("=== %d passed, %d failed, %.0fs" % (passed, failed, time.time() - began))
sys.exit(failed > 0)

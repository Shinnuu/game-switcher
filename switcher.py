"""Keep several BizHawk games open at once and play one at a time.

    pyw -3.13 switcher.py <session.json>

Every game has its own emulator and its own Archipelago client. The one you play runs; the
others are frozen where you left them. F11 (Shift+F11 back) or a click of the right stick
goes to the next game, Ctrl+1, Ctrl+2 ... to a certain one, and so does clicking its window.

A frozen game's client stays logged in but neither reads nor writes the game. Items that
arrive wait until you come back, and DeathLinks are ignored (playing.py).
"""
import ctypes
import json
import mmap
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from urllib.parse import quote

from multiworld import AP, HERE, NO_WINDOW, PYTHON, load_settings, open_session, writable

BIZHAWK = load_settings()["bizhawk"]
CLIENTS = {"bizhawk": "game_client.py", "snes": "snes_client.py"}
CHANNEL_SIZE = 128                  # shared memory: the port of the game being played, since when, and the ports still booting
NOBODY = "-----"                    # in place of the port: leave every game alone
FIRST_PORT = 43755                  # clear of Archipelago's own range and of the live tests'
SERVER_PORT = 38790                 # for a multiworld run from here; the next free one
WARMUP, LONGEST = 1500, 7200        # frames a game in the background gets to boot: at least, and until its client knows it at most

# What the stock connector script needs. Each must match exactly once.
CONNECTOR_EDITS = [
    # a port per game, so a client cannot find the wrong one; and the freezing itself
    ("local SOCKET_PORT_FIRST = 43055\nlocal SOCKET_PORT_RANGE_SIZE = 5\n", """local SOCKET_PORT_FIRST = {port}
local SOCKET_PORT_RANGE_SIZE = 0

local switch_away = false       -- another game is being played
local switch_frozen = false
local switch_user_paused = false
local switch_sound = true
local switch_polls = 0
local switch_answered = false
local function switch_update ()
    local ok, told = pcall(comm.mmfRead, "{channel}", {size})
    local active = ok and told:sub(1, 5)
    local booting = ok and told:find("{port}", 20, true)
    if not ok or active == "-----" then
        switch_away = false
        switch_frozen = false
    elseif active == "{port}" then
        if switch_away and not switch_frozen then client.SetSoundOn(switch_sound) end
        if switch_frozen and not switch_user_paused then client.unpause() end
        switch_away = false
        switch_frozen = false
    else
        if not switch_away then
            switch_away = true
            switch_user_paused = client.ispaused()
            switch_sound = client.GetSoundOn()
            client.SetSoundOn(false)
        end
        if not switch_frozen and emu.framecount() >= (booting and {longest} or {warmup}) then
            switch_frozen = true
            client.SetSoundOn(switch_sound)
        end
        if switch_frozen and not client.ispaused() then client.pause() end
    end
end
"""),
    # messages wait until they can be seen
    ("if message_timer <= 0 and not message_queue:is_empty() then",
     "if message_timer <= 0 and not message_queue:is_empty() and not switch_away then"),
    # The SNES games ask for one value at a time, dozens of times, and one answer a frame made that seconds.
    # While questions keep coming, stay a few milliseconds longer.
    ("    -- Reset timeout timer\n    timeout_timer = 5\n", "    -- Reset timeout timer\n    timeout_timer = 5\n    switch_answered = true\n"),
    ("            repeat\n                send_receive()\n            until not locked\n", """            switch_answered = false
            repeat
                send_receive()
            until not locked
            local enough = socket.socket.gettime() + 0.006
            while switch_answered and current_state == STATE_CONNECTED and socket.socket.gettime() < enough do
                switch_answered = false
                client_socket:settimeout(0.002)
                repeat
                    send_receive()
                until not locked
                client_socket:settimeout(0)
            end
"""),
    # the frame counter stands still while frozen
    ("            if emu.framecount() % 30 == 0 then\n",
     "            switch_polls = switch_polls + 1\n            if switch_polls % 30 == 0 then\n"),
    # keep answering the client while no frames are being run
    ("    while true do\n        emu.frameadvance()\n    end\nend", """    while true do
        emu.yield()
        switch_update()
        if client.ispaused() then tick() end
    end
end"""),
]

user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetForegroundWindow.argtypes = []
for _name, _args in {
    "SetForegroundWindow": [wintypes.HWND], "BringWindowToTop": [wintypes.HWND], "IsWindowVisible": [wintypes.HWND],
    "IsIconic": [wintypes.HWND], "ShowWindow": [wintypes.HWND, ctypes.c_int], "GetWindowRect": [wintypes.HWND, ctypes.c_void_p],
    "GetWindowTextW": [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], "GetWindowThreadProcessId": [wintypes.HWND, ctypes.c_void_p],
    "PostMessageW": [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM],
    "SetWindowPos": [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT],
    "MonitorFromWindow": [wintypes.HWND, wintypes.DWORD], "GetMonitorInfoW": [wintypes.HANDLE, ctypes.c_void_p],
    "RegisterHotKey": [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT], "UnregisterHotKey": [wintypes.HWND, ctypes.c_int],
}.items():
    getattr(user32, _name).argtypes = _args
user32.MonitorFromWindow.restype = wintypes.HANDLE
SW_HIDE, SW_MINIMIZED_QUIETLY, SW_RESTORE, WM_CLOSE, WM_HOTKEY = 0, 7, 9, 0x10, 0x312
VK_F11, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT, RIGHT_STICK = 0x7A, 2, 4, 0x4000, 0x0080


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def windows_of(pid):
    """{handle: title} of a process's visible windows."""
    found = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def one(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(300)
            user32.GetWindowTextW(hwnd, title, 300)
            found[hwnd] = title.value
        return True
    user32.EnumWindows(one, 0)
    return found


def rect_of(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def fills_screen(hwnd):
    info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    m = info.monitor
    return rect_of(hwnd) == (m.left, m.top, m.right, m.bottom)


def bring_forward(hwnd):
    """Windows only lets the program that got the last input do this. A controller is not input to it, so
    borrow the right from the window in front."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    me, front = kernel32.GetCurrentThreadId(), user32.GetForegroundWindow()
    other = user32.GetWindowThreadProcessId(front, None) if front else 0
    joined = other and other != me and user32.AttachThreadInput(me, other, True)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    if joined:
        user32.AttachThreadInput(me, other, False)
    until = time.time() + 0.3
    while user32.GetForegroundWindow() != hwnd:
        if time.time() > until:
            return False
        time.sleep(0.005)
    return True


# What several games at once need, whatever the player's BizHawk is set to. Only the copies are changed.
SETTINGS = {
    "SingleInstanceMode": False,                # every game would end up in the first window
    "RunInBackground": True,                    # a game in the background would never boot
    "AcceptBackgroundInput": False, "AcceptBackgroundInputControllerOnly": False,       # every game would get every button
    "StartPaused": False, "RunLuaDuringTurbo": True,
    "RAHardcoreMode": False,                    # RetroAchievements' hardcore mode is not for scripts
}


def suitable(path, target):
    """Copies BizHawk's settings with what this needs."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            config = json.load(f)
        config.update({name: value for name, value in SETTINGS.items() if name in config})
        # The worlds of SNES games expect the save memory where Snes9x has it, and some games do not start in BSNES
        # without a firmware. Snes9x is BizHawk's own choice as well.
        config.get("PreferredCores", {})["SNES"] = "Snes9x"
        for name in ("RecentLua", "RecentLuaSession"):                          # not another script beside ours
            if isinstance(config.get(name), dict):
                config[name]["AutoLoad"] = False
        with open(target, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
    except (OSError, ValueError, AttributeError, TypeError):
        shutil.copy(path, target)


def plain_folder():
    """Somewhere to put BizHawk's scripts. Its Lua cannot open a path with letters like é, and such a name is often the player's own."""
    places = [tempfile.gettempdir(), os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "GameSwitcher"), os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "GameSwitcher")]
    for place in places:
        if place.isascii():
            try:
                os.makedirs(place, exist_ok=True)
                if writable(place):
                    return place
            except OSError:
                pass
    return places[0]


def free_ports(first, count):
    import socket
    found = []
    while len(found) < count:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", first))
                found.append(first)
            except OSError:
                pass
        first += 1
    return found


class Process:
    """A helper without a window. Its output goes to `say`."""
    def __init__(self, name, args, cwd, say):
        self.name, self.lines, self.say, self.linked, self.known = name, [], say, False, False
        self.p = subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW,
                                  env=dict(os.environ, SKIP_REQUIREMENTS_UPDATE="1", PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"))
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.lines.append(line.rstrip())
            if "Running handler for" in line or "Connected to BizHawk" in line:
                self.linked = True
                self.known = self.known or "Running handler for" in line
            elif "Lost connection to BizHawk" in line:
                self.linked = False
            if line.startswith("\x1e"):                       # playing.py: text with its colours, hints, progress
                try:
                    self.say(self.name, json.loads(line[1:]))
                    continue
                except ValueError:
                    pass
            self.say(self.name, line.rstrip())

    def type(self, text):
        self.p.stdin.write(text + "\n"), self.p.stdin.flush()

    def seen(self, words, seconds):
        until = time.time() + seconds
        while time.time() < until:
            if any(words in line for line in list(self.lines)):
                return True
            time.sleep(0.05)
        return False

    def stop(self):
        if self.p.poll() is None:
            self.p.terminate()
            self.p.wait(10)


class Game:
    def __init__(self, about, port):
        self.label, self.slot, self.disc, self.kind, self.port = about["label"], about["slot"], about["disc"], about["client"], port
        self.window = self.emulator = self.client = None


class Session:
    def __init__(self, spec, say, first_port=FIRST_PORT, test=None):
        """`test` is for test_live.py: {"config": path, "driver": {label: lua}, "client": [extra arguments]}. The
        emulators then stay minimised, and nothing is brought to the front."""
        self.spec, self.test, self.player = spec, test, (NOBODY, time.time())

        def heard(name, said):
            if isinstance(said, str) and "Running handler for" in said:
                self._tell()                                # one fewer to wait for
            say(name, said)
        self.say = heard
        ports = free_ports(first_port, len(spec["games"]))
        self.games = [Game(about, port) for about, port in zip(spec["games"], ports)]
        self.name = "GameSwitcher%d_%d" % (os.getpid(), first_port)
        self.channel = mmap.mmap(-1, CHANNEL_SIZE, tagname=self.name)
        self._tell(NOBODY)
        self.work = tempfile.mkdtemp(prefix="game-switcher-", dir=plain_folder())
        self.active, self.server, self.front, self.lock = None, None, None, threading.RLock()

    def _tell(self, who=None):
        if who is not None:
            self.player = who, time.time()
        booting = ",".join(str(g.port) for g in self.games if not (g.client and g.client.known))
        self.channel[:] = ("%s %.3f %s" % (*self.player, booting)).encode()[:CHANNEL_SIZE].ljust(CHANNEL_SIZE, b"\0")

    # ---- starting and stopping ----------------------------------------------
    def start(self):
        address = self.spec["server"] = self.spec.get("server") or "localhost:%d" % free_ports(SERVER_PORT, 1)[0]
        if self.spec.get("host"):
            self.server = Process("server", [*PYTHON, "MultiServer.py", "--host", "localhost",
                                             "--port", address.rsplit(":", 1)[1], self.spec["host"]], AP, self.say)
            if not self.server.seen("server listening", 40):
                raise RuntimeError("the Archipelago server did not start")
        for game in self.games:
            self._start_emulator(game)
            game.client = Process(game.label, [*PYTHON, os.path.join(HERE, CLIENTS[game.kind]), str(game.port),
                                              "archipelago://%s:None@%s" % (quote(game.slot), address), self.name,
                                              *(self.test or {}).get("client", ())], AP, self.say)
        if not self.test:
            for game in self.games:
                self._find_window(game)

    def _start_emulator(self, game):
        folder = os.path.join(self.work, str(game.port))
        lua = shutil.copytree(os.path.join(AP, "data", "lua"), os.path.join(folder, "lua"))
        script = os.path.join(lua, "connector_bizhawk_generic.lua")
        with open(script, encoding="utf-8") as f:
            text = f.read()
        for old, new in CONNECTOR_EDITS:
            if text.count(old) != 1:
                raise RuntimeError("Archipelago's connector script has changed; this no longer fits it:\n" + old)
            for word, value in {"{port}": game.port, "{channel}": self.name, "{warmup}": WARMUP, "{longest}": LONGEST, "{size}": CHANNEL_SIZE}.items():
                new = new.replace(word, str(value))
            text = text.replace(old, new)
        with open(script, "w", encoding="utf-8") as f:
            f.write(text)
        show = subprocess.STARTUPINFO()
        if self.test:
            both = os.path.join(folder, "both.luases")
            with open(both, "w") as f:
                f.write("1 %s\n1 %s\n" % (script, self.test["driver"][game.label]))
            script = both
            show.dwFlags, show.wShowWindow = subprocess.STARTF_USESHOWWINDOW, SW_MINIMIZED_QUIETLY
        # A copy each: BizHawk rewrites its settings as it closes, and several would overwrite each other's.
        config, own = os.path.join(folder, "config.ini"), (self.test or {}).get("config") or os.path.join(BIZHAWK, "config.ini")
        if os.path.exists(own):                         # a BizHawk that was never opened has none yet, and makes it
            suitable(own, config)
        game.emulator = subprocess.Popen('"%s" --config="%s" --lua="%s" "%s"' % (
            os.path.join(BIZHAWK, "EmuHawk.exe"), config, script, game.disc), cwd=BIZHAWK, startupinfo=show)

    def _find_window(self, game):
        until = time.time() + 60
        while time.time() < until and game.emulator.poll() is None:
            windows = windows_of(game.emulator.pid)
            consoles = [h for h, title in windows.items() if title.startswith("Lua Console")]
            mains = [h for h, title in windows.items() if "BizHawk" in title and h not in consoles]
            if mains and consoles:
                game.window = mains[0]
                for console in consoles:
                    user32.ShowWindow(console, SW_HIDE)
                return
            time.sleep(0.1)
        raise RuntimeError("no BizHawk window appeared for " + game.label)

    def stop(self):
        """Closes the emulators the way the X button does, which is what writes the memory cards."""
        for game in self.games:
            if game.emulator and game.emulator.poll() is None:
                for hwnd in [game.window] if game.window else windows_of(game.emulator.pid):
                    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        until, left = time.time() + 20, []
        for game in self.games:
            try:
                game.emulator and game.emulator.wait(max(0.1, until - time.time()))
            except subprocess.TimeoutExpired:
                left.append(game.label)
        for game in self.games:
            game.client and game.client.stop()
        if self.server:
            self.server.type("/save")
            time.sleep(2)
            self.server.stop()
        if not left:
            shutil.rmtree(self.work, ignore_errors=True)
        return left

    # ---- switching -----------------------------------------------------------
    def activate(self, index):
        with self.lock:
            before, self.active = self.active, index
            game = self.games[index]
            self._tell(game.port)
            if self.test:
                return True
            if before not in (None, index):
                old = self.games[before].window
                if not (user32.IsIconic(old) or fills_screen(old) or fills_screen(game.window)):
                    left, top, right, bottom = rect_of(old)         # same place, same size
                    user32.SetWindowPos(game.window, None, left, top, right - left, bottom - top, 0x14)
            if bring_forward(game.window):
                self.front = game.window
                return True
            self.say("switcher", "Windows did not let %s come to the front" % game.label)
            if before is not None:
                self.active = before
                self._tell(self.games[before].port)
            return False

    def follow(self, stop):
        """Hotkeys, the controller, and windows chosen by hand. Runs in its own thread until `stop` is set."""
        pad = ctypes.WinDLL("xinput1_4")
        state, message = (ctypes.c_ubyte * 16)(), wintypes.MSG()
        hotkeys, held, next_try = False, True, 0.0
        keys = [(1, 0, VK_F11), (2, MOD_SHIFT, VK_F11)] + [(10 + i, MOD_CONTROL, ord("1") + i) for i in range(min(9, len(self.games)))]
        while not stop.is_set():
            time.sleep(0.01)
            if self.active is None:
                continue
            front, windows, step = user32.GetForegroundWindow(), [g.window for g in self.games], 0
            here = front in windows
            if front != self.front:
                self.front = front
                if here and windows.index(front) != self.active:
                    self.activate(windows.index(front))
                    continue
            if here != hotkeys:                         # they stay ordinary keys everywhere else
                for number, extra, key in keys:
                    if here:
                        user32.RegisterHotKey(None, number, extra | MOD_NOREPEAT, key)
                    else:
                        user32.UnregisterHotKey(None, number)
                hotkeys = here
            while user32.PeekMessageW(ctypes.byref(message), None, WM_HOTKEY, WM_HOTKEY, 1):
                if message.wParam >= 10:
                    if self.games[message.wParam - 10].emulator.poll() is None:
                        self.activate(message.wParam - 10)
                else:
                    step = 1 if message.wParam == 1 else -1
            if time.time() >= next_try:
                if pad.XInputGetState(0, ctypes.byref(state)) == 0:
                    pressed = bool(int.from_bytes(bytes(state[4:6]), "little") & RIGHT_STICK)
                    if pressed and not held and here:
                        step = 1
                    held = pressed
                else:
                    held, next_try = True, time.time() + 2      # asking for an absent controller is slow
            if step:
                alive = [i for i, g in enumerate(self.games) if g.emulator.poll() is None]
                others = [i for i in alive if i != self.active]
                if others:
                    self.activate(min(others, key=lambda i: (step * (i - self.active)) % len(self.games)))


def play(path):
    """Opens a multiworld and stays until it is closed. Says so if it is open already."""
    spec = open_session(path)
    # two switchers on one multiworld would share its saves
    kernel32.CreateMutexW(None, False, "GameSwitcher " + spec["path"].lower().replace("\\", "/"))
    if ctypes.get_last_error() == 183:
        return "%s is open already." % spec["name"]
    events, stop = queue.Queue(), threading.Event()
    session = Session(spec, lambda name, text: events.put((name, text)))

    def run():
        try:
            session.start()
            session.activate(0)
            session.follow(stop)
        except Exception as error:
            events.put(("failed", str(error)))
    threading.Thread(target=run, daemon=True).start()
    from play_window import PlayWindow
    PlayWindow(session, events, stop).mainloop()


if __name__ == "__main__":
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    print(play(sys.argv[1]) or "")

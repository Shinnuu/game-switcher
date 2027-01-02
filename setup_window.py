"""Game Switcher's first window: continue with a multiworld, or pick games and make a new one.

    pyw -3.13 setup_window.py

Options are ordinary Archipelago YAMLs. Each game uses its standard options, a YAML of your own
(read again every time, wherever it is), or what was set in the form here, which is saved as a YAML
in options/ and can be used anywhere else.
"""
import ctypes
import gc
import os
import queue
import re
import shutil
import threading
import time
import tkinter as tk
import traceback
from tkinter import filedialog, messagebox, ttk

import yaml

import finder
import multiworld
import theme
from multiworld import HERE, Problem, player_name, short

OPTIONS = os.path.join(HERE, "options")
LOOKING = "Looking for your games. This can take a minute ..."
QUIET_GROUPS = ("Item & Location Options",)     # the same for every game, and rarely wanted


def brief(lines, most=4):
    return lines if len(lines) <= most else lines[:most] + ["... and %d more like these." % (len(lines) - most)]


# ---- between a YAML's values and what the form shows ------------------------
def to_text(option, value):
    if isinstance(value, dict) and option["kind"] != "yaml":                    # weights: {on: 50, off: 0}
        likely = [key for key, weight in value.items() if weight]
        if len(likely) != 1:
            return yaml.safe_dump(value, default_flow_style=True, width=10000).strip()
        value = likely[0]
    if option["kind"] == "choice":
        name = str(value).lower()
        return "Random" if name == "random" else dict(option["choices"]).get(name, str(value))
    if option["kind"] == "range":
        return str(value)
    if option["kind"] == "set":
        return ", ".join(map(str, value or ()))
    return "" if value in (None, "", [], {}) else yaml.safe_dump(value, default_flow_style=True, width=10000).replace("\n...", "").strip()


def from_text(option, text):
    text = text.strip()
    try:
        if text.startswith("{") and option["kind"] != "yaml":
            return yaml.safe_load(text)
        if option["kind"] == "choice" and option.get("free") and text.lower() not in [n for pair in option["choices"] for n in (pair[0], pair[1].lower())]:
            return text
        if option["kind"] == "choice":
            names = {shown.lower(): name for name, shown in option["choices"]} | {name: name for name, _ in option["choices"]}
            name = "random" if text.lower() == "random" else names[text.lower()]
            return {"true": True, "false": False}.get(name, name)
        if option["kind"] == "range":
            if text.lower() in option["named"] or text.lower().startswith("random"):
                return text.lower()
            if not option["low"] <= int(text) <= option["high"] and int(text) not in option["named"].values():
                raise ValueError
            return int(text)
        if option["kind"] == "set":
            return [part.strip() for part in text.split(",") if part.strip()]
        return yaml.safe_load(text) if text else (option["default"] if option["default"] in ([], {}, "") else [])
    except (KeyError, ValueError, yaml.YAMLError):
        raise Problem("%s cannot be \"%s\"." % (option["name"], text) + (
            "\nIt goes from %d to %d." % (option["low"], option["high"]) if option["kind"] == "range" else ""))


class Scrolled(ttk.Frame):
    """A frame that scrolls. Put things in .inside."""
    def __init__(self, parent, **more):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, background=theme.BACK, **more)
        bar = ttk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.pack(side="left", fill="both", expand=True)

        def scrolled(first, last):                          # the bar is only there when there is something to scroll
            bar.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                bar.pack_forget()
            elif not bar.winfo_manager():
                bar.pack(side="right", fill="y", before=self.canvas)
        self.bar = bar
        self.canvas.configure(yscrollcommand=scrolled)
        self.inside = ttk.Frame(self.canvas)
        item = self.canvas.create_window(0, 0, window=self.inside, anchor="nw")
        self.inside.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(item, width=e.width))
        self.bind("<Enter>", lambda _: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda _: self.unbind_all("<MouseWheel>"))

    def _wheel(self, event):
        if self.inside.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-event.delta // 120, "units")


class Editor(tk.Toplevel):
    def __init__(self, parent, game, about, options, saved):
        super().__init__(parent, background=theme.BACK)
        self.title("%s options" % game)
        self.geometry("1200x780")
        self.game, self.options, self.saved = game, options, saved
        top = ttk.Frame(self)
        top.pack(fill="x", padx=12, pady=8)
        ttk.Label(top, text="Player name").pack(side="left")
        self.name = ttk.Entry(top, width=18)
        self.name.insert(0, str(options.get("name") or player_name(game)))
        self.name.pack(side="left", padx=8)
        self.more = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Show item and location options", variable=self.more, command=self._show_more).pack(side="right")
        bottom = ttk.Frame(self)
        bottom.pack(side="bottom", fill="x", padx=12, pady=10)
        ttk.Button(bottom, text="Standard options", command=self._reset).pack(side="left")
        ttk.Button(bottom, text="Save a copy as YAML...", command=self._copy).pack(side="left", padx=8)
        ttk.Button(bottom, text="Save", command=self._save).pack(side="right")
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right", padx=8)
        self.help = tk.Text(self, width=40, wrap="word", relief="flat", padx=14, pady=10, font=theme.FONT, state="disabled", background=theme.LOW,
                            foreground=theme.WHITE, highlightthickness=0)
        self.help.tag_configure("name", font=theme.BOLD, foreground=theme.PRIMARY)
        self.help.pack(side="right", fill="y", padx=(0, 12))
        form = Scrolled(self)
        form.pack(side="left", fill="both", expand=True, padx=12)
        self.fields, self.quiet = [], []
        values = options.get(game) or {}
        for group in about["groups"]:
            box = ttk.LabelFrame(form.inside, text=group["name"])
            if group["name"] in QUIET_GROUPS:
                self.quiet.append(box)
            else:
                box.pack(fill="x", pady=6, padx=(0, 10))
            box.columnconfigure(1, weight=1)
            for row, option in enumerate(group["options"]):
                self._field(box, row, option, values.get(option["key"], option["default"]))
        self._describe(about["groups"][0]["options"][0])
        self.transient(parent)
        self.grab_set()

    def _field(self, box, row, option, value):
        label, text = ttk.Label(box, text=option["name"]), tk.StringVar(value=to_text(option, value))
        if option["kind"] == "set":
            field = ttk.Menubutton(box, textvariable=text, width=36)
            menu = tk.Menu(field, tearoff=False)
            ticks = {}

            def chosen():
                text.set(", ".join(key for key in option["keys"] if ticks[key].get()))
            for key in option["keys"]:
                ticks[key] = tk.BooleanVar(value=key in text.get().split(", "))
                menu.add_checkbutton(label=key, variable=ticks[key], command=chosen)
            text.trace_add("write", lambda *_: [tick.set(key in text.get().split(", ")) for key, tick in ticks.items()])
            field["menu"] = menu
        elif option["kind"] == "yaml":
            field = ttk.Entry(box, textvariable=text, width=38)
        else:
            named = [shown for _, shown in option["choices"]] if option["kind"] == "choice" else list(option["named"])
            field = ttk.Combobox(box, textvariable=text, values=named + ["Random" if option["kind"] == "choice" else "random"], width=36)
            field.unbind_class("TCombobox", "<MouseWheel>")                     # scrolling the form must not change an option
            if option["kind"] == "choice":
                field.bind("<Key>", lambda e: None if e.keysym in ("Tab", "Up", "Down", "Escape", "Return") or option.get("free") or text.get().startswith("{") else "break")
        label.grid(row=row, column=0, sticky="w", padx=8, pady=3)
        field.grid(row=row, column=1, sticky="e", padx=8, pady=3)
        for part in (label, field):
            part.bind("<Enter>", lambda _: self._describe(option), add="+")
        self.fields.append((option, text))

    def _describe(self, option):
        text = re.sub(r"(?<![\n.:])\n(?!\n|[-*] )", " ", option["doc"]) or "No description."       # the source code's line breaks
        if option["kind"] == "range":
            text += "\n\nFrom %d to %d." % (option["low"], option["high"])
        if option["kind"] == "yaml":
            text += "\n\nWritten as in a YAML, for example [a, b] or {a: 1}."
        self.help["state"] = "normal"
        self.help.delete("1.0", "end")
        self.help.insert("end", option["name"] + "\n\n", "name")
        self.help.insert("end", text.replace("**", "").replace("``", ""))
        self.help["state"] = "disabled"

    def _show_more(self):
        for box in self.quiet:
            box.pack(fill="x", pady=6, padx=(0, 10)) if self.more.get() else box.pack_forget()

    def _reset(self):
        for option, text in self.fields:
            text.set(to_text(option, option["default"]))

    def result(self):
        """The whole YAML: what it had, with the options that differ from the standard or were in it already."""
        old, new = self.options.get(self.game) or {}, {}
        for option, text in self.fields:
            if text.get() == to_text(option, old.get(option["key"], option["default"])):
                if option["key"] in old:
                    new[option["key"]] = old[option["key"]]                     # untouched, whatever the form made of it
            elif text.get() != to_text(option, option["default"]) or option["key"] in old:
                new[option["key"]] = from_text(option, text.get())
        name = self.name.get().strip()
        if not name or len(name) > 16:
            raise Problem("The player name needs 1 to 16 characters.")
        return {**self.options, "name": name, "game": self.game, self.game: {**{k: v for k, v in old.items() if k not in new}, **new}}

    def _write(self, path):
        try:
            multiworld.write_yaml(path, self.result())
            return True
        except Problem as problem:
            messagebox.showwarning("Options", str(problem), parent=self)
            return False

    def _copy(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".yaml", filetypes=[("YAML", "*.yaml")], initialfile=short(self.game) + ".yaml")
        path and self._write(path)

    def _save(self):
        os.makedirs(OPTIONS, exist_ok=True)
        path = os.path.join(OPTIONS, short(self.game) + ".yaml")
        if self._write(path):
            self.saved(path)
            self.destroy()


class Picker(tk.Toplevel):
    """Which games are in the list."""
    def __init__(self, parent):
        super().__init__(parent, background=theme.BACK)
        self.setup, self.new = parent, set()
        self.title("Choose games")
        self.geometry("620x700")
        ttk.Label(self, text="Tick the games you want in your list.", foreground=theme.SOFT, padding=(14, 12)).pack(anchor="w")
        bottom = ttk.Frame(self)
        bottom.pack(side="bottom", fill="x", padx=14, pady=12)
        ttk.Button(bottom, text="Add games (.apworld)...", command=self._add).pack(side="left")
        ttk.Button(bottom, text="Done", style="Go.TButton", command=self._done).pack(side="right")
        self.list = Scrolled(self)
        self.list.pack(fill="both", expand=True, padx=14)
        self.ticks, self.wanted = {}, {}
        self._fill()
        self.transient(parent)
        self.grab_set()

    def _fill(self):
        shown = {game for game, tick in self.ticks.items() if tick.get()} if self.ticks else set(self.setup.known["shown"]) | self.new
        for part in self.list.inside.winfo_children():
            part.destroy()
        self.list.inside.columnconfigure(0, weight=1)
        self.ticks = {}
        for row, game in enumerate(sorted(self.setup.about, key=self.setup._order)):
            self.ticks[game] = tk.BooleanVar(value=game in shown)
            ttk.Checkbutton(self.list.inside, text=short(game) if short(game) == game else "%s   (%s)" % (short(game), game), variable=self.ticks[game]).grid(row=row, column=0, sticky="w")
            have = self.setup._have(game)
            ttk.Label(self.list.inside, text="game found" if have else "", foreground=theme.TEXT["green"]).grid(row=row, column=1, sticky="e", padx=10)
        if not self.ticks:
            ttk.Label(self.list.inside, text="You have not added any games yet.").grid(row=0, column=0, sticky="w", pady=4)
        line = len(self.ticks) + 1
        ttk.Label(self.list.inside, text="Archipelago's own games (tick to download)", foreground=theme.PRIMARY, font=theme.BOLD).grid(
            row=line, column=0, columnspan=2, sticky="w", pady=(14, 4))
        already, self.wanted = {game for game, tick in self.wanted.items() if tick.get()}, {}
        for row, game in enumerate(sorted(multiworld.obtainable(), key=str.lower), line + 1):
            self.wanted[game] = tk.BooleanVar(value=game in already)
            ttk.Checkbutton(self.list.inside, text=game, variable=self.wanted[game]).grid(row=row, column=0, sticky="w")
        ttk.Label(self.list.inside, foreground=theme.SOFT, wraplength=520, justify="left", text="Not here: games with a client program of their own, which cannot be "
                  "frozen. For example MegaMan Battle Network 3, Ocarina of Time, The Legend of Zelda and Link's Awakening.").grid(
            row=line + 2 + len(self.wanted), column=0, columnspan=2, sticky="w", pady=(14, 8))

    def _add(self):
        paths = filedialog.askopenfilenames(parent=self, title="Archipelago worlds", filetypes=[("Archipelago world", "*.apworld")])
        if paths:
            self.add(list(paths))

    def add(self, paths):
        self.title("Adding worlds ...")
        self.configure(cursor="watch")
        self.update()
        new, why = multiworld.add_worlds(paths)
        self.title("Choose games")
        self.configure(cursor="")
        if why:
            messagebox.showwarning("Game Switcher", "\n\n".join(brief(why)), parent=self)
        self.setup.about = multiworld.worlds()["games"]
        self.new |= set(new)
        self._fill()
        for game in new:
            self.ticks[game].set(True)

    def _done(self):
        setup, wanted = self.setup, [game for game, tick in self.wanted.items() if tick.get()]
        setup.known["shown"] = sorted(game for game, tick in self.ticks.items() if tick.get())
        multiworld.save_settings(setup.known)
        self.destroy()

        def there(_):
            setup.known["shown"] = sorted({*setup.known["shown"], *wanted})
            multiworld.save_settings(setup.known)
            setup._show_games(multiworld.worlds())
            missing = [short(game) for game in setup.known["shown"] if not setup._have(game)]
            if missing and messagebox.askyesno("Game Switcher", "These still need the original game:\n\n%s\n\nLook for them on this computer now?" % ", ".join(missing)):
                setup._say(LOOKING)
                setup._work(lambda: setup._look_for_games(), setup._looked)
        if wanted:
            setup._say("Downloading from Archipelago ...")
            setup._work(lambda: multiworld.obtain(wanted), there)
        else:
            there(None)


class Setup(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Game Switcher")
        self.known, self.chosen, self.events, self.busy = multiworld.load_settings(), None, queue.Queue(), False
        self.about, self.rows, self.fresh, self.doing, self.since = {}, {}, set(), "", 0
        theme.apply(self)
        self.geometry("%dx%d" % (min(1240, self.winfo_screenwidth() - 40), min(860, self.winfo_screenheight() - 110)))
        # what has to stay in view, whatever there is above it, comes first
        ttk.Label(self, text="Version " + multiworld.VERSION, padding=(14, 0, 14, 8), foreground=theme.LINE).pack(side="bottom", anchor="e")
        self.status = ttk.Label(self, text="Looking at the installed games ...", padding=(14, 0, 14, 4), wraplength=980, justify="left", foreground=theme.SOFT)
        self.status.pack(side="bottom", fill="x")
        older = ttk.LabelFrame(self, text="Continue with")
        older.pack(fill="x", padx=14, pady=(12, 6))
        self.older = Scrolled(older, height=60)
        self.older.pack(fill="x", padx=2, pady=2)
        self.old = self.older.inside
        self.new = ttk.LabelFrame(self, text="New multiworld")
        self.new.pack(fill="both", expand=True, padx=14, pady=6)
        go = ttk.Frame(self.new)
        go.pack(side="bottom", fill="x", padx=8, pady=10)
        ttk.Label(go, text="Name").pack(side="left")
        self.name = ttk.Entry(go, width=30)
        self.name.insert(0, multiworld.free_name(self.known))
        self.name.pack(side="left", padx=8)
        self.go = ttk.Button(go, text="Create and play", style="Go.TButton", command=self._create)
        self.go.pack(side="right")
        tools = ttk.Frame(self.new)
        tools.pack(side="bottom", fill="x", padx=8, pady=(6, 0))
        self.auto = ttk.Button(tools, text="Set up automatically", command=self._auto)
        self.auto.pack(side="left", padx=(0, 8))
        self.pick = ttk.Button(tools, text="Choose games...", command=self._pick)
        self.pick.pack(side="left", padx=(0, 8))
        self.find = ttk.Button(tools, text="Find my games in a folder...", command=self._find)
        self.find.pack(side="left")
        self.bizhawk = ttk.Button(tools, text="Choose BizHawk...", command=self._bizhawk)
        self.bizhawk.pack(side="left", padx=8)
        self.games = Scrolled(self.new)
        self.games.pack(fill="both", expand=True, padx=8, pady=(6, 0))
        self.table = self.games.inside
        self._show_old()
        self._work(lambda: (multiworld.tidy(), multiworld.worlds())[1], self._first)
        self._listen()

    def _first(self, worlds):
        self._show_games(worlds)
        if not os.path.exists(multiworld.SETTINGS) and messagebox.askyesno(
                "Game Switcher", "Welcome! Shall I look for BizHawk, your games and your Archipelago worlds on this computer?\n\n"
                "It only looks, takes up to a minute, and sends nothing anywhere. You can also choose everything yourself."):
            self._auto()

    def report_callback_exception(self, *error):
        report(error[1])

    # ---- finding everything ----------------------------------------------------
    def _auto(self):
        self._say("Looking for BizHawk and Archipelago worlds ...")
        self._work(self._look, self._ask)

    def _say(self, text):
        self.events.put(lambda: self._doing(text))

    def _doing(self, text):
        self.doing, self.since = text, time.time()
        self.status["text"] = text

    def _look(self):
        """In the worker's thread: BizHawk and worlds."""
        if not os.path.isfile(os.path.join(self.known["bizhawk"], "EmuHawk.exe")):
            found = finder.bizhawks()
            self.known["bizhawk"] = found[0] if found else ""
        lying = finder.loose_apworlds()                                         # first: it may come across Archipelago
        new, newer = multiworld.other_worlds(finder.apworlds())
        games, why = multiworld.add_worlds(new, self._say) if new else ([], [])
        self.fresh = set(games)
        loose, _ = multiworld.other_worlds(lying)
        return [self._bizhawk_line(), *(["Added from your Archipelago: %s." % ", ".join(sorted(map(short, games)))] if games else []), *brief(why)], newer, loose

    def _ask(self, result):
        """What to do with the worlds that were found."""
        lines, newer, loose = result
        take = []
        if newer and messagebox.askyesno("Game Switcher", "Your Archipelago has newer versions of these:\n\n" + "\n".join(
                "%s: %s here, %s there" % (short(game), ours, theirs) for _, game, ours, theirs in newer) +
                "\n\nUse the newer ones here too? Multiworlds you have already begun will use them as well."):
            take += [path for path, *_ in newer]
        if loose and messagebox.askyesno("Game Switcher", "These Archipelago worlds are on this computer:\n\n" + "\n".join(
                "%s   (%s)" % (short(multiworld.about_world(path)[0]), os.path.dirname(path)) for path in loose[:12]) + ("\n..." if len(loose) > 12 else "") +
                "\n\nAdd them? Worlds are programs, so only add them if you trust where they came from."):
            take += loose
        self._work(lambda: self._look_for_games(lines, take), self._looked)

    def _look_for_games(self, lines=(), take=()):
        """In the worker's thread: the worlds that were agreed to, and the original games of all there are."""
        lines = list(lines)
        if take:
            games, why = multiworld.add_worlds(list(take), self._say)
            self.fresh |= set(games)
            lines += (["Added: %s." % ", ".join(sorted(map(short, games)))] if games else []) + brief(why)
        self._say(LOOKING)
        known = multiworld.worlds()["games"]
        if not known:
            return [], lines + ["You have no Archipelago worlds yet. \"Choose games...\" has Archipelago's own, and adds the .apworld files you have."]
        files, sure, packed = finder.games(self.known["bizhawk"], [self.known["multiworlds"], os.path.join(HERE, "originals")])
        found, _ = multiworld.find_roms(files, self.known, 40, sure)
        wanted = (set(self.known["shown"]) | self.fresh | set(found)) & set(known)          # not what only came along with another
        missing = [short(game) for game in wanted if not self._have(game)]
        if found:
            lines.append("Games found: %s." % ", ".join(sorted(map(short, found))))
        if missing:
            lines.append("Not found: %s. If you have them, press \"Find my games in a folder...\"." % ", ".join(sorted(missing)))
            names = multiworld.file_names([game for game in wanted if not self._have(game)])
            packed = [os.path.basename(path) for path, games in finder.likely(packed, names) if games]
            if packed:                                                          # only what may really be one of them
                lines.append("These may be some of them, but have to be unpacked or converted to .bin first: %s." % ", ".join(brief(packed)))
        return sorted(wanted), lines

    def _looked(self, result):
        games, lines = result
        self._found(games)
        messagebox.showinfo("Game Switcher", "\n\n".join(lines))

    def _bizhawk_line(self):
        if not self.known["bizhawk"]:
            return "BizHawk was not found. Get version 2.10, start it once, then press \"Choose BizHawk...\"."
        version = finder.version(os.path.join(self.known["bizhawk"], "EmuHawk.exe"))
        text = "BizHawk %d.%d: %s" % (*version, self.known["bizhawk"])
        return text if version in finder.WORKS else text + "\nThis was made with version %d.%d. Others may not work." % finder.TESTED

    # ---- doing things that take a while ----------------------------------------
    def _work(self, job, done):
        self.busy = True
        self._enable()
        gc.collect()                            # Tk's things may only be cleaned up by the thread that made them
        gc.disable()

        def run():
            try:
                result = job()
                self.events.put(lambda: done(result))
            except Problem as problem:
                self.events.put(lambda text=str(problem): self._failed(text))
            except Exception as error:
                self.events.put(lambda text=repr(error): self._failed(text))
        threading.Thread(target=run, daemon=True).start()

    def _listen(self):
        while not self.events.empty():
            self.events.get()()
        if self.busy and self.doing and time.time() - self.since >= 3:
            self.status["text"] = "%s (%d seconds)" % (self.doing, time.time() - self.since)
        self.after(100, self._listen)

    def _failed(self, text):
        self._ready("")
        messagebox.showerror("Game Switcher", text)

    def _ready(self, text):
        self.busy, self.doing = False, ""
        gc.enable()
        self.status["text"] = text
        self._enable()

    def _enable(self):
        state = "disabled" if self.busy else "normal"
        for button in (self.go, self.auto, self.pick, self.find, self.bizhawk, *(b for row in self.rows.values() for b in row["buttons"]),
                       *(b for row in self.old.winfo_children() for b in row.winfo_children())):
            if isinstance(button, (ttk.Button, ttk.Checkbutton)):
                button["state"] = state
        for game, row in self.rows.items():
            if not self._have(game):
                row["tick"]["state"] = "disabled"

    # ---- multiworlds there are -------------------------------------------------
    def _show_old(self):
        for part in self.old.winfo_children():
            part.destroy()
        found = multiworld.existing(self.known)
        for name, path, games in found:
            games = ", ".join(games)
            row = ttk.Frame(self.old)
            row.pack(fill="x", padx=8, pady=2)
            ttk.Button(row, text="Play", command=lambda path=path: self._play(path)).pack(side="left")
            ttk.Label(row, text=name if len(name) <= 30 else name[:28] + "...", width=26).pack(side="left", padx=8)
            ttk.Button(row, text="Delete", command=lambda name=name, path=path: self._delete(name, path)).pack(side="right")
            ttk.Label(row, text=games if len(games) <= 64 else games[:62].rsplit(",", 1)[0] + " ...", foreground=theme.SOFT).pack(side="left")
        if not found:
            row = ttk.Frame(self.old)
            row.pack(fill="x", padx=8, pady=4)
            ttk.Label(row, text="Nothing yet. Pick some games below.").pack(anchor="w")
        self.update_idletasks()
        self.older.canvas["height"] = min(self.old.winfo_reqheight(), 170)

    def _play(self, path):
        gone = [g["label"] for g in multiworld.open_session(path)["games"] if g.get("game") and g["game"] not in self.about]
        if gone:
            self._ready("")
            messagebox.showwarning("Game Switcher", "The Archipelago world of %s is not here any more. Add it again with \"Choose games...\"." % ", ".join(gone))
        elif multiworld.is_open(path):
            self._ready("")
            messagebox.showinfo("Game Switcher", "This one is open already.")
        elif self._bizhawk_there():
            self.chosen = path
            self.destroy()

    def _delete(self, name, path):
        if multiworld.is_open(path):
            messagebox.showwarning("Game Switcher", "%s is open. Close it first." % name)
            return
        folder = os.path.dirname(path)
        size = sum(os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f)))
        if messagebox.askokcancel("Game Switcher", "Delete %s, its games and its progress on the server (%.1f GB)?\nBizHawk's memory cards stay." % (name, size / 2**30), icon="warning"):
            try:
                os.rename(folder, folder + ".deleted")                          # refused while anything in it is open
                shutil.rmtree(folder + ".deleted", ignore_errors=True)
            except OSError:
                messagebox.showwarning("Game Switcher", "%s is open. Close it first." % name)
            self._show_old()

    # ---- the games -------------------------------------------------------------
    def _have(self, game):
        return multiworld.have(self.known, game)

    def _show_games(self, worlds):
        """The player's own list of games. Every game Archipelago can play this way can be put in it."""
        self.about = worlds["games"]
        ticked = {game for game, row in self.rows.items() if row["ticked"].get()} if self.rows else set(self.known["picked"])
        for part in self.table.winfo_children():
            part.destroy()
        self.rows = {}
        for number, game in enumerate(sorted((g for g in self.known["shown"] if g in self.about), key=self._order)):
            tick_it = tk.BooleanVar(value=game in ticked and self._have(game))
            tick = ttk.Checkbutton(self.table, text=short(game), variable=tick_it)
            original, options = ttk.Label(self.table), ttk.Label(self.table, foreground=theme.SOFT)
            choose = ttk.Button(self.table, text="Choose file...", command=lambda g=game: self._choose(g))
            edit = ttk.Button(self.table, text="Options...", command=lambda g=game: self._edit(g))
            own = ttk.Button(self.table, text="Use my YAML...", command=lambda g=game: self._own(g))
            for column, part in enumerate((tick, original, choose, options, edit, own)):
                part.grid(row=number, column=column, sticky="w", padx=6, pady=2)
            self.table.columnconfigure(3, weight=1)
            self.rows[game] = {"tick": tick, "ticked": tick_it, "original": original, "options": options, "choose": choose, "buttons": [tick, choose, edit, own]}
            self._refresh(game)
        failed = worlds["failed"]
        self._ready("These could not be loaded: " + ", ".join(failed) if failed else "Tick the games you want in this multiworld." if self.rows else
                    "No games yet. \"Set up automatically\" looks for yours, and \"Choose games...\" adds them.")

    @staticmethod
    def _order(game):
        return not short(game).startswith("X"), short(game).lower()

    def _refresh(self, game):
        row, path, have = self.rows[game], self.known["yamls"].get(game), self._have(game)
        row["original"].configure(text="game found" if have else "game not found", foreground=theme.TEXT["green" if have else "salmon"])
        lacking = [name for name in self.about[game]["roms"] if not os.path.exists(self.known["roms"].get(game, {}).get(name, ""))]
        row["choose"].grid() if lacking else row["choose"].grid_remove()
        row["options"]["text"] = "standard options" if not path else "options set here" if os.path.dirname(path) == OPTIONS else "from " + os.path.basename(path)
        if not have:
            row["ticked"].set(False)

    def _pick(self):
        return Picker(self)

    def _found(self, games):
        self.known["shown"] = sorted({*self.known["shown"], *games})
        multiworld.save_settings(self.known)
        self._show_games(multiworld.worlds())
        have = [short(game) for game in games if self._have(game)]
        self._ready("Found: " + ", ".join(sorted(have)) if have else "No game that fits was found. It has to be the right version.")

    def _find(self):
        folder = filedialog.askdirectory(title="Where are your original games?")
        if folder:
            self._doing("Looking through the folder ...")
            self._work(lambda: multiworld.find_roms([folder], self.known)[0], self._found)

    def _choose(self, game):
        roms, there = self.about[game]["roms"], self.known["roms"].get(game, {})
        lacking = [name for name in roms if not os.path.exists(there.get(name, ""))] or list(roms)
        path = filedialog.askopenfilename(title="%s: %s" % (short(game), " or ".join(roms[name]["what"] for name in lacking)))
        if not path:
            return
        path = finder.disc(os.path.normpath(path))

        def take(name=lacking[0]):
            self.known["roms"].setdefault(game, {})[name] = path
            return [game]
        if not roms[lacking[0]]["checked"]:                                     # its world does not say how to recognise it
            self._found(take())
            return
        self._doing("Checking the file ...")

        def checked(found):
            if game in found:
                self._found(found)
            elif messagebox.askyesno("Game Switcher", "%s does not look like the version this needs:\n%s\n\nUse it anyway?" % (
                    os.path.basename(path), " or ".join(roms[name]["what"] for name in lacking)), icon="warning"):
                self._found(take())
            else:
                self._ready("")
        self._work(lambda: multiworld.find_roms([path], self.known)[0], checked)

    def _bizhawk_there(self):
        if os.path.exists(os.path.join(self.known["bizhawk"], "EmuHawk.exe")):
            return True
        messagebox.showinfo("Game Switcher", "BizHawk was not found. Please choose its EmuHawk.exe.")
        return self._bizhawk()

    def _bizhawk(self):
        path = filedialog.askopenfilename(title="Where is EmuHawk.exe?", filetypes=[("EmuHawk", "EmuHawk.exe")])
        if path:
            self.known["bizhawk"] = os.path.dirname(os.path.abspath(path))
            multiworld.save_settings(self.known)
            self.status["text"] = self._bizhawk_line()
        return bool(path)

    def _own(self, game):
        path = filedialog.askopenfilename(title="Options for " + game, filetypes=[("YAML", "*.yaml *.yml"), ("All files", "*.*")])
        if path:
            try:
                multiworld.read_yaml(path, game)
                self._use(game, os.path.abspath(path))
            except Problem as problem:
                messagebox.showwarning("Game Switcher", str(problem))

    def _use(self, game, path):
        self.known["yamls"][game] = path
        multiworld.save_settings(self.known)
        self._refresh(game)

    def _edit(self, game):
        path = self.known["yamls"].get(game)
        try:
            options = multiworld.read_yaml(path, game) if path else multiworld.default_yaml(game)
        except Problem as problem:
            messagebox.showwarning("Game Switcher", "%s\nStarting from the standard options." % problem)
            options = multiworld.default_yaml(game)
        return Editor(self, game, self.about[game], options, lambda path: self._use(game, path))

    # ---- a new one -------------------------------------------------------------
    def _create(self):
        picked = [game for game, row in self.rows.items() if row["ticked"].get()]
        if not picked:
            messagebox.showinfo("Game Switcher", "Tick at least one game.")
        elif self._bizhawk_there():
            self.known["picked"] = picked
            multiworld.save_settings(self.known)
            name, picks = self.name.get(), [(game, self.known["yamls"].get(game)) for game in picked]
            say = self._say
            self._work(lambda: multiworld.create(name, picks, self.known, say), self._play)


def report(error):
    """Nothing may fail without a word: pythonw has nowhere else to say it."""
    text = "Game Switcher %s\n%s" % (multiworld.VERSION, "".join(traceback.format_exception(error)))
    path = os.path.join(HERE, "error.txt")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        text = "The details are in %s." % path
    except OSError:
        pass
    messagebox.showerror("Game Switcher", "Something went wrong: %s\n\n%s" % (error, text))


def main():
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    if not multiworld.writable():
        tk.Tk().withdraw()
        messagebox.showerror("Game Switcher", "Windows does not let this folder be changed:\n%s\n\nPlease move the whole Game Switcher folder somewhere else, "
                             "for example to your Documents, and start it there." % HERE)
        return
    setup = Setup()
    setup.mainloop()
    chosen = setup.chosen
    del setup
    gc.collect()
    gc.enable()
    if chosen:
        import switcher
        problem = switcher.play(chosen)
        if problem:
            tk.Tk().withdraw()
            messagebox.showinfo("Game Switcher", problem)


if __name__ == "__main__":
    try:
        main()
    except Exception as failure:
        report(failure)

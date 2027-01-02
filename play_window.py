"""The switcher's window: what Archipelago's client shows, for all games together.

"All" has everything once, each game's tab only its own client, and "Hints" the hints of all of them.
"""
import re
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import theme as t

KEPT = 1000                         # lines in a tab, as in the client
HINT_COLUMNS = (("receiving", "Receiving Player", 0), ("item", "Item", 0.17), ("finding", "Finding Player", 0.39), ("location", "Location", 0.55), ("status", "Status", 0.88))
SHARED = {"ItemSend", "ItemCheat", "Hint", "Join", "Part", "Chat", "ServerChat", "TagsChanged", "Goal", "Release", "Collect", "Countdown"}     # every client hears these
TERMINAL = re.compile(r"\x1b\[[0-9;]*m")


class PlayWindow(tk.Tk):
    def __init__(self, session, events, stop):
        super().__init__()
        t.apply(self)
        self.session, self.events, self.stop = session, events, stop
        self.title("Game Switcher - " + session.spec["name"])
        many = len(session.games) > 12
        self.geometry("%dx%d" % (min(1060, self.winfo_screenwidth() - 40), min(840 if many else 680, self.winfo_screenheight() - 110)))
        self.slots, self.hints, self.recent, self.warned = {}, {}, {}, time.time() + 60
        top = tk.Frame(self, background=t.BACK)
        top.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(top, text="Server:", font=t.FONT, foreground=t.PRIMARY, background=t.BACK).pack(side="left")
        self.server = tk.Label(top, font=t.FONT, foreground=t.WHITE, background=t.BACK)
        self.server.pack(side="left", padx=6)
        tk.Label(top, text="Next: F11 or right stick click    Previous: Shift+F11    Direct: Ctrl+1, Ctrl+2 ...", font=t.SMALL, foreground=t.SOFT,
                 background=t.BACK).pack(side="right")
        row = tk.Frame(self, background=t.BACK)
        row.pack(fill="x", padx=8, pady=4)
        self.cards = []
        for i, game in enumerate(session.games):
            row.columnconfigure(i % 6, weight=1, uniform="games")
            card = tk.Frame(row, background=t.LOW, cursor="hand2")
            card.grid(row=i // 6, column=i % 6, sticky="ew", padx=3, pady=3)
            name = tk.Label(card, text=game.label if len(game.label) <= 15 else game.label[:13].rstrip(" -") + "...", font=t.BOLD, anchor="w")
            state, count = tk.Label(card, font=t.SMALL, anchor="w"), tk.Label(card, font=t.SMALL, anchor="e")
            bar = tk.Canvas(card, height=3, highlightthickness=0, background=t.HIGHEST)
            name.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=(1 if many else 5, 0))
            state.grid(row=1, column=0, sticky="w", padx=8)
            count.grid(row=1, column=1, sticky="e", padx=8)
            bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0 if many else 4, 0))
            card.columnconfigure(1, weight=1)
            for part in (card, name, state, count):
                part.bind("<Button-1>", lambda _, i=i: self._switch(i))
            self.cards.append({"parts": (card, name, state, count), "state": state, "count": count, "bar": bar, "progress": (0, 0), "shown": None})
        tabs = tk.Frame(self, background=t.LOW)
        tabs.pack(fill="x", padx=10, pady=(6, 0))
        bottom = tk.Frame(self, background=t.BACK)
        bottom.pack(side="bottom", fill="x", padx=10, pady=8)
        self.prompt = tk.Label(bottom, font=t.BOLD, foreground=t.ON_PRIMARY, background=t.PRIMARY, padx=10, pady=3)
        self.prompt.pack(side="left")
        self.entry = tk.Entry(bottom, font=t.FONT, foreground=t.WHITE, background=t.LOW, insertbackground=t.WHITE, relief="flat", highlightthickness=1,
                              highlightbackground=t.LINE, highlightcolor=t.PRIMARY)
        self.entry.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=4)
        self.entry.bind("<Return>", self._send)
        self.body = tk.Frame(self, background=t.LOG)
        self.body.pack(fill="both", expand=True, padx=10)
        self.scroll = ttk.Scrollbar(self.body)
        self.scroll.pack(side="right", fill="y")
        self.tabs = {}
        few = len(session.games) <= 7                                           # more do not fit beside each other
        self.picked = tk.StringVar(value="One game ...")
        for name in ["All", "Hints", *(g.label for g in session.games)]:
            button = tk.Label(tabs, text=name, font=t.FONT, padx=14, pady=5, cursor="hand2")
            if few or name in ("All", "Hints"):
                button.pack(side="left")
            button.bind("<Button-1>", lambda _, name=name: self.show(name))
            text = tk.Text(self.body, font=t.FONT, foreground=t.WHITE, background=t.LOG, wrap="word" if name != "Hints" else "none", state="disabled", relief="flat",
                           padx=6, pady=4, spacing3=3, selectbackground=t.CHOSEN, selectforeground=t.WHITE, highlightthickness=0, cursor="arrow")
            for colour, value in t.TEXT.items():
                text.tag_configure(colour, foreground=value)
            text.tag_configure("game", foreground=t.SOFT)
            text.tag_configure("head", underline=True, foreground=t.PRIMARY)
            text.tag_configure("striped", background=t.HIGH)
            text.tag_configure("plain", background=t.LOW)
            self.tabs[name] = (button, text)
        if not few:
            self.picker = ttk.Combobox(tabs, textvariable=self.picked, values=[g.label for g in session.games], state="readonly", width=34, height=20)
            self.picker.pack(side="left", padx=10, pady=3)
            self.picker.bind("<<ComboboxSelected>>", lambda _: self.show(self.picked.get()))
        self.tabs["Hints"][1].bind("<Configure>", self._columns)
        self.show("All")
        self._hints()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._refresh()

    # ---- tabs ----------------------------------------------------------------
    def show(self, name):
        self.tab = name
        if name in ("All", "Hints"):
            self.picked.set("One game ...")
        for label, (button, text) in self.tabs.items():
            chosen = label == name
            button.configure(background=t.CHOSEN if chosen else t.LOW, foreground=t.PRIMARY if chosen else t.WHITE)
            text.pack_forget()
        text = self.tabs[name][1]
        text.pack(side="left", fill="both", expand=True)
        text.configure(yscrollcommand=self.scroll.set)
        self.scroll.configure(command=text.yview)
        text.see("end" if name != "Hints" else "1.0")

    def _line(self, name, parts):
        text = self.tabs[name][1]
        follow = text.yview()[1] > 0.999
        text["state"] = "normal"
        for words, colour in parts:
            text.insert("end", words, colour or "white")
        text.insert("end", "\n")
        extra = int(text.index("end-1c").split(".")[0]) - 1 - KEPT
        if extra > 0:
            text.delete("1.0", "%d.0" % (extra + 1))
        text["state"] = "disabled"
        if follow:
            text.see("end")

    # ---- what the clients say --------------------------------------------------
    def _parts(self, segments, own):
        """A player is magenta if it is you and yellow if not: in a game's tab that game, in "All" any of yours."""
        return [(words, colour if slot is None else "magenta" if slot in own else "yellow") for words, colour, slot in segments]

    def hear(self, name, said):
        if name == "failed":
            messagebox.showerror("Game Switcher", said)
            name = "switcher"
        if isinstance(said, dict):
            if "slot" in said:
                self.slots[name] = said["slot"]
            if "progress" in said:
                self.cards[self._number(name)]["progress"] = tuple(said["progress"])
            if "hints" in said:
                self.hints[name] = said["hints"]
                self._hints()
            if "print" not in said:
                return
            own, private = self._parts(said["print"], {self.slots.get(name)}), said.get("type") not in SHARED
            everyone = self._parts(said["print"], set(self.slots.values()))
        else:
            if name == "server" and said.startswith("Notice"):                  # the clients say it as well, in colour
                return
            own = everyone = [(TERMINAL.sub("", said), None)]
            private = True
        if name in self.tabs:
            self._line(name, own)
        words, now = "".join(w for w, _ in everyone), time.time()
        again = now - self.recent.get(words, 0) < 3
        self.recent[words] = now
        if not again and words.strip():
            self._line("All", ([(name + "   ", "game")] if private else []) + everyone)
        if len(self.recent) > 2000:
            self.recent = {w: at for w, at in self.recent.items() if now - at < 3}

    def _number(self, label):
        return next(i for i, g in enumerate(self.session.games) if g.label == label)

    def _columns(self, event=None):
        text = self.tabs["Hints"][1]
        width = (event.width if event else text.winfo_width()) - 20
        text.configure(tabs=[max(1, int(width * at)) for _, _, at in HINT_COLUMNS[1:]])

    def _hints(self):
        seen, rows = set(), []
        for hints in self.hints.values():                                       # the finder and the receiver both list a hint
            for hint in hints:
                if hint["key"] not in seen:
                    seen.add(hint["key"])
                    rows.append(hint)
        rows.sort(key=lambda hint: (hint["found"], hint["key"]))
        text = self.tabs["Hints"][1]
        text["state"] = "normal"
        text.delete("1.0", "end")
        for number, (_, title, _) in enumerate(HINT_COLUMNS):
            text.insert("end", "\t" * (number > 0) + title, ("head", "striped"))
        text.insert("end", "\n", "striped")
        for line, hint in enumerate(rows):
            back = "plain" if line % 2 else "striped"
            for number, (key, _, _) in enumerate(HINT_COLUMNS):
                text.insert("end", "\t" * (number > 0), back)
                for words, colour in self._parts(hint[key], set(self.slots.values())):
                    text.insert("end", words, (colour or "white", back))
            text.insert("end", "\n", back)
        if not rows:
            text.insert("end", "No hints yet. Type !hint and an item's name below.\n", "game")
        text["state"] = "disabled"

    # ---- the games and the command line ------------------------------------------
    def _switch(self, i):
        game = self.session.games[i]
        if self.session.active is None:
            return
        if game.window and game.emulator.poll() is None:
            self.session.activate(i)
        elif game.trouble != "opening":                                         # its window was closed, or never came
            threading.Thread(target=self.session.reopen, args=(i,), daemon=True).start()

    def _target(self):
        """Commands go to the game whose tab is open, otherwise to the one being played."""
        if self.tab in ("All", "Hints"):
            return self.session.active
        return self._number(self.tab)

    def _send(self, _):
        words, target = self.entry.get().strip(), self._target()
        if words and target is not None:
            game = self.session.games[target]
            if game.client and game.client.p.poll() is None:
                game.client.type(words)
                for name in ("All", game.label):
                    self._line(name, ([(game.label + "   ", "game")] if name == "All" else []) + [(words, "orange")])
            self.entry.delete(0, "end")

    def _refresh(self):
        self.again = self.after(150, self._refresh)                             # first, so that one bad line cannot stop the window
        self.server["text"] = self.session.spec.get("server") or "starting ..."
        target = self._target()
        self.prompt["text"] = "Command:" if target is None else "Command (%s):" % self.session.games[target].label
        silent = []
        for i, (card, game) in enumerate(zip(self.cards, self.session.games)):
            linked = bool(game.client and game.client.linked)
            if not linked:
                silent.append(game.label)
            closed = game.emulator is None or game.emulator.poll() is not None
            state = ("starting" if self.session.active is None and not game.trouble or game.trouble == "opening" else "closed, click to open" if closed or game.trouble
                     else "connecting" if not linked else "playing" if i == self.session.active else "frozen")
            shown = (state, card["progress"], card["bar"].winfo_width())
            if shown != card["shown"]:
                card["shown"] = shown
                playing = i == self.session.active
                for part in card["parts"]:
                    part["background"] = t.PRIMARY if playing else t.LOW
                for part in card["parts"][1:]:
                    part["foreground"] = t.ON_PRIMARY if playing else t.PRIMARY if part is card["parts"][1] else t.SOFT
                done, total = card["progress"]
                card["state"]["text"], card["count"]["text"] = state, "%d/%d" % (done, total) if total else ""
                card["bar"].delete("all")
                card["bar"].create_rectangle(0, 0, card["bar"].winfo_width() * done // max(1, total), 3, fill=t.TEXT["green"], width=0)
        silent = [g.label for g in self.session.games if g.label in silent and not g.trouble and g.emulator and g.emulator.poll() is None]
        if silent and self.session.active is not None and time.time() > self.warned:
            self.warned = time.time() + 60
            self.events.put(("switcher", "No connection to %s yet. Without it nothing is sent or received. Look at its window: BizHawk may "
                             "show a message there, for example about missing firmware." % ", ".join(silent)))
        while not self.events.empty():
            self.hear(*self.events.get())

    def destroy(self):
        self.after_cancel(self.again)
        super().destroy()

    def _close(self):
        if not messagebox.askokcancel("Game Switcher", "This closes every game. Save in each one first."):
            return
        self.stop.set()
        left = self.session.stop()
        if left:
            messagebox.showwarning("Game Switcher", "Still open, please close by hand: " + ", ".join(left))
        self.destroy()

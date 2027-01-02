"""What both clients share: whether their game is being played, and what a frozen game ignores.

- A frozen game is left alone. The clients trust a reading once two in a row agree, and a game
  frozen halfway through a screen change would pass that test.
- A DeathLink counts only if the game is being played when it arrives, and still is when it would
  land. Others are ignored, and so are those in the first second after a switch: a death in the
  game just left may only be arriving now.

Who is being played is read from the switcher's shared memory. Asking the emulator instead takes a
moment, and a switch during that moment used to kill the game switched to.

--deaths-reach-frozen turns the second rule off, so that a test can show it matters.
"""
import copy
import json
import mmap
import os
import sys
import time
import traceback

sys.path.insert(0, os.getcwd())                 # run from an Archipelago source folder
port, address, channel, *flags = sys.argv[1:]
sys.argv[1:] = ["--nogui"]                      # where Archipelago looks when it decides whether to open a client window

from CommonClient import logger                                                 # noqa: E402
from NetUtils import JSONtoTextParser, status_colors, status_names              # noqa: E402

CHANNEL_SIZE = 1024                             # switcher.py: the port being played, since when, and more
shared = mmap.mmap(-1, CHANNEL_SIZE, tagname=channel, access=mmap.ACCESS_READ)
READ_AFTER, DEATHS_AFTER = 0.5, 1.0             # seconds after a switch
DEATHS_REACH_FROZEN = "--deaths-reach-frozen" in flags
GAME = next((flag[7:] for flag in flags if flag.startswith("--game=")), "")     # what was made for this port
seen_errors = set()


def report(error):
    """An error in a world's client. The stock client would stop for good without a word; this one goes on."""
    text = "".join(traceback.format_exception(error))
    if text not in seen_errors:
        seen_errors.add(text)
        logger.error("Something went wrong in the client, which goes on:\n" + text)


def mine(handlers):
    """Of a system's handlers, the one for this game. Another world might claim the same original, or stumble over it."""
    return [handler for handler in handlers if getattr(handler, "game", "") == GAME] or list(handlers)


def being_played(settled=READ_AFTER):
    active, since = bytes(shared[:CHANNEL_SIZE]).rstrip(b"\0").split()[:2]
    return active == b"-----" or active == port.encode() and time.time() - float(since) >= settled


def tell(**what):
    """To the switcher's window, which reads it from the client's output."""
    print("\x1e" + json.dumps(what), flush=True)


class Coloured(JSONtoTextParser):
    """The client's own text, as [words, colour, player's slot] for the switcher's window instead of a terminal."""
    def __call__(self, nodes):
        return "\x1e" + json.dumps({"print": self.parts(nodes), "type": self.ctx.printing})

    def parts(self, nodes):
        self.out = []
        for node in nodes:
            self.handle_node(node)
        return self.out

    def _handle_color(self, node):
        self.out.append([node.get("text", ""), node["color"].split(";")[0], node.get("slot")])
        return ""

    def _handle_text(self, node):
        self.out.append([node.get("text", ""), None, None])
        return ""

    def _handle_player_id(self, node):
        node["slot"] = int(node["text"])
        return super()._handle_player_id(node)


class OnlyWhilePlayed:
    """Goes in front of an Archipelago client context."""
    printing = None

    def __init__(self, *args, **more):
        super().__init__(*args, **more)
        self.deaths, self.told = [], {}
        self.jsontotextparser = Coloured(self)

    def on_print_json(self, args):
        self.printing = args.get("type")
        super().on_print_json(args)

    def _report(self, cmd):
        """What the client's own window would show beside the text, when it has changed."""
        if cmd in ("Connected", "RoomUpdate"):
            self._tell_once("progress", [len(self.checked_locations), len(self.checked_locations | self.missing_locations)])
        hints = self.stored_data.get("_read_hints_%s_%s" % (self.team, self.slot))
        if hints is not None and cmd in ("Connected", "Retrieved", "SetReply"):
            parts, rows = lambda **node: Coloured(self).parts([copy.deepcopy(node)]), []
            for hint in hints:
                status = hint.get("status") or 0
                rows.append({"key": "%d %d" % (hint["finding_player"], hint["location"]), "found": bool(hint["found"]),
                             "receiving": parts(type="player_id", text=hint["receiving_player"]), "finding": parts(type="player_id", text=hint["finding_player"]),
                             "item": parts(type="item_id", text=hint["item"], flags=hint["item_flags"], player=hint["receiving_player"]),
                             "location": parts(type="location_id", text=hint["location"], player=hint["finding_player"])
                             + (parts(type="color", color="blue", text=" (%s)" % hint["entrance"]) if hint["entrance"] else []),
                             "status": parts(type="color", color="green" if hint["found"] else status_colors.get(status, "red"),
                                             text="Found" if hint["found"] else status_names.get(status, "Unknown").strip("()").capitalize())})
            self._tell_once("hints", rows)

    def _tell_once(self, name, value):
        if self.told.get(name) != value:
            self.told[name] = value
            tell(**{name: value})

    def _death(self, deliver, *args):
        if DEATHS_REACH_FROZEN:
            deliver(*args)
        elif being_played(DEATHS_AFTER):
            self.deaths.append((deliver, args))
        elif deliver.__name__ == "on_package":                                  # each death comes both ways; say it once
            logger.info("DeathLink ignored, this game is frozen")

    def on_deathlink(self, data):               # how some games hear of a death
        self._death(super().on_deathlink, data)

    def on_package(self, cmd, args):            # how the others do
        if cmd == "Connected":
            self.told = {}
            tell(slot=self.slot)
        if cmd == "Bounced" and "DeathLink" in args.get("tags", ()):
            self._death(super().on_package, cmd, args)
        else:
            super().on_package(cmd, args)
        self._report(cmd)

    def deliver_deaths(self):
        """Call on every look at the game. True if it is being played."""
        deaths, self.deaths = self.deaths, []
        if not being_played():
            return False
        for deliver, args in deaths:
            deliver(*args)
        return True

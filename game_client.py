"""Archipelago's own BizHawk client for one game of the switcher.

    game_client.py <connector port> <archipelago://slot:password@host:port> <channel> [--deaths-reach-frozen]

It works for any game that uses Archipelago's generic BizHawk client. What differs from the stock
client is in playing.py.
"""
import asyncio

from playing import OnlyWhilePlayed, address, being_played, mine, port, report

import worlds._bizhawk as bizhawk
from worlds._bizhawk import context

bizhawk.BIZHAWK_SOCKET_PORT_RANGE_START, bizhawk.BIZHAWK_SOCKET_PORT_RANGE_SIZE = int(port), 1
QUICK = 0.1                                     # seconds between looks for the switch back


class Context(OnlyWhilePlayed, context.BizHawkClientContext):
    def __init__(self, *args):
        super().__init__(*args)
        self.text_passthrough_categories.add(context.TextCategory.INCOMING)     # there is no client window to read it in


async def find_handler(ctx, system):
    handlers = [h for systems, games in context.AutoBizHawkClientRegister.game_handlers.items() if system in systems for h in games.values()]
    for handler in mine(handlers):
        try:
            if await handler.validate_rom(ctx):
                return handler
        except (bizhawk.RequestFailedError, bizhawk.NotConnectedError):
            raise
        except Exception as error:
            report(error)
    return None


async def get_handler(ctx, system):
    handler = await find_handler(ctx, system)
    if handler is not None and "game_watcher" not in vars(handler):
        watch, interval = handler.game_watcher, ctx.watcher_timeout

        async def game_watcher(ctx):
            nonlocal interval
            if ctx.deliver_deaths():
                if ctx.watcher_timeout == QUICK:
                    ctx.watcher_timeout = interval
                try:
                    await watch(ctx)
                except (bizhawk.RequestFailedError, bizhawk.NotConnectedError):
                    pass                                                        # the loop around this connects again
                except Exception as error:
                    report(error)
                    await asyncio.sleep(1)
            elif ctx.watcher_timeout != QUICK:
                # Dying takes the Mega Man games 1.15 seconds. Someone who dies and switches away at once has to
                # be seen in what is left of that on coming back, or that death is never sent.
                interval, ctx.watcher_timeout = ctx.watcher_timeout, QUICK
        handler.game_watcher = game_watcher
    return handler


context.BizHawkClientContext = Context
context.AutoBizHawkClientRegister.get_handler = staticmethod(get_handler)

if __name__ == "__main__":
    context.launch("--nogui", "--connect", address)

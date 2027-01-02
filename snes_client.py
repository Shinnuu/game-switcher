"""Archipelago's own SNES client for one game of the switcher, without SNI.

    snes_client.py <connector port> <archipelago://host:port> <channel> [--deaths-reach-frozen]

Archipelago's SNES games read and write through a program called SNI, by the addresses of a flash
cartridge. Here the same calls go to BizHawk's generic connector script instead, so a SNES game is
opened, frozen and found exactly like the others. The games' own code is not changed; it reaches the
game only through the functions replaced below. Which slot to log in to is read from the ROM.
"""
import asyncio
import copy
import time
import types

from playing import DEATHS_REACH_FROZEN, OnlyWhilePlayed, address, being_played, mine, port, report

import Utils

Utils.init_logging("SNIClient", exception_logger="Client")                      # before the worlds are loaded
import SNIClient as sni                                                         # noqa: E402
import worlds._bizhawk as bizhawk                                               # noqa: E402
from worlds.AutoSNIClient import AutoSNIClientRegister                          # noqa: E402

bizhawk.BIZHAWK_SOCKET_PORT_RANGE_START, bizhawk.BIZHAWK_SOCKET_PORT_RANGE_SIZE = int(port), 1
AREAS = ((0xF50000, "WRAM"), (0xE00000, "CARTRAM"), (0x000000, "CARTROM"))       # SNI's address of each BizHawk area
LOST = (bizhawk.NotConnectedError, bizhawk.RequestFailedError)


def place(address):
    start, area = next(a for a in AREAS if address >= a[0])
    return address - start, area


class Context(OnlyWhilePlayed, sni.SNIContext):
    def __init__(self, *args):
        super().__init__(*args)
        self.game_link = bizhawk.BizHawkContext()

    def on_print_json(self, args):
        super().on_print_json(args)
        # there is no client window to read it in
        if args.get("type") == "ItemSend" and args["receiving"] == self.slot != args["item"].player:
            sni.async_start(show(self, self.rawjsontotextparser(copy.deepcopy(args["data"]))))


async def show(ctx, text):
    try:
        await bizhawk.display_message(ctx.game_link, text)
    except LOST:
        pass


async def ask(ctx, request, *args):
    """Until it is answered: the client takes a missing answer for a changed game, and logs out."""
    while not ctx.exit_event.is_set():
        try:
            if ctx.game_link.connection_status == bizhawk.ConnectionStatus.NOT_CONNECTED:
                if not await bizhawk.connect(ctx.game_link):
                    await asyncio.sleep(0.5)
                    continue
                await bizhawk.get_script_version(ctx.game_link)
                sni.snes_logger.info("Connected to BizHawk")
            return await request(ctx.game_link, *args)
        except LOST as error:
            sni.snes_logger.info("Lost connection to BizHawk: %s" % error)
    return None


async def snes_connect(ctx, address, device_index=-1):
    ctx.snes_socket = types.SimpleNamespace(open=True, closed=False, close=lambda: asyncio.sleep(0))
    ctx.snes_state = sni.SNESState.SNES_ATTACHED


async def snes_read(ctx, address, size):
    offset, area = place(address)
    async with ctx.snes_request_lock:
        answer = await ask(ctx, bizhawk.read, [(offset, size, area)])
    return answer and answer[0]


async def snes_write(ctx, write_list):
    async with ctx.snes_request_lock:
        await ask(ctx, bizhawk.write, [(place(address)[0], data, place(address)[1]) for address, data in write_list])
    return not ctx.exit_event.is_set()


async def find_handler(ctx):
    for handler in mine(AutoSNIClientRegister.game_handlers.values()):
        try:
            if await handler.validate_rom(ctx):
                return handler
        except Exception as error:
            report(error)
    return None


async def get_handler(ctx):
    handler = await find_handler(ctx)
    if handler is not None and "game_watcher" not in vars(handler):
        sni.snes_logger.info("Running handler for " + handler.game)
        watch, validate, kill = handler.game_watcher, handler.validate_rom, handler.deathlink_kill_player
        heartbeat = 0

        async def game_watcher(ctx):
            if ctx.deliver_deaths():
                try:
                    await watch(ctx)
                except Exception as error:                                      # the stock loop would let go of the game
                    report(error)
                    await asyncio.sleep(1)

        async def validate_rom(ctx):
            nonlocal heartbeat
            if not ctx.rom or being_played():
                return await validate(ctx)
            if time.time() >= heartbeat:            # the script gives up on a client it has not heard from for 5 seconds
                heartbeat = time.time() + 1
                await ask(ctx, bizhawk.ping)
            return True

        async def deathlink_kill_player(ctx):       # tried again and again until the game allows it
            if being_played() or DEATHS_REACH_FROZEN:
                await kill(ctx)
            else:
                ctx.death_state = sni.DeathState.alive
                sni.snes_logger.info("DeathLink dropped, this game was frozen before it landed")
        handler.game_watcher, handler.validate_rom, handler.deathlink_kill_player = game_watcher, validate_rom, deathlink_kill_player
    return handler


sni.snes_connect, sni.snes_read, sni.snes_write = snes_connect, snes_read, snes_write
AutoSNIClientRegister.get_handler = staticmethod(get_handler)



async def main():
    """SNIClient.main, for this Context: it finds its own class by name, so that cannot be replaced."""
    ctx = Context("", address, None)
    ctx.server_task = asyncio.create_task(sni.server_loop(ctx), name="ServerLoop")
    ctx.run_cli()
    await snes_connect(ctx, "")
    watcher = asyncio.create_task(sni.game_watcher(ctx), name="GameWatcher")
    await ctx.exit_event.wait()
    ctx.server_address = None
    await watcher
    await ctx.shutdown()


if __name__ == "__main__":
    asyncio.run(main())

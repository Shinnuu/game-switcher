-- One game of test_live.py. The generated script in front sets GAME, JOB, STATE, LOG and COMMAND.
-- "boot" plays to the first stage and saves a state there; "play" loads it and reports what it sees.
local X2, X3, X4, X5, X6 = GAME == "X2", GAME == "X3", GAME == "X4", GAME == "X5", GAME == "X6"
local SNES = X2 or X3
local r8 = function(a, area) return memory.read_u8(a, area or (SNES and "WRAM" or "MainRAM")) end
local w8 = function(a, v, area) memory.write_u8(a, v, area or (SNES and "WRAM" or "MainRAM")) end
local HP     = SNES and 0x09FF or X4 and 0x141924 or X5 and 0x09A0FC or 0x0970FC
local PLAYER = X4 and 0x1418CC or X5 and 0x09A0A4 or 0x0970A4
local LIFE   = X3 and 0x1FD2 or X4 and 0x172206 or X5 and 0x0D1C47 or 0x0CCF2B      -- maximum life
local SCREEN = SNES and 0x00D1 or X4 and 0x1721C0 or X5 and 0x0D1C00 or 0x0CCED0
local STAGE  = SNES and 4 or X4 and 6 or 0x0A
-- 1 = under control, 2 = dying, anything else = neither
local function player()
    if not SNES then return r8(PLAYER) end
    local s = r8(0x00D2)
    return s == 6 and 2 or s == 4 and r8(HP) & 0x7F > 0 and 1 or 0
end
local function life() return X2 and r8(0x010A, "CARTRAM") or r8(LIFE) end
local function kill()               -- the way each game's client does it
    if X2 then w8(0x0162, 1, "CARTRAM"); return end
    w8(HP, 0x80)
    if X3 then w8(0x0A7B, 0x8C); w8(0x0A7D, r8(0x0A7D) & 0x7F) end
end

local out = io.open(LOG, "w")
local function say(m) out:write(m .. "\n"); out:flush() end

if JOB == "boot" then
    client.speedmode(800)
    local steady, last = 0, ""
    for i = 1, 24000 do
        local inside = r8(SCREEN) == STAGE and player() == 1 and (not SNES or r8(X2 and 0x1F25 or 0x1F45) == 0)
        steady = inside and steady + 1 or 0
        if steady > (SNES and 240 or 400) then break end
        local start, confirm = SNES and "P1 Start" or "Start", SNES and "P1 B" or "X"
        local pad = {}
        if inside then                                      -- only talking is left to get through, and Start would pause
            if not SNES and i % 14 < 4 then pad[confirm] = true end
        elseif i % 60 < 4 then pad[start] = true
        elseif i % 60 >= 30 and i % 60 < 34 then pad[confirm] = true end
        if SNES then joypad.set(pad) else joypad.set(pad, 1) end
        emu.frameadvance()
        local now = r8(SCREEN) .. "/" .. player()
        if now ~= last and i < 15000 then last = now; say(string.format("f%d screen/player %s hp=%d", i, now, r8(HP))) end
    end
    if SNES then joypad.set({}) else joypad.set({}, 1) end
    for _ = 1, 90 do emu.frameadvance() end
    savestate.save(STATE)
    client.screenshot(STATE .. ".png")
    say(string.format("BOOTED screen=%d player=%d hp=%d life=%d frame=%d", r8(SCREEN), player(), r8(HP), life(), emu.framecount()))
    client.exit()
    while true do emu.frameadvance() end
end

for _ = 1, 5 do emu.frameadvance() end
savestate.load(STATE)
client.speedmode(100)
say("READY")
local done, n = 0, 0
while true do
    emu.frameadvance()
    n = n + 1
    local hp, full = r8(HP), life()
    if r8(SCREEN) == STAGE and player() == 1 and hp & 0x7F > 0 and hp & 0x7F < full then w8(HP, full) end     -- enemies do not count
    if n % 5 == 0 then
        local f = io.open(COMMAND)
        local number = f and tonumber(f:read("a")) or 0
        if f then f:close() end
        if number > done then done = number; kill(); say("KILLED") end
    end
    if n % 3 == 0 then say(string.format("HB %d %d %d %d %d", emu.framecount(), r8(SCREEN), player(), r8(HP), life())) end
end

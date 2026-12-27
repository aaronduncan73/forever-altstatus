-- Offline Lua 5.1 test of the level history. Run from the repository root.
local frame, timers = {}, {}
function CreateFrame() return frame end
function frame:RegisterEvent(name) self[name] = true end
function frame:SetScript(_, handler) self.send = handler end
SlashCmdList = {}
C_Timer = {After = function(_, fn) timers[#timers + 1] = fn end}
local now, clock, level = 5000, 100, 10
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return level end
function time() return now end
function GetTime() return clock end
local asked = 0
function RequestTimePlayed() asked = asked + 1 end
local ns = {}
for _, name in ipairs({"LegacyIDs", "ForeverAltStatus"}) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
local function db() return ForeverAltStatusDB.chars.Ada end

-- Level-up before /played is known: time now, /played filled in later.
level = 11
frame.send(frame, "PLAYER_LEVEL_UP", 11)
assert(db().levels[11].at == 5000 and db().levels[11].played == nil)
frame.send(frame, "TIME_PLAYED_MSG", 3600, 5)
assert(db().levels[11].played == 3595, "filled from the next answer")
assert(db().levels[11].took == nil)

-- Level-up with /played known: total and time on the level just finished.
clock, now, level = 700, 5600, 12
frame.send(frame, "PLAYER_LEVEL_UP", 12)
local e = db().levels[12]
assert(e.at == 5600 and e.played == 4200 and e.took == 605, e.took)
frame.send(frame, "TIME_PLAYED_MSG", 4210, 10)
assert(db().levels[12].played == 4200, "a later answer never overwrites")

-- The same level again (a repeat event) keeps the first record.
now = 9999
frame.send(frame, "PLAYER_LEVEL_UP", 12)
assert(db().levels[12].at == 5600)
assert(db().levels[11].played == 3595, "history is never pruned")

-- The game goes on giving the old level until the next login. The one from the event stays, also at logout.
frame.send(frame, "PLAYER_LEVEL_UP", 13)
assert(db().level == 13)
frame.send(frame, "TIME_PLAYED_MSG", 4300, 3)
assert(db().level == 13 and db().playedLevel == 3)
frame.send(frame, "PLAYER_LOGOUT")
assert(level == 12 and db().level == 13, db().level)

print("Level history: first answer fill-in, totals, time per level, no overwrite, no step back passed")

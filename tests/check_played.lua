-- Offline Lua 5.1 test of the time played: asked for once, and brought up to the moment of logging out.
local frame, timers = {}, {}
function CreateFrame() return frame end
function frame:RegisterEvent(name) self[name] = true end
function frame:SetScript(_, handler) self.send = handler end
SlashCmdList = {}
C_Timer = { After = function(seconds, fn) timers[#timers + 1] = { seconds, fn } end }
local now, clock, asked = 5000, 100, 0
function time() return now end
function GetTime() return clock end
function UnitName() return "Ada", "Vale" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 26 end
function RequestTimePlayed() asked = asked + 1 end
local function start()
    timers = {}
    assert(loadfile("addon/ForeverAltStatus/ForeverAltStatus.lua"))("ForeverAltStatus", {})
    frame.send(frame, "PLAYER_LOGIN")
end
local function later()
    local due = timers
    timers = {}
    for _, timer in ipairs(due) do timer[2]() end
end
local function send(event, ...) assert(frame[event]) frame.send(frame, event, ...) end
local function ada() return ForeverAltStatusDB.chars["Ada Vale"] end

-- Nobody else asked, so this addon does. At logout the time since the answer is added.
start()
later()
assert(asked == 1)
send("TIME_PLAYED_MSG", 90000, 4000)
assert(ada().played == 90000 and ada().playedLevel == 4000 and ada().playedAt == 5000)
now, clock = 8600, 3700.5
send("PLAYER_LOGOUT")
assert(ada().played == 93600 and ada().playedLevel == 7600 and ada().playedAt == 8600, ada().played)

-- Another addon was first: it isn't asked, and printed in the chat, a second time.
start()
send("TIME_PLAYED_MSG", 93600, 7600)
later()
assert(asked == 1)

-- A new level has a count of its own. Until the game says, none is better than the old one.
send("PLAYER_LEVEL_UP", 27)
assert(ada().playedLevel == nil and ada().level == 27)
clock = clock + 100
send("PLAYER_LOGOUT")
assert(ada().played == 93700 and ada().playedLevel == nil)
start()
send("PLAYER_LEVEL_UP", 28)
later()
assert(asked == 3, "asked at login and again after the level")

-- Without any answer a logout leaves what was known, and a hidden one counts as none.
function issecretvalue(value) return value == "hidden" end
start()
send("TIME_PLAYED_MSG", "hidden", "hidden")
send("PLAYER_LOGOUT")
assert(ada().played == 93700)
print("Time played: asked once, added to at logout, a new level and no answer passed")

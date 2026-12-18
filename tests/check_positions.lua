-- Offline position snapshots, including timer registration and protected APIs.
local frame, now, inside, ticks, tick = {}, 100, false, 0
function CreateFrame() return frame end
function frame:RegisterEvent(event) self[event] = true end
function frame:SetScript(_, handler) self.send = handler end
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 34 end
function time() return now end
function GetTime() return 30 end
function IsInInstance() return inside end
function GetInstanceInfo() return "Wailing Caverns" end
SlashCmdList = {}
C_Timer = { NewTicker = function(seconds, callback)
    assert(seconds == 60)
    ticks, tick = ticks + 1, callback
    return {}
end }
C_Map = {
    GetBestMapForUnit = function() return inside and 99 or 1453 end,
    GetPlayerMapPosition = function()
        if not inside then return { GetXY = function() return .2, .75 end } end
    end,
}
local ns = {}
for _, name in ipairs({"LegacyIDs", "ForeverAltStatus"}) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
local function fire(event, ...)
    assert(frame[event])
    frame.send(frame, event, ...)
end
fire("PLAYER_ENTERING_WORLD")
fire("PLAYER_ENTERING_WORLD")
assert(ticks == 1)
local c = ForeverAltStatusDB.chars.Ada
now = 160
tick()
assert(c.pos.at == 160)
now = 165
fire("PLAYER_LOGOUT")
assert(c.pos.map == 1453 and c.pos.x == .2 and c.pos.y == .75 and c.pos.at == now)
inside, now = true, 170
fire("ZONE_CHANGED_NEW_AREA")
assert(c.pos.instance == "Wailing Caverns" and c.pos.map == 99 and not c.pos.x)
fire("PLAYER_LOGOUT")
assert(c.posOutside.map == 1453 and c.posOutside.at == 165 and c.posOutside.x == .2)
C_Map.GetBestMapForUnit = function() error("unavailable") end
fire("PLAYER_LOGOUT")
assert(c.pos.instance == "Wailing Caverns")
inside = false
local x, delayed, queued = .19, nil, 0
C_Map.GetBestMapForUnit = function() return 1431 end
C_Map.GetPlayerMapPosition = function() return x and {x=x, y=.44} end
C_Timer.After = function(delay, run)
    assert(delay == 2)
    queued, delayed = queued + 1, run
end
fire("ZONE_CHANGED")
assert(c.pos.map == 1431 and c.pos.x == .19)
x = .21
fire("ZONE_CHANGED_INDOORS")
assert(c.pos.x == .21)
fire("UNIT_SPELLCAST_SUCCEEDED", "party1")
assert(queued == 0)
fire("UNIT_SPELLCAST_SUCCEEDED", "player")
fire("UNIT_SPELLCAST_SUCCEEDED", "player")
assert(queued == 1 and c.pos.x == .21)
x, now = .74, 172
delayed()
assert(c.pos.x == .74 and c.pos.at == 172)
x, now = .75, 173
fire("PLAYER_CAMPING")
assert(c.pos.x == .75 and c.pos.at == 173)
x, now = nil, 174
fire("PLAYER_LOGOUT")
assert(c.pos.x == .75 and c.pos.at == 173 and c.posOutside.x == .75)
print("Position, hearth delay, subzones, camping and nil logout passed")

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
local function fire(event)
    assert(frame[event])
    frame.send(frame, event)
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
print("position checks passed")

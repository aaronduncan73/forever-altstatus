-- Lua 5.1. Fly in a simulated game: whole flights are kept, broken ones only counted.
local frame, clock, stamp, flying, tickers = {}, 0, 1000, false, {}
function CreateFrame() return frame end
function frame:RegisterEvent(event) self[event] = true end
function frame:SetScript(_, handler) self.send = handler end
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 30 end
function UnitFactionGroup() return "Alliance" end
function GetBuildInfo() return "1.60.1", "70245" end
function time() return stamp end
function GetTime() return clock end
function UnitOnTaxi() return flying end
SlashCmdList = {}
local printed
function print_(msg) printed = msg end
C_Timer = {
    After = function(_, cb) cb() end,
    NewTicker = function(step, cb)
        local t = { step = step, cb = cb, Cancel = function(self) self.dead = true end }
        tickers[#tickers + 1] = t
        return t
    end,
}
C_Map = {
    GetBestMapForUnit = function() return 1431 end,
    GetPlayerMapPosition = function() return { x = 0.77571, y = 0.44287 } end,
}
Enum = { FlightPathState = { Current = 0, Reachable = 1, Unreachable = 2 } }
function GetTaxiMapID() return 1415 end
local open = {
    { name = "Stormwind, Elwynn", nodeID = 2, slotIndex = 1, state = 0 },
    { name = "Darkshire, Duskwood", nodeID = 12, slotIndex = 2, state = 1 },
    { name = "Booty Bay, Stranglethorn", nodeID = 19, slotIndex = 3, state = 1 },
    { name = "Nethergarde Keep, Blasted Lands", nodeID = 45, slotIndex = 4, state = 1 },
}
local shown = open
C_TaxiMap = { GetAllTaxiNodes = function() return shown end }
function GetNumRoutes(slot) return ({ 0, 1, 2, 2 })[slot] end
function TaxiGetNodeSlot(slot, hop) return slot == 3 and hop == 2 and 2 or 99 end
local took = 0
function TakeTaxiNode() took = took + 1 end
function TaxiRequestEarlyLanding() end
C_SummonInfo = { ConfirmSummon = function() end }
function hooksecurefunc(owner, name, hook)
    if type(owner) == "string" then owner, name, hook = _G, owner, name end
    local original = owner[name]
    owner[name] = function(...) original(...) hook(...) end
end
assert(loadfile("addon/ForeverAltStatus/ForeverAltStatus.lua"))("ForeverAltStatus", {})

local function pass(seconds)
    local stop = clock + seconds
    while clock < stop - 0.001 do
        clock = clock + 0.2
        for _, t in ipairs(tickers) do if not t.dead then t.cb() end end
    end
end
local function live()
    local n = 0
    for _, t in ipairs(tickers) do if not t.dead then n = n + 1 end end
    return n
end
local function board(slot)
    shown = open
    frame:send("TAXIMAP_OPENED")
    TakeTaxiNode(slot)
    pass(1.4)
    flying = true
    pass(0.2)
end
local function fly(slot, seconds)
    board(slot)
    pass(seconds)
    flying = false
    stamp = stamp + 300
    pass(0.2)
end
local function store() return ForeverAltStatusDB.flights end

assert(live() == 0)
for _ = 1, 3 do fly(2, 90) end
assert(took == 3 and #store().rows == 3 and live() == 0)
local row = store().rows[1]
assert(row.from == 2 and row.to == 12 and row.hops == 1 and #row.via == 0)
assert(math.abs(row.seconds - 90) <= 0.4, row.seconds)
assert(row.side == 1 and row.build == "1.60.1.70245" and row.flier == nil)
assert(row.land.map == 1431 and row.land.x == 0.7757 and row.land.y == 0.4429)
for key in pairs(row) do assert(key ~= "name" and key ~= "who") end

-- The perk is read at take-off, and a through-flight keeps its stops.
ForeverAltStatusDB.chars.Ada.legacySpent = { [110300] = 1 }
fly(3, 150)
row = store().rows[4]
assert(row.flier == true and row.hops == 2 and row.via[1] == 12 and #row.via == 1)
ForeverAltStatusDB.chars.Ada.legacySpent = {}
fly(4, 100)
row = store().rows[5]
assert(row.flier == false and row.hops == 2 and row.via == nil)      -- a stop the map can't name

-- The map can be gone by the time the flight is taken. The opened map is used.
frame:send("TAXIMAP_OPENED")
shown = {}
TakeTaxiNode(2)
pass(1) flying = true pass(60) flying = false pass(0.4)
assert(#store().rows == 6 and store().rows[6].to == 12)

-- Broken flights are never credited.
board(2) pass(20) TaxiRequestEarlyLanding() pass(20) flying = false pass(0.4)
board(2) pass(20) C_SummonInfo.ConfirmSummon() pass(5) flying = false pass(0.4)
board(2) pass(20) frame:send("PLAYER_LEAVING_WORLD") flying = false pass(0.4)
board(2) pass(20) frame:send("PLAYER_LOGOUT") flying = false pass(0.4)
fly(2, 2)
assert(#store().rows == 6 and live() == 0)
local skipped = store().skipped
assert(skipped.early == 1 and skipped.teleport == 1 and skipped.loading == 1 and skipped.reload == 1)
assert(skipped.length == 1)

-- Not enough money, or the player walked off: nothing is recorded and the timer stops.
frame:send("TAXIMAP_OPENED")
TakeTaxiNode(2)
pass(12)
assert(live() == 0 and #store().rows == 6)
-- Flying without a flight seen from the start, as after a reload.
flying = true frame:send("PLAYER_CONTROL_GAINED") pass(5) flying = false pass(1)
assert(#store().rows == 6)
-- Control returns before the next tick: the landing is timed at once.
board(2) pass(30) clock = clock + 0.05 flying = false frame:send("PLAYER_CONTROL_GAINED")
assert(#store().rows == 7 and live() == 0)

print = print_
SlashCmdList.FOREVERALTSTATUS("flights off")
fly(2, 90)
assert(#store().rows == 7 and store().off == true and printed:find("not timed"))
SlashCmdList.FOREVERALTSTATUS("flights on")
fly(2, 90)
assert(#store().rows == 8 and store().off == nil)
for _ = 1, 500 do fly(2, 10) end
assert(#store().rows == 500 and store().dropped == 8)
io.write("Flight timing, stops, perks, broken flights and the full history passed\n")

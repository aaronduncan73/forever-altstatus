-- Lua 5.1. Walk in a simulated game: turns are kept, and every break stays a break.
local W, H = 3000, 2000
local clock, stamp, x, y, map, speed = 0, 1000, 500, 500, 1431, 0
local taxi, dead, seen, ticker, printed = false, false, true, nil, {}
local frames = {}
function CreateFrame()
    local f = {}
    function f:RegisterEvent(event) self[event] = true end
    function f:SetScript(_, handler) self.send = handler end
    frames[#frames + 1] = f
    return f
end
local function send(event) for _, f in ipairs(frames) do if f[event] then f:send(event) end end end
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 30 end
function UnitFactionGroup() return "Horde" end
function UnitOnTaxi() return taxi end
function UnitIsDeadOrGhost() return dead end
function GetUnitSpeed() return speed end
function IsMounted() return speed > 10 end
function IsSwimming() return false end
function GetBuildInfo() return "1.60.1", "70245" end
function time() return stamp end
function GetTime() return clock end
SlashCmdList = {}
C_Timer = { After = function() end, NewTicker = function(step, cb)
    ticker = { step = step, cb = cb, Cancel = function(self) self.dead = true end }
    return ticker
end }
C_Map = { GetBestMapForUnit = function() return map end, GetMapWorldSize = function() return W, H end,
          GetPlayerMapPosition = function() return seen and { x = x / W, y = y / H } or nil end }
print = function(msg) printed[#printed + 1] = msg end
local shared = {}
for _, file in ipairs({ "ForeverAltStatus", "Walks" }) do
    assert(loadfile("addon/ForeverAltStatus/" .. file .. ".lua"))("ForeverAltStatus", shared)
end

local function fas(text) SlashCmdList.FOREVERALTSTATUS(text) end
local function tick() clock = clock + 0.25 if ticker and not ticker.dead then ticker.cb() end end
local function go(tx, ty, pace)
    pace = pace or 7
    speed = pace
    while math.abs(tx - x) + math.abs(ty - y) > 0.01 do
        local dx, dy = tx - x, ty - y
        local far = math.sqrt(dx * dx + dy * dy)
        local step = math.min(far, pace * 0.25)
        x, y = x + dx / far * step, y + dy / far * step
        tick()
    end
    speed = 0
    for _ = 1, 4 do tick() end
end
local function carry(tx, ty)            -- the ground moves, the player stands still
    for i = 1, 20 do x, y = x + (tx - x) / (21 - i), y + (ty - y) / (21 - i) tick() end
end
local function rows() return ForeverAltStatusDB.walks.rows end
local function last() return rows()[#rows()] end
local function spots(leg)
    local out = {}
    for a, b in leg.xy:gmatch("([%d.]+),([%d.]+)") do out[#out + 1] = { a * W, b * H } end
    return out
end
local function near(p, a, b) return math.abs(p[1] - a) < 2.5 and math.abs(p[2] - b) < 2.5 end

-- Nothing is sampled before the player asks.
assert(not ticker)
fas("walk start  Old Fishing Run ")
assert(ticker and shared.Walk.run)
go(700, 500) go(700, 650) go(760, 650)
fas("walk stop")
local row = last()
assert(ticker.dead and #rows() == 1 and row.name == "Old Fishing Run")
assert(row.level == 30 and row.side == 2 and row.build == "1.60.1.70245" and not row.mounted)
assert(#row.legs == 1 and not row.legs[1].gap and row.legs[1].map == 1431)
local p = spots(row.legs[1])
assert(near(p[1], 500, 500) and near(p[#p], 760, 650) and #p <= 10, #p)
local corners = 0
for _, q in ipairs(p) do if near(q, 700, 500) or near(q, 700, 650) then corners = corners + 1 end end
assert(corners >= 2)
assert(math.abs(row.legs[1].seconds - 410 / 7) < 3, row.legs[1].seconds)

-- A pause leaves a part out, and the two halves are never joined.
fas("walk start") go(800, 650) fas("walk pause") go(900, 700) fas("walk resume") go(950, 700, 14) fas("walk stop")
row = last()
assert(#row.legs == 2 and row.legs[2].gap == "paused" and row.mounted and row.name == nil)
assert(near(spots(row.legs[2])[1], 900, 700))

-- A teleport, a flight, death, a loading screen and a place without a position.
fas("walk start") go(960, 720) x, y = 1500, 900 tick() go(1520, 900) fas("walk stop")
assert(#last().legs == 2 and last().legs[2].gap == "jump")
fas("walk start") go(1540, 900) taxi = true x = 1900 tick() tick() taxi = false go(1950, 900) fas("walk stop")
assert(#last().legs == 2 and last().legs[2].gap == "flight")
fas("walk start") go(1960, 920) dead = true tick() x = 1990 dead = false go(1995, 930) fas("walk stop")
assert(last().legs[2].gap == "dead")
fas("walk start") go(1960, 920) send("PLAYER_LEAVING_WORLD") go(1980, 920) fas("walk stop")
assert(last().legs[2].gap == "loading")
fas("walk start") go(1960, 920) seen = false tick() seen = true go(1980, 920) fas("walk stop")
assert(last().legs[2].gap == "unknown")

-- A boat: none of the crossing is kept, also when the player strolls along the deck.
fas("walk start") go(1980, 940) carry(2200, 940) go(2200, 960) fas("walk stop")
row = last()
assert(#row.legs == 2 and row.legs[2].gap == "carried", #row.legs)
for _, leg in ipairs(row.legs) do for _, q in ipairs(spots(leg)) do
    assert(q[1] < 1996 or q[1] > 2190, q[1])
end end

-- Blink is still a walk. A map border only starts a new leg.
fas("walk start") go(2220, 960) x = x + 20 tick() go(2280, 960) map = 1433 go(2320, 960) fas("walk stop")
row = last()
assert(#row.legs == 2 and row.legs[2].map == 1433 and not row.legs[2].gap)

-- Logging out keeps the walk. Discard and standing still keep nothing.
local n = #rows()
fas("walk start") go(2330, 980) send("PLAYER_LOGOUT")
assert(#rows() == n + 1 and not shared.Walk.run)
fas("walk start") go(2340, 980) fas("walk discard") fas("walk start") tick() fas("walk stop")
assert(#rows() == n + 1)
fas("walk start") fas("walk start") assert(printed[#printed]:find("Already recording"))
fas("WALK Discard") fas("walk stop") assert(printed[#printed]:find("No walk"))
fas("walk") assert(printed[#printed]:find("walks kept"))

-- Bounded: a full walk stops by itself, and the oldest walks make room.
shared.Walk.POINTS = 40
fas("walk start")
for i = 1, 60 do go(2340 + i * 3, i % 2 == 0 and 980 or 990) end
assert(not shared.Walk.run and last().full and #spots(last().legs[1]) <= 42)
for i = 1, 40 do fas("walk start " .. i) go(1000 + i * 5, 1000) fas("walk stop") end
assert(#rows() == 30 and last().name == "40")
for _, r in ipairs(rows()) do for key in pairs(r) do assert(key ~= "who") end end
fas("walk clear") assert(#rows() == 0)
io.write("Walk recording, turns, breaks, boats and the limits passed\n")

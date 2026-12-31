-- Records a walk while the player asks for it. Nothing is sampled at any other time.
--
--   /fas walk start [name]     begin
--   /fas walk pause | resume   leave a part out
--   /fas walk stop             keep it (logging out or /reload does this too)
--   /fas walk discard          forget the walk being recorded
--   /fas walk clear            forget every walk kept so far
--
-- Saved as ForeverAltStatusDB.walks = { rows = { {
--     at = time() when it ended, name, level, side (1 Alliance, 2 Horde), build,
--     mounted, swam = true when that happened, full = true when it ran out of room,
--     legs = { { map = UiMapID, gap = why the walk was broken before this leg, or nil,
--                seconds spent moving, xy = "0.12345,0.54321;..." }, ... },
-- } } }. The newest 30 walks are kept, and no character is named.
local _, shared = ...
local Num, Str, Safe, MapXY, DB, Print = shared.Num, shared.Str, shared.Safe, shared.MapXY, shared.DB, shared.Print

local Walk = {
    KEEP = 30, POINTS = 3000, LEGS = 200, STEP = 0.25,
    MOVED = 1,              -- yards before a new spot is looked at
    BEND = 1.5,             -- yards from a straight line that make a turn
    STRAIGHT = 100,         -- yards of straight line before a point is kept anyway
    JUMP = 45, PACE = 20,   -- further than this is no walk. Blink and Charge are shorter
}
shared.Walk = Walk

local GAPS = {
    paused = "Paused.", flight = "On a flight. That part is left out.", dead = "Dead. That part is left out.",
    carried = "Being carried. That part is left out.", unknown = "No position here. That part is left out.",
}

function Walk.Store()
    local db = DB()
    if type(db.walks) ~= "table" then db.walks = {} end
    if type(db.walks.rows) ~= "table" then db.walks.rows = {} end
    return db.walks
end

-- Width and height of a map in yards. The usual zone size is close enough when the game won't say.
function Walk.Size(id)
    Walk.sizes = Walk.sizes or {}
    if not Walk.sizes[id] then
        local ok, width, height = false
        if C_Map.GetMapWorldSize then ok, width, height = pcall(C_Map.GetMapWorldSize, id) end
        width, height = ok and Num(width), ok and Num(height)
        Walk.sizes[id] = width and height and width > 0 and height > 0 and { width, height } or { 4000, 2667 }
    end
    return Walk.sizes[id][1], Walk.sizes[id][2]
end

local function FromLine(p, a, b)
    local dx, dy = b.x - a.x, b.y - a.y
    local length = dx * dx + dy * dy
    local t = length > 0 and math.max(0, math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / length)) or 0
    return math.sqrt((p.x - a.x - t * dx) ^ 2 + (p.y - a.y - t * dy) ^ 2)
end
local function Apart(a, b) return math.sqrt((a.x - b.x) ^ 2 + (a.y - b.y) ^ 2) end

local function Keep(run, spot)
    local width, height = Walk.Size(run.leg.map)
    run.leg.text[#run.leg.text + 1] = string.format("%.5f,%.5f", spot.x / width, spot.y / height)
    run.leg.last = spot
    run.points = run.points + 1
end

-- End the leg being walked. `reason` says why the next one isn't joined to it.
function Walk.Close(run, reason)
    local leg = run.leg
    if leg then
        if #leg.waiting > 0 then Keep(run, leg.waiting[#leg.waiting]) end
        if #leg.text > 1 then
            run.legs[#run.legs + 1] = { map = leg.map, gap = leg.gap, xy = table.concat(leg.text, ";"),
                                        seconds = math.floor(leg.seconds * 10 + 0.5) / 10 }
        end
        run.leg = nil
    end
    if reason then
        if not run.gap and GAPS[reason] then Print(GAPS[reason]) end
        run.gap = run.gap or reason
    end
end

local function Begin(run, id, spot)
    local gap = #run.legs > 0 and run.gap or nil
    if run.gap and run.gap ~= "paused" and GAPS[run.gap] then Print("Recording again.") end
    run.gap = nil
    run.leg = { map = id, gap = gap, text = {}, waiting = {}, seconds = 0, newest = spot }
    Keep(run, spot)
end

-- True when the player's own speed can't explain a step: boats and trams move the ground.
local function Moved(distance, passed)
    local speed = Num(Safe(GetUnitSpeed, "player"))
    return speed and distance > (speed * 1.3 + 3) * passed, speed
end

-- Two steps in a row. One alone can be Blink, or stopping just before the look.
local function Carried(run, distance, passed)
    run.carried = Moved(distance, passed) and (run.carried or 0) + 1 or 0
    return run.carried > 1
end

local function Broken()
    if UnitOnTaxi and Safe(UnitOnTaxi, "player") == true then return "flight" end
    if UnitIsDeadOrGhost and Safe(UnitIsDeadOrGhost, "player") == true then return "dead" end
end

function Walk.Sample()
    local run = Walk.run
    if not run or run.paused then return end
    local now, reason = GetTime(), Broken()
    local id = not reason and Num(Safe(C_Map.GetBestMapForUnit, "player"))
    local ok, x, y = pcall(MapXY, id)
    if reason or not id or not ok or not x then return Walk.Close(run, reason or "unknown") end
    local width, height = Walk.Size(id)
    local spot = { x = x * width, y = y * height, at = now }
    if run.leg and run.leg.map ~= id then Walk.Close(run) end
    if not run.leg then
        if run.adrift then              -- wait on a boat until the player walks again
            local before = run.adrift
            local moving, speed = Moved(Apart(spot, before), now - before.at)
            run.adrift = { x = spot.x, y = spot.y, at = now, map = id }
            if before.map ~= id or moving or speed == 0 then return end
            run.adrift = nil
        end
        return Begin(run, id, spot)
    end
    local leg = run.leg
    local distance, passed = Apart(spot, leg.newest), now - leg.newest.at
    if distance > Walk.JUMP + Walk.PACE * passed then
        Walk.Close(run, "jump")
        return Begin(run, id, spot)
    end
    if Carried(run, distance, passed) then
        leg.waiting[#leg.waiting] = nil     -- the step taken before this was noticed
        run.adrift = { x = spot.x, y = spot.y, at = now, map = id }
        return Walk.Close(run, "carried")
    end
    if distance < Walk.MOVED then return end
    if IsMounted and Safe(IsMounted) == true then run.mounted = true end
    if IsSwimming and Safe(IsSwimming) == true then run.swam = true end
    leg.seconds = leg.seconds + math.min(passed, 1)
    leg.newest = spot
    local turned = Apart(spot, leg.last) > Walk.STRAIGHT
    for _, old in ipairs(leg.waiting) do turned = turned or FromLine(old, leg.last, spot) > Walk.BEND end
    if turned and #leg.waiting > 0 then
        Keep(run, leg.waiting[#leg.waiting])
        leg.waiting = {}
    end
    leg.waiting[#leg.waiting + 1] = spot
    if run.points >= Walk.POINTS or #run.legs >= Walk.LEGS then
        run.full = true
        Walk.Stop()
    end
end

function Walk.Start(name)
    if Walk.run then return Print("Already recording. /fas walk stop keeps it, /fas walk discard forgets it.") end
    if not (C_Map and C_Map.GetBestMapForUnit and C_Timer and C_Timer.NewTicker) then
        return Print("This game version can't record walks.")
    end
    local faction = Safe(UnitFactionGroup, "player")
    local run = { legs = {}, points = 0, name = Str(name) and name:sub(1, 80), level = Num(Safe(UnitLevel, "player")),
                  side = faction == "Alliance" and 1 or faction == "Horde" and 2 or nil }
    local ok, version, build = pcall(GetBuildInfo)
    if ok and Str(version) then run.build = version .. (Str(build) and "." .. build or "") end
    Walk.run = run
    run.ticker = C_Timer.NewTicker(Walk.STEP, function() pcall(Walk.Sample) end)
    Print("Recording your walk. /fas walk stop when you get there. /fas walk pause leaves a part out.")
    pcall(Walk.Sample)
end

local function End()
    local run = Walk.run
    Walk.run = nil
    if run and run.ticker then run.ticker:Cancel() end
    return run
end

function Walk.Stop()
    local run = End()
    if not run then return Print("No walk is being recorded.") end
    Walk.Close(run)
    if #run.legs == 0 then return Print("You didn't go anywhere, so nothing was kept.") end
    local rows = Walk.Store().rows
    rows[#rows + 1] = { at = time(), name = run.name, level = run.level, side = run.side, build = run.build,
                        mounted = run.mounted, swam = run.swam, full = run.full, legs = run.legs }
    if #rows > Walk.KEEP then
        table.remove(rows, 1)
        Print("Only the newest " .. Walk.KEEP .. " walks are kept, so the oldest was let go.")
    end
    Print((run.full and "The walk is full, so recording stopped. " or "") .. "Walk kept"
        .. (run.name and " as " .. run.name or "") .. ". After /reload, open Saved journeys > Recorded walks.")
end

function Walk.Discard()
    Print(End() and "Walk forgotten." or "No walk is being recorded.")
end

function Walk.Pause()
    if not Walk.run then return Print("No walk is being recorded.") end
    if Walk.run.paused then return Print("Already paused. /fas walk resume carries on.") end
    pcall(Walk.Sample)
    Walk.Close(Walk.run, "paused")
    Walk.run.paused, Walk.run.adrift = true, nil
end

function Walk.Resume()
    if not (Walk.run and Walk.run.paused) then return Print("No walk is paused.") end
    Walk.run.paused = nil
    Print("Recording again.")
    pcall(Walk.Sample)
end

function Walk.Status()
    local run, kept = Walk.run, #Walk.Store().rows
    Print((run and (run.paused and "A walk is paused. " or "A walk is being recorded. ") or "") .. kept .. " walks kept. "
        .. "Use /fas walk start [name], pause, resume, stop, discard or clear.")
end

function Walk.Command(word, name)
    word = word:lower()
    if word == "start" then Walk.Start(name)
    elseif word == "stop" then Walk.Stop()
    elseif word == "pause" then Walk.Pause()
    elseif word == "resume" then Walk.Resume()
    elseif word == "discard" then Walk.Discard()
    elseif word == "clear" then
        Walk.Store().rows = {}
        Print("The walks kept so far are forgotten.")
    else Walk.Status() end
end

-- A loading screen breaks the walk. Logging out or /reload keeps what there is.
local frame = CreateFrame("Frame")
pcall(frame.RegisterEvent, frame, "PLAYER_LEAVING_WORLD")
pcall(frame.RegisterEvent, frame, "PLAYER_LOGOUT")
frame:SetScript("OnEvent", function(_, event)
    if not Walk.run then return end
    if event == "PLAYER_LOGOUT" then pcall(Walk.Stop) else pcall(Walk.Close, Walk.run, "loading") end
end)

-- chars[who].ledger = { rows (lifetime per map/level), session = { start, at, rows },
--   kept = the last session of KEEP or longer, only while `session` is shorter than that,
--   areas (per map/level/subzone), quests (QuestTimes), mobs, samples (Encounters), zones (Rewards) }.
-- Rows carry seconds by state (s), XP by origin (xp), kills, deaths and signed copper (money).
-- rest and group are included in kill XP. Only session rows survive a UI reload as this evening.
local _, A = ...
local Num, Str, Safe = A.Num, A.Str, A.Safe
local L = { events={}, windows={}, gains={}, tags={}, active={}, flags={} }
A.Ledger = L
local frame = CreateFrame("Frame")
local counts = setmetatable({}, {__mode="k"})

-- The most rows of each list. The game reads all of them at every login, so they stay well under a megabyte for a
-- character. The row that was touched longest ago makes room.
L.LIMITS = { rows=600, areas=600, mobs=1000, samples=500, quests=1000, zones=80, items=120, parts=24,
             open=40, pieces=40, sources=16, runs=100, runParts=20, bosses=50, mobLevels=80 }
local KEEP = 300                    -- a shorter visit doesn't replace the last session, in seconds without breaks
local WALKED = 3                    -- a mailbox is out of reach after walking this long
local NAMED = 5                     -- how long the game may take to name the place after a login

local function now() return Num(Safe(time)) or 0 end
function L.Clock() return Num(Safe(GetTime)) or L.last or 0 end

-- An aggregate has a bounded key space. No walk through it on the normal hit path.
function L.Bucket(t, key, limit)
    if not t[key] then
        local n = counts[t]
        if not n then
            n = 0
            for _ in pairs(t) do n = n + 1 end
        end
        while n >= limit do
            local oldest, at
            for k,row in pairs(t) do
                if not at or row.at < at then oldest, at = k, row.at end
            end
            t[oldest] = nil
            n = n - 1
        end
        counts[t] = n + 1
        t[key] = {}
    end
    t[key].at = L.data.session.at or now()
    return t[key]
end

local function row(rows, key, limit)
    local r = L.Bucket(rows, key, limit)
    if not r.s then
        r.level, r.map = L.level, L.map
        r.s, r.xp, r.money = {}, {}, {}
    end
    if L.named or not r.zone then r.zone = L.zone end
    return r
end

local function place(phase)
    local _, _, kind = A.Try(IsInInstance or function() end)
    kind = Str(kind)
    L.blocked = kind == "raid" or kind == "pvp" or kind == "arena" or Safe(IsInRaid) == true
    -- PLAYER_LOGIN can still report the outdoor zone. Wait for the world
    -- before deciding whether the character returned to the same instance.
    if L.DungeonPlace and phase~="login" then A.Try(L.DungeonPlace,kind) end
    L.map = Num(Safe(C_Map and C_Map.GetBestMapForUnit, "player")) or 0
    local zone = Str(Safe(GetRealZoneText))
    L.named, L.zone = zone ~= nil, zone or "Unknown"
    L.asked = L.Clock()
    -- Right after a login the game may not know yet. Book nothing until it does, or NAMED seconds have gone by.
    if not L.named and L.since and L.asked-L.since<NAMED then
        L.current, L.total, L.area = nil, nil, nil
        return
    end
    L.since = nil
    L.part = Str(Safe(GetSubZoneText)) or L.zone
    local key = L.map .. ":" .. L.level
    L.key = key .. ":" .. L.part
    L.total = row(L.data.rows, key, L.LIMITS.rows)
    L.current = row(L.data.session.rows, key, L.LIMITS.rows)
    if L.blocked then L.area = nil return end
    L.area = row(L.data.areas, L.key, L.LIMITS.areas)
    L.area.part = L.part
end

local function add(r, group, key, n)
    if not r then return end
    local t = group and r[group] or r
    t[key] = (t[key] or 0) + n
end

function L.Add(group, key, n, context)
    local c = context or L
    add(c.current, group, key, n)
    add(c.total, group, key, n)
    add(c.area, group, key, n)
    if c.runPart and (group=="s" or group=="xp" or key=="kills" or key=="deaths") then
        add(c.runPart, group, key, n)
    end
end

function L.Context()
    return {current=L.current, total=L.total, area=L.area, runPart=L.runPart, level=L.level, map=L.map, key=L.key}
end

local function mode()
    local f = L.flags
    if f.away then return "away" end
    if f.dead then return "dead" end
    if f.flight then return "flight" end
    if next(L.windows) then return "town" end
    if f.fight then return "fight" end
    return f.moving and "way" or "still"
end

function L.Book()
    local t = L.Clock()
    if t==L.last then return end
    if not L.named and (L.since or t-L.asked>=NAMED) then
        place()
        if L.since then return end
    end
    -- Control events can precede the taxi flag change in either direction.
    -- Recheck before charging the first non-zero interval after the event.
    if L.checkTaxi then
        L.flags.flight = Safe(UnitOnTaxi,"player")
        L.checkTaxi = nil
    end
    -- MAIL_SHOW sometimes has no MAIL_CLOSED. Don't charge the rest of the evening to the mailbox after walking away,
    -- but a step beside it ends nothing.
    if L.flags.moving and L.windows.MAIL and t-L.moved>=WALKED then L.windows.MAIL=nil end
    local dt, state = t-L.last, mode()
    L.last = t
    if dt<=0 then return end
    L.data.session.at = now()
    L.Add("s", state, dt)
    if L.DungeonTime then L.DungeonTime(state,dt) end
    if state == "fight" or state == "way" or state == "still" then
        L.play = L.play + dt
    end
end

-- The bar is the sole source of total XP. Classify a matching change on either side
-- of its event. A late hand-in moves XP from 'other', never creates additional XP.
local function pair()
    for i=#L.gains,1,-1 do
        local g = L.gains[i]
        if L.last-g.t > 2 then table.remove(L.gains,i)
        else
            for j=#L.tags,1,-1 do
                local tag = L.tags[j]
                if math.abs(g.t-tag.t)<=2 and g.amount >= tag.amount then
                    L.Add("xp","other",-tag.amount,g)
                    L.Add("xp",tag.kind,tag.amount,g)
                    -- This client never says how much was rested. A kill takes its whole XP off the rested pool, or what is
                    -- left there, and half of that is the bonus. Nothing but kills uses the pool.
                    local line = tag.line
                    if line and line.runMob then line.runMob.xp=line.runMob.xp+tag.amount end
                    if line and line.rest == 0 and g.spent > 0 then
                        local used = math.min(tag.amount,g.spent)
                        local extra = math.floor(used/2)
                        g.spent = g.spent - used
                        if line.mob then line.mob.rest = line.mob.rest + extra end
                        L.Add("xp","rest",extra,g)           -- in the row that has the XP
                    end
                    g.amount = g.amount - tag.amount
                    table.remove(L.tags,j)
                    if g.amount == 0 then table.remove(L.gains,i) break end
                end
            end
        end
    end
end

function L.Tag(kind, amount, line)
    if not amount or amount <= 0 then return end
    A.Append(L.tags, {kind=kind, amount=amount, t=L.last, line=line}, 16)
    pair()
end

local function bar()
    local xp, maximum = Num(Safe(UnitXP,"player")), Num(Safe(UnitXPMax,"player"))
    if not xp or not maximum then return end
    local level = A.Level() or L.level
    local pool = Num(Safe(GetXPExhaustion))
    if L.bar then
        local diff = xp-L.bar
        if level > L.barLevel then
            if xp == L.bar and maximum == L.maximum and level < 60 then return end
            diff = L.maximum - L.bar + (level < 60 and xp or 0)
        elseif diff < 0 then return end
        if diff > 0 and L.barLevel < 60 then
            local g = L.Context()
            g.amount, g.t = diff, L.last
            -- An empty pool is nil. More than the XP can't have gone: then the game just didn't answer.
            g.spent = L.pool and L.pool - (pool or 0) or 0
            if g.spent > diff then g.spent = 0 end
            L.Add("xp","other",diff,g)
            A.Append(L.gains,g,16)
            pair()
        end
    end
    L.bar, L.maximum, L.barLevel, L.pool = xp, maximum, level, pool
end

local function hearth()
    local fn = C_Item and C_Item.GetItemCooldown or GetItemCooldown
    if not fn or not L.data then return end     -- it can be asked for a moment after the recorder was switched off
    local ok,start,duration = A.Try(fn,6948)
    if not ok then return end
    start,duration = Num(start),Num(duration)
    if start and duration and (duration == 0 or duration > 2) then
        L.data.hearthReady = now() + math.ceil(math.max(0,start+duration-L.Clock()))
    end
end

local function lasted(session)
    local seconds = 0
    for _,r in pairs(session.rows or {}) do
        for state,n in pairs(r.s or {}) do
            if state ~= "away" then seconds = seconds + n end
        end
    end
    return seconds >= KEEP
end

-- The clock gives fractions with many digits, and the file is text. Hundredths are plenty.
local function round(t)
    for k,v in pairs(t) do
        if t==L.data and k=="runs" then round(v[#v] or {})
        elseif type(v) == "table" then round(v)
        elseif type(v) == "number" and v%1 ~= 0 then t[k] = math.floor(v*100+0.5)/100 end
    end
end

L.Round = round

-- Somebody played without being recorded. The quests and the dungeon run that were open have a hole in them now.
local function hole(ledger)
    if type(ledger) ~= "table" then return end
    if ledger.session then ledger.session.pending = nil end
    local last = ledger.runs and ledger.runs[#ledger.runs]
    if last and last.resume then
        if not last.resume.left then last.partial = true end
        last.resume = nil
    end
end

local function login()
    local c = A.Me()
    if not c or not c.level or A.DB().v ~= 2 then return end
    if A.Off("play") then return hole(c.ledger) end
    c.ledger = c.ledger or {rows={}, areas={}, quests={}, mobs={}, samples={}, zones={}}
    L.data, L.level, L.last = c.ledger, c.level, L.Clock()
    L.play,L.kills,L.looted = 0,0,0
    L.previous = L.data.session
    if L.previous and lasted(L.previous) then L.data.kept = L.previous end
    L.data.session = {start=now(),at=now(),rows={}}
    L.flags.away = Safe(UnitIsAFK,"player")
    L.flags.flight = Safe(UnitOnTaxi,"player")
    L.flags.dead = Safe(UnitIsDeadOrGhost,"player")
    L.flags.fight = Safe(UnitAffectingCombat,"player")
    L.since = L.last
    if L.DungeonLogin then L.DungeonLogin() end
    place("login")
    bar()
    hearth()
    L.balance = Num(Safe(GetMoney))
end

local function entering(_,reload)
    if L.previous then
        local continuing = not (issecretvalue and issecretvalue(reload)) and reload
        if continuing then L.data.session = L.previous end
        if L.Resume then L.Resume(L.previous.pending, continuing) end
        L.previous.pending = nil
    end
    L.previous = nil
    bar()                   -- XP for discovering a dungeon comes with the loading screen, and belongs to the road there
    place()
end

function L.On(event, fn)
    L.events[event] = fn
    if event == "UNIT_SPELLCAST_SUCCEEDED" and frame.RegisterUnitEvent and
            pcall(frame.RegisterUnitEvent,frame,event,"player") then return end
    pcall(frame.RegisterEvent,frame,event)
end

local function handle(event,...)
    if L.data then L.Book() end
    L.events[event](...)
end

frame:SetScript("OnEvent",function(_,event,...)
    if not L.data and event ~= "PLAYER_LOGIN" then return end
    if event=="UNIT_TARGET" or event=="UNIT_LEVEL" then
        if not L.runPart or not L.PartyUnit[Str(...)] then return end
    end
    local _,_,elapsed=A.Run(event,handle,event,...)
    if elapsed and L.data then
        local s = L.data.session
        s.ms, s.calls = (s.ms or 0)+elapsed,(s.calls or 0)+1
        if event=="PARTY_KILL" or event=="UNIT_DIED" or event=="CHAT_MSG_COMBAT_XP_GAIN" then
            s.killMs,s.killCalls=(s.killMs or 0)+elapsed,(s.killCalls or 0)+1
        end
    end
end)

L.On("PLAYER_LOGIN",login)
L.On("PLAYER_ENTERING_WORLD",entering)
L.On("PLAYER_XP_UPDATE",bar)
L.On("PLAYER_LEVEL_UP",function(level)
    if Num(level) then bar() L.level=level place() end
end)
L.On("UPDATE_EXHAUSTION",function()
    local pool=Num(Safe(GetXPExhaustion))
    if pool and (not L.pool or pool>L.pool) then L.pool=pool end
end)
L.On("PLAYER_STARTED_MOVING",function()
    if not L.flags.moving then L.moved=L.last end
    L.flags.moving=true
end)
L.On("PLAYER_STOPPED_MOVING",function() L.flags.moving=false end)
L.On("PLAYER_FLAGS_CHANGED",function() L.flags.away=Safe(UnitIsAFK,"player") end)
local function taxi(expected)
    L.flags.flight = Safe(UnitOnTaxi,"player")
    L.checkTaxi = (L.flags.flight == true) ~= expected
end
L.On("PLAYER_CONTROL_LOST",function() taxi(true) end)
L.On("PLAYER_CONTROL_GAINED",function() taxi(false) end)
L.On("PLAYER_DEAD",function()
    if not L.flags.dead then L.Add(nil,"deaths",1) end
    L.flags.dead=true
end)
L.On("PLAYER_ALIVE",function() L.flags.dead=Safe(UnitIsDeadOrGhost,"player") end)
L.On("PLAYER_UNGHOST",function() L.flags.dead=false end)
for _,e in ipairs({"ZONE_CHANGED","ZONE_CHANGED_NEW_AREA","ZONE_CHANGED_INDOORS","GROUP_ROSTER_UPDATE"}) do
    L.On(e,function() bar() place() end)
end
for _,pairing in ipairs({"MERCHANT_SHOW","TRAINER_SHOW","MAIL_SHOW","BANKFRAME_OPENED","AUCTION_HOUSE_SHOW"}) do
    local key = pairing:gsub("_%u+$","")
    L.On(pairing,function()
        L.windows[key]=true
        if key=="MERCHANT" and L.DungeonRepair then L.DungeonRepair() end
    end)
    L.On(key.."_CLOSED",function() L.windows[key]=nil end)
end
L.On("BAG_UPDATE_COOLDOWN",hearth)
L.On("PLAYER_CAMPING",hearth)
L.On("PLAYER_LOGOUT",function()
    if L.Flush then L.Flush() end
    if L.Suspend then L.Suspend() end
    if L.DungeonLogout then L.DungeonLogout() end
    L.data.session.at=now()
    if lasted(L.data.session) then L.data.kept=nil end
    round(L.data)
end)

-- Switched off (Options.lua): end it as a logout does. It only starts again with a fresh load, when nothing is left over
-- from before, such as the XP bar or what was in the bags.
function L.Close()
    if not L.data then return end
    local ledger = L.data
    L.Book()
    L.events.PLAYER_LOGOUT()
    L.data, L.runPart = nil, nil
    hole(ledger)
end

function L.Report()
    if not L.data then return end
    L.Book()
    local s,seconds,kills,xp,net,away= L.data.session,0,0,0,0,0
    for _,r in pairs(s.rows) do
        for _,v in pairs(r.s) do seconds=seconds+v end
        for _,v in pairs(r.money) do net=net+v end
        away=away+(r.s.away or 0)
        kills=kills+(r.kills or 0)
        xp=xp+(r.xp.kill or 0)+(r.xp.quest or 0)+(r.xp.other or 0)
    end
    A.Print(string.format("Session: %.0f s online, %.0f s away, %d XP, %d kills, %+d copper.",
        seconds,away,xp,kills,net))
    if s.calls then A.Print(string.format("Recorder: %.4f ms/event (%d events).",s.ms/s.calls,s.calls)) end
    if kills>0 and s.killMs then
        A.Print(string.format("Kill events: %.4f ms/credited kill.",s.killMs/kills))
    end
end

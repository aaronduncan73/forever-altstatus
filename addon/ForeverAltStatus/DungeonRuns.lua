-- A visit to a party instance. The ledger owns the clock, XP attribution and
-- kill credit. Nothing here scans prior runs or saves a player identifier.
local _, A = ...
local L, Num, Str, Safe = A.Ledger, A.Num, A.Str, A.Safe
local limits = L.LIMITS
local hidden = issecretvalue or function() return false end
local BREAK = 30*60
local PORTAL = 120                    -- assembly window on either side of the portal
local run, trip, initial, roster
local levels, ring, nextSlot, bossUnits, seen, mobCount
local party = {party1=true,party2=true,party3=true,party4=true}
L.PartyUnit=party

local function now() return Num(Safe(time)) or 0 end

-- Readable identities live only in memory. Incomplete reads cannot prove
-- a substitution. A complete roster is sorted so swapping slots is harmless.
local function group(previous)
    local sizes, keys, known = {}, {}, {}
    local n=Num(Safe(GetNumSubgroupMembers))
    if not n and previous then n=#previous end
    for i=1,4 do
        local u="party"..i
        if (n and i<=n) or Safe(UnitExists,u) then
            local id=Str(Safe(UnitGUID,u))
            local level=Num(Safe(UnitLevel,u))
            if not level or level<=0 or level>63 then
                level=id and roster and roster.known[id] or 0
            end
            sizes[#sizes+1]=level
            if id then
                keys[#keys+1]=id
                known[id]=level
            end
        end
    end
    if #keys==#sizes then
        table.sort(keys)
        local signature=table.concat(keys,":")
        local changed=roster and roster.signature~=signature
        roster={signature=signature,known=known,count=#sizes}
        return sizes,changed
    end
    if roster then
        for id,level in pairs(known) do
            if roster.known[id] then roster.known[id]=level end
        end
    end
    if n and roster and n~=roster.count then roster=nil end
    return sizes
end

-- Cancel equal levels one at a time (including duplicates). A zero on
-- either side is a missing observation, not evidence of a level change.
local function reconcile(old,sizes)
    if #old~=#sizes then return false end
    local remaining={}
    for i,level in ipairs(old) do remaining[i]=level end
    for _,level in ipairs(sizes) do
        if level~=0 then
            local match,unknown
            for j,previous in ipairs(remaining) do
                if level==previous then match=j break end
                if previous==0 then unknown=j end
            end
            if not match and not unknown then return false end
            table.remove(remaining,match or unknown)
        end
    end
    for i,level in ipairs(sizes) do
        if level==0 then sizes[i]=table.remove(remaining) end
    end
    return true
end

local function split()
    if not run or trip then return end
    local parts=run.parts
    local p=parts[#parts]
    local sizes,changed=group(p and p.party)
    local same=p and not changed and reconcile(p.party,sizes) and p.level==L.level
    table.sort(sizes)
    if p and (same or (not next(p.s) and not next(p.xp) and p.kills==0 and p.deaths==0)) then
        p.level,p.party,L.runPart=L.level,sizes,p
        return
    end
    if #parts>=limits.runParts then
        -- Keep the first parts intact rather than crediting the wrong party.
        run.partial,L.runPart=true,nil
        return
    end
    p={level=L.level,party=sizes,s={},xp={},kills=0,deaths=0,mobs={}}
    parts[#parts+1]=p
    L.runPart=p
    mobCount[p]=0
end

local function resetCache()
    levels,ring,nextSlot,bossUnits,seen,mobCount={},{},0,{},{},{}
    roster=nil
    if run then
        for _,id in ipairs(run.bosses) do seen[id]=true end
    end
end

-- Link a level only to the very same spawn. Numeric-only events have no
-- spawn identity and must not inherit the level of a nearby creature.
function L.DungeonTarget(unit,guid)
    if not L.runPart then return end
    guid=Str(guid or Safe(UnitGUID,unit))
    if not guid or not guid:find("^Creature%-") then return end
    if unit:find("^boss") or Safe(UnitClassification,unit)=="worldboss" then
        bossUnits[L.Creature(guid) or 0]=true
    end
    local level=Num(Safe(UnitLevel,unit))
    if not level or level<=0 or level>63 then return end
    if not levels[guid] then
        nextSlot=nextSlot%128+1
        if ring[nextSlot] then levels[ring[nextSlot]]=nil end
        ring[nextSlot]=guid
    end
    levels[guid]=level
end

local function bosses()
    if not L.runPart then return end
    for i=1,5 do L.DungeonTarget("boss"..i) end
end

function L.DungeonTargets()
    L.DungeonTarget("target")
    for u in pairs(party) do L.DungeonTarget(u.."target") end
    bosses()
end

local function boss(id)
    if seen[id] or not (bossUnits[id] or A.DungeonBossIDs[id]) then return end
    if #run.bosses<limits.bosses then
        run.bosses[#run.bosses+1]=id
        seen[id]=true
    else run.partial=true end
end

-- A boss that is being looted is dead, also when the game didn't say who died.
function L.DungeonLoot(id)
    if L.runPart then boss(id) end
end

-- The creatures of one level, 0 where nobody knows it, with `kills` more of them.
function L.DungeonMob(part,kills,guid)
    if not run or not mobCount[part] then return end
    local level=levels[guid] or 0
    local m=part.mobs[level]
    if not m then
        if mobCount[part]>=limits.mobLevels then run.partial=true return end
        mobCount[part]=mobCount[part]+1
        m={n=0,xp=0}
        part.mobs[level]=m
    end
    m.n=m.n+(kills or 0)
    return m
end

function L.DungeonKill(part,id,guid)
    if not run or not mobCount[part] then return end
    boss(id)
    return L.DungeonMob(part,1,guid)
end

-- A boss fight that was won. Its number isn't the creature's, so the name goes with it, and the program looks that up.
local function won(id,name,_,_,success)
    id,success=Num(id),not hidden(success) and success
    if not L.runPart or not id or (success~=1 and success~=true) then return end
    local list=run.encounters or {}
    for _,old in ipairs(list) do if old.id==id then return end end
    if #list>=limits.bosses then run.partial=true return end
    list[#list+1]={id=id,name=Str(name)}
    run.encounters=list
end

local function start(id,name,diff,partial)
    local t=now()
    run={map=id,name=name,difficulty=diff,start=t,at=t,outside=0,
         partial=partial or nil,bosses={},parts={}}
    L.data.runs=L.data.runs or {}
    A.Append(L.data.runs,run,L.LIMITS.runs)
    resetCache()
end

-- Only book a trip to the dungeon if the character actually returns. The
-- ledger already distinguishes AFK from dead, including on a corpse run.
function L.DungeonTime(state,seconds)
    if not trip then return end
    if L.data.session.at-run.at>=BREAK then
        L.Round(run)
        run,trip=nil,nil
        return
    end
    if trip.ghost and (state=="dead" or (state=="away" and L.flags.dead)) then
        trip[state]=(trip[state] or 0)+seconds
    else
        trip.left=trip.left+seconds
    end
end

-- The wall clock decides whether a return is still plausible. The ledger
-- alone contributes seconds, so neither a logout nor a reload adds time.
function L.DungeonLogin()
    initial,run,trip,L.runPart=true,nil,nil,nil
    local rows=L.data.runs
    local last=rows and rows[#rows]
    local saved=last and last.resume
    if not saved then return end
    last.resume=nil
    if saved.addon~=A.DB().addon then return end
    if saved.left then
        if now()-last.at>=BREAK then return end
        trip=saved
    end
    run=last
    resetCache()
end

function L.DungeonLogout()
    if not run then return end
    if not trip then run.at=now() end
    run.resume=trip or {}
    run.resume.addon=A.DB().addon
end

local function leave()
    if not run or trip then return end
    if initial then
        -- Logged out inside but the client placed us outside. Keep the
        -- original at, even if we log out again before walking back in.
        if now()-run.at>=BREAK then run=nil return end
    else
        run.at=now()
    end
    local ghost=L.flags.dead or Safe(UnitIsDeadOrGhost,"player") or nil
    trip={left=0,ghost=ghost,returning=ghost}
    L.runPart=nil
end

-- At assembly there is no prior progress to mix with a new clear. Never
-- use a creature GUID field as proof of instance identity on this client.
local function gathering()
    if run.at-run.start>PORTAL or now()-run.at>PORTAL or #run.bosses>0 then return false end
    for _,p in ipairs(run.parts) do
        if p.kills>0 or p.deaths>0 or p.s.fight or next(p.xp) then return false end
    end
    return true
end

local function resumeTrip()
    local p=run.parts[#run.parts]
    for _,state in ipairs({"dead","away"}) do
        if trip[state] then p.s[state]=(p.s[state] or 0)+trip[state] end
    end
    run.outside=run.outside+trip.left
    if not trip.returning and not gathering() then run.partial=true end
end

local function enter(id,name,diff)
    -- For a moment after the loading screen the game gives 0, which says nothing.
    if run and run.map==id then
        if diff==0 then diff=run.difficulty elseif run.difficulty==0 then run.difficulty=diff end
    end
    local changed=run and (run.map~=id or run.difficulty~=diff)
    if not run or changed or (trip and now()-run.at>=BREAK) then
        if changed and not trip and not initial then run.at=now() end
        if run then L.Round(run) end
        start(id,name,diff,initial)
    elseif trip then
        resumeTrip()
    end
    trip=nil
    run.at=now()
    split()
    if L.runPart and not mobCount[L.runPart] then
        local n=0
        for _ in pairs(L.runPart.mobs) do n=n+1 end
        mobCount[L.runPart]=n
    end
    L.DungeonTargets()
end

function L.DungeonPlace(kind)
    if not kind then return end
    if kind~="party" or L.blocked then
        leave()
    elseif GetInstanceInfo then
        local ok,name,what,diff,_,_,_,_,id=A.Try(GetInstanceInfo)
        id=Num(id)
        if not ok or Str(what)~="party" or not id or id<=0 then return end
        enter(id,Str(name) or "",Num(diff) or 0)
    end
    initial=false
end

-- A request to reset is not confirmation. Only accept the game's success
-- message for this instance, in the installed locale.
local function reset(msg)
    if not trip or not Str(msg) or not Str(INSTANCE_RESET_SUCCESS) or run.name=="" then return end
    local ok,expected=pcall(string.format,INSTANCE_RESET_SUCCESS,run.name)
    if ok and msg==expected then
        L.Round(run)
        run,trip,L.runPart=nil,nil,nil
    end
end

L.On("CHAT_MSG_SYSTEM",reset)
L.On("INSTANCE_ENCOUNTER_ENGAGE_UNIT",bosses)
L.On("ENCOUNTER_END",won)
L.On("UNIT_TARGET",function(unit)
    if L.runPart and party[Str(unit)] then L.DungeonTarget(unit.."target") end
end)
L.On("UNIT_LEVEL",function(unit)
    if L.runPart and party[Str(unit)] then split() end
end)
function L.DungeonRepair()
    if trip then trip.returning=true end
end

-- A visit to a party instance. The ledger owns the clock, XP attribution and
-- kill credit. Nothing here scans prior runs or saves a player identifier.
local _, A = ...
local L, Num, Str, Safe = A.Ledger, A.Num, A.Str, A.Safe
local limits = L.LIMITS
local BREAK = 30*60
local run, left, outside, initial, roster, returning
local levels, ring, nextSlot, bossUnits, seen, mobCount
local party = {party1=true,party2=true,party3=true,party4=true}
L.PartyUnit=party

local function now() return Num(Safe(time)) or 0 end

-- Only the levels leave memory. A replacement of the same level also starts
-- a part when both rosters have readable identities. Reordering does not.
local function group()
    local sizes, keys = {}, {}
    local n = Num(Safe(GetNumSubgroupMembers)) or 0
    for i=1,4 do
        local u="party"..i
        if i<=n or Safe(UnitExists,u) then
            local level=Num(Safe(UnitLevel,u))
            sizes[#sizes+1]=level and level>0 and level<=63 and level or 0
            keys[#keys+1]=Str(Safe(UnitGUID,u)) or ""
        end
    end
    table.sort(sizes)
    table.sort(keys)
    return sizes,table.concat(keys,":")
end

local function split()
    if not run or left then return end
    local sizes, keys=group()
    local parts=run.parts
    local p=parts[#parts]
    if p and p.level==L.level and (not roster or keys==roster)
            and table.concat(sizes,",")==table.concat(p.party,",") then
        roster,L.runPart=keys,p
        return
    end
    if #parts>=limits.runParts then
        -- Keep the first parts intact rather than crediting the wrong party.
        run.partial,L.runPart=true,nil
        return
    end
    p={level=L.level,party=sizes,s={},xp={},kills=0,deaths=0,mobs={}}
    parts[#parts+1]=p
    roster,L.runPart=keys,p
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

function L.DungeonKill(part,id,guid)
    if not run or not mobCount[part] then return end
    if not seen[id] and (bossUnits[id] or A.DungeonBossIDs[id]) then
        if #run.bosses<limits.bosses then
            run.bosses[#run.bosses+1]=id
            seen[id]=true
        else run.partial=true end
    end
    local level=levels[guid] or 0
    local m=part.mobs[level]
    if not m then
        if mobCount[part]>=limits.mobLevels then run.partial=true return end
        mobCount[part]=mobCount[part]+1
        m={n=0,xp=0}
        part.mobs[level]=m
    end
    m.n=m.n+1
    return m
end

local function start(id,name,diff,partial)
    local t=now()
    run={map=id,name=name,difficulty=diff,start=t,at=t,outside=0,
         partial=partial or nil,bosses={},parts={}}
    L.data.runs=L.data.runs or {}
    A.Append(L.data.runs,run,L.LIMITS.runs)
    resetCache()
end

-- A checkpoint is only present on a clean logout. Paused play never uses
-- the difference between login and logout wall clocks as time played.
function L.DungeonLogin()
    initial,run,left,outside,returning,L.runPart=true,nil,nil,0,nil,nil
    local rows=L.data.runs
    local last=rows and rows[#rows]
    local saved=last and last.resume
    if not saved then return end
    last.resume=nil
    if saved.addon~=A.DB().addon then return end
    run=last
    if saved.left then
        if now()-last.at>=BREAK then run=nil return end
        left,outside,returning=L.last,saved.left,saved.returning
    end
    resetCache()
end

function L.DungeonLogout()
    if not run then return end
    if left then
        local gap=outside+L.last-left
        if gap<BREAK then run.resume={left=gap,returning=returning,addon=A.DB().addon} end
    else
        run.at=now()
        run.resume={addon=A.DB().addon}
    end
end

local function leave()
    if not run or left then return end
    if initial then
        -- Logged out inside and logged back into a different place.
        run=nil
        return
    end
    run.at=now()
    returning=L.flags.dead or Safe(UnitIsDeadOrGhost,"player") or nil
    left,outside,L.runPart=L.last,0,nil
end

local function enter(id,name,diff)
    local gap=left and outside+L.last-left or 0
    local changed=run and (run.map~=id or run.difficulty~=diff)
    if not run or changed or gap>=BREAK then
        if changed and not left and not initial then run.at=now() end
        if run then L.Round(run) end
        start(id,name,diff,initial)
    elseif left then
        run.outside=run.outside+gap
        if not returning then run.partial=true end
    end
    left,outside,returning=nil,0,nil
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
    if not left or not Str(msg) or not Str(INSTANCE_RESET_SUCCESS) or run.name=="" then return end
    local ok,expected=pcall(string.format,INSTANCE_RESET_SUCCESS,run.name)
    if ok and msg==expected then
        L.Round(run)
        run,left,L.runPart=nil,nil,nil
    end
end

L.On("CHAT_MSG_SYSTEM",reset)
L.On("INSTANCE_ENCOUNTER_ENGAGE_UNIT",bosses)
L.On("UNIT_TARGET",function(unit)
    if L.runPart and party[Str(unit)] then L.DungeonTarget(unit.."target") end
end)
L.On("UNIT_LEVEL",function(unit)
    if L.runPart and party[Str(unit)] then split() end
end)
function L.DungeonRepair()
    if left then returning=true end
end

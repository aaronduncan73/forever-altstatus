-- ledger.mobs aggregates creature/difference/area XP. ledger.samples stores sums
-- over at most 20 single-target fights per map, player level and level difference.
local _, A = ...
local L, Num, Str, Safe = A.Ledger, A.Num, A.Str, A.Safe
local secret = issecretvalue or function() return false end
local deaths, lines, formats = {}, {}, {}
local credits, paid = {}, {}         -- when a hidden creature was credited without XP so far, and the other way round
local target, fight, pause
local blind                         -- inside a dungeon the game can hide from addons which creature died
-- A death, the party's credit for it and its line in the chat come within this many seconds of each other, in any order.
local SAME_KILL = 1.5
-- So long after a death its corpse can still be looted to show that the kill was ours.
local LOOTED = 10

local function creature(value)
    local s = Str(value)
    if not s then return Num(value) end
    return tonumber(s:match("^Creature%-%d+%-%d+%-%d+%-%d+%-(%d+)%-") or s:match("^(%d+)$"))
end
L.Creature = creature

-- Compile Blizzard's localised printf strings once, including reordered %2$d.
local function escape(s) return (s:gsub("(%W)","%%%1")) end
local function pattern(fmt)
    local order, parts, pos = {}, {"^"}, 1
    while true do
        local i,j,index,kind = fmt:find("%%(%d*)%$?([sd])",pos)
        if not i then break end
        parts[#parts+1]=escape(fmt:sub(pos,i-1))
        parts[#parts+1]=kind=="d" and "(%d+)" or "(.-)"
        order[#order+1]=tonumber(index) or #order+1
        pos=j+1
    end
    return table.concat(parts)..escape(fmt:sub(pos)).."$",order
end

for _,suffix in ipairs({"FIRSTPERSON","FIRSTPERSON_GROUP","EXHAUSTION1","EXHAUSTION2",
        "EXHAUSTION1_GROUP","EXHAUSTION2_GROUP","FIRSTPERSON_UNNAMED","FIRSTPERSON_UNNAMED_GROUP"}) do
    local fmt = Str(_G["COMBATLOG_XPGAIN_"..suffix])
    if fmt then
        local p,order = pattern(fmt)
        formats[#formats+1]={p=p,order=order,rest=suffix:find("EXHAUSTION"),group=suffix:find("GROUP"),
                             unnamed=suffix:find("UNNAMED")}
    end
end

local function bonus(s) return s and tonumber(s:match("%d+")) or 0 end
local function decode(msg)
    for _,fmt in ipairs(formats) do
        -- The normal two-field format is common. Avoid both capture
        -- tables for that case, including reordered translations.
        if #fmt.order==2 and not fmt.unnamed and not fmt.rest and not fmt.group then
            local a,b=msg:match(fmt.p)
            if a then return tonumber(fmt.order[1]==2 and a or b),0,0 end
        else
            local found = {msg:match(fmt.p)}
            if found[1] then
                local v = {}
                for i,k in ipairs(fmt.order) do v[k]=found[i] end
                local at = fmt.unnamed and 1 or 2
                local amount = tonumber(v[at])
                if amount then
                    return amount,fmt.rest and bonus(v[at+1]) or 0,fmt.group and bonus(v[#v]) or 0,fmt.unnamed
                end
            end
        end
    end
end

local function aim()
    local guid = Safe(UnitGUID,"target")
    local id = creature(guid)
    if L.runPart then L.DungeonTarget("target",guid) end
    if id then
        target = {id=id,level=Num(Safe(UnitLevel,"target")),name=Str(Safe(UnitName,"target"))}
        if fight and fight.id ~= id then fight.multiple=true end
    elseif not fight then target=nil end
end

local function begin()
    L.flags.fight = true
    if L.runPart then L.DungeonTargets() end
    if pause and pause.map == L.map then
        local gap = L.play - pause.play
        pause.sample.wait = pause.sample.wait + gap
        pause.sample.gaps = pause.sample.gaps + 1
    end
    pause = nil
    fight = {start=L.last,id=target and target.id,target=target,context=L.Context(),n=0}
end

local function finish()
    L.flags.fight = false
    local f = fight
    fight=nil
    target=nil
    if not f or f.n ~= 1 or f.multiple or not f.diff or not f.context.area or L.blocked then return end
    local c = f.context
    local s = L.Bucket(L.data.samples,c.map..":"..c.level..":"..f.diff,L.LIMITS.samples)
    if not s.n then
        s.map,s.level,s.diff,s.n,s.seconds,s.wait,s.gaps=c.map,c.level,f.diff,0,0,0,0
    end
    if s.n >= 20 then return end
    s.n,s.seconds = s.n+1,s.seconds+L.last-f.start
    pause = {sample=s,play=L.play,map=L.map}
end

local function attach(d, line)
    d.paid=true
    local m = d.mob
    line.mob,line.context,line.runMob=m,d.context,d.runMob
    L.Tag("kill",line.xp,line)
    m.xp,m.rest,m.group = m.xp+line.xp,m.rest+line.rest,m.group+line.group
    if line.rest>0 then L.Add("xp","rest",line.rest,d.context) end
    if line.group>0 then L.Add("xp","group",line.group,d.context) end
end

local function matchLine(d)
    if d.paid then return end
    for i,line in ipairs(lines) do
        if L.last-line.t<=SAME_KILL and (not line.unnamed or d.party or d.paired) then
            attach(d,table.remove(lines,i))
            return
        end
    end
end

local function count(d)
    if d.mob then return matchLine(d) end
    if d.pending then L.Add(nil,"uncertain",-1,d.context) d.pending=nil end
    local c, t = d.context,d.target
    local diff = t and t.id==d.id and t.level and t.level>0 and t.level-c.level or nil
    local m = L.Bucket(L.data.mobs,c.key..":"..d.id..":"..(diff or "?"),L.LIMITS.mobs)
    if not m.n then
        m.n,m.xp,m.rest,m.group = 0,0,0,0
        m.id,m.map,m.part,m.level,m.diff=d.id,c.map,c.area.part,c.level,diff
    end
    d.mob,m.n = m,m.n+1
    if c.runPart then d.runMob=L.DungeonKill(c.runPart,d.id,d.guid) end
    L.Add(nil,"kills",1,c)
    L.kills=L.kills+1
    if fight and fight.context == c then fight.n,fight.diff=fight.n+1,diff end
    matchLine(d)
end

-- Of a hidden creature, the credit and the XP come within a few frames. Take the one that waits for the other.
local SAME_MOMENT = 0.2
local function taken(times)
    while times[1] and L.last-times[1]>SAME_MOMENT do table.remove(times,1) end
    return table.remove(times,1)
end

local function hiddenKill()
    L.DungeonMob(L.runPart,1)
    L.Add(nil,"kills",1)
    L.kills=L.kills+1
end

-- XP for a kill that nobody can put a creature to. The line in the chat names one, so it is never a quest's.
-- Some kills give XP without the party's credit. They count as well.
local function pay(line)
    if not taken(credits) then
        hiddenKill()
        A.Append(paid,L.last,20)
    end
    line.context,line.runMob = L.Context(),L.DungeonMob(L.runPart)
    L.Tag("kill",line.xp,line)
    if line.rest>0 then L.Add("xp","rest",line.rest) end
    if line.group>0 then L.Add("xp","group",line.group) end
end

-- The party's credit is counted. A death alone could be anybody's, and it can't be matched to a credit.
local function hidden(party)
    blind=true
    if party and not taken(paid) then
        hiddenKill()
        A.Append(credits,L.last,20)
    end
    for i=#lines,1,-1 do
        if not lines[i].unnamed and L.last-lines[i].t<=SAME_KILL then pay(table.remove(lines,i)) end
    end
end

local function death(party, first, second)
    if L.blocked or not L.area then return end
    local id = (party and creature(second)) or creature(first) or (not party and creature(second))
    if not id and L.runPart and secret(first) and (secret(second) or not party) then return hidden(party) end
    if not id or id<=0 then return end
    blind=nil
    local guid
    if L.runPart then
        guid=party and Str(second) or Str(first)
        if not guid or not guid:find("^Creature%-") then guid=nil end
    end
    local d
    for i=#deaths,1,-1 do
        local old=deaths[i]
        if L.last-old.t>SAME_KILL then break end
        if old.id==id and old.party~=party and not old.paired
                and (not guid or not old.guid or guid==old.guid) then
            d=old
            d.paired=true
            if party then d.t=L.last end
            break
        end
    end
    if not d then
        local context=fight and fight.context
        if not context or context.runPart~=L.runPart then context=L.Context() end
        d={id=id,t=L.last,party=party,context=context,target=fight and fight.target or target}
        A.Append(deaths,d,20)
    end
    if guid then d.guid=guid end
    -- A target ID identifies the species, not an individual spawn. A neighbour
    -- can kill another of the same kind while we are still fighting ours.
    -- PARTY_KILL also covers personal grey kills without an XP message.
    local recent=lines[#lines]
    if party or (recent and not recent.unnamed and L.last-recent.t<=SAME_KILL) then
        count(d)
    elseif not d.mob and not d.pending then
        d.pending=true
        L.Add(nil,"uncertain",1,d.context)
    end
end

-- A receipt can support an otherwise unconfirmed death. It may also be
-- from a previously credited corpse of this kind. Never credit it twice.
function L.Confirm(id)
    local candidate
    for i=#deaths,1,-1 do
        local d=deaths[i]
        if L.last-d.t>LOOTED then break end
        if d.id==id and d.context.area==L.area then
            if d.mob or candidate then return end
            candidate=d
        end
    end
    if candidate then count(candidate) end
end

local function xp(msg)
    if L.blocked or not Str(msg) then return end
    local amount,rest,group,unnamed=decode(msg)
    if not amount then return end
    -- Quest hand-ins also fire XP chat, before or after QUEST_TURNED_IN.
    -- Unnamed text alone is never evidence that a nearby death was ours.
    local line={xp=amount,rest=rest,group=group,t=L.last,unnamed=unnamed}
    if blind and L.runPart and not unnamed then return pay(line) end
    -- Nearby deaths can straddle the credit event in the same frame.
    -- Prefer an unpaid party kill, even if another death arrived later.
    local fallback
    for i=#deaths,1,-1 do
        local d=deaths[i]
        if L.last-d.t>SAME_KILL then break end
        if not d.paid then
            if d.party or d.paired then attach(d,line) return end
            if not unnamed and not fallback then fallback=d end
        end
    end
    if fallback then
        count(fallback)
        if not fallback.paid then attach(fallback,line) return end
    end
    A.Append(lines,line,20)
end

L.On("PLAYER_TARGET_CHANGED",aim)
L.On("PLAYER_REGEN_DISABLED",begin)
L.On("PLAYER_REGEN_ENABLED",finish)
L.On("UNIT_DIED",function(...) death(false,...) end)
L.On("PARTY_KILL",function(...) death(true,...) end)
L.On("CHAT_MSG_COMBAT_XP_GAIN",xp)

-- A hand-in says its XP in the chat too. It isn't the XP of a kill.
function L.ForgetLine(amount)
    for i=#lines,1,-1 do
        if lines[i].unnamed and lines[i].xp==amount then table.remove(lines,i) return end
    end
end

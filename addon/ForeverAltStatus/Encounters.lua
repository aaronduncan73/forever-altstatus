-- ledger.mobs aggregates creature/difference/area XP. ledger.samples stores sums
-- over at most 20 single-target fights per map, player level and level difference.
-- ledger.quests is a FIFO of actual hand-ins. Only full observations inform planning.
local _, A = ...
local L, Num, Str, Safe = A.Ledger, A.Num, A.Str, A.Safe
local deaths, lines, formats = {}, {}, {}
local target, fight, pause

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
    local id = creature(Safe(UnitGUID,"target"))
    if id then
        target = {id=id,level=Num(Safe(UnitLevel,"target")),name=Str(Safe(UnitName,"target"))}
        if fight and fight.id ~= id then fight.multiple=true end
    elseif not fight then target=nil end
end

local function begin()
    L.flags.fight = true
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
    local s = L.Bucket(L.data.samples,c.map..":"..c.level..":"..f.diff,1500)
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
    line.mob,line.context=m,d.context
    L.Tag("kill",line.xp,line)
    m.xp,m.rest,m.group = m.xp+line.xp,m.rest+line.rest,m.group+line.group
    if line.rest>0 then L.Add("xp","rest",line.rest,d.context) end
    if line.group>0 then L.Add("xp","group",line.group,d.context) end
end

local function matchLine(d)
    if d.paid then return end
    for i,line in ipairs(lines) do
        if L.last-line.t<=1.5 and (not line.unnamed or d.party or d.paired) then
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
    local m = L.Bucket(L.data.mobs,c.key..":"..d.id..":"..(diff or "?"),3000)
    if not m.n then
        m.n,m.xp,m.rest,m.group = 0,0,0,0
        m.id,m.map,m.part,m.level,m.diff=d.id,c.map,c.area.part,c.level,diff
    end
    d.mob,m.n = m,m.n+1
    L.Add(nil,"kills",1,c)
    L.kills=L.kills+1
    if fight and fight.context == c then fight.n,fight.diff=fight.n+1,diff end
    matchLine(d)
end

local function death(party, first, second)
    if L.blocked or not L.area then return end
    local id = (party and creature(second)) or creature(first) or (not party and creature(second))
    if not id or id<=0 then return end
    local d
    for i=#deaths,1,-1 do
        local old=deaths[i]
        if L.last-old.t>1.5 then break end
        if old.id==id and old.party~=party and not old.paired then
            d=old
            d.paired=true
            if party then d.t=L.last end
            break
        end
    end
    if not d then
        d={id=id,t=L.last,party=party,context=fight and fight.context or L.Context(),target=fight and fight.target or target}
        A.Append(deaths,d,20)
    end
    -- A target ID identifies the species, not an individual spawn. A neighbour
    -- can kill another of the same kind while we are still fighting ours.
    -- PARTY_KILL also covers personal grey kills without an XP message.
    local recent=lines[#lines]
    if party or (recent and not recent.unnamed and L.last-recent.t<=1.5) then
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
        if L.last-d.t>10 then break end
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
    -- Nearby deaths can straddle the credit event in the same frame.
    -- Prefer an unpaid party kill, even if another death arrived later.
    local fallback
    for i=#deaths,1,-1 do
        local d=deaths[i]
        if L.last-d.t>1.5 then break end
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

local mark, killed = 0,0
local function reset() mark,killed=L.play,L.kills end
-- A reload continues one evening. A fresh login starts new counters
-- but still owes the next advancing quest the interval since last progress.
function L.Suspend()
    local pending = {play=L.play,kills=L.kills,looted=L.looted,mark=mark,
                     killed=killed,quests={}}
    -- At the limit, prefer observations that can still be used for planning.
    for _,q in pairs(L.active) do
        if not q.tracked then A.Append(pending.quests,q,40) end
    end
    for _,q in pairs(L.active) do
        if q.tracked then A.Append(pending.quests,q,40) end
    end
    L.data.session.pending=pending
end

function L.Resume(p, continuing)
    if not p then return end
    if continuing then
        L.play,L.kills,L.looted=p.play,p.kills,p.looted
        mark,killed=p.mark,p.killed
    else
        -- Move the baselines back by the unassigned play, never by wall time.
        mark,killed=L.play-(p.play-p.mark),L.kills-(p.kills-p.killed)
    end
    L.active={}
    for _,q in ipairs(p.quests) do
        if not continuing then
            q.start=q.start and L.play-(p.play-q.start)
            q.first=q.first and L.kills-(p.kills-q.first)
            q.lastLoot,q.firstLoot=0,0
        end
        L.active[q.id]=q
    end
end

local function active(id)
    if not L.active[id] then L.active[id]={id=id,seconds=0,kills=0,looted=0,hits=0} end
    return L.active[id]
end
local function split(moved)
    local n = #moved
    if n==0 then return end
    for _,q in ipairs(moved) do
        q.seconds=q.seconds+(L.play-math.max(mark,q.start or 0))/n
        q.kills=q.kills+(L.kills-math.max(killed,q.first or 0))/n
    end
    reset()
end

-- Item objectives can stay in the log for days. Count attempts only for
-- creature types observed dropping that quest's item. Keep names in memory
-- only, long enough to match the delayed objective scan.
local corpses={}
local function known(q,id)
    if q.sources then
        for _,v in ipairs(q.sources) do if v==id then return true end end
    end
end

function L.ObserveCorpse(id,items)
    L.looted=L.looted+1
    A.Append(corpses,{index=L.looted,id=id,items=items,t=L.last},64)
    for _,q in pairs(L.active) do
        if known(q,id) then q.looted=q.looted+1 end
    end
end

local function matches(q,text,items)
    if not items then return false end
    for _,item in pairs(items) do
        if item.quest and item.quest>0 then
            if item.quest==q.id then return true end
        elseif text and item.name and text:find(item.name,1,true) then
            return true
        end
    end
    return false
end

local function drops(q,text,delta,credited)
    for i=#corpses,1,-1 do
        local c=corpses[i]
        if c.index<=(q.lastLoot or 0) or L.last-c.t>10 then break end
        if not credited[c.index] and matches(q,text,c.items) then
            if not known(q,c.id) then
                q.sources=q.sources or {}
                if #q.sources>=16 then return end
                A.Append(q.sources,c.id,16)
                -- Include previous misses of this kind since acceptance.
                for _,prior in ipairs(corpses) do
                    if prior.id==c.id and prior.index>(q.firstLoot or 0) then
                        q.looted=q.looted+1
                    end
                end
            end
            -- A stack of several quest items is one successful corpse.
            q.hits=q.hits+1
            credited[c.index]=true
            delta=delta-1
            if delta<=0 then break end
        end
    end
end

-- Called by the existing scan, before it publishes the new objective counts.
function A.Progress(before, counts, seen)
    if not L.data then return end
    L.Book()
    local moved={}
    for id,rows in pairs(counts) do
        local q=active(id)
        local advanced,credited=false,nil
        for i,r in ipairs(rows) do
            local old=before[id] and before[id][i]
            -- Older clients expose only localised objective text.
            local have=Num(r.have)
            local prior=old and Num(old.have)
            local delta=have and have-(prior or (q.start and 0 or have)) or 0
            if delta>0 then advanced=true end
            if r.kind=="item" and delta>0 then
                credited=credited or {}
                drops(q,Str(r.text),delta,credited)
            end
        end
        if credited then q.lastLoot=L.looted end
        if advanced then moved[#moved+1]=q end
    end
    split(moved)
end

L.On("QUEST_ACCEPTED",function(a,b)
    local id=Num(b) or Num(a)
    if not id then return end
    local q=active(id)
    q.tracked=true
    q.start,q.first,q.lastLoot,q.firstLoot=L.play,L.kills,L.looted,L.looted
end)
L.On("QUEST_REMOVED",function(id)
    if Num(id) then L.active[id]=nil end
end)
L.On("QUEST_TURNED_IN",function(id,amount,coins)
    if not Num(id) then return end
    for i=#lines,1,-1 do
        if lines[i].unnamed and lines[i].xp==Num(amount) then table.remove(lines,i) break end
    end
    L.Tag("quest",Num(amount))
    if L.Reward then L.Reward(Num(coins)) end
    local q=active(id)
    split({q})
    -- A scan alone cannot prove we saw acceptance, including old saves.
    q.complete,q.tracked=q.tracked,nil
    q.level,q.at,q.xp=L.level,Num(Safe(time)),Num(amount)
    q.start,q.first,q.item,q.lastLoot=nil,nil,nil,nil
    q.sources,q.firstLoot=nil,nil
    A.Append(L.data.quests,q,2000)
    L.active[id]=nil
end)

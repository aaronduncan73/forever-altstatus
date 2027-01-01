-- ledger.quests holds the last hand-ins: how much play each quest took, its kills and what its creatures dropped.
-- Only quests that were followed from being taken to the hand-in (complete) are used for planning.
--
-- Play belongs to the quest that moves on next, if it was in the log by then. Taking a quest therefore cuts the play
-- since the last step into pieces. A new quest only gets the pieces after it was taken, and the earlier ones wait for
-- an older quest. Quests handed in at one stop share the way there.
local _, A = ...
local L, Num, Str, Safe = A.Ledger, A.Num, A.Str, A.Safe
L.active = {}

local OPEN = L.LIMITS.open                     -- quests that are carried over a logout, as many as the log holds
local PIECES = L.LIMITS.pieces                   -- pieces that can wait for an older quest
local STOP = 60                     -- play between two hand-ins that still are one stop, in seconds
local LOOTED = 10                   -- from a corpse to the objective that its loot moved on, in seconds

-- Each piece = { from = L.play as it began, seconds, kills }. What came after the last cut isn't a piece yet.
local pieces, mark, killed = {}, 0, 0
local stop                          -- the last hand-ins: { at = L.play, map, pieces = each with .to, the quests sharing it }

local function owns(q, piece) return (q.start or piece.from) <= piece.from end

local function cut()
    local seconds, kills = L.play-mark, L.kills-killed
    if seconds>0 or kills>0 then pieces[#pieces+1]={from=mark,seconds=seconds,kills=kills} end
    mark,killed=L.play,L.kills
end

-- Nobody waits for play from before the oldest quest in the log. One that was there before recording began has no start.
local function tidy()
    local first, waiting = math.huge, {}
    for _,q in pairs(L.active) do
        first=math.min(first,q.tracked and q.start or -math.huge)
    end
    for _,piece in ipairs(pieces) do
        if piece.from>=first then waiting[#waiting+1]=piece end
    end
    -- Whoever had taken a quest by the first of two pieces still had it in the second, so the first one takes both.
    while #waiting>PIECES do
        local second = table.remove(waiting,2)
        waiting[1].seconds=waiting[1].seconds+second.seconds
        waiting[1].kills=waiting[1].kills+second.kills
    end
    pieces=waiting
end

local function give(q, piece, share)
    q.seconds,q.kills=q.seconds+piece.seconds*share,q.kills+piece.kills*share
end

-- Gives the play since the last step to the quests that moved on now. Returns the pieces that it gave away.
local function split(moved)
    if #moved==0 then return end
    cut()
    local waiting, given = {}, {}
    for _,piece in ipairs(pieces) do
        piece.to={}
        for _,q in ipairs(moved) do
            if owns(q,piece) then piece.to[#piece.to+1]=q end
        end
        for _,q in ipairs(piece.to) do give(q,piece,1/#piece.to) end
        if piece.to[1] then given[#given+1]=piece
        else
            piece.to=nil
            waiting[#waiting+1]=piece
        end
    end
    pieces=waiting
    return given
end

-- The first hand-in at a stop has been given the whole way there. The next ones take their share of it back, also
-- from the rows that are already saved.
local function handIn(q)
    if not stop or stop.map~=L.map or L.play-stop.at>STOP then stop={pieces={}} end
    for _,piece in ipairs(stop.pieces) do
        if q.tracked and owns(q,piece) then
            local n=#piece.to
            for _,other in ipairs(piece.to) do give(other,piece,1/(n+1)-1/n) end
            give(q,piece,1/(n+1))
            piece.to[n+1]=q
        end
    end
    for _,piece in ipairs(split({q})) do stop.pieces[#stop.pieces+1]=piece end
    stop.at,stop.map=L.play,L.map
end

-- A reload continues one evening. A new login starts new counters, but the quests in the log still get the play
-- since their last step. The time in between is never counted.
function L.Suspend()
    tidy()
    local pending = {play=L.play,kills=L.kills,looted=L.looted,mark=mark,killed=killed,pieces=pieces,quests={}}
    -- At the limit, prefer observations that can still be used for planning.
    for _,q in pairs(L.active) do
        if not q.tracked then A.Append(pending.quests,q,OPEN) end
    end
    for _,q in pairs(L.active) do
        if q.tracked then A.Append(pending.quests,q,OPEN) end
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
    pieces=p.pieces or {}
    L.active={}
    for _,q in ipairs(p.quests) do
        if not continuing then
            q.start=q.start and L.play-(p.play-q.start)
            q.lastLoot,q.firstLoot=0,0
        end
        L.active[q.id]=q
    end
    if continuing then return end
    for _,piece in ipairs(pieces) do piece.from=L.play-(p.play-piece.from) end
end

local function active(id)
    if not L.active[id] then L.active[id]={id=id,seconds=0,kills=0,looted=0,hits=0} end
    return L.active[id]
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
        if c.index<=(q.lastLoot or 0) or L.last-c.t>LOOTED then break end
        if not credited[c.index] and matches(q,text,c.items) then
            if not known(q,c.id) then
                q.sources=q.sources or {}
                if #q.sources>=L.LIMITS.sources then return end
                A.Append(q.sources,c.id,L.LIMITS.sources)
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
    tidy()
end

L.On("QUEST_ACCEPTED",function(a,b)
    local id=Num(b) or Num(a)
    if not id then return end
    cut()
    tidy()
    local q=active(id)
    q.tracked=true
    q.start,q.lastLoot,q.firstLoot=L.play,L.looted,L.looted
end)
L.On("QUEST_REMOVED",function(id)
    if Num(id) then L.active[id]=nil end
end)
L.On("QUEST_TURNED_IN",function(id,amount,coins)
    if not Num(id) then return end
    L.ForgetLine(Num(amount))
    L.Tag("quest",Num(amount))
    if L.Reward then L.Reward(Num(coins)) end
    local q=active(id)
    handIn(q)
    -- A scan alone cannot prove we saw acceptance, including old saves.
    q.complete,q.tracked=q.tracked,nil
    q.level,q.at,q.xp=L.level,Num(Safe(time)),Num(amount)
    q.start,q.first,q.item,q.lastLoot=nil,nil,nil,nil
    q.sources,q.firstLoot=nil,nil
    A.Append(L.data.quests,q,L.LIMITS.quests)
    L.active[id]=nil
end)

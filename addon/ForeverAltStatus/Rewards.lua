-- Signed copper by source in each time row. Mail and auction changes reconcile
-- the wallet only. zones[map].items[item].parts[subzone].<source> = quantity.
-- A loot window offers items. Only receipts, not offers, belong to the player.
local _, A = ...
local L, Num, Str, Safe = A.Ledger, A.Num, A.Str, A.Safe
local loot, cast, expected, last, repair, flying, cash, pending
local skills = { [8613]="skin", [2575]="mine", [2366]="herb", [7620]="fish" }
local function spellName(id)
    return Str(Safe(C_Spell and C_Spell.GetSpellName or GetSpellInfo,id))
end

local function spell(unit,_,id)
    if Str(unit)~="player" or not Num(id) then return end
    local kind = skills[id]
    if not kind then
        local name=spellName(id)
        if name then
            for base,how in pairs(skills) do
                if spellName(base)==name then kind=how break end
            end
        end
    end
    cast=kind and {kind=kind,t=L.last} or nil
    if id==8690 and C_Timer then A.Soon("hearth",L.events.PLAYER_CAMPING,2) end
end

local function price(id)
    local fn=C_Item and C_Item.GetItemInfo or GetItemInfo
    if not fn then return end
    local ok,_,_,_,_,_,_,_,_,_,_,copper,kind=A.Try(fn,id)
    if ok then return Num(copper),Num(kind) end
end

local function held(id)
    return Num(Safe(C_Item and C_Item.GetItemCount or GetItemCount,id))
end

local function readSlot(i)
    -- Coin-only slots carry a source even when there is no item link.
    local npc=L.Creature(Safe(GetLootSourceInfo,i))
    if npc and not loot.skill then
        loot.creature=npc
        if L.DungeonLoot then L.DungeonLoot(npc) end
    end
    local link=Str(Safe(GetLootSlotLink,i))
    local id=link and tonumber(link:match("item:(%d+)"))
    if not id or not GetLootSlotInfo then return end
    local ok,_,name,qty,_,quality,_,quest,qid= A.Try(GetLootSlotInfo,i)
    if not ok or not Num(qty) or qty<=0 or not Num(quality) then return end
    if (issecretvalue and (issecretvalue(quest) or issecretvalue(qid))) then return end
    local copper,class=price(id)
    local kind=loot.skill or (npc and "kill" or "other")
    if quest or (Num(qid) or 0)>0 or class==12 then
        if npc then
            loot.objectives=loot.objectives or {}
            loot.objectives[i]={name=Str(name),quest=Num(qid)}
        end
        return
    end
    loot.slots[i]={id=id,n=qty,quality=quality,copper=copper,kind=kind}
    if not loot.before[id] then loot.before[id]=held(id) end
end

local function opened()
    if L.blocked or not L.area then return end
    if not loot then
        L.Flush()
        local skill=cast and L.last-cast.t<4 and cast.kind
        if Safe(IsFishingLoot) then skill="fish" end
        loot={slots={},before={},skill=skill,ctx=L.Context(),group=Safe(IsInGroup)==true}
        cast=nil
    end
    if next(loot.slots) then return end
    for i=1,math.min(64,Num(Safe(GetNumLootItems)) or 0) do readSlot(i) end
end

local function received(s,n,ctx)
    if n<=0 then return end
    if s.quality==0 then
        if s.copper then L.Add(nil,"grey",s.copper*n,ctx) end
        return
    end
    local c=ctx
    local zone=L.Bucket(L.data.zones,c.map,L.LIMITS.zones)
    zone.items=zone.items or {}
    local item=L.Bucket(zone.items,s.id,L.LIMITS.items)
    item.parts=item.parts or {}
    local part=L.Bucket(item.parts,c.area.part,L.LIMITS.parts)
    part[s.kind]=(part[s.kind] or 0)+n
end

-- On this client a bag update can precede the actual change in item count.
-- Solo only, an item link matching a cleared slot corroborates a receipt.
-- Group chat can be about somebody else and always needs a bag increase.
local function lootMessage(msg)
    local w=loot or pending
    if not w or w.group or not Str(msg) or (w.closed and L.last-w.closed>2) then return end
    local id=tonumber(msg:match("item:(%d+)"))
    if not id then return end
    for _,s in pairs(w.slots) do
        if s.id==id and not s.message then
            s.message=true
            if w.closed and s.cleared then
                received(s,s.n-(s.booked or 0),w.ctx)
                s.booked=s.n
            end
            return
        end
    end
end
L.On("CHAT_MSG_LOOT",lootMessage)

-- Never apply the same increase to two slots or two windows.
local function receipts(window)
    local delta,wait={},false
    for id,before in pairs(window.before) do
        local after=held(id)
        if after then delta[id]=math.max(0,after-before) end
    end
    for _,s in pairs(window.slots) do
        local n=delta[s.id]
        if n then
            local got=math.min(s.n,n)
            delta[s.id]=n-got
            if s.cleared and s.message and not window.group then got=s.n end
            received(s,got-(s.booked or 0),window.ctx)
            s.booked=math.max(s.booked or 0,got)
            if s.cleared and got<s.n then wait=true end
        elseif s.cleared and not window.group and not s.booked then
            received(s,s.n,window.ctx)
            s.booked=s.n
        end
    end
    return wait
end

local function recheck()
    if pending and (L.Clock()-pending.closed>2 or not receipts(pending)) then pending=nil end
end

function L.Flush()
    recheck()
    pending=nil
end

local function close()
    if not loot then return end
    if loot.creature then
        if loot.taken then L.Confirm(loot.creature) end
        L.ObserveCorpse(loot.creature,loot.objectives)
    end
    if receipts(loot) then
        loot.closed=L.last
        pending=loot
        if C_Timer and C_Timer.After then A.Soon("loot receipts",recheck,0.5) end
    end
    loot=nil
end

local function wallet(kind,amount,c)
    if kind=="loot" or kind=="quest" then
        L.Add("money",kind,amount,c)
    else
        c=c or L
        for _,r in ipairs({c.current,c.total}) do r.money[kind]=(r.money[kind] or 0)+amount end
    end
end

function L.Reward(n)
    if not n or n<=0 then return end
    if last and last.amount==n and L.last-last.t<=2 and last.kind=="other" then
        wallet("other",-n,last)
        wallet("quest",n,last)
        last=nil
    else
        expected={amount=n,t=L.last}
    end
end

local function reason(delta)
    local w=L.windows
    if w.MAIL then return "mail" end
    if w.AUCTION_HOUSE then return "auction" end
    if expected and expected.amount==delta and L.last-expected.t<=2 then
        expected=nil
        return "quest"
    end
    if w.MERCHANT then
        if delta>0 then return "vendor" end
        if repair and L.last-repair<=2 then repair=nil return "repair" end
        return "purchase"
    end
    if w.TRAINER and delta<0 then return "training" end
    if delta<0 and ((flying and L.last-flying<=5) or L.flags.flight) then return "flight" end
    if delta>0 and (loot or (cash and L.last-cash<=1.5)) then cash=nil return "loot" end
    return "other"
end

local function money()
    local value=Num(Safe(GetMoney))
    if not value then return end
    local delta=L.balance and value-L.balance or 0
    L.balance=value
    if delta==0 then return end
    last=L.Context()
    last.amount,last.kind,last.t=delta,reason(delta),L.last
    wallet(last.kind,delta,last)
end

-- Secure post-hooks observe actions only. Some builds deliver PLAYER_MONEY first.
local function charge(kind)
    if last and last.amount<0 and L.Clock()-last.t<0.5 and
            (last.kind=="purchase" or last.kind=="other") then
        wallet(last.kind,-last.amount,last)
        last.kind=kind
        wallet(kind,last.amount,last)
    elseif kind=="repair" then repair=L.Clock()
    else flying=L.Clock() end
end
if hooksecurefunc then
    if RepairAllItems then A.Try(hooksecurefunc,"RepairAllItems",function() charge("repair") end) end
    if TakeTaxiNode then A.Try(hooksecurefunc,"TakeTaxiNode",function() charge("flight") end) end
end
-- Chat gives context only. The wallet supplies the amount, including in a party.
L.On("CHAT_MSG_MONEY",function()
    if last and last.amount>0 and L.last-last.t<=1.5 then
        if last.kind=="other" then
            wallet("other",-last.amount,last)
            last.kind="loot"
            wallet("loot",last.amount,last)
        end
        if last.kind=="loot" then return end
    end
    cash=L.last
end)
L.On("BAG_UPDATE_DELAYED",recheck)
L.On("PLAYER_MONEY",money)
L.On("UNIT_SPELLCAST_SUCCEEDED",spell)
L.On("LOOT_READY",opened)
L.On("LOOT_OPENED",opened)
L.On("LOOT_SLOT_CLEARED",function(i)
    if loot and Num(i) then
        if not loot.group then loot.taken=true end
        if loot.slots[i] then loot.slots[i].cleared=true end
    end
end)
L.On("LOOT_CLOSED",close)

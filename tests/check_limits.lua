-- Push every ledger collection past capacity, then inspect the saved tree.
local g=assert(loadfile("tests/check_game.lua"))("fixture")
local send=g.send
local data=g.login()
local L,ns=g.L,g.ns
local limits=L.LIMITS
local function step()
    g.t=g.t+3
    send("ZONE_CHANGED")
end
local function fight()
    send("PLAYER_TARGET_CHANGED")
    send("PLAYER_REGEN_DISABLED")
    send("PARTY_KILL",g.npc)
    g.t=g.t+1
    send("PLAYER_REGEN_ENABLED")
end
local item,holding=1,0
function GetItemCount() return holding end
function GetNumLootItems() return 1 end
function GetLootSlotLink() return "item:"..item end
function GetLootSlotInfo() return "", "Cloth", 1, nil,1,false,false end
local function loot()
    send("LOOT_READY")
    holding=holding+1
    send("LOOT_SLOT_CLEARED",1)
    send("LOOT_CLOSED")
end
for i=1,math.max(limits.rows,limits.areas,limits.samples,limits.zones)+2 do
    g.map=i
    step()
    fight()
    loot()
end
for i=1,limits.items+2 do item=i step() loot() end
for i=1,limits.parts+2 do g.zone="area"..i step() loot() end
for i=1,limits.mobs+2 do g.npc=i step() send("PARTY_KILL",i) end
for i=1,limits.quests+2 do
    step()
    send("QUEST_ACCEPTED",i)
    send("QUEST_TURNED_IN",i,0,0)
end
local id=8000
send("QUEST_ACCEPTED",id)
for i=1,limits.sources+2 do
    L.ObserveCorpse(i,{{quest=id}})
    ns.Progress({},{[id]={{kind="item",have=1}}},{})
end
for i=1,math.max(limits.open,limits.pieces)+3 do
    step() send("QUEST_ACCEPTED",i)
    if i>limits.open-1 then send("QUEST_REMOVED",i) end
end
ns.Progress({},{[9001]={},[9002]={}},{}) -- older, untracked quests also compete for space
-- Use the instance ID, independent of the current outdoor map.
g.kind="party"
for i=1,limits.runs+2 do
    g.instance=i
    step()
end
local run=data.runs[#data.runs]
local first=run.parts[1]
for i=1,limits.bosses+2 do
    g.guids={boss1="Creature-0-0-1-2-"..(90000+i).."-b"}
    send("INSTANCE_ENCOUNTER_ENGAGE_UNIT")
    send("PARTY_KILL",90000+i)
end
-- Level 0 and 1..63 are all the reader accepts. Exercise eviction
-- pressure below that domain as well as checking the production ceiling.
assert(limits.mobLevels==80)
limits.mobLevels=60
for i=1,limits.mobLevels+2 do
    g.mob,g.npc=i,80000+i
    send("PLAYER_TARGET_CHANGED")
    send("PARTY_KILL","player",UnitGUID("target"))
end
for i=1,limits.runParts+2 do
    g.t=g.t+1 -- a real interval, not repeated notifications on one empty part
    g.group={i}
    send("GROUP_ROSTER_UPDATE")
end
assert(not ForeverAltStatusDB.errors)
for i=1,52 do ns.Run("test"..i,error,"test",0) end
send("PLAYER_LOGOUT")
ns.Limit(ForeverAltStatusDB)
assert(#ForeverAltStatusDB.errors==50)
local checked={}
local function full(key,rows)
    local n=0
    for _ in pairs(rows) do n=n+1 end
    assert(n==limits[key],key..": saved "..n..", expected "..limits[key])
    checked[key]=true
end
for _,key in ipairs({"rows","areas","samples","mobs","quests","zones"}) do full(key,data[key]) end
full("rows",data.session.rows)
full("items",data.zones[g.map].items)
full("parts",data.zones[g.map].items[item].parts)
local pending=data.session.pending
full("runs",data.runs)
full("bosses",run.bosses)
full("runParts",run.parts)
full("mobLevels",first.mobs)
assert(run.partial and data.runs[1].map==3)
full("open",pending.quests)
full("pieces",pending.pieces)
for _,q in ipairs(pending.quests) do if q.sources then full("sources",q.sources) end end
assert(data.quests[1].id==3 and data.quests[#data.quests].id==limits.quests+2)

-- A new collection must be exercised, even when it grows via table.insert or an alias.
local function audit(t,fields)
    for k,v in pairs(t) do
        if type(v)=="table" then assert(fields[k],"unchecked saved collection: "..k) end
    end
end
local function verify()
    audit(ForeverAltStatusDB,{chars=true,quotes=true,categories=true,trainers=true,vendor=true,errors=true})
    audit(ns.Me(),{ledger=true})
    audit(data,{session=true,kept=true,rows=true,areas=true,mobs=true,quests=true,samples=true,zones=true,runs=true})
    for _,r in ipairs(data.runs) do
        audit(r,{bosses=true,parts=true,resume=true})
        for _,p in ipairs(r.parts) do audit(p,{mobs=true,party=true,s=true,xp=true}) end
    end
    audit(data.session,{rows=true,pending=true})
    audit(pending,{pieces=true,quests=true})
    for _,rows in ipairs({data.rows,data.session.rows,data.areas}) do
        for _,r in pairs(rows) do audit(r,{s=true,xp=true,money=true}) end
    end
    for _,q in ipairs(pending.quests) do audit(q,{sources=true}) end
    for _,z in pairs(data.zones) do
        audit(z,{items=true})
        for _,it in pairs(z.items) do audit(it,{parts=true}) end
    end
    for key in pairs(limits) do assert(checked[key],"untested limit: "..key) end
end
verify()
data.surprises={}
for i=1,1001 do table.insert(data.surprises,i) end
local ok,why=pcall(verify)
assert(not ok and why:find("surprises"),"unbounded list escaped the check")
-- Finite game snapshots also have a defensive logout trim. Use the real
-- policies with tiny ceilings instead of sorting 100,000 invented vendors.
local function oversized()
    local rows={}
    for i=1,5 do rows[i]={at=i} end
    return rows
end
local fake={v=2}
local policies=ns.SnapshotLimits
for k in pairs(policies.root) do
    policies.root[k]=3
    fake[k]=oversized()
end
local c=fake.chars[5]
for k in pairs(policies.personal) do
    policies.personal[k]=3
    c[k]=oversized()
end
ns.Limit(fake)
for _,pair in ipairs({{fake,policies.root},{c,policies.personal}}) do
    for k in pairs(pair[2]) do
        local rows=pair[1][k]
        assert(not rows[1] and not rows[2] and rows[3] and rows[4] and rows[5],k)
    end
end
print("Saved collection limits and negative control passed.")

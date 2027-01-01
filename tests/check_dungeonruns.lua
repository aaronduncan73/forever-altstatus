-- Exercise real addon writes, including fresh Lua states across logout.
local g=assert(loadfile("tests/check_game.lua"))("fixture")
local send=g.send
local function wait(seconds) g.t=g.t+seconds end
local function place(kind,id)
    g.kind,g.instance=kind,id
    send("ZONE_CHANGED_NEW_AREA")
    send("PLAYER_ENTERING_WORLD",false,false)
end
local function enter(id) place("party",id or 36) end
local function leave() place("none") end
local function gain(n)
    g.xp=g.xp+n
    send("PLAYER_XP_UPDATE","player")
end
local function kill(id,level)
    g.npc,g.mob=id,level
    send("PLAYER_TARGET_CHANGED")
    local guid=UnitGUID("target")
    send("PARTY_KILL","player",guid)
    send("UNIT_DIED",guid)
end
local function reload(seconds,isReload)
    send("PLAYER_LOGOUT")
    wait(seconds)
    return g.login(isReload)
end
local function literal(v)
    if type(v)=="string" then return string.format("%q",v) end
    if type(v)~="table" then return tostring(v) end
    local fields={}
    for k,x in pairs(v) do fields[#fields+1]="["..literal(k).."]="..literal(x) end
    table.sort(fields)
    return "{"..table.concat(fields,",").."}"
end

local data=g.login()
for _,kind in ipairs({"raid","pvp","arena"}) do place(kind,36) wait(10) end
leave()
assert(not data.runs)
g.group={18,17,20,18}
enter()
local r=data.runs[1]
assert(r.map==36 and r.name=="The Sunken Pantry" and r.difficulty==1 and not r.partial)
local p=r.parts[1]
assert(table.concat(p.party,",")=="17,18,18,20")
send("PLAYER_REGEN_DISABLED")
wait(1500)
kill(644,18)
send("CHAT_MSG_COMBAT_XP_GAIN","18000 XP, Creature (+3000, rested) +900")
gain(18000)
kill(642,17)
kill(644,18)
send("PLAYER_REGEN_ENABLED")
send("PLAYER_STARTED_MOVING")
wait(600)
send("PLAYER_STOPPED_MOVING")
send("PLAYER_DEAD")
wait(60) leave() wait(40) enter() wait(40)
send("PLAYER_UNGHOST")
g.afk=true send("PLAYER_FLAGS_CHANGED","player")
wait(300)
g.afk=false send("PLAYER_FLAGS_CHANGED","player")
wait(200)
reload(10,true)
wait(300)
gain(4500)
send("QUEST_TURNED_IN",1,4500,0)
leave()
send("PLAYER_LOGOUT")
assert(#data.runs==1 and #r.parts==1 and not r.partial)
assert(r.at-r.start==3050 and r.outside==40 and p.deaths==1)
assert(p.s.fight==1500 and p.s.way==600 and p.s.dead==100 and p.s.still==500 and p.s.away==300)
assert(p.xp.kill==18000 and p.xp.quest==4500 and p.xp.other==0 and p.xp.rest==3000 and p.xp.group==900)
assert(p.kills==3 and p.mobs[18].n==2 and p.mobs[18].xp==18000 and p.mobs[17].xp==0)
assert(table.concat(r.bosses,",")=="644,642")
if arg[1]=="emit" then
    io.write("ForeverAltStatusDB = ",literal(ForeverAltStatusDB),"\n")
    return
end

-- A repair and a long logout inside. Only the online seconds count.
g.login()
wait(25) send("MERCHANT_SHOW") wait(5) send("MERCHANT_CLOSED") enter()
wait(3)
send("PLAYER_LOGOUT")
wait(86400)
g.load()
g.kind="none" -- the world can lag behind PLAYER_LOGIN
send("PLAYER_LOGIN")
g.kind="party"
send("PLAYER_ENTERING_WORLD",true,false)
wait(5)
assert(#data.runs==1 and not r.partial and r.outside==70)
leave()
assert(p.s.still==508)
wait(1800) enter()
assert(#data.runs==2 and not data.runs[2].partial)
leave()
INSTANCE_RESET_SUCCESS="%s has been reset."
send("CHAT_MSG_SYSTEM","Somewhere else has been reset.")
enter()
assert(#data.runs==2 and data.runs[2].partial)
leave()
send("CHAT_MSG_SYSTEM","The Sunken Pantry has been reset.")
enter()
assert(#data.runs==3 and not data.runs[3].partial)
local current=data.runs[3]
-- A party member levels, then two players trade slots, then a replacement
-- at the same level arrives. Persist anonymous sorted levels only.
g.guids={party1="one",party2="two"}
g.group={17,-1}
send("GROUP_ROSTER_UPDATE")
assert(table.concat(current.parts[2].party,",")=="0,17")
g.group[2]=18
send("UNIT_LEVEL","party2")
g.guids.party1,g.guids.party2="two","one"
g.group={18,17}
send("GROUP_ROSTER_UPDATE")
assert(#current.parts==3)
g.guids.party1="three"
send("GROUP_ROSTER_UPDATE")
assert(#current.parts==4 and not literal(current):find("three"))
local before=current.parts[4]
-- Grey kill and two paid kills, one bar update over a level boundary.
gain(49960-g.xp)
wait(3)
send("PLAYER_REGEN_DISABLED")
kill(91,1)
kill(92,17)
send("CHAT_MSG_COMBAT_XP_GAIN","Creature: 30 XP.")
g.guids.party1target="Creature-0-0-1-2-93-b"
g.mob=19
send("UNIT_TARGET","party1")
send("UNIT_DIED",g.guids.party1target)
send("PARTY_KILL","player",g.guids.party1target)
send("CHAT_MSG_COMBAT_XP_GAIN","Creature: 50 XP.")
g.level,g.xp,g.maximum=19,40,55000
send("PLAYER_LEVEL_UP",19)
send("PLAYER_XP_UPDATE","player")
assert(before.kills==3 and before.xp.kill==80 and before.mobs[1].xp==0)
assert(before.mobs[17].xp==30 and before.mobs[19].xp==50)
local after=current.parts[5]
assert(after.level==19)
-- Unknown spawn of the same species must not inherit its neighbour's level.
send("PARTY_KILL","player","Creature-0-0-1-2-93-c")
send("PLAYER_REGEN_ENABLED")
assert(after.kills==1 and after.mobs[0].n==1)
send("QUEST_TURNED_IN",2,90,0)
gain(90)
assert(after.xp.quest==90 and after.xp.other==0 and not after.xp.kill)
g.guids.boss1="Creature-0-0-1-2-98765-d"
send("INSTANCE_ENCOUNTER_ENGAGE_UNIT")
send("PARTY_KILL","player",g.guids.boss1)
assert(current.bosses[1]==98765)
assert(not literal(current):find("Creature%-"))
-- Login without a saved checkpoint inside is a partial observation.
send("PLAYER_LOGOUT")
current.resume=nil
g.login()
assert(#data.runs==4 and data.runs[4].partial)
send("PLAYER_LOGOUT")
data.runs[4].resume.addon="older"
g.login()
assert(#data.runs==5 and data.runs[5].partial)
leave()
reload(3600,false)
enter()
assert(#data.runs==6 and not data.runs[6].partial)
g.diff=2
enter()
assert(#data.runs==7 and data.runs[7].difficulty==2)
assert(not ForeverAltStatusDB.errors)
print("Dungeon continuity, split credit, anonymity and XP passed.")

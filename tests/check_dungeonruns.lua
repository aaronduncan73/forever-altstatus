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
wait(60) leave() wait(40) enter()
send("PLAYER_UNGHOST")
leave() send("MERCHANT_SHOW") wait(40) send("MERCHANT_CLOSED") enter()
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
kill(91,17) -- existing progress makes this return ambiguous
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
assert(#current.parts==1 and table.concat(current.parts[1].party,",")=="0,17")
wait(1)
g.group[2]=18
send("UNIT_LEVEL","party2")
assert(#current.parts==1 and table.concat(current.parts[1].party,",")=="17,18")
g.group[2]=19
send("UNIT_LEVEL","party2")
wait(1)
g.guids.party1,g.guids.party2="two","one"
g.group={19,17}
send("GROUP_ROSTER_UPDATE")
assert(#current.parts==2)
g.guids.party1="three"
send("GROUP_ROSTER_UPDATE")
assert(#current.parts==3 and not literal(current):find("three"))
local before=current.parts[3]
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
local after=current.parts[4]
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

-- Regression cases for returns, missing party observations and the portal.
local function fresh()
    ForeverAltStatusDB=nil
    g.t,g.kind,g.group,g.guids,g.afk,g.ghost=0,"none",{18,18},nil,false,false
    g.diff,g.xp,g.level=1,0,18
    local d=g.login()
    enter()
    return d,d.runs[1],d.runs[1].parts[1]
end

local function relogOutside(offline,walk)
    local d,first,part=fresh()
    wait(1800)
    send("PLAYER_LOGOUT")
    wait(offline)
    g.kind="none"
    g.login()
    assert(first.at-first.start==1800)
    wait(walk) enter() wait(300) kill(639,19) leave()
    assert(not ForeverAltStatusDB.errors)
    return d,first,part
end

local function outsideLogin()
    local d,first,part=relogOutside(600,60)
    assert(#d.runs==1 and first.partial and first.bosses[1]==639)
    assert(part.s.still==2100 and first.outside==60)
    -- The deadline is measured from the last moment inside, not login.
    for _,times in ipairs({{1801,10},{1790,10}}) do
        d,first,part=relogOutside(times[1],times[2])
        assert(#d.runs==2 and part.s.still==1800 and first.outside==0)
        assert(not first.bosses[1] and d.runs[2].bosses[1]==639)
    end
end

function UnitIsDeadOrGhost() return g.ghost end
local function corpseRun()
    local d,first,p=fresh()
    wait(600) send("PLAYER_DEAD") wait(10)
    g.ghost=true
    leave() wait(240) enter()
    g.ghost=false
    send("PLAYER_UNGHOST")
    wait(600) leave()
    assert(#d.runs==1 and not first.partial and first.outside==0)
    assert(p.s.dead==250 and p.s.still==1200 and p.deaths==1)

    d,first,p=fresh()
    send("PLAYER_DEAD") wait(10)
    g.ghost=true
    leave() wait(20)
    g.afk=true send("PLAYER_FLAGS_CHANGED","player")
    wait(120) reload(30,true)
    g.afk=false send("PLAYER_FLAGS_CHANGED","player")
    wait(40) g.ghost=false send("PLAYER_UNGHOST")
    wait(5) enter()
    assert(p.s.dead==70 and p.s.away==120 and first.outside==5)
    assert(#d.runs==1 and not first.partial)
    -- An abandoned trip contributes nothing to the old run.
    send("PLAYER_DEAD") wait(10) leave() wait(1800) enter()
    assert(#d.runs==2 and p.s.dead==80 and first.outside==5)
end

local function rosterNoise()
    local _,first,p=fresh()
    g.group={17,19}
    g.guids={party1="a",party2="b"}
    send("GROUP_ROSTER_UPDATE")
    for i=1,30 do
        wait(10)
        g.guids=i%2==0 and {party1="a",party2="b"} or nil
        g.group={i%3==0 and 0 or 17,i%4==0 and -1 or 19}
        send("GROUP_ROSTER_UPDATE")
        assert(#first.parts==1 and table.concat(p.party,",")=="17,19")
    end
    assert(p.s.still==300 and not first.partial)
    -- Missing while reordered, then a real replacement at the same level.
    g.guids,g.group={party1="b",party2="a"},{0,17}
    send("GROUP_ROSTER_UPDATE")
    assert(#first.parts==1)
    g.guids.party2="c"
    send("GROUP_ROSTER_UPDATE")
    assert(#first.parts==2 and table.concat(first.parts[2].party,",")=="17,19")
    g.group={19,18}
    send("UNIT_LEVEL","party2")
    assert(#first.parts==2 and table.concat(first.parts[2].party,",")=="18,19")
    kill(80,19)
    g.group={19,20}
    send("UNIT_LEVEL","party2")
    assert(#first.parts==3 and first.parts[2].kills==1)
end

local function portal()
    local d,first,p=fresh()
    wait(20) leave() wait(60) enter() wait(1800) kill(639,19) leave()
    assert(#d.runs==1 and not first.partial and first.outside==60)
    assert(p.s.still==1820 and first.bosses[1]==639)
    d,first=fresh()
    wait(20) leave() wait(121) enter()
    assert(first.partial)
    d,first=fresh()
    wait(10) leave()
    send("CHAT_MSG_SYSTEM","The Sunken Pantry has been reset.")
    wait(10) enter()
    assert(#d.runs==2 and not d.runs[2].partial)
end

outsideLogin()
corpseRun()
rosterNoise()
portal()
assert(not ForeverAltStatusDB.errors)
print("Outside login, corpse return, roster noise and portal assembly passed.")

-- What the game hides inside, as the first real run showed: both GUIDs of a death are secret, and so is the target's. The XP
-- chat, the sources of loot and the result of a boss fight can be read. That the fight's name can be read is assumed.
local SECRET = {}
local function hiddenRun()
    function issecretvalue(v) return v == SECRET end
    COMBATLOG_XPGAIN_FIRSTPERSON_GROUP = "%s dies, you gain %d experience. (+%d group bonus)"
    ForeverAltStatusDB = nil
    g.t, g.kind, g.group, g.guids, g.ghost, g.diff, g.xp, g.level = 0, "none", {19,19,19,23}, nil, false, 0, 0, 20
    local plain, target = g.npc, UnitGUID
    function UnitGUID(unit) if unit == "target" and g.kind == "party" then return SECRET end return target(unit) end
    local d = g.login()
    -- XP for discovering the place is there as the loading screen ends, and no part of the run.
    g.xp = 135
    enter() wait(1)
    send("PLAYER_XP_UPDATE", "player")
    g.diff = 1 send("GROUP_ROSTER_UPDATE")
    local r = d.runs[1]
    assert(#d.runs == 1 and r.difficulty == 1 and not r.partial)
    local p = r.parts[1]
    wait(3)
    local function paid(amount, group)
        send("CHAT_MSG_COMBAT_XP_GAIN", ("Oven Rat dies, you gain %d experience. (+%d group bonus)"):format(amount, group))
    end
    send("PLAYER_TARGET_CHANGED")
    send("PLAYER_REGEN_DISABLED")
    -- Chat before anything was hidden. Then the other ways round, with two paid by one change of the bar. Then a grey one.
    paid(84, 24) send("PARTY_KILL", SECRET, SECRET) send("UNIT_DIED", SECRET) wait(.1) gain(84)
    wait(5)
    paid(96, 28) send("PARTY_KILL", SECRET, SECRET) send("UNIT_DIED", SECRET) wait(.5)
    send("PARTY_KILL", SECRET, SECRET) send("UNIT_DIED", SECRET) paid(40, 12) wait(.1) gain(136)
    wait(5)
    send("PARTY_KILL", SECRET, SECRET) send("UNIT_DIED", SECRET)
    -- A death that isn't ours, and two creatures on one credit.
    wait(5) send("UNIT_DIED", SECRET)
    wait(5) send("UNIT_DIED", SECRET) paid(256, 74) send("PARTY_KILL", SECRET, SECRET) send("UNIT_DIED", SECRET) paid(256, 74)
    wait(.2) gain(512)
    -- The second creature gave XP without the party's credit, and counts all the same.
    assert(p.kills == 6 and p.mobs[0].n == 6 and p.mobs[0].xp == 732)
    assert(p.xp.kill == 732 and (p.xp.other or 0) == 0 and p.xp.group == 212)
    -- XP for something else is still something else.
    wait(5) gain(50)
    assert(p.xp.other == 50)
    -- The chat says nothing of rest in a group. Half of it is the bonus when the rested pool falls by all of it.
    assert(not p.xp.rest)
    local pool = 1000
    function GetXPExhaustion() return pool end
    send("UPDATE_EXHAUSTION") wait(5)
    send("PARTY_KILL", SECRET, SECRET) paid(40, 12) wait(.1) pool = 960 gain(40)
    assert(p.xp.rest == 20 and p.xp.kill == 772 and p.kills == 7)
    wait(5) send("PARTY_KILL", SECRET, SECRET) paid(40, 12) wait(.1) gain(40)
    assert(p.xp.rest == 20 and p.xp.kill == 812 and p.kills == 8)
    GetXPExhaustion = nil
    -- Only fights that were won, each once.
    send("ENCOUNTER_END", 2741, "The Pastry Chef", 1, 5, 0)
    assert(not r.encounters)
    send("ENCOUNTER_END", 2741, "The Pastry Chef", 1, 5, 1)
    send("ENCOUNTER_END", 2741, "The Pastry Chef", 1, 5, true)
    send("ENCOUNTER_END", 2742, SECRET, 1, 5, 1)
    send("ENCOUNTER_END", 2743, "Hidden", 1, 5, SECRET)
    assert(#r.encounters == 2 and r.encounters[1].name == "The Pastry Chef" and not r.encounters[2].name)
    -- A known boss by its loot, once, and nothing for an ordinary corpse.
    function GetNumLootItems() return 1 end
    for _, id in ipairs({ 644, 644, 598 }) do
        function GetLootSourceInfo() return "Creature-0-0-1-2-" .. id .. "-a" end
        send("LOOT_READY") send("LOOT_OPENED") send("LOOT_CLOSED") wait(3)
    end
    assert(#r.bosses == 1 and r.bosses[1] == 644)
    -- Outside, where nothing is hidden, a line waits for its creature again.
    leave() wait(5)
    g.npc = 77 send("PLAYER_TARGET_CHANGED")
    send("PARTY_KILL", "player", UnitGUID("target")) paid(30, 9) gain(30)
    assert(p.kills == 8 and r.parts[1].xp.kill == 812 and next(d.mobs))
    assert(not ForeverAltStatusDB.errors, (ForeverAltStatusDB.errors or {{}})[1].message)
    g.npc, UnitGUID, issecretvalue = plain, target, nil
end
hiddenRun()
print("A dungeon that hides its creatures passed.")

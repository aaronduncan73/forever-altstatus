-- Invented short evening. Two log entries advance on one kill, on either side
-- of a level change. The character APIs deliberately lag behind the event.
local folder="addon/ForeverAltStatus/"
local frames,ns,output={}, {}, {}
local clock,xp,maximum,balance=0,90,100,1000
local holding,qty,quality,quest=3,2,1,false
local instance,away,group="none",false,false
local hidden={}
local files={"Storage","ForeverAltStatus","Ledger","Encounters","QuestTimes","Rewards"}
function issecretvalue(v) return v==hidden end
function CreateFrame()
    local f={events={}}
    function f:RegisterEvent(e) self.events[e]=true end
    function f:RegisterUnitEvent(e,u) assert(u=="player") self.events[e]=true end
    function f:SetScript(_,fn) self.receive=fn end
    frames[#frames+1]=f
    return f
end
local function send(e,...)
    for _,f in ipairs(frames) do if f.events[e] then f.receive(f,e,...) end end
end
function time() return 1800000000+clock end
function GetTime() return clock end
function debugprofilestop() return os.clock()*1000 end
function UnitClass() return "Mage","MAGE" end
function UnitName(unit) return unit=="player" and "Ada" or "Boar" end
function UnitGUID() return "Creature-0-0-1-2-75-test" end
function UnitLevel(unit) return unit=="player" and 11 or 10 end
function UnitXP() return xp end
function UnitXPMax() return maximum end
function GetRealZoneText() return "Vale" end
function GetSubZoneText() return "Hill" end
function GetMoney() return balance end
function IsInInstance() return instance~="none",instance end
function UnitIsAFK() return away end
function IsInGroup() return group end
function GetItemCooldown() return 3,3600 end
function GetItemCount() return holding end
function GetNumLootItems() return 1 end
function GetLootSlotLink() return "item:100" end
function GetLootSlotInfo() return "", "Cloth", qty, nil,quality,false,quest end
function GetLootSourceInfo() return UnitGUID() end
function GetItemInfo() return nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,9,7 end
function GetBuildInfo() return "1.60","100" end
C_Map={GetBestMapForUnit=function() return 7 end}
C_Timer={After=function() end}
SlashCmdList={}
COMBATLOG_XPGAIN_FIRSTPERSON="%s: %d XP."
COMBATLOG_XPGAIN_FIRSTPERSON_UNNAMED="You gain %d XP."
COMBATLOG_XPGAIN_EXHAUSTION1_GROUP="%2$d XP, %1$s (%3$s, %4$s) +%5$d"
local old={price=21,stack=1,seen=1}
ForeverAltStatusDB={v=1,chars={Ada={played=900}},vendor={[1]=old},quotes={[1]={
    a=old,b={price=10,stack=2},c={price=40,stack=1},d={price=30,stack=1}}}}
for _,file in ipairs(files) do
    assert(loadfile(folder..file..".lua"))("ForeverAltStatus",ns)
end
local L=ns.Ledger
local function event(name,...) L.Book() ns.Run(name,L.events[name],...) end
send("PLAYER_LOGIN")
send("PLAYER_ENTERING_WORLD",true,false)
local db=ForeverAltStatusDB
assert(db.v==2 and db.game=="1.60.100" and db.chars.Ada.played==900 and db.addon)
assert(not db.quotes[1].c and db.quotes[1].d and db.vendor[1]==old)
ns.Upgrade(db)
assert(db.quotes[1].a==old)
assert(L.data.hearthReady==1800003603)
-- Same compact fixture syntax as a replay. No real session belongs here.
local script=[[
0 ACCEPT 1
0 ACCEPT 2
2 FIGHT
12 KILL 75 10 n 20
13 CALM
]]
local actions={
    ACCEPT=function(id) event("QUEST_ACCEPTED",id) end,
    FIGHT=function() send("PLAYER_TARGET_CHANGED") send("PLAYER_REGEN_DISABLED") end,
    KILL=function(id)
        send("CHAT_MSG_COMBAT_XP_GAIN","20 XP, Boar (+8, rested) +2")
        send("UNIT_DIED",id)
        send("PARTY_KILL",id)
        xp,maximum=10,150
        send("PLAYER_LEVEL_UP",12)
        send("PLAYER_XP_UPDATE","player")
    end,
    CALM=function() send("PLAYER_REGEN_ENABLED") end,
}
for line in script:gmatch("[^\n]+") do
    local at,op,id=line:match("^(%d+) (%u+)%s*(%d*)")
    clock=tonumber(at)
    actions[op](tonumber(id))
end
ns.Progress({},{[2]={{kind="monster",text="1 / 10"}}},{})
local progress={{kind="monster",have=1}}
ns.Progress({},{[1]=progress,[2]=progress},{})
event("QUEST_TURNED_IN",1,0,0)
event("QUEST_TURNED_IN",2,0,0)
assert(L.data.quests[1].kills==0.5 and L.data.quests[2].seconds==6.5)
event("QUEST_ACCEPTED",3)
event("QUEST_REMOVED",3)
assert(#L.data.quests==2 and not L.active[3])
local first=L.data.rows["7:11"]
assert(first.kills==1 and first.xp.kill==20 and first.xp.rest==8 and first.xp.group==2)
assert(L.data.samples["7:11:-1"].seconds==11)
assert(L.level==12)
local r=L.current
away=true send("PLAYER_FLAGS_CHANGED","player")
clock=400 away=false send("PLAYER_FLAGS_CHANGED","player")
assert(r.s.away==387)
xp=15 send("PLAYER_XP_UPDATE","player") event("QUEST_TURNED_IN",4,5,50)
assert(r.xp.quest==5 and r.xp.other==0 and L.data.quests[3].seconds==0)
balance=balance+50 send("PLAYER_MONEY")
for _=1,25 do
    clock=clock+2 actions.FIGHT()
    -- Two bystanders kill the same species. Only the party event gives us
    -- a grey kill. The matching death may arrive before or after it.
    clock=clock+2 send("UNIT_DIED",75)
    clock=clock+1.5 send("UNIT_DIED",75)
    clock=clock+0.5
    if _%2==0 then send("UNIT_DIED",75) end
    send("PARTY_KILL",75)
    if _%2==1 then send("UNIT_DIED",75) end
    actions.CALM()
end
assert(r.kills==25 and L.data.samples["7:12:-2"].n==20)
send("UNIT_DIED",76)
send("UNIT_DIED",hidden)
instance="raid" send("ZONE_CHANGED")
send("PARTY_KILL",75)
assert(r.kills==25)
instance="none" send("ZONE_CHANGED")
local function coins(n) balance=balance+n send("PLAYER_MONEY") end
event("MERCHANT_SHOW") coins(100) coins(-60) event("MERCHANT_CLOSED")
event("MAIL_SHOW") coins(200) event("MAIL_CLOSED")
assert(r.money.vendor==100 and r.money.purchase==-60 and r.money.quest==50 and r.money.mail==200)
assert(not L.area.money.vendor and not L.area.money.mail)
local function receive(n)
    send("LOOT_READY")
    send("LOOT_OPENED")
    holding=holding+n
    send("LOOT_SLOT_CLEARED",1)
    send("LOOT_CLOSED")
end
receive(2)
group=true receive(0)
quest=true receive(1)
quest=false quality=0 receive(2)
quality=1 send("UNIT_SPELLCAST_SUCCEEDED","player",nil,8613) receive(1)
local part=L.data.zones[7].items[100].parts.Hill
assert(part.kill==2 and part.skin==1 and r.grey==18)
receive(0)
holding=holding+2
send("BAG_UPDATE_DELAYED")
send("BAG_UPDATE_DELAYED")
assert(part.kill==4)
-- Delayed inventory and duplicate close events. A group member's message
-- or a full bag must not become our receipt.
send("CHAT_MSG_LOOT","|Hitem:100:0|h[Cloth]|h")
assert(part.kill==4)
group=false receive(0)
send("LOOT_CLOSED")
send("BAG_UPDATE_DELAYED")
send("CHAT_MSG_LOOT","|Hitem:100:0|h[Cloth]|h")
send("CHAT_MSG_LOOT","|Hitem:100:0|h[Cloth]|h")
holding=holding+2 send("BAG_UPDATE_DELAYED")
assert(part.kill==6)
send("LOOT_READY")
send("LOOT_CLOSED")
send("CHAT_MSG_LOOT","|Hitem:100:0|h[Cloth]|h")
assert(part.kill==6)
clock=clock+3 coins(42) send("CHAT_MSG_MONEY")
clock=clock+3 send("CHAT_MSG_MONEY") coins(8)
assert(r.money.loot==50 and L.area.money.loot==50)
-- Walking away without MAIL_CLOSED must end both service time and transfer attribution.
clock=clock+3 event("MAIL_SHOW") coins(-10)
send("PLAYER_STARTED_MOVING")
clock=clock+3 coins(24)
clock=clock+1.1 send("CHAT_MSG_MONEY")
assert(not L.windows.MAIL and r.money.mail==190 and r.money.loot==74)
send("PLAYER_STOPPED_MOVING")
-- A step beside the mailbox ends nothing: gold that is taken after it is still mail.
event("MAIL_SHOW") send("PLAYER_STARTED_MOVING")
clock=clock+1 send("PLAYER_STOPPED_MOVING")
clock=clock+20 coins(500)
assert(L.windows.MAIL and r.money.mail==690 and r.money.other==0)
coins(-500) event("MAIL_CLOSED")
-- Bare XP chat can be a quest, even with a nearby death and the bar changing first.
clock=clock+4
send("UNIT_DIED",88)
send("CHAT_MSG_COMBAT_XP_GAIN","You gain 40 XP.")
xp=xp+40 send("PLAYER_XP_UPDATE","player")
event("QUEST_TURNED_IN",5,40,0)
assert(r.xp.quest==45 and not r.xp.kill and r.kills==25)
-- A stale bar at level-up, followed by a second XP event. No rested text.
local pool=80
function GetXPExhaustion() return pool end
send("UPDATE_EXHAUSTION")
clock=clock+3 actions.FIGHT()
send("CHAT_MSG_COMBAT_XP_GAIN","You gain 100 XP.")
send("UNIT_DIED",75)
send("PARTY_KILL","Player-0-1",UnitGUID())
send("PLAYER_LEVEL_UP",13)
xp,maximum,pool=5,200,nil
send("PLAYER_XP_UPDATE","player")
send("PLAYER_XP_UPDATE","player")
actions.CALM()
assert(L.current.xp.kill==100 and (L.current.xp.other or 0)==0)
-- The last 80 of the rested pool went into it, and half of them are the bonus.
assert(L.current.xp.rest==40)
clock=clock+3 pool=200 send("UPDATE_EXHAUSTION")
actions.FIGHT()
local credited=L.kills
send("UNIT_DIED",75)
clock=clock+0.2
send("PARTY_KILL",75)
send("UNIT_DIED",75)
send("CHAT_MSG_COMBAT_XP_GAIN","Boar: 36 XP.")
assert(L.kills==credited+1)
xp,pool=xp+36,pool-36
send("PLAYER_XP_UPDATE","player")
actions.CALM()
assert(L.current.xp.rest==58 and L.current.xp.kill==136)
-- Other open item quests must not inherit every corpse in this session.
event("QUEST_ACCEPTED",17)
event("QUEST_ACCEPTED",18)
local function goal(n,name) return {kind="item",text=n.."/8 "..name,have=n} end
local start={[17]={goal(0,"Tusk"),goal(0,"Hide")},[18]={goal(0,"Feather")}}
local nextStep={[17]={goal(2,"Tusk"),goal(1,"Hide")},[18]=start[18]}
L.ObserveCorpse(101,nil)
L.ObserveCorpse(101,{{name="Hide"}})
L.ObserveCorpse(102,{{name="Tusk"}})
L.ObserveCorpse(103,nil)
ns.Progress(start,nextStep,{})
L.ObserveCorpse(101,nil)
assert(L.active[17].looted==4 and L.active[17].hits==2)
assert(L.active[18].looted==0 and L.active[18].hits==0)
assert(not db.errors,db.errors and db.errors[1].message)
ns.Run("test",error,"invented")
ns.Run("test",error,"again")
SlashCmdList.FOREVERALTSTATUS("test error")
assert(db.errors[2].job=="diagnostic test" and db.errors[2].message=="Deliberate test")
SlashCmdList.FOREVERALTSTATUS("clear test")
assert(#db.errors==1)
assert(db.errors[1].count==2 and db.errors[1].message=="invented")
for i=1,60 do ns.Run("job"..i,error,"invented") end
assert(#db.errors==50 and db.errors[1].job=="job11")
local tiny={}
for i=1,4 do clock=clock+1 L.Bucket(tiny,i,3) end
assert(not tiny[1] and tiny[2])
event("QUEST_ACCEPTED",9)
clock=clock+10
ns.Progress({},{[9]=progress},{})
event("PLAYER_LOGOUT")
local previous=L.data.session
L.active={}
L.events.PLAYER_LOGIN()
event("PLAYER_ENTERING_WORLD",false,true)
assert(L.data.session==previous and not previous.pending)
clock=clock+5
event("QUEST_TURNED_IN",9,0,0)
assert(L.data.quests[5].seconds==15 and L.data.quests[5].complete)

-- Control notifications can see the old taxi flag in both directions.
-- The fare can arrive in the same frame. Neither flight nor training
-- should contribute to elapsed quest time.
local aboard=false
function UnitOnTaxi() return aboard end
local travel=L.current.s
local play=L.play
send("PLAYER_CONTROL_LOST")
aboard=true coins(-30)
clock=clock+6 send("ZONE_CHANGED")
clock=clock+14 send("PLAYER_CONTROL_GAINED")
aboard=false
clock=clock+3 send("TRAINER_SHOW")
clock=clock+7 send("TRAINER_CLOSED")
assert(travel.flight==20 and L.play==play+3)
-- Losing control alone (e.g. a stun) is not evidence of a flight.
send("PLAYER_CONTROL_LOST")
clock=clock+4 send("PLAYER_CONTROL_GAINED")
clock=clock+1 L.Book()
assert(travel.flight==20 and L.play==play+8)
-- A fresh login resets the evening, not the work on accepted quests.
local function relog()
    event("PLAYER_LOGOUT")
    local evening=L.data.session
    -- Recreate the addon so none of its local counters survives logout.
    frames,ns={},{}
    for _,file in ipairs(files) do
        assert(loadfile(folder..file..".lua"))("ForeverAltStatus",ns)
    end
    L=ns.Ledger
    clock=clock+86400
    L.events.PLAYER_LOGIN()
    event("PLAYER_ENTERING_WORLD",true,false)
    assert(L.data.session~=evening and not (L.current and next(L.current.s)))
end
event("QUEST_ACCEPTED",30)
clock=clock+1200 L.Book()
L.ObserveCorpse(103,{{name="Thread"}})
L.kills=L.kills+2
ns.Progress({[30]={goal(0,"Thread")}}, {[30]={goal(1,"Thread")}}, {})
event("QUEST_ACCEPTED",31)
clock=clock+90
ns.Progress({}, {[31]=progress}, {})
-- Already in the log at installation. Its start was never seen.
ns.Progress({}, {[32]=progress}, {})
-- Old pending rows may contain a start counter but no coverage marker.
L.active[32].start=0
relog()
L.ObserveCorpse(103,nil)
clock=clock+40 event("QUEST_TURNED_IN",30,0,0)
local history=L.data.quests
local saved=history[#history]
assert(saved.seconds==1240,"expected 1240, got "..saved.seconds)
assert(saved.complete and saved.kills==2 and saved.hits==1 and saved.looted==2)
clock=clock+3 event("QUEST_TURNED_IN",31,0,0)
-- Both were handed in at one stop, so each gets half of the 40 seconds there.
assert(history[#history].seconds==113 and history[#history].complete and saved.seconds==1220)
clock=clock+3 event("QUEST_TURNED_IN",32,0,0)
assert(not history[#history].complete)
assert(L.play==46 and L.kills==0)
event("QUEST_ACCEPTED",33)
clock=clock+60 ns.Progress({}, {[33]=progress}, {})
event("QUEST_REMOVED",33)
relog()
assert(not L.active[33])
event("QUEST_ACCEPTED",33)
clock=clock+5 event("QUEST_TURNED_IN",33,0,0)
assert(history[#history].seconds==5 and history[#history].complete)
-- The walk after the last objective is still unassigned at logout.
-- Include it exactly once, even if we never observed an objective change.
local function overnight(id, progressed)
    clock=clock+60 L.Book()        -- time and kills before acceptance do not count
    L.kills=L.kills+1
    event("QUEST_ACCEPTED",id)
    if progressed then
        clock=clock+300
        L.kills=L.kills+2
        ns.Progress({}, {[id]=progress}, {})
        clock=clock+600
    else
        clock=clock+900
    end
    L.kills=L.kills+1
    relog()
    clock=clock+30 event("QUEST_TURNED_IN",id,0,0)
    assert(L.play==30 and L.kills==0 and L.current.s.still==30)
    return history[#history]
end
local delivery=overnight(34,false)
local walk=overnight(35,true)
assert(delivery.seconds==930 and walk.seconds==930,
       "expected 930 each, got "..delivery.seconds.." and "..walk.seconds)
assert(delivery.complete and delivery.kills==1 and walk.complete and walk.kills==3)

-- A second logout must not reset or double the unassigned interval.
event("QUEST_ACCEPTED",36)
clock=clock+100 relog()
clock=clock+40 relog()
clock=clock+10 event("QUEST_TURNED_IN",36,0,0)
assert(history[#history].seconds==150 and L.play==10)

-- Who gets a stretch of play: a quest taken on the way leaves the earlier part to an older one.
local function given(...)
    local sum,out=0,{}
    for i,id in ipairs({...}) do
        for n=#history,1,-1 do if history[n].id==id then out[i]=history[n].seconds break end end
        sum=sum+out[i]
    end
    return sum,out
end
local function wait(n) clock=clock+n L.Book() end
relog()
event("QUEST_ACCEPTED",40) wait(900)
event("QUEST_ACCEPTED",41) wait(60)
ns.Progress({}, {[41]=progress}, {})
wait(60)
event("QUEST_TURNED_IN",40,0,0)
event("QUEST_TURNED_IN",41,0,0)
local sum,got=given(40,41)
assert(sum==1020 and got[1]==930 and got[2]==90,got[1].." and "..got[2])
-- The same over a reload and two evenings. Nothing is counted twice and nothing is lost.
event("QUEST_ACCEPTED",42) wait(100)
event("QUEST_ACCEPTED",43) wait(20)
relog()
wait(30) ns.Progress({}, {[43]=progress}, {})
event("PLAYER_LOGOUT")
L.events.PLAYER_LOGIN()
event("PLAYER_ENTERING_WORLD",false,true)
relog()
wait(40) event("QUEST_TURNED_IN",42,0,0)
wait(61) event("QUEST_TURNED_IN",43,0,0)
sum,got=given(42,43)
assert(sum==251 and got[1]==140 and got[2]==111,got[1].." and "..got[2])
-- Three hand-ins at one stop share the walk there, and a quest taken there has no part in it.
event("QUEST_ACCEPTED",44) event("QUEST_ACCEPTED",45) event("QUEST_ACCEPTED",46)
wait(300)
event("QUEST_TURNED_IN",44,0,0) wait(5)
event("QUEST_ACCEPTED",47) wait(5)
event("QUEST_TURNED_IN",45,0,0) event("QUEST_TURNED_IN",47,0,0)
event("QUEST_TURNED_IN",46,0,0)
sum,got=given(44,45,46,47)
assert(math.abs(sum-310)<1e-6 and math.abs(got[1]-100)<1e-6 and math.abs(got[2]-got[3])<1e-6 and got[4]<=5)
-- A quest that is handed in elsewhere a minute later has its own walk.
event("QUEST_ACCEPTED",48) event("QUEST_ACCEPTED",49) wait(200)
event("QUEST_TURNED_IN",48,0,0) wait(61) event("QUEST_TURNED_IN",49,0,0)
sum,got=given(48,49)
assert(got[1]==200 and got[2]==61)
-- Any order of events: while a followed quest is open, every second of play goes to one of the quests. Each logout rounds.
math.randomseed(7)
for _=1,60 do
    relog()
    while history[1] do table.remove(history) end
    local open,nextId={},200
    local played=0
    event("QUEST_ACCEPTED",199)
    for _=1,40 do
        local n=math.random(0,90) wait(n) played=played+n
        local what=math.random(5)
        if what<=2 then event("QUEST_ACCEPTED",nextId) open[#open+1]=nextId nextId=nextId+1
        elseif what<=4 and open[1] then ns.Progress({}, {[open[math.random(#open)]]=progress}, {})
        elseif open[1] then event("QUEST_TURNED_IN",table.remove(open,math.random(#open)),0,0) end
        if math.random(12)==1 then relog() end
    end
    while open[1] do event("QUEST_TURNED_IN",table.remove(open),0,0) end
    event("QUEST_TURNED_IN",199,0,0)
    local total=0
    for i=1,#history do
        total=total+history[i].seconds
        assert(history[i].seconds>=-1e-6 and history[i].complete)
    end
    assert(math.abs(total-played)<0.5,total.." of "..played)
end

-- The last session of five minutes stays beside a shorter visit, and goes when a longer one takes its place.
relog() wait(400) relog()
local long=L.data.kept
assert(long and long.start==L.data.session.start-86400-400)
wait(44) relog()
assert(L.data.kept==long and L.data.session~=long)
-- A break doesn't make a visit longer.
away=true send("PLAYER_FLAGS_CHANGED","player") wait(900)
away=false send("PLAYER_FLAGS_CHANGED","player") wait(10)
event("PLAYER_LOGOUT")
assert(L.data.kept==long)
L.events.PLAYER_LOGIN() event("PLAYER_ENTERING_WORLD",false,true)
wait(400) event("PLAYER_LOGOUT")
assert(not L.data.kept)
-- The saved file has no long fractions.
wait(1/3) event("PLAYER_LOGOUT")
for _,seconds in pairs(L.current.s) do assert(#tostring(seconds)<9) end

-- Right after a login the game can have no name for the place. What comes before it belongs to the place as well.
local function named(name) GetRealZoneText=function() return name end end
named("") relog()
assert(not next(L.data.session.rows))
clock=clock+2 L.Book()
named("Vale") wait(1)
local only,row=next(L.data.session.rows)
assert(row.zone=="Vale" and row.s.still==3 and not next(L.data.session.rows,only))
-- It may take longer, without any event for it. The row gets its name all the same.
named("") relog() wait(6)
only,row=next(L.data.session.rows)
assert(row.zone=="Unknown" and row.s.still==6)
named("Vale") wait(5)
assert(row.zone=="Vale" and row.s.still==11 and not next(L.data.session.rows,only))

local earlier={}
for id=100,149 do earlier[id]=progress end
ns.Progress({},earlier,{})
event("QUEST_ACCEPTED",99)
relog()
local count=0
for _ in pairs(L.active) do count=count+1 end
assert(count==40 and L.active[99].tracked)
print("Recording, isolation, migration, timing, receipts and diagnostics passed.")

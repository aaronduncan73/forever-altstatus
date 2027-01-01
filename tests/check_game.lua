-- A tiny game for the recorder. Load exactly what the client loads, in order.
local folder = "addon/ForeverAltStatus/"
local files, version = {}
for line in io.lines(folder.."ForeverAltStatus.toc") do
    version = line:match("^## Version:%s*(%S+)") or version
    local file = line:match("^%s*([^#].-%.lua)%s*$")
    if file then files[#files+1]=file end
end
assert(version and #files>0)
local game = {t=0, map=1, zone="Hill", level=18, npc=75, mob=18, xp=0, maximum=50000, kind="none"}
function time() return 1800000000+game.t end
function GetTime() return game.t end
function UnitClass() return "Mage","MAGE" end
function UnitName(unit) return unit=="player" and "Test" or "Creature" end
function UnitGUID(unit)
    if unit=="target" then return "Creature-0-0-1-2-"..game.npc.."-a" end
    return game.guids and game.guids[unit]
end
function GetInstanceInfo() return "The Sunken Pantry",game.kind,game.diff or 1,nil,nil,nil,nil,game.instance end
function GetNumSubgroupMembers() return #(game.group or {}) end
function UnitLevel(unit)
    if unit=="player" then return game.level end
    if unit:match("^party%d$") then return game.group[tonumber(unit:sub(6))] end
    return game.mob
end
function UnitXP() return game.xp end
function UnitXPMax() return game.maximum end
function UnitIsAFK() return game.afk end
function GetRealZoneText() return "Valley" end
function GetSubZoneText() return game.zone end
function IsInInstance() return game.kind~="none",game.kind end
C_Map={GetBestMapForUnit=function() return game.map end}
C_Timer={After=function() end}
SlashCmdList={}
COMBATLOG_XPGAIN_FIRSTPERSON="%s: %d XP."
COMBATLOG_XPGAIN_EXHAUSTION1_GROUP="%2$d XP, %1$s (%3$s, %4$s) +%5$d"
function CreateFrame()
    local frame={events={}}
    function frame:RegisterEvent(e) self.events[e]=true end
    function frame:SetScript(_,fn) self.receive=fn end
    return frame
end
function game.load()
    local ns={}
    for _,name in ipairs(files) do assert(loadfile(folder..name))("ForeverAltStatus",ns) end
    game.ns,game.L=ns,ns.Ledger
    return ns
end
-- Send to the real ledger handler, including elapsed time and diagnostic guards.
function game.send(event,...)
    local L=game.L
    if L.data then L.Book() end
    local ok,why=game.ns.Run(event,assert(L.events[event],event),...)
    assert(ok,why)
end
function game.login(reload)
    game.load()
    game.send("PLAYER_LOGIN")
    game.send("PLAYER_ENTERING_WORLD",not reload,reload or false)
    return game.L.data
end
local function diagnostics()
    local ns=game.load()
    local db=ns.DB()
    assert(db.addon==version,"Storage fallback differs from .toc")
    ns.Run("probe",error,"first",0)
    local e=db.errors[1]
    game.t=7
    ns=game.load()
    ns.DB()
    ns.Run("probe",error,"second",0)
    assert(e==db.errors[1] and e.count==2 and e.message=="first")
    assert(e.at==1800000000 and e.last==time() and e.addon==version)
    db.errors[2]={job="legacy",count=1,at=1}
    assert(#game.load().DB().errors==2)
    C_AddOns={GetAddOnMetadata=function(name,key)
        assert(name=="ForeverAltStatus" and key=="Version")
        return "new"
    end}
    ns=game.load()
    ns.Run("probe",error,"still failing",0)
    assert(#ns.DB().errors==1 and db.errors[1].addon=="new" and db.errors[1].count==1)
    C_AddOns=nil
    GetAddOnMetadata=function() return "later" end
    assert(#game.load().DB().errors==0 and db.addon=="later")
    GetAddOnMetadata=error
    assert(game.load().DB().addon==version)
    print("Version, migration and diagnostics passed.")
end
if ...~="fixture" then diagnostics() end
return game

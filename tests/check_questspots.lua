-- Offline quest event signatures, object matching, deduplication and storage limits.
local frame, now, inside, ticks, tick = {}, 100, false, 0
function CreateFrame() return frame end
function frame:RegisterEvent(event) self[event] = true end
function frame:SetScript(_, handler) self.send = handler end
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 34 end
function time() return now end
function GetTime() return 30 end
function IsInInstance() return inside end
function GetInstanceInfo() return "Wailing Caverns" end
SlashCmdList = {}
C_Timer = { NewTicker = function(seconds, callback)
    assert(seconds == 60)
    ticks, tick = ticks + 1, callback
    return {}
end }
C_Map = {
    GetBestMapForUnit = function() return inside and 99 or 1453 end,
    GetPlayerMapPosition = function()
        if not inside then return { GetXY = function() return .2, .75 end } end
    end,
}
local ns = {}
for _, name in ipairs({"LegacyIDs", "ForeverAltStatus"}) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
local function fire(event, ...)
    assert(frame[event])
    frame.send(frame, event, ...)
end
local x = .21
C_Map.GetPlayerMapPosition = function() return {x=x, y=.54} end
fire("QUEST_ACCEPTED", 97328)
local groups = ForeverAltStatusDB.questSpots
local rows = groups[97328]
assert(#rows == 1 and rows[1].map == 1453 and rows[1].x == x and rows[1].at == now)
x = .22
fire("QUEST_ACCEPTED", 4, 97328)
assert(#rows == 1 and rows[1].x == .21)
fire("QUEST_TURNED_IN", 97328, 100, 20)
assert(#rows == 2 and rows[2].kind == "end")
inside = true
fire("QUEST_ACCEPTED", 7)
inside = false
assert(not groups[7])
function GetNumLootItems() return 1 end
function GetLootSlotInfo() return nil,nil,nil,nil,nil,false,true,97328 end
function GetLootSourceInfo() return "Creature-1",1 end
fire("LOOT_OPENED")
assert(#rows == 2)
function GetLootSourceInfo() return "GameObject-1",1 end
fire("LOOT_OPENED")
assert(#rows == 3 and rows[3].kind == "object")
function GetLootSlotInfo() return nil,nil,nil,nil,nil,false,true end
function GetLootSlotLink() return "|Hitem:246:0" end
C_QuestLog = { GetNumQuestLogEntries=function() return 2 end,
               GetInfo=function(i) return {questID=90+i} end }
fire("LOOT_OPENED")
assert(groups[91][1].item == 246 and groups[92][1].item == 246)
function GetLootSourceInfo() error("Unavailable") end
fire("LOOT_OPENED")
for i=1,30 do x=i/40; fire("QUEST_ACCEPTED", 7) end
assert(#groups[7] == 20)
for i=1,2100 do fire("QUEST_ACCEPTED", 10000+i) end
local total = 0
for _, group in pairs(groups) do total = total + #group end
assert(total == 2000 and not groups[12100] and rows[1].x == .21)
print("Quest spots OK")

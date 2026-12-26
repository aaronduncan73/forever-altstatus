-- Lua 5.1. Exercise event coalescing and partial log reads without the client.
local frame, now, rows = {}, 100, {{questID=111}}
function CreateFrame() return frame end
function frame:RegisterEvent(event) self[event] = true end
function frame:SetScript(_, handler) self.send = handler end
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 20 end
function time() return now end
SlashCmdList = {}
C_QuestLog = {
    GetNumQuestLogEntries = function() return #rows end,
    GetInfo = function(i) return rows[i] or nil end,
    IsComplete = function(id) return id == 111 end,
    IsFailed = function(id) return id == 333 end,
}
assert(loadfile("addon/ForeverAltStatus/ForeverAltStatus.lua"))("ForeverAltStatus", {})
local function scan(stamp)
    now = stamp
    frame:send("QUEST_LOG_UPDATE")
end
scan(100)
local c = ForeverAltStatusDB.chars.Ada
assert(c.quests[111] == 1 and c.questsAt == 100 and not c.questsPartial)
rows = {false, {questID=222}}
scan(110)
assert(c.quests[111] == 1 and c.quests[222] == 0 and c.questsAt == 100 and c.questsPartial == 110)
rows = {{questID=111}}
local complete = C_QuestLog.IsComplete
C_QuestLog.IsComplete = function() error("busy") end
scan(120)
assert(c.quests[111] == 1 and c.questsAt == 100 and c.questsPartial == 120)
C_QuestLog.IsComplete = complete
rows = {{isHeader=true, isCollapsed=true}, {questID=333}}
scan(121)
assert(c.quests[111] == 1 and c.quests[333] == -1 and c.questsAt == 100)
rows = {{isHeader=true}, {questID=222}}
scan(130)
assert(not c.quests[111] and not c.quests[333] and c.quests[222] == 0)
assert(not c.questsPartial and c.questsAt == 130)
local count = C_QuestLog.GetNumQuestLogEntries
C_QuestLog.GetNumQuestLogEntries = function() return nil end
scan(131)
assert(c.questsAt == 130 and c.questsPartial == 131 and c.quests[222] == 0)
C_QuestLog.GetNumQuestLogEntries = count
rows = {}
scan(140)
scan(141)
assert(not next(c.quests) and c.questsAt == 141 and not c.questsPartial)
local queued, calls = nil, 0
C_Timer = {After=function(seconds, cb)
    assert(seconds == 3)
    queued, calls = cb, calls + 1
end}
rows = {{questID=111}}
scan(150)
scan(151)
assert(calls == 1 and c.questsAt == 141)
frame:send("PLAYER_LOGOUT")
assert(c.quests[111] == 1 and c.questsAt == 151)
now = 153
queued()
assert(c.questsAt == 153 and not c.questsPartial)
C_Timer = nil
-- Objective counts: saved with the log, kept when one can't be read, dropped with the quest.
C_QuestLog.GetQuestObjectives = function(id)
    return {{text="Crystal Fang: 3/8", type="item", numFulfilled=3, numRequired=8}}
end
scan(155)
local line = c.objectives[111][1]
assert(line.kind == "item" and line.have == 3 and line.need == 8 and line.text == "Crystal Fang: 3/8")
C_QuestLog.GetQuestObjectives = function() return {{text="Crystal Fang", type="item"}} end
scan(156)
assert(c.objectives[111][1].have == 3)
-- While logging out the game has let go of the objectives and calls every quest unfinished.
-- That wipes neither a count nor "done".
C_QuestLog.GetQuestObjectives = function() return {} end
C_QuestLog.IsComplete = function() return false end
assert(c.quests[111] == 1)
frame:send("PLAYER_LOGOUT")
assert(c.objectives[111][1].have == 3 and c.quests[111] == 1)
-- With its objectives in sight the game is believed: something was thrown away.
C_QuestLog.GetQuestObjectives = function()
    return {{text="Crystal Fang: 7/8", type="item", numFulfilled=7, numRequired=8}}
end
scan(156)
assert(c.quests[111] == 0)
frame:send("PLAYER_LOGOUT")
assert(c.quests[111] == 0)
-- Every objective met is done, whatever the other answer says.
C_QuestLog.GetQuestObjectives = function()
    return {{text="Crystal Fang: 8/8", type="item", numFulfilled=8, numRequired=8}}
end
scan(156)
assert(c.quests[111] == 1)
C_QuestLog.GetQuestObjectives = function() return {} end
C_QuestLog.IsComplete = complete
function GetNumQuestLeaderBoards() return 1 end
function GetQuestLogLeaderBoard() return "Crystal Fang: 5/8", "item", nil end
scan(156)
assert(c.objectives[111][1].text == "Crystal Fang: 5/8")
GetNumQuestLeaderBoards, GetQuestLogLeaderBoard = nil, nil
C_QuestLog.GetQuestObjectives = function() error("busy") end
rows = {false, {questID=222}}
scan(157)
assert(c.objectives[111] and not c.objectives[222] and c.questsPartial == 157)
rows = {}
scan(158)
scan(159)
assert(not next(c.objectives))
C_QuestLog = nil
function GetNumQuestLeaderBoards() return 1 end
function GetQuestLogLeaderBoard() return "Crystal Fang: 2/8", "item", nil end
function GetNumQuestLogEntries() return 1 end
function GetQuestLogTitle() return "Test", 12, nil, false, false, -1, nil, 444 end
scan(160)
assert(c.quests[444] == -1 and not c.quests[111])
function GetQuestLogTitle() return "Test", 12, nil, false, false, nil, nil, 444 end
function GetQuestLogLeaderBoard() return "Crystal Fang: 8/8", "item", true end
scan(161)
assert(c.quests[444] == 1)
function GetQuestLogLeaderBoard() return "Crystal Fang: 2/8", "item", nil end
scan(162)
assert(c.quests[444] == 0)
assert(c.objectives[444][1].text == "Crystal Fang: 2/8" and c.objectives[444][1].kind == "item")
print("Quest log staging, recovery, abandonment, coalescing and logout passed")

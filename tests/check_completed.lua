-- Full history, event deltas and defensive reads with Lua 5.1.
local frame, now, ticks, name = {}, 100, {}, "Ada"
function CreateFrame() return frame end
function frame:RegisterEvent(event) self[event] = true end
function frame:SetScript(_, handler) self.send = handler end
function UnitName() return name end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 20 end
function time() return now end
SlashCmdList = {}
C_Timer = {After=function(seconds, cb)
    assert(seconds > 0)
    ticks[#ticks+1] = cb
end}
C_QuestLog = {GetAllCompletedQuestIDs=function() return {400, 100, 100, 0, -3, "42"} end}
assert(loadfile("addon/ForeverAltStatus/ForeverAltStatus.lua"))("ForeverAltStatus", {})
local function enter()
    frame:send("PLAYER_ENTERING_WORLD")
    frame:send("PLAYER_ENTERING_WORLD")
    assert(#ticks == 1)
    table.remove(ticks)()
end
enter()
local c = ForeverAltStatusDB.chars.Ada
assert(table.concat(c.completed, ",") == "100,400" and c.completedAt == 100)
now = 115
for _, id in ipairs({300, 300, 50, 600}) do frame:send("QUEST_TURNED_IN", id) end
local expected = "50,100,300,400,600"
assert(table.concat(c.completed, ",") == expected)
local previous = c.completedAt
for _, get in ipairs({function() error("busy") end, function() end, function() return {} end}) do
    C_QuestLog.GetAllCompletedQuestIDs = get
    enter()
    assert(c.completedAt == previous and table.concat(c.completed, ",") == expected)
end
C_QuestLog.GetAllCompletedQuestIDs = nil
function GetQuestsCompleted(into) into[500] = true end
enter()
assert(c.completedAt == 115 and table.concat(c.completed, ",") == "50,100,300,400,500,600")
name = "Bram"
function GetQuestsCompleted() return {[900]=true, [200]=false} end
enter()
assert(table.concat(ForeverAltStatusDB.chars.Bram.completed, ",") == "900")
C_QuestLog.GetAllCompletedQuestIDs = function()
    local ids = {}
    for i=5000,1,-1 do ids[#ids+1] = i end
    return ids
end
enter()
local ids = ForeverAltStatusDB.chars.Bram.completed
assert(#ids == 5000 and ids[1] == 1 and ids[5000] == 5000)
print("Full completion history, turn-ins, delayed reads, legacy API and 5,000 IDs passed")

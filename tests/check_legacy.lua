-- Offline Lua 5.1 smoke test. Run from the repository root.
local timers, frame = {}, {}
function CreateFrame() return frame end
function frame:RegisterEvent(name) self[name] = true end
function frame:SetScript(_, handler) self.send = handler end
SlashCmdList = {}
C_Timer = {After = function(delay, fn)
    if delay == 5 then timers[#timers + 1] = fn end
end}
local character, now = "Ada", 1000
function UnitName() return character end
function time() return now end
function GetCategoryList() return {1} end
function GetCategoryNumAchievements() return 1 end
function GetAchievementInfo(id, index)
    if index then return 684 end
    if id == 64030 then return id, "Variant", 99, false end
    if id ~= 684 then error("unavailable") end
    return id, "Raid", 99, character == "Ada", 12, 15, 26, "Clear the raid"
end
C_Traits = {GetTraitCurrencyForAchievement = function(currency, id)
    assert(currency == 4225)
    if id == 684 and character == "Ada" then return 10 end
    error("temporarily missing")
end}
function GetAchievementNumCriteria(id)
    if id == 684 then return character == "Ada" and 2 or 1 end
    if id == 728 then return 1 end
    error("unavailable")
end
function GetAchievementCriteriaInfo(id, index)
    if id == 728 then return "Area", 43, character == "Ada", 1, 1, nil, nil, 0, nil, 822 end
    local done = character == "Ada"
    return "Step " .. index, 165, done, done and 4 or 2, 4, nil, nil, 9, nil, index
end
local ns = {}
for _, name in ipairs({"LegacyIDs", "ForeverAltStatus"}) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
assert(#ns.rewards > 0 and #ns.support > 0)
assert(frame.ACHIEVEMENT_EARNED and frame.CRITERIA_UPDATE)
frame:send("PLAYER_LOGIN")
-- Login also schedules a five-second quest read after Legacy.
frame:send("CRITERIA_UPDATE")
frame:send("ACHIEVEMENT_EARNED")
assert(#timers == 2)
timers[1]()
local state = ForeverAltStatusDB.legacy
local row = state.achievements[684]
assert(state.who == "Ada" and state.updated == 1000)
assert(state.listed[684] and not state.listed[64030])
assert(state.achievements[64030].points == nil)
assert(row.name == "Raid" and row.description == "Clear the raid")
assert(row.points == 10 and row.achievementPoints == 99 and row.date == "2026-12-15")
assert(row.criteria[1].text == "Step 1" and row.criteria[1].required == 4)
character, now = "Bram", 2000
frame:send("ACHIEVEMENT_EARNED")
frame:send("CRITERIA_UPDATE")
assert(#timers == 3)
timers[3]()
assert(state.who == "Bram" and state.updated == 2000)
assert(row.done and row.points == 10 and row.count == 2)
assert(row.criteria[1].quantity == 4 and row.criteria[2].done)
assert(state.explored.Ada[822] and not state.explored.Bram[822])
GetAchievementInfo = function() error("client not ready") end
now = 3000
frame:send("CRITERIA_UPDATE")
timers[4]()
assert(state.updated == 2000)
print("Legacy login, throttle, currency, variants, merges and failed reads passed")

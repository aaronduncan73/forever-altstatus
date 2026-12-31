-- Offline Lua 5.1 smoke test. Run from the repository root.
local timers, frame = {}, {}
function CreateFrame() return frame end
function frame:RegisterEvent(name) self[name] = true end
function frame:SetScript(_, handler) self.send = handler end
SlashCmdList = {}
C_Timer = {After = function(delay, fn)
    if delay == 5 or delay == 60 then timers[#timers + 1] = fn timers.delay = delay end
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
assert(frame.ACHIEVEMENT_EARNED and frame.CRITERIA_UPDATE and frame.TRAIT_CONFIG_UPDATED)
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
assert(#timers == 3 and timers.delay == 60)
timers[3]()
assert(state.who == "Bram" and state.updated == 2000)
assert(row.done and row.points == 10 and row.count == 2)
assert(row.criteria[1].quantity == 4 and row.criteria[2].done)
assert(state.explored.Ada[822] and not state.explored.Bram[822])
-- The first read and a lower value on a different character are baselines.
assert(state.seen.Ada[684][1] == 4 and state.seen.Bram[684][1] == 2)
assert(not state.credit[684])
local amount = 6
function GetAchievementCriteriaInfo(id, index)
    if id == 684 and index == 1 then return "Steps", 165, false, amount, 20 end
end
local function refresh(who, n)
    character, now, amount = who, now + 10, n
    frame:send("CRITERIA_UPDATE")
    timers[#timers]()
end
refresh("Ada", 6)
local by = state.credit[684][1]
assert(by.Ada == 2 and not by.Bram)
refresh("Ada", 6)
refresh("Bram", 6)
assert(by.Ada == 2 and not by.Bram)
refresh("Bram", 9)
refresh("Ada", 4)
refresh("Ada", 9)
assert(by.Ada == 2 and by.Bram == 3 and state.seen.Ada[684][1] == 9)
local currency, staged, missing, spent = 4225, false, false, 2
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 30 end
function C_Traits.GetConfigIDByTreeID(tree) return tree + 10 end
function C_Traits.ConfigHasStagedChanges() return staged end
function C_Traits.GetTreeCurrencyInfo(config, tree, committed)
    assert(config == tree + 10 and committed)
    return {{traitCurrencyID=currency, spent=spent, quantity=5 - spent}}
end
function C_Traits.GetTreeNodes(tree) return {tree + 1} end
function C_Traits.GetNodeInfo(config, id)
    if missing and id == 1190 then error("not ready") end
    return {ranksPurchased=id == 1188 and spent or 0, activeEntry={entryID=5}}
end
function C_Traits.GetEntryInfo() return {definitionID=8} end
function C_Traits.GetDefinitionInfo() return {overrideName="Example perk"} end
function C_Traits.GetNodeCost() return {{ID=4225, amount=1}} end
frame:send("TRAIT_CONFIG_UPDATED")
local chars = ForeverAltStatusDB.chars
assert(chars.Ada.legacySpent[1188] == 2 and chars.Ada.legacyPoints == 2 and chars.Ada.legacyLeft == 3)
assert(chars.Ada.legacyNodes[1188].name == "Example perk" and chars.Ada.legacyNodes[1188].cost == 1)
missing, spent = true, 1
frame:send("TRAIT_CONFIG_UPDATED")
missing, staged = false, true
frame:send("TRAIT_CONFIG_UPDATED")
assert(chars.Ada.legacySpent[1188] == 2)
character, staged, currency = "Bram", false, 99
frame:send("TRAIT_CONFIG_UPDATED")
assert(not chars.Bram.legacySpent)
currency = 4225
frame:send("TRAIT_CONFIG_UPDATED")
assert(chars.Bram.legacySpent[1188] == 1 and chars.Ada.legacySpent[1188] == 2)
spent = 0
frame:send("TRAIT_CONFIG_UPDATED")
assert(not next(chars.Bram.legacySpent) and chars.Bram.legacyPoints == 0 and chars.Bram.legacyLeft == 5)
GetAchievementInfo = function() error("client not ready") end
local lastUpdate = state.updated
now = 3000
frame:send("CRITERIA_UPDATE")
timers[#timers]()
assert(state.updated == lastUpdate)
print("Legacy login, throttle, currency, credit, allocations, variants, merges and failed reads passed")

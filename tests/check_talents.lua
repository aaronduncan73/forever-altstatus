-- Offline Lua 5.1 test of the talents that are recorded. Run from the repository root.
local frame, timers = {}, {}
function CreateFrame() return frame end
function frame:RegisterEvent(name) self[name] = true end
function frame:SetScript(_, handler) self.send = handler end
SlashCmdList = {}
C_Timer = {After = function(delay, fn) if delay == 4 then timers[#timers + 1] = fn end end}
local character, level = "Ada", 26
function UnitName() return character end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return level end
function time() return 1000 end

-- Two sets of talents. Three trees, 600 between their columns and 2,200 between two trees, and one
-- talent that stands far to the right of its own.
local COLUMNS = {1000, 1600, 2200, 4400, 5000, 7200, 7800, 102800}
local RANKS = {[70] = {3, 0, 0, 0, 0, 5, 5, 1}, [71] = {0, 0, 0, 5, 4, 0, 0, 0}}
local group, staged, missing = 1, false, false
C_SpecializationInfo = {
    GetActiveSpecGroup = function() return group end,
    GetCombatConfigIDForSpecGroup = function(n) return 69 + n end}
C_Traits = {
    GetConfigsByType = function(kind) assert(kind == 4) return {71} end,
    ConfigHasStagedChanges = function() return staged end,
    GetConfigInfo = function() return {treeIDs = {1100}} end,
    GetTreeNodes = function(tree) assert(tree == 1100) return {8, 7, 6, 5, 4, 3, 2, 1, 9} end,
    GetNodeInfo = function(config, id)
        if missing and id == 5 then return nil end
        return {posX = COLUMNS[id], ranksPurchased = RANKS[config] and RANKS[config][id]}   -- the ninth has neither
    end}

local ns = {}
for _, name in ipairs({"LegacyIDs", "ForeverAltStatus"}) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
assert(frame.TRAIT_CONFIG_UPDATED and frame.ACTIVE_TALENT_GROUP_CHANGED)
local function saved()
    local c = ForeverAltStatusDB and ForeverAltStatusDB.chars[character]
    return c and c.talents and table.concat(c.talents, "/")
end

frame:send("PLAYER_LOGIN")
assert(not saved(), "the game needs a moment")
assert(#timers == 1)
timers[1]()
assert(saved() == "3/0/11", saved())

-- While somebody is choosing, nothing is bought yet. Then it is.
RANKS[70][2], staged = 2, true
frame:send("TRAIT_CONFIG_UPDATED")
assert(saved() == "3/0/11")
staged = false
frame:send("TRAIT_CONFIG_UPDATED")
assert(saved() == "5/0/11")

-- The other set, and a client that only lists the talents in use.
group = 2
frame:send("ACTIVE_TALENT_GROUP_CHANGED")
assert(saved() == "0/9/0")
C_SpecializationInfo, character = nil, "Bram"
frame:send("TRAIT_CONFIG_UPDATED")
assert(saved() == "0/9/0")

-- Half an answer keeps the last whole one, and one tree isn't taken for three.
RANKS[71][4], missing = 0, true
frame:send("TRAIT_CONFIG_UPDATED")
assert(saved() == "0/9/0")
missing, character = false, "Cora"
COLUMNS = {0, 0, 0, 0, 0, 0, 0, 0}
frame:send("TRAIT_CONFIG_UPDATED")
assert(not saved())
C_Traits = nil
frame:send("TRAIT_CONFIG_UPDATED")
print("Talents at login, while choosing, with two sets, on older clients and with failed reads passed")

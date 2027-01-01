-- Offline Lua 5.1 test of weapon skills, professions and recipes. Run from the repository root.
local frame, timers = {}, {}
function CreateFrame() return frame end
function frame:RegisterEvent(name) self[name] = true end
function frame:SetScript(_, handler) self.send = handler end
SlashCmdList = {}
C_Timer = { After = function(seconds, fn) timers[#timers + 1] = { seconds, fn } end }
local HIDDEN = {}
function issecretvalue(value) return value == HIDDEN end
local now = 1000
function time() return now end
function GetTime() return now end
function UnitName() return "Ada", "Vale" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 26 end
local function send(event, ...) assert(frame[event], event .. " isn't listened to") frame.send(frame, event, ...) end
local function later()                      -- everything that waits for a moment
    local due = timers
    timers = {}
    for _, timer in ipairs(due) do timer[2]() end
end
local function same(a, b) assert(a == b, tostring(a) .. " isn't " .. tostring(b)) end

-- What the game answers. A line without a rank isn't known yet.
local lines = { [43] = { rank = 120, maxRank = 130 }, [228] = { rank = 4, maxRank = 130 }, [415] = { rank = 1, maxRank = 1 } }
C_SkillInfo = { GetSkillLineInfoByID = function(id) return lines[id] end }
local trades = { [1] = { "Tailoring", 0, 90, 150, 0, 0, 197 }, [2] = { "Enchanting", 0, 60, 75, 0, 0, 333 },
                 [5] = { "Cooking", 0, 41, 75, 0, 0, 185 } }
function GetProfessions() return trades[1] and 1, trades[2] and 2, nil, nil, trades[5] and 5, nil end
function GetProfessionInfo(index) return unpack(trades[index], 1, 7) end

local open, state = "Tailoring", { ready = true }
local OWN = { [3915] = "Tailoring", [2963] = "Tailoring", [2387] = "Tailoring", [7418] = "Enchanting" }
local info = {
    [2963] = { name = "Bolt of Linen Cloth", learned = true, relativeDifficulty = 3, categoryID = 12 },
    [2387] = { name = "Linen Cloak", learned = true, relativeDifficulty = 0, categoryID = 13 },
    [3915] = { name = "Brown Linen Shirt", learned = false, relativeDifficulty = 1, categoryID = 13 },
    [7418] = { name = "Enchant Bracer", learned = true, relativeDifficulty = 2 } }
local schematic = {
    [2963] = { outputItemID = 2996, quantityMin = 2, reagentSlotSchematics = { { quantityRequired = 2, reagents = { { itemID = 2589 } } } } },
    [2387] = { outputItemID = 2570, quantityMin = 1, reagentSlotSchematics = {
        { quantityRequired = 1, reagents = { { itemID = 2996 } } }, { quantityRequired = 3, reagents = { { itemID = 2320 }, { itemID = 1 } } } } } }
local list = { 2963, 2387, 3915, 7418 }
C_TradeSkillUI = {
    GetAllRecipeIDs = function() return list end,
    GetRecipeInfo = function(id) return info[id] end,
    GetRecipeSchematic = function(id) return schematic[id] end,
    GetBaseProfessionInfo = function() return { professionName = open } end,
    GetProfessionInfoByRecipeID = function(id) return { professionName = "", parentProfessionName = OWN[id] } end,
    GetCategoryInfo = function(id) return { name = id == 12 and "Materials" or "Cloaks", uiOrder = id } end,
    GetRecipeItemLink = function(id) return id == 7418 and "|Hitem:900060::::|h[Bracer]|h" or nil end,
    IsTradeSkillReady = function() return state.ready end,
    IsTradeSkillLinked = function() return state.linked end,
    IsTradeSkillGuild = function() return state.guild end }

local ns = {}
for _, name in ipairs({ "LegacyIDs", "ForeverAltStatus" }) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end

-- Without Defense, which everybody has, the list of skills isn't there yet and nothing is noted.
send("PLAYER_LOGIN")
later()
local ada = ForeverAltStatusDB.chars["Ada Vale"]
assert(not ada.skills and not ada.professions)
lines[95] = { rank = 118, maxRank = 130 }
send("SKILL_LINES_CHANGED")
later()
same(ada.skills[43].rank, 120) same(ada.skills[43].max, 130) same(ada.skills[228].rank, 4) same(ada.skills[415].max, 1)
same(ada.skills[95].rank, 118) assert(not ada.skills[55])
same(ada.professions.Tailoring.rank, 90) same(ada.professions.Tailoring.max, 150) same(ada.professions.Tailoring.line, 197)
same(ada.professions.Enchanting.rank, 60) same(ada.professions.Cooking.max, 75) same(ada.professionsAt, 1000)

-- A profession that can't be read for a moment takes none of the others away.
trades[1][1], now = HIDDEN, 1010
send("SKILL_LINES_CHANGED")
later()
same(ada.professions.Tailoring.rank, 90) same(ada.professionsAt, 1000)
trades[1][1], trades[1][3] = "Tailoring", 95
send("SKILL_LINES_CHANGED")
later()
same(ada.professions.Tailoring.rank, 95) same(ada.professionsAt, 1010)

-- An open profession window. Its list can hold another profession's recipes, and ones that aren't learned.
local function recipes(name) return ada.recipes and ada.recipes[name] end
for _, wrong in ipairs({ { ready = false }, { ready = true, linked = true }, { ready = true, guild = true } }) do
    state = wrong
    send("TRADE_SKILL_SHOW")
    later()
    assert(not recipes("Tailoring"), "not this character's own window")
end
state, now = { ready = true }, 1020
send("TRADE_SKILL_SHOW")
later()
local sewing = recipes("Tailoring")
same(sewing.at, 95) same(sewing.seen, 1020)
local bolt, cloak = sewing.list[2963], sewing.list[2387]
same(bolt.name, "Bolt of Linen Cloth") same(bolt.colour, 3) same(bolt.item, 2996) same(bolt.made, 2) same(bolt.category, 12)
same(#bolt.reagents, 1) same(bolt.reagents[1][1], 2589) same(bolt.reagents[1][2], 2) assert(not bolt.partial)
same(cloak.colour, 0) same(#cloak.reagents, 2) same(cloak.reagents[2][1], 2320) same(cloak.reagents[2][2], 3)
assert(not sewing.list[3915] and not sewing.list[7418])
same(ForeverAltStatusDB.categories[12].name, "Materials") same(ForeverAltStatusDB.categories[13].order, 13)

-- A shorter list, or a recipe that can only be read in part, takes nothing away. A new one is marked until it is whole.
list, info[3915].learned = { 2387, 3915 }, true
schematic[2387] = { reagentSlotSchematics = { { quantityRequired = 1, reagents = {} } } }
info[2387].relativeDifficulty = 1
send("TRADE_SKILL_LIST_UPDATE")
later()
sewing = recipes("Tailoring")
same(sewing.list[2963].reagents[1][2], 2)
same(sewing.list[2387].colour, 1) same(sewing.list[2387].item, 2570) same(#sewing.list[2387].reagents, 2) assert(not sewing.list[2387].partial)
same(sewing.list[3915].partial, true) same(#sewing.list[3915].reagents, 0) same(sewing.list[3915].made, 1)
schematic[3915] = { outputItemID = 4344, quantityMin = 1, reagentSlotSchematics = { { quantityRequired = 1, reagents = { { itemID = 2996 } } } } }
send("TRADE_SKILL_LIST_UPDATE")
later()
assert(not recipes("Tailoring").list[3915].partial) same(recipes("Tailoring").list[3915].item, 4344)

-- A skill point just before closing. The delayed full scan cannot read
-- a closed window. A colour change needs no new reagent schematics.
local scans=0
local readSchematic=C_TradeSkillUI.GetRecipeSchematic
C_TradeSkillUI.GetRecipeSchematic=function(id)
    scans=scans+1
    return readSchematic(id)
end
trades[1][3],info[2387].relativeDifficulty=96,2
send("TRADE_SKILL_LIST_UPDATE")
send("SKILL_LINES_CHANGED")
state.ready=false
now=now+31
later()
same(recipes("Tailoring").at,96)
same(recipes("Tailoring").list[2387].colour,2)
same(ada.professions.Tailoring.rank,96)
same(scans,0)
-- The reverse order can expose the old colour in the skill event.
state.ready=true
send("TRADE_SKILL_SHOW")
later()
scans=0
trades[1][3]=97
send("SKILL_LINES_CHANGED")
info[2387].relativeDifficulty=3
send("TRADE_SKILL_LIST_UPDATE")
state.ready=false
now=now+31
later()
same(recipes("Tailoring").at,97)
same(recipes("Tailoring").list[2387].colour,3)
same(scans,0)
state.ready=true

-- The next window. Until the game has caught up its list is still the one before, which isn't filed under this name.
open, list = "Enchanting", { 2963 }
send("TRADE_SKILL_DATA_SOURCE_CHANGED")
later()
assert(not recipes("Enchanting"))
list = { 7418 }
send("TRADE_SKILL_LIST_UPDATE")
later()
same(recipes("Enchanting").list[7418].item, 900060) same(recipes("Enchanting").list[7418].partial, true)
assert(recipes("Tailoring").list[2963])

-- Unlearned: it goes with its recipes, and only its highest rank stays. The last one of all can go too.
trades[2] = nil
send("SKILL_LINES_CHANGED")
later()
assert(not ada.professions.Enchanting and not recipes("Enchanting") and recipes("Tailoring"))
same(ada.professionHigh.Enchanting, 60) same(ada.professionHigh.Tailoring, 97)
trades = {}
send("SKILL_LINES_CHANGED")
later()
assert(not next(ada.professions) and not next(ada.recipes))
same(ada.professionHigh.Tailoring, 97)

-- An older client has only a numbered list of names, with headings in between.
C_SkillInfo = nil
local ROWS = { { "Weapon Skills", true }, { "Swords", nil, nil, 126, nil, nil, 130 }, { "Defense", false, nil, 121, nil, nil, 130 },
               { "Plate Mail", nil, nil, 1, nil, nil, 1 }, { "Something new", nil, nil, 5, nil, nil, 5 } }
function GetNumSkillLines() return #ROWS end
function GetSkillLineInfo(i) return unpack(ROWS[i], 1, 7) end
send("SKILL_LINES_CHANGED")
later()
same(ada.skills[43].rank, 126) same(ada.skills[95].max, 130) same(ada.skills[293].rank, 1) assert(not ada.skills[228])

print("Weapon skills, professions, recipes in part, another window's list and unlearning passed")

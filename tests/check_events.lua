-- Offline Lua 5.1 test that what changes while somebody plays is what is saved when they log out. For each thing: it changes, the
-- game says so with the one event it has for that, and the record has the new value. Run from the repository root.
local frames, timers = {}, {}
function CreateFrame()
    local frame = { events = {} }
    function frame:RegisterEvent(name) self.events[name] = true end
    function frame:SetScript(_, handler) self.handler = handler end
    frames[#frames + 1] = frame
    return frame
end
local function send(event, ...)
    local heard = false
    for _, frame in ipairs(frames) do if frame.events[event] then heard = true frame.handler(frame, event, ...) end end
    assert(heard, event .. " isn't listened to")
end
local function later()
    for _ = 1, 3 do
        local due = timers
        timers = {}
        for _, fn in ipairs(due) do fn() end
    end
end
C_Timer = { After = function(_, fn) timers[#timers + 1] = fn end }
SlashCmdList = {}

local game = { xp = 100, rest = 10, resting = false, money = 5, zone = "Elwynn", place = "Goldshire", bind = "Goldshire", guild = "Early", worn = 901, level = 20,
               standing = 100, spell = 133, tabs = 1, open = false, skill = 40, x = .1, quests = 1 }
local now = 1000
function time() return now end
function GetTime() return now end
function UnitName() return "Ada", "Vale" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return game.level end
function UnitRace() return "Human", "Human", 1 end
function UnitXP() return game.xp end
function UnitXPMax() return 28000 end
function GetXPExhaustion() return game.rest end
function IsResting() return game.resting end
function GetMoney() return game.money end
function GetRealZoneText() return game.zone end
function GetSubZoneText() return game.place end
function GetBindLocation() return game.bind end
function GetGuildInfo() return game.guild end
function GetInventoryItemLink(_, slot) return slot == 1 and "|Hitem:" .. game.worn .. "::|h[Hat]|h" or nil end
function GetInventoryItemID(_, slot) return slot == 1 and game.worn or nil end
function GetAverageItemLevel() return 20, 20 end
Enum = { SpellBookSpellBank = { Player = 0 }, SpellBookItemType = { Spell = 1, FutureSpell = 2, Flyout = 4 }, PlayerInteractionType = { Banker = 8 } }
C_Container = { GetContainerNumSlots = function(bag) return (bag == 0 or (bag == -1 or bag == 5) and game.open) and 1 or 0 end,
                GetContainerItemInfo = function(bag) return { itemID = bag == 0 and game.worn or 7, stackCount = 1 } end,
                ContainerIDToInventoryID = function(bag) return 30 + bag end }
C_Reputation = { GetNumFactions = function() return 1 end,
                 GetFactionDataByIndex = function() return { factionID = 72, name = "Stormwind", currentStanding = game.standing } end }
C_SpellBook = { GetNumSpellBookSkillLines = function() return 2 end,
                GetSpellBookSkillLineInfo = function(tab) return { itemIndexOffset = tab - 1, numSpellBookItems = 1 } end,
                GetSpellBookItemInfo = function(i) return { spellID = i == 1 and 6603 or game.spell, itemType = 1 } end }
C_SkillInfo = { GetSkillLineInfoByID = function(id) return id == 95 and { rank = game.skill, maxRank = 100 } or nil end }
C_Map = { GetBestMapForUnit = function() return 1429 end, GetPlayerMapPosition = function() return { x = game.x, y = .5 } end }
C_QuestLog = { GetNumQuestLogEntries = function() return game.quests end, GetInfo = function(i) return { questID = 70 + i } end, IsComplete = function() return false end }

local ns = {}
for _, name in ipairs({ "LegacyIDs", "ForeverAltStatus", "Status", "Walks" }) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
send("PLAYER_LOGIN")
send("PLAYER_ENTERING_WORLD", true, false)
later()
local ada = ForeverAltStatusDB.chars["Ada Vale"]
local s = ada.status

local function changes(event, field, new, read, ...)
    local old = game[field]
    assert(read() ~= new, event .. ": the test starts with the new value")
    game[field] = new
    send(event, ...)
    later()
    assert(read() == new, event .. " leaves " .. field .. " at " .. tostring(read()) .. ", and it was " .. tostring(old))
end
changes("PLAYER_XP_UPDATE", "xp", 250, function() return s.xp end, "player")
changes("UPDATE_EXHAUSTION", "rest", 900, function() return s.rest end)
changes("PLAYER_UPDATE_RESTING", "resting", true, function() return s.resting end)
changes("PLAYER_LEVEL_UP", "xp", 3, function() return s.xp end, 21)
changes("PLAYER_MONEY", "money", 777, function() return s.money end)
changes("ZONE_CHANGED", "place", "Mirror Lake", function() return s.subzone end)
changes("ZONE_CHANGED_INDOORS", "place", "Lion's Pride Inn", function() return s.subzone end)
changes("ZONE_CHANGED_NEW_AREA", "zone", "Westfall", function() return s.zone end)
changes("HEARTHSTONE_BOUND", "bind", "Sentinel Hill", function() return s.bind end)
changes("PLAYER_GUILD_UPDATE", "guild", "The Late Shift", function() return s.guild end)
changes("PLAYER_EQUIPMENT_CHANGED", "worn", 902, function() return tonumber(s.gear[1]:match("item:(%d+)")) end, 1, false)
changes("PLAYER_AVG_ITEM_LEVEL_UPDATE", "worn", 903, function() return tonumber(s.gear[1]:match("item:(%d+)")) end)
changes("UPDATE_FACTION", "standing", 350, function() return s.reps[72] end)
changes("SPELLS_CHANGED", "spell", 116, function() return tonumber(s.spells:match("^%d+")) end)
changes("SKILL_LINES_CHANGED", "skill", 41, function() return ada.skills[95].rank end)
changes("QUEST_LOG_UPDATE", "quests", 2, function() return ada.quests[72] and 2 or 1 end)
for i, event in ipairs({ "ZONE_CHANGED", "ZONE_CHANGED_INDOORS", "ZONE_CHANGED_NEW_AREA", "PLAYER_CAMPING", "PLAYER_LOGOUT" }) do
    changes(event, "x", .1 + i / 10, function() return ada.pos.x end)
end
-- A bag put on or taken off. The game names no bag for that, so all of them are read.
game.worn = 904
send("BAG_CONTAINER_UPDATE")
later()
assert(s.bags[0].slots == "904:1", s.bags[0].slots)
-- An older client's bank, which has its own two events.
game.open = true
send("BANKFRAME_OPENED")
assert(s.bank and s.bank[1].slots == "7:1" and s.bank[2].slots == "7:1")
send("BANKFRAME_CLOSED")
s.bank = nil
send("BAG_UPDATE", -1)
send("BAG_UPDATE_DELAYED")
assert(not s.bank, "the bank is closed")
-- And Forever's own, which can get another tab while it is open.
send("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 8)
assert(s.bank)
s.bank = nil
send("BANK_TABS_CHANGED")
assert(s.bank, "a new tab is read at once")
send("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 8)
s.bank = nil
send("BAG_UPDATE_DELAYED")
assert(not s.bank, "the bank is closed")
-- The mailbox says how many letters there are only while it is open.
function GetInboxNumItems() return 0 end
send("MAIL_SHOW")
send("MAIL_INBOX_UPDATE")
assert(s.mail and s.mailAt == now)
s.mail = nil
send("MAIL_CLOSED")
send("MAIL_INBOX_UPDATE")
assert(not s.mail, "the mailbox is closed")
print("Every event that changes a character is heard, and the new value is what is saved")

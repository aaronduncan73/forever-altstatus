-- Offline Lua 5.1 test of what the companion addon records of a whole character. Run from the repository root.
local frames, timers, hooks = {}, {}, {}
function CreateFrame()
    local frame = { events = {} }
    function frame:RegisterEvent(name) self.events[name] = true end
    function frame:SetScript(_, handler) self.handler = handler end
    frames[#frames + 1] = frame
    return frame
end
local function send(event, ...)
    for _, frame in ipairs(frames) do if frame.events[event] then frame.handler(frame, event, ...) end end
end
local function later()                      -- everything that waits for a moment
    local due = timers
    timers = {}
    for _, fn in ipairs(due) do fn() end
end
C_Timer = { After = function(_, fn) timers[#timers + 1] = fn end }
function hooksecurefunc(name, fn) hooks[name] = fn end
SlashCmdList = {}
local said = {}
function print(text) said[#said + 1] = text end
local HIDDEN = {}
function issecretvalue(value) return value == HIDDEN end

-- The character, as the game tells it.
local now, who, gone = 1000, { "Ada", "Vale" }, false
function time() return now end
function UnitName() return who[1], who[2] end
function UnitClass() return "Magierin", "MAGE" end
function UnitLevel() return 26 end
function UnitRace() return "Mensch", "Human", 1 end
function UnitSex() return 3 end
function UnitGUID() return "Player-1-0000000A" end
function UnitFactionGroup() return "Alliance" end
function GetBindLocation() return "Goldhain" end
local guild
function GetGuildInfo() return guild end
local xp = 1200
function UnitXP() return gone and 0 or xp end
function UnitXPMax() return gone and 0 or 28000 end
function GetMaxPlayerLevel() return 60 end
function GetXPExhaustion() return not gone and 9000 or nil end
function IsResting() return not gone end
local zone, part = "Dämmerwald", "Dunkelhain"
function GetRealZoneText() return zone end
function GetSubZoneText() return part end
local money = 65286
function GetMoney() return gone and 0 or money end

local HOOD = "|cnIQ2:|Hitem:900002::::::::26:1489::::::|h[Damp Pantry Hood]|h|r"
local STAFF = "|cnIQ2:|Hitem:900006:241:::::::26:1489::::::|h[Knotted Pine Staff]|h|r"
local links, worn = { [1] = HOOD }, { [1] = 900002, [16] = 900006, [31] = 900050 }
function GetInventoryItemLink(_, slot) return not gone and links[slot] or nil end
function GetInventoryItemID(_, slot) return not gone and worn[slot] or nil end
function GetAverageItemLevel() return gone and 0 or 21.456, gone and 0 or 19.5 end

local NAMES = { [2589] = "Linen Cloth", [6948] = "Hearthstone", [900006] = "Knotted Pine Staff", [900050] = "Red Sack",
                [900051] = "Big Red Sack", [118] = "Minor Healing Potion" }
C_Item = { GetItemNameByID = function(id) return NAMES[id] end, GetItemQualityByID = function() return 1 end }
Enum = { BagIndex = { Backpack = 0, Bag_1 = 1, Bag_2 = 2, Bag_3 = 3, Bag_4 = 4, ReagentBag = 5, Keyring = -2, Characterbanktab = -5,
                      CharacterBankTab_1 = 6, CharacterBankTab_2 = 7, CharacterBankTab_3 = 8 },
         PlayerInteractionType = { Banker = 8 }, SpellBookSpellBank = { Player = 0 },
         SpellBookItemType = { None = 0, Spell = 1, FutureSpell = 2, PetAction = 3, Flyout = 4 } }
local sizes = { [0] = 4, [1] = 2, [6] = 3, [8] = 2 }
local inside = {
    [0] = { { itemID = 6948, stackCount = 1, isBound = true, quality = 1, hyperlink = "|Hitem:6948::::::::26:1489::11::::|h[Ruhestein]|h" },
            [3] = { itemID = 2589, stackCount = 14, isBound = false, quality = 1, hyperlink = "|Hitem:2589::::::::26::::::|h[x]|h" } },
    [1] = { [2] = { itemID = 900006, stackCount = 1, isBound = HIDDEN, quality = 2, hyperlink = STAFF } },
    [6] = { [2] = { itemID = 2589, stackCount = 20, quality = 1 } }, [8] = { { itemID = 118, stackCount = 5, quality = 1 } } }
local open = false
C_Container = {
    GetContainerNumSlots = function(bag) return (gone or bag > 5 and not open) and 0 or sizes[bag] or 0 end,
    GetContainerItemInfo = function(bag, slot) return inside[bag] and inside[bag][slot] end,
    GetContainerItemID = function(bag, slot) return bag == -5 and slot == 3 and 900051 or nil end,
    ContainerIDToInventoryID = function(bag) return 30 + bag end }

local letters = {
    { nil, nil, "Bram Stone", "For the road", 500, 0, 27.12345, 1, false, nil },
    { nil, nil, "Auction House", "Sold: Linen", 0, 0, 2.5, nil, true, true } }
function GetInboxNumItems() return #letters end
function GetInboxHeaderInfo(i) return unpack(letters[i], 1, 10) end
function GetInboxItem(i, n) if i == 1 and n == 2 then return "Minor Healing Potion", 118, 0, 3, 1 end end
function GetSendMailMoney() return 70 end
function GetSendMailItem(n) if n == 1 then return "Linen Cloth", 2589, 0, 12, 1 end end
function SendMail() end

local folded = false
local FACTIONS = { { factionID = 469, name = "Alliance", isHeader = true, isHeaderWithRep = false, currentStanding = 0 },
                   { factionID = 72, name = "Stormwind", isChild = false, currentStanding = 7300 },
                   { factionID = 169, name = "Steamwheedle Cartel", isHeader = true, currentStanding = 0 },
                   { factionID = 21, name = "Booty Bay", currentStanding = 550 } }
C_Reputation = { GetNumFactions = function() return folded and 3 or 4 end,
                 GetFactionDataByIndex = function(i) return FACTIONS[i] end,
                 GetFactionDataByID = function(id) return id == 21 and { factionID = 21, name = "Booty Bay", currentStanding = 600 } or nil end }

local pages = { { name = "General", itemIndexOffset = 0, numSpellBookItems = 1 } }
local SPELLS = { { spellID = 6603, itemType = 1 }, { spellID = 133, itemType = 1 }, { spellID = 116, itemType = 1 },
                 { spellID = 2120, itemType = 2 }, { actionID = 9, itemType = 4 } }
C_SpellBook = { GetNumSpellBookSkillLines = function() return #pages end,
                GetSpellBookSkillLineInfo = function(tab) return pages[tab] end,
                GetSpellBookItemInfo = function(i) return SPELLS[i] end }
function GetFlyoutInfo(id) return "Portal", "", id == 9 and 2 or 0, true end
function GetFlyoutSlotInfo(_, n) return 10058 + n, 0, n == 1 end

local ns = {}
for _, name in ipairs({ "LegacyIDs", "ForeverAltStatus", "Status", "Walks" }) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
local function saved(name) return ForeverAltStatusDB.chars[name or "Ada Vale"].status end
local function same(a, b) assert(a == b, tostring(a) .. " isn't " .. tostring(b)) end

-- At once what is always there, and a moment later the rest. The staff's link isn't there yet.
send("PLAYER_ENTERING_WORLD")
local ada = saved()
same(ada.race, 1) same(ada.sex, 3) same(ada.side, 1) same(ada.guid, "Player-1-0000000A") same(ada.bind, "Goldhain")
same(ada.xp, 1200) same(ada.xpMax, 28000) same(ada.rest, 9000) same(ada.resting, true) same(ada.money, 65286)
same(ada.zone, "Dämmerwald") same(ada.subzone, "Dunkelhain") same(ada.at, 1000)
assert(not ada.bags and not ada.gear and not ada.guild)
guild = "The Late Shift"
later()
same(ada.guild, "The Late Shift")
same(ada.gear[1], HOOD) assert(not ada.gear[16])
same(ada.ilvl, 19.5) same(ada.ilvlAll, 21.46)
links[16] = STAFF
later()
same(ada.gear[16], STAFF)

-- Bags slot by slot, with a link only where the ID doesn't say it all. A hidden answer is no answer.
same(ada.bags[0].slots, "6948:1:1,,2589:14,") assert(not ada.bags[0].links and not ada.bags[0].item)
same(ada.bags[1].slots, ",900006:1") same(ada.bags[1].links[2], STAFF) same(ada.bags[1].item, 900050)
assert(not ada.bags[2] and not ada.bags[6])
same(ForeverAltStatusDB.items[2589], "1:Linen Cloth") same(ForeverAltStatusDB.items[900050], "1:Red Sack")

-- Only a bag that changed is read again, soon after it did.
inside[0][3].stackCount, inside[1][2] = 15, nil
send("BAG_UPDATE", 0)
send("BAG_UPDATE_DELAYED")
same(ada.bags[0].slots, "6948:1:1,,2589:14,")
later()
same(ada.bags[0].slots, "6948:1:1,,2589:15,") same(ada.bags[1].slots, ",900006:1")

-- The bank is only read while it is open. Its second tab was never bought, and the third has a bag in it.
send("BAG_UPDATE", 6)
send("BAG_UPDATE_DELAYED")
later()
assert(not ada.bank)
open, now = true, 1010
send("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 8)
same(ada.bank[1].slots, ",2589:20,") assert(not ada.bank[2] and not ada.bank[1].item)
same(ada.bank[3].slots, "118:5,") same(ada.bank[3].item, 900051) same(ada.bankAt, 1010)
inside[6][2] = nil
send("BAG_UPDATE", 6)
send("BAG_UPDATE_DELAYED")
open = false
send("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 8)
later()
same(ada.bank[1].slots, ",,") same(ada.bank[3].slots, "118:5,")

-- Where a mailbox stands. From another side it is still the same one, and nothing is noted without a position or in an instance.
local spot, indoors, side = { x = .5, y = .5 }, false, "Alliance"
function UnitFactionGroup() return side end
function IsInInstance() return indoors end
C_Map = { GetBestMapForUnit = function() return 1453 end, GetPlayerMapPosition = function() return spot end,
          GetMapWorldSize = function() return 1000, 500 end }
local function mailbox(x, y)
    spot = x and { x = x, y = y }
    send("MAIL_SHOW")
    send("MAIL_CLOSED")
    return ForeverAltStatusDB.mailboxes or {}
end
same(#mailbox(), 0)
indoors = true
same(#mailbox(.5, .5), 0)
indoors = false
local boxes = mailbox(.5, .5)
same(#boxes, 1) same(boxes[1].map, 1453) same(boxes[1].x, .5) same(boxes[1].side, 1) same(boxes[1].at, 1010)
same(#mailbox(.53, .5), 2)                  -- 30 yards along
now = 1015
same(#mailbox(.5, .53), 2)                  -- 15 yards from the first
same(boxes[2].y, .5) same(boxes[2].at, 1015) same(boxes[1].x, .53)
side = "Horde"
mailbox(.5, .5)
same(boxes[2].side, 3) same(boxes[1].side, 1)
side, now = "Alliance", 1010
ns.Status.BOXES = 2
same(#mailbox(.9, .9), 2) same(boxes[1].x, .5) same(boxes[2].x, .9)
ns.Status.BOXES = 300

-- Mail, and a letter to another character of this account once the game has taken it.
send("MAIL_INBOX_UPDATE")
assert(not ada.mail, "the mailbox isn't open")
send("MAIL_SHOW")
send("MAIL_INBOX_UPDATE")
same(#ada.mail, 2) same(ada.mailAt, 1010)
same(ada.mail[1].from, "Bram Stone") same(ada.mail[1].money, 500) same(ada.mail[1].left, 27.123) same(ada.mail[1].items, "118:3")
assert(not ada.mail[1].back and not ada.mail[2].items and not ada.mail[2].money)
same(ada.mail[2].back, true)
who = { "Bram", "Stone" }
send("PLAYER_ENTERING_WORLD")
now = 1020
hooks.SendMail("ada vale", "Cloth")
send("MAIL_FAILED")
send("MAIL_SEND_SUCCESS")
same(#ada.mail, 2)
hooks.SendMail("ada vale", "Cloth")
same(#ada.mail, 2)
send("MAIL_SEND_SUCCESS")
same(#ada.mail, 3) same(ada.mail[3].from, "Bram Stone") same(ada.mail[3].items, "2589:12") same(ada.mail[3].money, 70)
same(ada.mail[3].left, 30) same(ada.mail[3].at, 1020) same(ada.mailAt, 1010)
hooks.SendMail("Somebody Else", "Cloth")
send("MAIL_SEND_SUCCESS")
who = { "Ada", "Vale" }

-- A faction under a folded heading is asked for by its ID. Which heading it is under stays known.
same(ada.reps[72], 7300) same(ada.reps[21], 550) assert(not ada.reps[469] and not ada.reps[169])
same(ForeverAltStatusDB.factions[72].under, 469) same(ForeverAltStatusDB.factions[21].under, 169)
folded = true
send("UPDATE_FACTION")
later()
same(ada.reps[21], 600) same(ForeverAltStatusDB.factions[21].under, 169)

-- The spell book is whole once the class has its own page. What can only be learned later isn't in it.
assert(not ada.spells, "only the page for everybody")
pages[2] = { name = "Fire", itemIndexOffset = 1, numSpellBookItems = 4 }
send("SPELLS_CHANGED")
later()
same(ada.spells, "116,133,6603,10059")

-- On the way out, what changed a moment ago is still read, and nothing after that: the game says 0 to everything.
inside[0][3].stackCount = 16
send("BAG_UPDATE", 0)
send("PLAYER_LEAVING_WORLD")
same(ada.bags[0].slots, "6948:1:1,,2589:16,")
gone, now, zone = true, 1100, ""
for _, event in ipairs({ "PLAYER_XP_UPDATE", "PLAYER_UPDATE_RESTING", "PLAYER_MONEY", "PLAYER_EQUIPMENT_CHANGED", "ZONE_CHANGED",
                         "BAG_UPDATE_DELAYED", "UPDATE_FACTION", "PLAYER_GUILD_UPDATE" }) do send(event) end
later()
send("PLAYER_LOGOUT")
same(ada.at, 1100) same(ada.xp, 1200) same(ada.resting, true) same(ada.money, 65286) same(ada.gear[1], HOOD)
same(ada.zone, "Dämmerwald") same(ada.ilvl, 19.5) same(ada.guild, "The Late Shift")

-- Back again: what came as 0 too early doesn't count either. Taking everything off does, after a few looks.
send("PLAYER_ENTERING_WORLD")
same(ada.xp, 1200) same(ada.xpMax, 28000)
gone, links, worn = false, {}, {}
for _ = 1, 7 do later() end
assert(next(ada.gear) == nil)

-- What it says of itself.
said = {}
SlashCmdList.FOREVERALTSTATUS("status")
assert(said[1]:find("2 stacks in the bags, the bank, 3 letters, 2 factions, 4 spells, 2 mailboxes. It is saved when you log out.", 1, true), said[1])
C_Container.GetContainerItemInfo = function() error("gone from this client") end
C_Container.GetContainerNumSlots = nil
UnitName = function() return nil end
said = {}
SlashCmdList.FOREVERALTSTATUS("status")
assert(said[1]:find("doesn't say who is playing", 1, true), said[1])
io.write("A whole character: at login, while playing, at the bank, the mailbox and logout passed\n")

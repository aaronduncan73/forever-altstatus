-- Everything the window shows of a character, so that no other addon is needed for it: level, experience, rest, gold,
-- place, gear, bags, bank, mail, standing with each faction and the spells they know.
--
-- Read when the game says that something changed, and saved as ForeverAltStatusDB.chars["First Last"].status = {
--     at = time() of the newest reading, and at logout the moment of that,
--     race = its ID, sex (2 male, 3 female), side (1 Alliance, 2 Horde), guid, guild, bind,
--     xp, xpMax, rest, resting, money (copper), zone, subzone,
--     ilvl = item level of what they wear, ilvlAll = with what is in the bags,
--     gear = { [equipment slot] = link },
--     bags = { [0 the backpack, 1-4, 5 the reagent bag, 6 the keyring] = {
--         item = the bag's own ID,
--         slots = "itemID:count" for each slot, a comma between two, nothing for an empty one, ":1" more if soulbound,
--         links = { [slot] = link } where the ID doesn't say it all: enchanted, or with a random bonus } },
--     bank = { [tab] = the same }, bankAt = when the bank was last open,
--     mail = { { from, subject, money, left = days left at `at`, back = true once it was returned, items = "itemID:count,...",
--                at }, ... }, mailAt = when the mailbox was last open,
--     reps = { [factionID] = standing }, spells = "spellID,...",
-- }. For everybody together: ForeverAltStatusDB.items = { [itemID] = "quality:name" } and
-- ForeverAltStatusDB.factions = { [factionID] = { name = ..., under = the ID of its heading } }.
-- Every mailbox that was opened, the latest last: ForeverAltStatusDB.mailboxes = { { map = UiMapID, x, y = where the character
-- stood, side = 1 Alliance, 2 Horde, 3 both have used it, at }, ... }.
local _, shared = ...
local pcall = shared.Try or pcall
local Num, Str, Safe, DB, Me, Soon = shared.Num, shared.Str, shared.Safe, shared.DB, shared.Me, shared.Soon
local MapXY = shared.MapXY
local secret = issecretvalue or function() return false end

local Status = { changed = {}, tries = 0, LETTER = 30, BOXES = 300, BESIDE = 20 }
shared.Status = Status

local function True(value) return not secret(value) and value and true or nil end

local function Shared(name)
    local db = DB()
    if type(db[name]) ~= "table" then db[name] = {} end
    return db[name]
end

-- The record of whoever is playing. On the way out the game already answers 0 to most questions, so nothing is
-- read any more by then.
local function Mine()
    local c = not Status.leaving and Me()
    if not c then return nil end
    if type(c.status) ~= "table" then c.status = {} end
    c.status.at = c.seen
    return c.status
end

---------------------------------------------------------------------------
-- The character
---------------------------------------------------------------------------
function Status.Who()
    local s = Mine()
    if not s then return end
    local ok, _, _, race = pcall(UnitRace, "player")
    s.race = ok and Num(race) or s.race
    s.sex = Num(Safe(UnitSex, "player")) or s.sex
    s.guid = Str(Safe(UnitGUID, "player")) or s.guid
    local faction = Safe(UnitFactionGroup, "player")
    s.side = faction == "Alliance" and 1 or faction == "Horde" and 2 or s.side
    s.bind = Str(Safe(GetBindLocation)) or s.bind
end

-- Right after login the game says that nobody has a guild, so this one is only asked later.
function Status.Guild()
    local s = Mine()
    if s then s.guild = Str(Safe(GetGuildInfo, "player")) end
end

function Status.Level()
    local s = Mine()
    local xp, most = Num(Safe(UnitXP, "player")), Num(Safe(UnitXPMax, "player"))
    if not (s and xp and most) then return end
    -- 0 is what the game says too early or too late, unless there is nothing left to earn.
    local top = (Me().level or 0) >= (Num(Safe(GetMaxPlayerLevel)) or 60)
    if most > 0 or top then
        s.xp, s.xpMax = xp, most
        s.rest, s.resting = Num(Safe(GetXPExhaustion)) or 0, True(Safe(IsResting))
    end
end

function Status.Place()
    local s, zone = Mine(), Str(Safe(GetRealZoneText))
    if s and zone then s.zone, s.subzone = zone, Str(Safe(GetSubZoneText)) end
end

function Status.Money()
    local s, money = Mine(), Num(Safe(GetMoney))
    if s and money then s.money = money end
end

---------------------------------------------------------------------------
-- What they wear and carry
---------------------------------------------------------------------------
-- Just after login the game can know which item is worn before it has the link, or say that nothing is worn at all.
-- Then the old link stays, and it is asked again a few times.
function Status.Gear()
    local s = Mine()
    if not s then return end
    local old, gear, waiting = type(s.gear) == "table" and s.gear or {}, {}, false
    for slot = 1, 19 do
        gear[slot] = Str(Safe(GetInventoryItemLink, "player", slot))
        if not gear[slot] and Num(Safe(GetInventoryItemID, "player", slot)) then
            gear[slot], waiting = old[slot], true
        end
    end
    if next(gear) == nil and next(old) then waiting = true end
    Status.tries = waiting and Status.tries + 1 or 0
    if waiting and Status.tries < 6 then
        if next(gear) == nil then gear = old end
        Soon("status.gear", Status.Gear, 2)
    end
    s.gear = gear
    local ok, all, worn = pcall(GetAverageItemLevel)
    all, worn = ok and Num(all), ok and Num(worn)
    if worn and worn > 0 then
        s.ilvl, s.ilvlAll = math.floor(worn * 100 + 0.5) / 100, all and math.floor(all * 100 + 0.5) / 100 or nil
    end
end

-- The name everybody's record of an item shares.
local function Name(id, quality)
    local name = C_Item and Str(Safe(C_Item.GetItemNameByID, id))
    quality = Num(quality) or C_Item and Num(Safe(C_Item.GetItemQualityByID, id))
    if name then Shared("items")[id] = (quality or 1) .. ":" .. name end
end

-- Whether a link says more than the item's ID: an enchantment, a random ending or a bonus.
local function Special(link)
    local n = 0
    for part in ((link:match("item:([%-%d:]+)") or "") .. ":"):gmatch("([^:]*):") do
        n = n + 1
        if (n == 2 or n == 7 or n == 13) and part ~= "" and part ~= "0" then return true end
    end
    return false
end

-- One bag as it is saved, or nil without a bag there.
local function Bag(id, own)
    local size = Num(Safe(C_Container.GetContainerNumSlots, id)) or 0
    if size <= 0 then return nil end
    local slots, links = {}, nil
    for i = 1, size do
        local info = Safe(C_Container.GetContainerItemInfo, id, i)
        local item = type(info) == "table" and Num(info.itemID)
        slots[i] = ""
        if item then
            slots[i] = item .. ":" .. (Num(info.stackCount) or 1) .. (True(info.isBound) and ":1" or "")
            Name(item, info.quality)
            local link = Str(info.hyperlink)
            if link and Special(link) then
                links = links or {}
                links[i] = link
            end
        end
    end
    return { item = own, slots = table.concat(slots, ","), links = links }
end

local Index = Enum and Enum.BagIndex or {}
local BAGS = { [0] = Index.Backpack or 0, [1] = Index.Bag_1 or 1, [2] = Index.Bag_2 or 2, [3] = Index.Bag_3 or 3,
               [4] = Index.Bag_4 or 4, [5] = Index.ReagentBag, [6] = Index.Keyring }
-- Forever's bank has tabs. The first is the bank itself, and each other one is a bag somebody put in.
local BANK = {}
for n = 1, 9 do BANK[n] = Index["CharacterBankTab_" .. n] end
if not BANK[1] then
    BANK[1] = Index.Bank or -1
    for n = 1, 7 do BANK[n + 1] = Index["BankBag_" .. n] or n + 4 end
end

local function Worn(bag)
    local slot = Num(Safe(C_Container.ContainerIDToInventoryID, bag))
    local item = slot and Num(Safe(GetInventoryItemID, "player", slot))
    if item then Name(item) end
    return item
end

-- Only the bags that changed, unless Status.every asks for all of them.
function Status.Bags()
    local s = not shared.Off("items") and Mine()
    if not s or (Num(Safe(C_Container.GetContainerNumSlots, BAGS[0])) or 0) <= 0 then return end
    local every = Status.every or type(s.bags) ~= "table"
    if every then s.bags = {} end
    for n = 0, 6 do
        local id = BAGS[n]
        if id and (every or Status.changed[id]) then
            s.bags[n] = Bag(id, n >= 1 and n <= 5 and Worn(id) or nil)
            Status.changed[id] = nil
        end
    end
    Status.every = nil
end

local function InBank(n, id)
    if n == 1 then return nil end
    if not Index.Characterbanktab then return Worn(id) end
    local item = Num(Safe(C_Container.GetContainerItemID, Index.Characterbanktab, n))
    if item then Name(item) end
    return item
end

-- Only while it is open: the rest of the time the game says that it is empty. `every`: all the tabs, and not only
-- those that changed.
function Status.Bank(every)
    local s = Status.banking and not shared.Off("items") and Mine()
    if not s or (Num(Safe(C_Container.GetContainerNumSlots, BANK[1])) or 0) <= 0 then return end
    every = every or type(s.bank) ~= "table"
    if every then s.bank = {} end
    for n, id in pairs(BANK) do
        if every or Status.changed[id] then
            s.bank[n] = Bag(id, InBank(n, id))
            Status.changed[id] = nil
        end
    end
    s.bankAt = time()
end

---------------------------------------------------------------------------
-- Mail
---------------------------------------------------------------------------
-- What `ask` answers for each attachment of a letter, as it is saved.
local function Attached(ask, most, ...)
    local items = {}
    for n = 1, most do
        local at = { ... }
        at[#at + 1] = n
        local ok, _, id, _, count, quality = pcall(ask, unpack(at))
        id = ok and Num(id)
        if id then
            items[#items + 1] = id .. ":" .. (Num(count) or 1)
            Name(id, quality)
        end
    end
    return #items > 0 and table.concat(items, ",") or nil
end

function Status.Mail()
    local s, count = Status.mailing and not shared.Off("items") and Mine(), Num(Safe(GetInboxNumItems))
    if not (s and count) then return end
    local letters = {}
    for i = 1, count do
        local ok, _, _, from, subject, money, _, left, has, _, back = pcall(GetInboxHeaderInfo, i)
        left, money, has = ok and Num(left), ok and Num(money), ok and Num(has)
        if left then
            letters[#letters + 1] = { from = Str(from), subject = Str(subject), money = money and money > 0 and money or nil,
                                      left = math.floor(left * 1000 + 0.5) / 1000, back = True(back), at = time(),
                                      items = has and has > 0 and Attached(GetInboxItem, ATTACHMENTS_MAX_RECEIVE or 16, i) or nil }
        end
    end
    s.mail, s.mailAt = letters, time()
end

-- A letter to another of your characters is in their mailbox from the moment the game has taken it.
function Status.Post(to, subject)
    Status.letter = nil
    if shared.Off("items") then return end
    to = Str(to) and to:lower():gsub("%-.*$", "")
    for name, c in pairs(DB().chars) do
        if to and name:lower() == to and type(c.status) == "table" then
            local money = Num(Safe(GetSendMailMoney))
            Status.letter = { to = c.status, subject = Str(subject), money = money and money > 0 and money or nil,
                              items = Attached(GetSendMailItem, ATTACHMENTS_MAX_SEND or 12) }
        end
    end
end

function Status.Posted()
    local letter = Status.letter
    Status.letter = nil
    if not letter then return end
    local theirs = letter.to
    if type(theirs.mail) ~= "table" then theirs.mail = {} end
    local ok, first, last = pcall(UnitName, "player")
    first, last = ok and Str(first), ok and Str(last)
    theirs.mail[#theirs.mail + 1] = { from = last and first .. " " .. last or first, subject = letter.subject,
                                      money = letter.money, items = letter.items, left = Status.LETTER, at = time() }
end

---------------------------------------------------------------------------
-- Reputations and spells
---------------------------------------------------------------------------
-- A faction under a heading that is folded isn't listed, so whoever was met before is asked for by ID. The list's order
-- says which heading a faction is under.
function Status.Reputations()
    local api, s = C_Reputation, Mine()
    local count = api and Num(Safe(api.GetNumFactions))
    if not (s and count and count > 0) then return end
    local names, reps, top, sub = Shared("factions"), {}, nil, nil
    for i = 1, count do
        local f = Safe(api.GetFactionDataByIndex, i)
        local id, name = type(f) == "table" and Num(f.factionID), type(f) == "table" and Str(f.name)
        if id and name then
            local under = True(f.isChild) and sub or top
            if name == FACTION_INACTIVE then
                under, top, sub = nil, nil, nil
            elseif True(f.isHeader) and True(f.isChild) and top then
                under, sub = top, id
            elseif True(f.isHeader) then
                under, top, sub = nil, id, nil
            end
            if not True(f.isHeader) or True(f.isHeaderWithRep) then reps[id] = Num(f.currentStanding) end
            names[id] = { name = name, under = under or (names[id] and names[id].under) }
        end
    end
    for id, before in pairs(type(s.reps) == "table" and s.reps or {}) do
        if reps[id] == nil then
            local f = Safe(api.GetFactionDataByID, id)
            reps[id] = type(f) == "table" and Num(f.currentStanding) or before
        end
    end
    s.reps = reps
end

-- A mage's portals can share one button.
local function Folded(id, known)
    local ok, _, _, size, there = pcall(GetFlyoutInfo, id)
    for n = 1, ok and True(there) and Num(size) or 0 do
        local fine, spell, _, learned = pcall(GetFlyoutSlotInfo, id, n)
        if fine and Num(spell) and True(learned) then known[#known + 1] = spell end
    end
end

-- The page for everybody is there before the class's own ones are: it alone isn't a whole book yet.
function Status.Spells()
    local s, book = Mine(), C_SpellBook
    if not (s and book and Enum and Enum.SpellBookSpellBank and Enum.SpellBookItemType) then return end
    local kinds, known, pages = Enum.SpellBookItemType, {}, 0
    for tab = 1, Num(Safe(book.GetNumSpellBookSkillLines)) or 0 do
        local page = Safe(book.GetSpellBookSkillLineInfo, tab)
        local from = type(page) == "table" and Num(page.itemIndexOffset)
        local size = type(page) == "table" and Num(page.numSpellBookItems)
        if from and size and size > 0 then pages = pages + 1 end
        for i = (from or 0) + 1, (from or 0) + (size or 0) do
            local spell = Safe(book.GetSpellBookItemInfo, i, Enum.SpellBookSpellBank.Player)
            spell = type(spell) == "table" and spell or {}
            local id, kind = Num(spell.spellID), Num(spell.itemType)
            if kind and kind == kinds.Flyout then Folded(Num(spell.actionID) or id, known)
            elseif id and kind ~= kinds.FutureSpell then known[#known + 1] = id end
        end
    end
    if pages > 1 and #known > 0 then
        table.sort(known)
        s.spells = table.concat(known, ",")
    end
end

-- A mailbox was opened. Within BESIDE yards of one that is known it is the same one, seen from another side: that keeps its place.
function Status.Box()
    if not C_Map or shared.Off("boxes") or Safe(IsInInstance) then return end
    local id = Num(Safe(C_Map.GetBestMapForUnit, "player"))
    local x, y = MapXY(id)
    if not x then return end
    local faction = Safe(UnitFactionGroup, "player")
    local side = faction == "Alliance" and 1 or faction == "Horde" and 2
    if not side then return end
    local rows, width, height = Shared("mailboxes"), shared.Walk.Size(id)
    local box = { map = id, x = x, y = y, side = side }
    for i, row in ipairs(rows) do
        if row.map == id and ((row.x - x) * width) ^ 2 + ((row.y - y) * height) ^ 2 <= Status.BESIDE ^ 2 then
            box = table.remove(rows, i)
            if box.side ~= side then box.side = 3 end
            break
        end
    end
    box.at = time()
    rows[#rows + 1] = box
    while #rows > Status.BOXES do table.remove(rows, 1) end
end

---------------------------------------------------------------------------
-- When to read, and /fas status
---------------------------------------------------------------------------
local PARTS = { "Who", "Guild", "Level", "Place", "Money", "Gear", "Bags", "Bank", "Mail", "Reputations", "Spells" }

local function Later(part, delay)
    Soon("status." .. part, function() pcall(Status[part]) end, delay)
end

local function Bank(open)
    if open and not Status.banking then
        Status.banking = true
        Status.Bank(true)
    elseif not open then
        Status.banking = nil
    end
end

local function Counted(text)
    local n = 0
    for _ in (text or ""):gmatch("%d+:%d+") do n = n + 1 end
    return n
end

-- Reads it all now, and says what there is of this character, or what went wrong.
function Status.Report()
    local wrong = 0
    Status.every = true
    for _, part in ipairs(PARTS) do
        local ok, problem = pcall(Status[part])
        if not ok then
            wrong = wrong + 1
            shared.Print(part .. " couldn't be read: " .. tostring(problem))
        end
    end
    local s = Mine()
    if not s then return shared.Print("The game doesn't say who is playing yet.") end
    local worn, inside, letters, factions = 0, 0, s.mail and #s.mail, 0
    for _ in pairs(s.gear or {}) do worn = worn + 1 end
    for _, bag in pairs(s.bags or {}) do inside = inside + Counted(bag.slots) end
    for _ in pairs(s.reps or {}) do factions = factions + 1 end
    shared.Print(string.format("Recorded: %d items worn, %d stacks in the bags, %s, %s, %d factions, %d spells, %d mailboxes.%s", worn, inside,
        s.bank and "the bank" or "no bank yet (open it once)",
        letters and letters .. " letters" or "no mailbox yet (open it once)", factions,
        select(2, (s.spells or ""):gsub("%d+", "")), #Shared("mailboxes"), wrong == 0 and " It is saved when you log out." or ""))
end

local Banker = Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType.Banker
local handlers = {
    PLAYER_ENTERING_WORLD = function()
        Status.leaving = nil
        for _, part in ipairs({ "Who", "Level", "Place", "Money" }) do pcall(Status[part]) end
        Status.every = true
        Later("Gear", 3)
        Later("Bags", 3)
        Later("Spells", 4)
        Later("Reputations", 5)
        Later("Guild", 6)
    end,
    -- What changed a moment ago is still there to be read. After this it isn't.
    PLAYER_LEAVING_WORLD = function()
        if next(Status.changed) or Status.every then pcall(Status.Bags) end
        Status.leaving, Status.banking, Status.mailing = true, nil, nil
    end,
    PLAYER_LOGOUT = function()
        local c = Me()
        if c and type(c.status) == "table" then c.status.at = c.seen end
    end,
    PLAYER_XP_UPDATE = Status.Level, UPDATE_EXHAUSTION = Status.Level, PLAYER_UPDATE_RESTING = Status.Level,
    PLAYER_LEVEL_UP = function() Later("Level", 1) end,
    PLAYER_MONEY = Status.Money,
    ZONE_CHANGED = Status.Place, ZONE_CHANGED_INDOORS = Status.Place, ZONE_CHANGED_NEW_AREA = Status.Place,
    HEARTHSTONE_BOUND = Status.Who, PLAYER_GUILD_UPDATE = function() Later("Guild", 1) end,
    PLAYER_EQUIPMENT_CHANGED = function() Later("Gear", 1) end,
    PLAYER_AVG_ITEM_LEVEL_UPDATE = function() Later("Gear", 1) end,
    BAG_UPDATE = function(bag)
        bag = Num(bag)
        if bag then Status.changed[bag] = true end
    end,
    BAG_UPDATE_DELAYED = function()
        Later("Bags", 1)
        if Status.banking then Status.Bank() end        -- it can be closed a moment later
    end,
    BAG_CONTAINER_UPDATE = function()
        Status.every = true
        Later("Bags", 1)
    end,
    BANKFRAME_OPENED = function() Bank(true) end,
    BANKFRAME_CLOSED = function() Bank(false) end,
    BANK_TABS_CHANGED = function() Status.Bank(true) end,
    PLAYER_INTERACTION_MANAGER_FRAME_SHOW = function(kind) if Banker and kind == Banker then Bank(true) end end,
    PLAYER_INTERACTION_MANAGER_FRAME_HIDE = function(kind) if Banker and kind == Banker then Bank(false) end end,
    MAIL_SHOW = function()
        Status.mailing = true
        Status.Box()
    end,
    MAIL_INBOX_UPDATE = Status.Mail,
    MAIL_CLOSED = function() Status.mailing = nil end,
    MAIL_SEND_SUCCESS = Status.Posted,
    MAIL_FAILED = function() Status.letter = nil end,
    UPDATE_FACTION = function() Later("Reputations", 10) end,
    SPELLS_CHANGED = function() Later("Spells", 3) end,
}
local frame = CreateFrame("Frame")
for event in pairs(handlers) do pcall(frame.RegisterEvent, frame, event) end
frame:SetScript("OnEvent", function(_, event, ...)
    if shared.Run then shared.Run(event, handlers[event], ...)
    else pcall(handlers[event], ...) end
end)
if hooksecurefunc and SendMail then
    pcall(hooksecurefunc, "SendMail", function(to, subject) pcall(Status.Post, to, subject) end)
end

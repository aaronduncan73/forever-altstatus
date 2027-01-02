-- Forever Alt Status: the companion addon for the Forever Alt Status window.
-- It shows your to-do list from there (/fas, see Todo.lua), and there is nothing to do for the rest. It notes, for each
-- character you log in with:
--   * everything the window shows of them: level, gold, gear, bags, bank, mail and more (see Status.lua)
--   * active raid names and reset times when instance information arrives
--   * outdoor quest starts, hand-ins and identifiable quest-object loot
--   * position at logout, zone changes and once a minute
--   * where the mailboxes stand that you open
--   * observed Legacy progress, profession highs and readable Legacy allocations
--   * how many talent points are in each tree, and how many Legacy points are left
--   * which quests in the log have their objectives done
--   * which flight points it knows (when you open a flight master's map)
--   * how long each whole flight takes, from take-off to landing (/fas flights off stops it)
--   * a walk, only while you record one (/fas walk start, see Walks.lua)
--   * weapon, armour and Defense skills (when you log in and when they change)
--   * professions and every learned recipe, with its reagents, colour and
--     what it makes (when you open a profession window)
--   * time played: whenever the game reports it (/played, or another addon
--     asking), and again when you log out, adding the time since then
-- and, for every character, what vendors charge (when you open a vendor;
-- the cheapest price seen wins) and what profession trainers teach (when
-- you open a profession trainer). It replaces the older VendorPrices addon.
--
-- Saved as ForeverAltStatusDB = {
--   v = 2, addon, game, errors (Storage.lua), chars[who].ledger (Ledger.lua),
--   legacy = { updated, who, achievements = { [id] = { name, points, done, date, criteria } }, explored },
--   vendor = { [itemID] = { name, price (copper per purchase), stack, vendor, zone, seen } },
--            (the cheapest quote below, kept here for older readers)
--   quotes = { [itemID] = { [vendor key] = { name, price, stack, vendor, zone, seen } } },
--            (each vendor's own last price; vendor key = NPC ID, else "name|zone")
--   categories = { [categoryID] = { name, order } },
--   trainers = { [profession] = { [recipe name] = { item, skill, cost, seen } } },
--   flights = { off, dropped = oldest rows let go when full, skipped = { [reason] = count },
--       rows = { { at = landing time(), from, to = node IDs, hops, via = { node IDs between },
--                  seconds in the air, side (1 Alliance, 2 Horde), flier = perk bought or nil when
--                  unknown, build, land = { map, x, y } }, ... } },   -- no character is named
--   walks = see Walks.lua,
--   items, factions = names for everybody's Status.lua records,
--   mailboxes = see Status.lua,
--   ticked, quiet, window = see Todo.lua,
--   off = see Options.lua,
--   chars = { ["First Last"] = {
--       class, level, seen, pos = { map, x, y, at, instance }, posOutside,
--       played = seconds played in all, playedLevel = at this level,
--       playedAt = when played was true (time()),
--       skills = { [skillLineID] = { rank, max } },
--       talents = { points in each of the three trees, from left to right }, legacyLeft = Legacy points to spend,
--       professions = { [name] = { rank, max, line } },
--       professionsAt = when professions was last read in full (time()),
--       quests = { [questID] = 1 objectives done, 0 not yet, -1 failed },
--       completed = sorted unique quest IDs, completedAt = last non-empty history scan,
--       questsAt = last complete log scan, questsPartial = last incomplete attempt, if any,
--       taxi = { [flight point name] = node ID, or true when the game gives none },
--       taxiAt = when a flight master's map was last read (time()),
--       status = see Status.lua,
--       recipes = { [profession] = { at = skill when read, seen,
--           list = { [recipeID] = { name, colour (0 orange .. 3 grey), category,
--                                   item, made, reagents = { { itemID, qty }, ... } } } } },
--   } },
-- }
--
-- /fas            your to-do list
-- /fas help       what can be typed
-- /fas options    choose what is recorded (Options.lua)
-- /fas quiet      say nothing about it at login, or do so again
-- /fas status     read this character now, and say what is recorded
-- /fas flights on | off   whether flights are timed
-- /fas walk start | pause | resume | stop | discard   record a walk
-- /fas 2678       what a vendor charges for one item ID

local _, shared = ...
local pcall = shared and shared.Try or pcall
local frame = CreateFrame("Frame")
local TS = C_TradeSkillUI
local secret = issecretvalue or function() return false end

local function Print(msg)
    print("|cff33ff99Forever Alt Status|r: " .. msg)
end

-- A plain number or string the game gave us, or nil.
local function Num(v)
    if secret(v) or type(v) ~= "number" then return nil end
    return v
end
local function Str(v)
    if secret(v) or type(v) ~= "string" or v == "" then return nil end
    return v
end

local function DB()
    ForeverAltStatusDB = ForeverAltStatusDB or {}
    local db = ForeverAltStatusDB
    db.v = db.v or 1
    db.vendor = db.vendor or {}
    db.quotes = db.quotes or {}
    db.categories = db.categories or {}
    db.trainers = db.trainers or {}
    db.chars = db.chars or {}
    if shared and shared.Upgrade then shared.Upgrade(db) end
    return db
end

-- Whether a part was switched off (Options.lua).
local function Off(part)
    local db = DB()
    if part == "flights" then return type(db.flights) == "table" and db.flights.off == true end
    return type(db.off) == "table" and db.off[part] == true
end

-- Who is playing. Forever names are "First Last"; UnitName gives the two parts separately.
local function Name()
    local first, last = UnitName("player")
    first, last = Str(first), Str(last)
    return first and last and first .. " " .. last or first
end

-- After a level-up the game can go on giving the old level until the next login, so the event's word counts.
local reached                -- the highest level gained since login

local function Level()
    local level = Num(UnitLevel("player"))
    return level and math.max(level, reached or 0)
end

local function Me()
    local key = Name()
    if not key then return nil end
    local db = DB()
    local c = db.chars[key] or {}
    db.chars[key] = c
    local _, class = UnitClass("player")
    c.class = Str(class) or c.class
    c.level = Level() or c.level
    c.seen = time()
    return c
end

---------------------------------------------------------------------------
-- Weapon, armour and Defense skills (Classic's skill line IDs)
---------------------------------------------------------------------------
local SKILLS = {
    43, 55, 44, 172, 54, 160, 173, 473, 136, 229, 162, -- melee and Unarmed
    45, 46, 226, 176, 228,                            -- ranged and wands
    95,                                               -- Defense
    415, 414, 413, 293, 433,                          -- cloth, leather, mail, plate, shields
    633,                                              -- Lockpicking
}

local function ReadSkill(id)
    if C_SkillInfo and C_SkillInfo.GetSkillLineInfoByID then
        local ok, s = pcall(C_SkillInfo.GetSkillLineInfoByID, id)
        if ok and type(s) == "table" then
            local rank, most = Num(s.rank), Num(s.maxRank)
            if rank and most then return rank, most end
        end
    end
end

-- Older clients only have the numbered skills list, which gives names.
local SKILL_IDS = {
    ["Swords"] = 43, ["Two-Handed Swords"] = 55, ["Axes"] = 44, ["Two-Handed Axes"] = 172,
    ["Maces"] = 54, ["Two-Handed Maces"] = 160, ["Daggers"] = 173, ["Fist Weapons"] = 473,
    ["Staves"] = 136, ["Polearms"] = 229, ["Unarmed"] = 162, ["Bows"] = 45, ["Guns"] = 46,
    ["Crossbows"] = 226, ["Thrown"] = 176, ["Wands"] = 228, ["Defense"] = 95,
    ["Cloth"] = 415, ["Leather"] = 414, ["Mail"] = 413, ["Plate Mail"] = 293, ["Shield"] = 433,
    ["Lockpicking"] = 633,
}

local function ReadSkillsByName(found)
    if not (GetNumSkillLines and GetSkillLineInfo) then return end
    for i = 1, GetNumSkillLines() do
        local name, header, _, rank, _, _, most = GetSkillLineInfo(i)
        local id = Str(name) and not header and SKILL_IDS[name]
        if id and Num(rank) and Num(most) then found[id] = { rank = rank, max = most } end
    end
end

local ScanProfessions                   -- defined with the recipes below

local function ScanSkills()
    local c = Me()
    if not c then return end
    local found = {}
    for _, id in ipairs(SKILLS) do
        local rank, most = ReadSkill(id)
        if rank then found[id] = { rank = rank, max = most } end
    end
    if not found[95] then ReadSkillsByName(found) end
    -- Every character has Defense: without it the list isn't ready yet.
    if found[95] then
        c.skills = found
        ScanProfessions(c, true)
    end
end

---------------------------------------------------------------------------
-- Professions and recipes
---------------------------------------------------------------------------
-- complete: the skill list is known to be loaded (Defense was read), so an
-- empty answer really means no professions (the last one was unlearned).
function ScanProfessions(c, complete)
    if not (GetProfessions and GetProfessionInfo) then return end
    local ok, a, b, d, e, f, g = pcall(GetProfessions)
    if not ok then return end
    local list = { a, b, d, e, f, g }
    local profs, unreadable = {}, false
    for i = 1, 6 do
        local index = list[i]
        if index then
            local name, _, rank, most, _, _, line = GetProfessionInfo(index)
            name = Str(name)
            if name and Num(rank) then
                profs[name] = { rank = rank, max = Num(most) or 0, line = Num(line) }
            else
                unreadable = true
            end
        end
    end
    if unreadable then return end            -- not ready: keep what was known
    if next(profs) or complete then
        -- Retain ranks only, separately from the current recipe/profession list.
        c.professionHigh = c.professionHigh or {}
        for _, snapshot in ipairs({c.professions or {}, profs}) do
            for name, p in pairs(snapshot) do
                c.professionHigh[name] = math.max(c.professionHigh[name] or 0, Num(p.rank) or 0)
            end
        end
        c.professionsAt = time()
        -- Recipes of a profession that was unlearned go with it.
        if c.recipes then
            for name in pairs(c.recipes) do
                if not profs[name] then c.recipes[name] = nil end
            end
        end
        c.professions = profs
    end
end

local function WindowProfession()
    local ok, info = pcall(TS.GetBaseProfessionInfo)
    if not ok or type(info) ~= "table" then return nil end
    return Str(info.professionName) or Str(info.parentProfessionName)
end

local function RecipeProfession(id)
    if not TS.GetProfessionInfoByRecipeID then return nil end
    local ok, info = pcall(TS.GetProfessionInfoByRecipeID, id)
    if not ok or type(info) ~= "table" then return nil end
    return Str(info.professionName) or Str(info.parentProfessionName)
end

local function Category(db, id)
    id = Num(id)
    if not id or db.categories[id] or not TS.GetCategoryInfo then return id end
    local ok, cat = pcall(TS.GetCategoryInfo, id)
    if ok and type(cat) == "table" and Str(cat.name) then
        db.categories[id] = { name = cat.name, order = Num(cat.uiOrder) or 0 }
    end
    return id
end

local function OutputItem(id, s)
    local item = s and Num(s.outputItemID)
    if not item and TS.GetRecipeItemLink then
        local ok, link = pcall(TS.GetRecipeItemLink, id)
        link = ok and Str(link)
        item = link and tonumber(link:match("|Hitem:(%d+)"))
    end
    if item and item > 0 then return item end
end

-- The reagents, or nil when the schematic couldn't be read in full (then
-- the last complete list is kept rather than replaced by a short one).
local function Reagents(s)
    local slots = s and s.reagentSlotSchematics
    if type(slots) ~= "table" then return nil end
    local out = {}
    for _, slot in ipairs(slots) do
        local r = type(slot.reagents) == "table" and slot.reagents[1]
        local item, qty = r and Num(r.itemID), Num(slot.quantityRequired)
        if not (item and qty) then return nil end
        out[#out + 1] = { item, qty }
    end
    return out
end

local function OpenProfession()
    if not (TS and TS.GetAllRecipeIDs and TS.GetRecipeInfo) then return end
    if TS.IsTradeSkillReady and not TS.IsTradeSkillReady() then return end
    if TS.IsTradeSkillLinked and TS.IsTradeSkillLinked() then return end
    if TS.IsTradeSkillGuild and TS.IsTradeSkillGuild() then return end
    return WindowProfession()
end

-- The list may be unreadable by the time the batch runs. On a skill-up
-- refresh only difficulty, leaving schematics and reagents to the batch.
local confirmColours
local function RefreshColours(fromList)
    local prof = OpenProfession()
    if not prof then return end
    local c = Me()
    local saved = c and c.recipes and c.recipes[prof]
    if not saved then return end
    ScanProfessions(c)
    local skill = c.professions and c.professions[prof]
    -- A skill notification can precede the list's new colours.
    if not skill or (skill.rank == saved.at and not (fromList and confirmColours == prof)) then return end
    confirmColours = not fromList and prof or nil
    local colours = {}
    for id in pairs(saved.list) do
        local info = TS.GetRecipeInfo(id)
        local colour = type(info) == "table" and info.learned and Num(info.relativeDifficulty)
        if colour and colour >= 0 and colour <= 3 then colours[id] = colour end
    end
    if not next(colours) then return end
    -- Never stamp an unreadable recipe's old colour with the new rank.
    for id, recipe in pairs(saved.list) do recipe.colour = colours[id] end
    saved.at, saved.seen = skill.rank, time()
end

local recipesReady
local function ScanRecipes()
    recipesReady = false
    local prof = OpenProfession()
    if not prof then return end
    local c = Me()
    if not c then return end
    ScanProfessions(c)
    local db = DB()
    local before = c.recipes and c.recipes[prof] and c.recipes[prof].list or {}
    -- Recipes can't be unlearned one by one, so one missing from this read
    -- (a filtered or still-loading list) keeps what was known of it.
    local list, any = {}, false
    for id, r in pairs(before) do list[id] = r end
    for _, id in ipairs(TS.GetAllRecipeIDs() or {}) do
        local r = TS.GetRecipeInfo(id)
        -- The game's list can hold another profession's recipes after switching
        -- windows, so each learned one is checked.
        if type(r) == "table" and r.learned and Str(r.name) then
            local own = RecipeProfession(id)
            if own == nil or own == prof then
                any = true
                local s
                if TS.GetRecipeSchematic then
                    local ok, got = pcall(TS.GetRecipeSchematic, id, false)
                    s = ok and type(got) == "table" and got or nil
                end
                local colour = Num(r.relativeDifficulty)
                local old = before[id] or {}
                local reagents = Reagents(s)
                list[id] = {
                    name = r.name,
                    colour = (colour and colour >= 0 and colour <= 3) and colour or nil,
                    category = Category(db, r.categoryID),
                    item = OutputItem(id, s) or old.item,
                    made = (s and Num(s.quantityMin)) or old.made or 1,
                    reagents = reagents or old.reagents or {},
                    -- incomplete until one read of its schematic succeeds
                    partial = (not reagents and (old.partial or not old.reagents)) or nil,
                }
            end
        end
    end
    if not any then return end           -- the wrong list: try again on the next update
    local known = c.professions and c.professions[prof]
    c.recipes = c.recipes or {}
    c.recipes[prof] = { at = known and known.rank, seen = time(), list = list }
    recipesReady = true
    for _, recipe in pairs(list) do
        if recipe.partial then recipesReady = false break end
    end
end

---------------------------------------------------------------------------
-- Vendor prices
---------------------------------------------------------------------------
-- Classic-era clients have GetMerchantItemInfo; newer ones moved it to
-- C_MerchantFrame.GetItemInfo, which returns a table. Accept either.
local function MerchantItem(index)
    if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
        local info = C_MerchantFrame.GetItemInfo(index)
        if info then
            return info.name, info.price, info.stackCount, info.hasExtendedCost
        end
        return nil
    end
    local name, _, price, stack, _, _, _, extended = GetMerchantItemInfo(index)
    return name, price, stack, extended
end

-- Who this vendor is: the NPC ID from its GUID, else name and zone.
local function VendorKey(vendor, zone)
    local guid = Str(UnitGUID and UnitGUID("npc"))
    local npc = guid and guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)%-")
    return npc and ("npc:" .. npc) or (vendor .. "|" .. zone)
end

-- The cheapest of every vendor's own last quote. An older single price, from
-- before quotes were kept, counts as one more vendor until that same vendor
-- (same name and zone) quotes again.
local function Cheapest(db, id, legacy)
    local best = nil
    for _, q in pairs(db.quotes[id] or {}) do
        if not best or q.price / q.stack < best.price / best.stack then best = q end
        if legacy and q.vendor == legacy.vendor and q.zone == legacy.zone then
            legacy = nil
        end
    end
    if legacy and not legacy.fromQuotes and
            (not best or legacy.price / (legacy.stack or 1) < best.price / best.stack) then
        return legacy
    end
    return best
end

local merchant, vendorStats
local function VendorClock()
    return debugprofilestop and debugprofilestop() or (GetTime and GetTime() * 1000 or 0)
end

local function ScanVendor(session)
    if not session or merchant ~= session or Off("shops") then return end
    if MerchantFrame and MerchantFrame.IsShown and not MerchantFrame:IsShown() then return end
    local vendor = Str(UnitName("npc"))
    local zone = Str(GetRealZoneText and GetRealZoneText()) or ""
    if not vendor or vendor ~= session.vendor or zone ~= session.zone then return end
    local start = vendorStats and VendorClock()
    local db = DB()
    local key = VendorKey(vendor, zone)
    local now = time()
    local count = GetMerchantNumItems()
    if vendorStats then
        vendorStats.calls = vendorStats.calls + 1
        vendorStats.items = vendorStats.items + count
    end
    for i = 1, count do
        local link = GetMerchantItemLink(i)
        local id = link and tonumber(link:match("item:(%d+)"))
        local name, price, stack, extended = MerchantItem(i)
        -- Gold-only items; token and honour costs are skipped.
        if id and name and price and price > 0 and not extended then
            stack = (stack and stack > 0) and stack or 1
            db.quotes[id] = db.quotes[id] or {}
            local previous = db.quotes[id][key]
            local best = db.vendor[id]
            if previous and best and previous.price == price and previous.stack == stack and
                    previous.vendor == vendor and previous.zone == zone and previous.name == name then
                previous.seen = now
                if best.vendor == vendor and best.zone == zone and best.price == price and
                        best.stack == stack then best.seen = now end
            else
                db.quotes[id][key] = { name = name, price = price, stack = stack,
                                       vendor = vendor, zone = zone, seen = now }
                if shared and shared.TrimQuotes then shared.TrimQuotes(db.quotes[id]) end
                best = Cheapest(db, id, best)
                if vendorStats then vendorStats.changes = vendorStats.changes + 1 end
                if best then
                    db.vendor[id] = { name = best.name, price = best.price, stack = best.stack,
                                      vendor = best.vendor, zone = best.zone, seen = best.seen,
                                      fromQuotes = best ~= db.vendor[id] or nil }
                end
            end
        end
    end
    if start then vendorStats.longest = math.max(vendorStats.longest, VendorClock() - start) end
end

local function MerchantShow()
    merchant = {vendor = Str(UnitName("npc")), zone = Str(GetRealZoneText and GetRealZoneText()) or ""}
    ScanVendor(merchant)
end

-- Every recipe a profession trainer teaches, learned or not and whatever
-- skill it needs: the trainer's filters are opened up while reading, then
-- put back as they were.
local FILTERS = { "available", "unavailable", "used" }
local scanningTrainer = false

-- Whether the open trainer teaches a profession (class trainers are skipped).
-- WoW Forever's client has C_Trainer; older ones have IsTradeskillTrainer.
-- If neither answers clearly, a service that needs a profession skill decides.
local function TradeskillTrainer()
    local kinds = Enum and Enum.TrainerType
    if C_Trainer and C_Trainer.GetTrainerType and kinds and kinds.Tradeskills
            and C_Trainer.GetTrainerType() == kinds.Tradeskills then
        return true
    end
    if IsTradeskillTrainer and IsTradeskillTrainer() then return true end
    for i = 1, GetNumTrainerServices() do
        if GetTrainerServiceSkillReq and Str((GetTrainerServiceSkillReq(i))) then return true end
    end
    return false
end

-- The profession a service belongs to. Forever's client has no
-- GetTrainerServiceSkillLine, but each recipe's skill requirement names it.
local function ServiceProfession(i)
    local prof = GetTrainerServiceSkillLine and Str(GetTrainerServiceSkillLine(i))
    if not prof and GetTrainerServiceSkillReq then
        prof = Str((GetTrainerServiceSkillReq(i)))
    end
    return prof
end

local function ReadTrainer()
    local services, count, best, most = {}, {}, nil, 0
    for i = 1, GetNumTrainerServices() do
        local name, second, third = GetTrainerServiceInfo(i)
        name = Str(name)
        if name and second ~= "header" and third ~= "header" then
            local prof = ServiceProfession(i)
            services[#services + 1] = { i = i, name = name, prof = prof }
            if prof then
                count[prof] = (count[prof] or 0) + 1
                if count[prof] > most then best, most = prof, count[prof] end
            end
        end
    end
    local trainers = DB().trainers
    for _, s in ipairs(services) do
        local prof = s.prof or best      -- a rank with no skill named
        if prof then
            local link = GetTrainerServiceItemLink and GetTrainerServiceItemLink(s.i)
            local _, skill = GetTrainerServiceSkillReq(s.i)
            trainers[prof] = trainers[prof] or {}
            trainers[prof][s.name] = {
                item = link and tonumber(link:match("item:(%d+)")) or nil,
                skill = Num(skill), cost = Num(GetTrainerServiceCost(s.i)), seen = time() }
        end
    end
end

-- Forever's client wants true/false here; older clients took 1/0.
local function SetFilter(f, on)
    return pcall(SetTrainerServiceTypeFilter, f, on)
        or pcall(SetTrainerServiceTypeFilter, f, on and 1 or 0)
end

local function ScanTrainer()
    if scanningTrainer or not GetNumTrainerServices or Off("shops") then return end
    if not TradeskillTrainer() then return end
    scanningTrainer = true
    local saved = {}
    if GetTrainerServiceTypeFilter and SetTrainerServiceTypeFilter then
        for _, f in ipairs(FILTERS) do
            local ok, was = pcall(GetTrainerServiceTypeFilter, f)
            if ok and not was and SetFilter(f, true) then saved[f] = true end
        end
    end
    local ok, err = pcall(ReadTrainer)
    for f in pairs(saved) do SetFilter(f, false) end
    scanningTrainer = false
    if not ok then Print("could not read this trainer: " .. tostring(err)) end
end

---------------------------------------------------------------------------
-- Time played. The game only says how long a character has played when
-- asked (/played), and other addons keep the figure from that moment, so
-- it goes stale over a session. Keep the last answer and when it came, and
-- at logout add the time since then.
---------------------------------------------------------------------------
local played = nil        -- { total, level, at = GetTime() } from the last report

-- Level history: chars[..].levels[N] = {at = when level N was reached,
-- played = total /played seconds then, took = seconds spent on level N-1}.
-- Kept for good: entries are only ever added or filled in, never removed.
local waitingLevel        -- level reached before the game had told us /played

local function FillLevel(total, level)
    if not waitingLevel then return end
    local c = Me()
    local entry = c and c.levels and c.levels[waitingLevel]
    waitingLevel = nil
    if entry and not entry.played then
        entry.played = math.max(0, total - (level or 0))
    end
end

local function TimePlayed(total, level)
    total, level = Num(total), Num(level)
    if not total then return end
    FillLevel(total, level)
    played = { total = total, level = level, at = GetTime() }
    local c = Me()
    if c then
        c.played, c.playedLevel, c.playedAt = total, level, time()
    end
end

---------------------------------------------------------------------------
-- Quest log: which quests' objectives are done (ready to hand in)
---------------------------------------------------------------------------
-- The game answers per log line; a collapsed header hides its quests, so
-- then the quests not seen keep what was recorded before.
-- Return validity separately from membership. A visible ID can still help
-- identify quest loot when its completion status is temporarily unavailable.
local function LogLine(i)
    if C_QuestLog and C_QuestLog.GetInfo then
        local ok, info = pcall(C_QuestLog.GetInfo, i)
        if not ok or type(info) ~= "table" or secret(info.isHeader) then return false end
        if info.isHeader then return not secret(info.isCollapsed) and not info.isCollapsed end
        local id = Num(info.questID)
        if not id or id <= 0 then return false end
        if C_QuestLog.IsFailed then
            local fine, failed = pcall(C_QuestLog.IsFailed, id)
            if not fine or secret(failed) then return false, id end
            if failed then return true, id, -1 end
        end
        local fine, ready = pcall(C_QuestLog.IsComplete, id)
        if not fine or secret(ready) or type(ready) ~= "boolean" then return false, id end
        return true, id, ready and 1 or 0
    end
    if GetQuestLogTitle then
        local ok, _, _, _, header, collapsed, complete, _, id = pcall(GetQuestLogTitle, i)
        if not ok or secret(header) then return false end
        if header then return not secret(collapsed) and not collapsed end
        id = Num(id)
        if not id or id <= 0 or secret(complete) then return false end
        return true, id, complete == 1 and 1 or complete == -1 and -1 or 0
    end
    return false
end

-- The game's own count for each objective, such as 3 of 8. Any line that can't
-- be read drops the whole answer, so an old one is kept rather than half a one.
-- So does an empty list: the game can give one for a quest that has objectives.
-- The second answer says whether every one of them is met.
local function Objectives(id, line)
    local out, met = {}, true
    if C_QuestLog and C_QuestLog.GetQuestObjectives then
        local ok, rows = pcall(C_QuestLog.GetQuestObjectives, id)
        if not ok or type(rows) ~= "table" or secret(rows) then return end
        for i, row in ipairs(rows) do
            if type(row) ~= "table" or secret(row) then return end
            local text, have, need = Str(row.text), Num(row.numFulfilled), Num(row.numRequired)
            if not text or not have or not need then return end
            out[i] = { kind = Str(row.type), text = text, have = have, need = need }
            met = met and have >= need
        end
        if #out > 0 then return out, met end
    end
    if GetNumQuestLeaderBoards and GetQuestLogLeaderBoard then
        local ok, n = pcall(GetNumQuestLeaderBoards, line)
        n = ok and Num(n)
        if not n then return end
        for i = 1, n do
            local fine, text, kind, done = pcall(GetQuestLogLeaderBoard, i, line)
            text = fine and Str(text)
            if not text then return end
            out[i] = { kind = Str(kind), text = text }     -- the count is in the text
            met = met and not secret(done) and done == true
        end
        if #out > 0 then return out, met end
    end
end

-- "Not done yet" is only as good as the objectives beside it. While logging out the
-- game has already let go of them and calls every quest unfinished: then what was
-- known before still holds.
local function State(state, rows, met, before)
    if state ~= 0 then return state end
    if rows then return met and 1 or 0 end
    return before == 1 and 1 or 0
end

local function ScanQuests(visible)
    local c = Me()
    if not c then return end
    local count
    if C_QuestLog and C_QuestLog.GetNumQuestLogEntries then
        local ok, n = pcall(C_QuestLog.GetNumQuestLogEntries)
        count = ok and Num(n)
    elseif GetNumQuestLogEntries then
        local ok, n = pcall(GetNumQuestLogEntries)
        count = ok and Num(n)
    else
        return
    end
    if not count or count < 0 or count % 1 ~= 0 then
        c.questsPartial = time()
        return
    end
    local seen, clean = {}, true
    local before, counts, states = c.objectives or {}, {}, c.quests or {}
    for i = 1, count do
        local valid, id, done = LogLine(i)
        local rows, met
        if id then
            rows, met = Objectives(id, i)
            counts[id] = rows or before[id]
        end
        if visible and id then visible[id] = true end
        if not valid then
            clean = false
        elseif id then
            seen[id] = State(done, rows, met, states[id])
        end
    end
    if shared and shared.Progress then pcall(shared.Progress, before, counts, seen) end
    if clean then
        c.quests, c.questsAt, c.questsPartial = seen, time(), nil
        c.objectives = counts
    else
        c.quests = c.quests or {}
        for id, state in pairs(seen) do c.quests[id] = state end
        for id, rows in pairs(counts) do before[id] = rows end
        c.objectives = before
        c.questsPartial = time()
    end
end

-- Completion history is distinct from objective progress. Keep just one
-- dense, sorted array on disk. The temporary lookup exists only during a scan.
local function QuestID(value)
    local id = Num(value)
    if id and id > 0 and id <= 2147483647 and id % 1 == 0 then return id end
end

local function ScanCompleted()
    local api = C_QuestLog and C_QuestLog.GetAllCompletedQuestIDs
    local ok, data
    if api then
        ok, data = pcall(api)
    elseif GetQuestsCompleted then
        local into = {}
        ok, data = pcall(GetQuestsCompleted, into)
        if ok and type(data) ~= "table" then data = into end
    end
    if not ok or type(data) ~= "table" or secret(data) then return end
    local ids, seen = {}, {}
    local function add(id)
        if id and not seen[id] then
            seen[id] = true
            ids[#ids + 1] = id
        end
    end
    for key, value in pairs(data) do
        if not secret(value) then
            if api then add(QuestID(value))
            elseif value == true or value == 1 then add(QuestID(key)) end
        end
    end
    if #ids == 0 then return end
    local c = Me()
    if not c then return end
    -- A turn-in may precede the client's history update.
    for _, id in ipairs(c.completed or {}) do add(QuestID(id)) end
    table.sort(ids)
    c.completed, c.completedAt = ids, time()
end

local function TurnedIn(value)
    local id = QuestID(value)
    if not id then return end
    local c = Me()
    if not c then return end
    local ids = c.completed or {}
    local lo, hi = 1, #ids
    while lo <= hi do
        local mid = math.floor((lo + hi) / 2)
        if ids[mid] == id then return end
        if ids[mid] < id then lo = mid + 1 else hi = mid - 1 end
    end
    table.insert(ids, lo, id)
    c.completed = ids
end

-- Known flight points. The flight map lists every point on the continent,
-- each with a state: learned (current or reachable) or not learned yet
-- (unreachable). Learned ones are added; a point the map says is not learned
-- is removed, which also clears wrong entries saved by 1.5.0-1.9.0.
local UNREACHABLE = (Enum and Enum.FlightPathState and Enum.FlightPathState.Unreachable) or 2

local function Learned(state)
    state = Num(state)
    return state == nil or state ~= UNREACHABLE
end

local function ScanTaxi()
    local c = Me()
    if not c then return end
    local known = c.taxi or {}
    local found = 0
    if C_TaxiMap and C_TaxiMap.GetAllTaxiNodes and GetTaxiMapID then
        local okMap, mapID = pcall(GetTaxiMapID)
        local ok, nodes = pcall(C_TaxiMap.GetAllTaxiNodes, okMap and Num(mapID) or 0)
        if ok and type(nodes) == "table" then
            for _, node in ipairs(nodes) do
                local name = type(node) == "table" and Str(node.name)
                if name and name:sub(1, 2) ~= "zz" then
                    if Learned(node.state) then
                        known[name] = Num(node.nodeID) or known[name] or true
                    else
                        known[name] = nil
                    end
                    found = found + 1
                elseif name then
                    known[name] = nil
                end
            end
        end
    end
    if found == 0 and NumTaxiNodes and TaxiNodeName then
        local ok, n = pcall(NumTaxiNodes)
        for i = 1, ok and Num(n) or 0 do
            local okName, name = pcall(TaxiNodeName, i)
            local okType, kind = pcall(TaxiNodeGetType or error, i)
            name = okName and Str(name)
            if name and name:sub(1, 2) ~= "zz" then
                if not okType or (kind ~= "NONE" and kind ~= "DISTANT") then
                    known[name] = known[name] or true
                else
                    known[name] = nil
                end
                found = found + 1
            end
        end
    end
    if found > 0 then
        c.taxi = known
        c.taxiAt = time()
    end
end

local pending = {}
local function Soon(key, fn, delay, trailing)
    -- Only vendor updates wait for quiet. All other users keep their first deadline.
    local untilTime = trailing and GetTime and C_Timer and C_Timer.After and (GetTime() + delay)
    if pending[key] then
        if untilTime then pending[key] = untilTime end
        return
    end
    pending[key] = untilTime or true
    local function run()
        if untilTime then
            local remaining = pending[key] - GetTime()
            if remaining > 0.001 then C_Timer.After(remaining, run) return end
        end
        pending[key] = nil
        if shared and shared.Run then
            shared.Run(type(key) == "string" and key or "vendor prices", fn)
        else fn() end
    end
    if C_Timer and C_Timer.After then C_Timer.After(delay or 0.5, run) else run() end
end

---------------------------------------------------------------------------
-- Legacy. The client lists one of two reward sets. Never add the hidden
-- variant to the balance, or use ordinary achievement points as Legacy points.
---------------------------------------------------------------------------
local _, legacyIDs = ...
local listed
local function Safe(fn, ...)
    if type(fn) ~= "function" then return nil end
    local ok, value = pcall(fn, ...)
    if ok and not secret(value) then return value end
end

local function ListedRewards()
    if listed then return listed end
    local categories = Safe(GetCategoryList)
    if type(categories) ~= "table" then return end
    local found, wanted = {}, {}
    for _, id in ipairs(legacyIDs.rewards) do wanted[id] = true end
    for _, category in ipairs(categories) do
        local n = Num(Safe(GetCategoryNumAchievements, category))
        if not n then return end
        for index = 1, n do
            local id = Num(Safe(GetAchievementInfo, category, index))
            if not id then return end
            if wanted[id] then found[id] = true end
        end
    end
    if next(found) then listed = found end
    return listed
end

-- The account maximum is the baseline, never the last value on this alt.
-- First observation is history. A lower or partial read cannot earn it again.
local function Observe(state, who, id, i, amount, previous)
    local seen = state.seen[who]
    seen[id] = seen[id] or {}
    seen[id][i] = amount
    if not previous or amount <= previous then return end
    local credit = state.credit
    credit[id] = credit[id] or {}
    local by = credit[id][i] or {}
    by[who] = (by[who] or 0) + (amount - previous)
    credit[id][i] = by
end

-- Names and quoted node costs are optional. A quote is not a receipt.
local function NodeDetails(api, config, id, node)
    local meta = {}
    local entry = node.activeEntry and Num(node.activeEntry.entryID)
    local info = entry and Safe(api.GetEntryInfo, config, entry)
    local def = info and info.definitionID and Safe(api.GetDefinitionInfo, info.definitionID)
    if def then
        meta.name = Str(def.overrideName) or (C_Spell and def.spellID
            and Str(Safe(C_Spell.GetSpellName, def.spellID)))
    end
    for _, cost in ipairs(Safe(api.GetNodeCost, config, id) or {}) do
        if Num(cost.ID) == 4225 then meta.cost = Num(cost.amount) end
    end
    return meta
end

local function Allocation(api, trees)
    local ranks, details, points, left = {}, {}, nil, nil
    for _, tree in ipairs(trees) do
        local config = Num(Safe(api.GetConfigIDByTreeID, tree))
        if not config or Safe(api.ConfigHasStagedChanges, config) ~= false then return end
        local currencies = Safe(api.GetTreeCurrencyInfo, config, tree, true)
        local matched
        for _, currency in ipairs(currencies or {}) do
            if Num(currency.traitCurrencyID) == 4225 then
                matched = true
                local spent = Num(currency.spent)
                -- Shared currency total: never add the same balance across trees.
                if points and spent ~= points then return end
                points, left = spent, Num(currency.quantity)
            end
        end
        if not matched then return end
        local nodes = Safe(api.GetTreeNodes, tree)
        if type(nodes) ~= "table" or not next(nodes) then return end
        for _, id in ipairs(nodes) do
            local node = Safe(api.GetNodeInfo, config, id)
            local n = node and Num(node.ranksPurchased)
            if not n or n < 0 then return end
            if n > 0 then
                ranks[id] = n
                details[id] = NodeDetails(api, config, id, node)
                details[id].tree = tree
            end
        end
    end
    if points and points > 0 and not next(ranks) then return end
    return ranks, details, points, left
end

local function ScanAllocation()
    if not C_Traits or not C_Traits.GetConfigIDByTreeID then return end
    local c = Me()
    if not c then return end
    local ids = Constants and Constants.LegacyConsts or {}
    local trees = {ids.LEGACY_TREE_PROFESSIONS_ID or 1187,
                   ids.LEGACY_TREE_ADVENTURE_ID or 1188,
                   ids.LEGACY_TREE_PROGRESSION_ID or 1189}
    -- Some builds use one Legacy config. Never replace a partial three-tree
    -- read with a different view, or accept any tree without currency 4225.
    local split = false
    for _, tree in ipairs(trees) do
        if Num(Safe(C_Traits.GetConfigIDByTreeID, tree)) then split = true end
    end
    local ranks, details, points, left = Allocation(C_Traits, split and trees or {1118})
    if ranks then
        c.legacySpent, c.legacyNodes = ranks, details
        c.legacyPoints, c.legacyLeft, c.legacySpentAt = points, left, time()
    end
end

-- Class talents: how many points are in each tree. The three trees are one trait tree, side by side,
-- and the space between two of them is wider than between any two of their columns.
local Talents = {GAP = 1500}

-- The set of talents in use, for those who have two.
function Talents.Config()
    local spec = C_SpecializationInfo
    local group = spec and Num(Safe(spec.GetActiveSpecGroup))
    local config = group and Num(Safe(spec.GetCombatConfigIDForSpecGroup, group))
    if config then return config end
    local list = Safe(C_Traits.GetConfigsByType, Enum and Enum.TraitConfigType and Enum.TraitConfigType.CamelotCombat or 4)
    return type(list) == "table" and Num(list[1]) or nil
end

function Talents.Scan()
    local config = C_Traits and Talents.Config()
    if not config or Safe(C_Traits.ConfigHasStagedChanges, config) ~= false then return end
    local info = Safe(C_Traits.GetConfigInfo, config)
    local tree = type(info) == "table" and type(info.treeIDs) == "table" and Num(info.treeIDs[1])
    local nodes = tree and Safe(C_Traits.GetTreeNodes, tree)
    if type(nodes) ~= "table" then return end
    local found = {}
    for _, id in ipairs(nodes) do
        local node = Safe(C_Traits.GetNodeInfo, config, id)
        if type(node) ~= "table" then return end    -- a partial read would lose points
        local x, rank = Num(node.posX), Num(node.ranksPurchased)
        if x and rank then found[#found + 1] = {x = x, rank = rank} end
    end
    table.sort(found, function(a, b) return a.x < b.x end)
    local points, at = {0, 0, 0}, 1
    for i, node in ipairs(found) do
        if i > 1 and node.x - found[i - 1].x > Talents.GAP then at = at + 1 end
        local slot = math.min(at, 3)                -- one hunter talent stands far to the right of its own tree
        points[slot] = points[slot] + node.rank
    end
    local c = at >= 3 and Me()
    if c then c.talents = points end
end

local function ReadReward(id, state, who)
    local records = state.achievements
    local ok, key, name, ordinary, done, month, day, year, description = pcall(GetAchievementInfo, id)
    if not ok or Num(key) ~= id or not Str(name) then return false end
    local row = records[id] or {}
    records[id] = row
    row.name = name
    row.description = Str(description) or row.description
    row.achievementPoints = Num(ordinary) or row.achievementPoints
    if C_Traits then
        local points = Num(Safe(C_Traits.GetTraitCurrencyForAchievement, 4225, id))
        if points and points > 0 then row.points = points end
    end
    if not secret(done) and type(done) == "boolean" then
        row.done = row.done or done
        if done and Num(year) and Num(month) and Num(day) and month > 0 and day > 0 then
            row.date = string.format("%04d-%02d-%02d", year < 100 and year + 2000 or year, month, day)
        end
    end
    local n = Num(Safe(GetAchievementNumCriteria, id))
    if not n then return true end
    row.count = math.max(row.count or 0, n)
    row.criteria = row.criteria or {}
    for i = 1, n do
        local got, text, kind, complete, amount, required, _, _, asset, _, cid =
            pcall(GetAchievementCriteriaInfo, id, i)
        if got and (Str(text) or Num(cid) or Num(kind)) then
            local c = row.criteria[i] or {}
            c.id = Num(cid) or c.id
            c.text = Str(text) or c.text
            c.kind = Num(kind) or c.kind
            c.asset = Num(asset) or c.asset
            if not secret(complete) and type(complete) == "boolean" then
                c.done = c.done or complete
            end
            if Num(amount) and amount >= 0 then
                Observe(state, who, id, i, amount, Num(c.quantity))
                c.quantity = math.max(c.quantity or 0, amount)
            end
            if Num(required) and required > 0 then c.required = required end
            row.criteria[i] = c
        end
    end
    return true
end

local retryAllocation
local function ScanLegacy()
    if retryAllocation then
        retryAllocation = nil
        pcall(ScanAllocation)  -- single delayed retry after login
    end
    if not legacyIDs or not legacyIDs.rewards or not GetAchievementInfo then return end
    local ok, first, last = pcall(UnitName, "player")
    local stamp = Num(Safe(time))
    if not ok or not Str(first) or not stamp then return end
    local who = Str(last) and first .. " " .. last or first
    local db = DB()
    local state = type(db.legacy) == "table" and db.legacy or {}
    state.achievements = state.achievements or {}
    state.explored = state.explored or {}
    state.seen, state.credit = state.seen or {}, state.credit or {}
    state.seen[who] = state.seen[who] or {}
    local visible = ListedRewards()
    local found = false
    for _, id in ipairs(legacyIDs.rewards) do
        if ReadReward(id, state, who) then found = true end
    end
    if not found then return end
    -- Supporting exploration is character evidence, not account credit.
    local seen = state.explored[who] or {}
    for _, id in ipairs(legacyIDs.support) do
        local n = Num(Safe(GetAchievementNumCriteria, id)) or 0
        for index = 1, n do
            local got, _, kind, done, _, _, _, _, _, _, cid = pcall(GetAchievementCriteriaInfo, id, index)
            if got and Num(kind) == 43 and not secret(done) and done and Num(cid) then seen[cid] = true end
        end
    end
    state.explored[who] = seen
    -- Keep all historical records, but total only a complete client listing.
    if visible then state.listed = visible end
    state.scopeKnown = state.listed ~= nil
    state.updated, state.who = stamp, who
    db.legacy = state
end

-- About 1,500 questions to the game each time, and a fight can call for it over and over: once a minute is
-- enough for what is only saved at logout, where one that still waits is read (SavePlayed).
local function QueueLegacy(delay)
    if not pcall(Soon, "legacy", function() pcall(ScanLegacy) end, delay or 5) then
        pending.legacy = nil
    end
end

local function SavePlayed()
    if pending.legacy then pcall(ScanLegacy) end
    if pending["recipe batch"] or pending.recipes then pcall(ScanRecipes) end
    pcall(ScanQuests)
    if not played then return end
    local c = Me()
    if not c then return end
    local since = math.floor(GetTime() - played.at)
    c.played = played.total + since
    c.playedLevel = played.level and (played.level + since) or nil
    c.playedAt = time()
end

-- A new level starts its own count: forget the old one until the game says.
local function LevelUp(newLevel)
    local c = Me()
    newLevel = Num(newLevel) or (c and c.level)
    reached = newLevel or reached
    if c and newLevel then
        c.levels = c.levels or {}
        local entry = c.levels[newLevel]
        if not entry then
            entry = { at = time() }
            if played then
                local since = math.floor(GetTime() - played.at)
                entry.played = played.total + since
                if played.level then entry.took = played.level + since end
            else
                waitingLevel = newLevel
            end
            c.levels[newLevel] = entry
        end
        c.level = newLevel
    end
    if played then played.level = nil end
    if c then c.playedLevel = nil end
    if RequestTimePlayed then Soon("played-level", RequestTimePlayed, 2) end
end

-- If nothing has asked within a few seconds of logging in, ask once, so
-- there is a figure to add to at logout (the game prints it in chat).
local function AskPlayed()
    if not played and RequestTimePlayed then RequestTimePlayed() end
end

---------------------------------------------------------------------------
-- Events
---------------------------------------------------------------------------
-- Normalised UiMap coordinates. Never interpret a missing vector as (0,0).
local function MapXY(id)
    if not id or not C_Map.GetPlayerMapPosition then return end
    local point = C_Map.GetPlayerMapPosition(id, "player")
    if not point then return end
    local x, y
    if point.GetXY then x, y = point:GetXY() else x, y = point.x, point.y end
    x, y = Num(x), Num(y)
    if not (x and y and x >= 0 and y >= 0 and x <= 1 and y <= 1) then return end
    if x == 0 and y == 0 then return end
    return x, y
end

local function SavePosition()
    if not C_Map or not C_Map.GetBestMapForUnit then return end
    local inside = IsInInstance and IsInInstance()
    local id = Num(C_Map.GetBestMapForUnit("player"))
    local now = time()
    if inside then
        local name = GetInstanceInfo and Str(GetInstanceInfo())
        if not name then return end
        local c = Me()
        if c then c.pos = { map = id, instance = name, at = now } end
        return
    end
    local x, y = MapXY(id)
    if not x then return end
    local c = Me()
    if c then
        c.pos = { map = id, x = x, y = y, at = now }
        c.posOutside = { map = id, x = x, y = y, at = now }
    end
end

-- Player observations, never authoritative locations. SavedVariables are
-- one-way, so a full store stops accepting new points instead of evicting.
local spotCount
local function RecordSpot(kind, qid, item)
    qid = Num(qid)
    if not qid or qid <= 0 or qid % 1 ~= 0 or Off("spots") then return end
    if not C_Map or not C_Map.GetBestMapForUnit or (IsInInstance and IsInInstance()) then return end
    local id = Num(C_Map.GetBestMapForUnit("player"))
    if not id or id <= 0 then return end
    local x, y = MapXY(id)
    if not x then return end
    local db = DB()
    db.questSpots = db.questSpots or {}
    if not spotCount then
        spotCount = 0
        for _, rows in pairs(db.questSpots) do spotCount = spotCount + #rows end
    end
    local rows = db.questSpots[qid] or {}
    if spotCount >= 2000 or #rows >= 20 then return end
    for _, s in ipairs(rows) do
        if s.kind == kind and s.map == id and s.item == item
            and (s.x-x)^2 + (s.y-y)^2 <= 0.000100000001 then return end
    end
    rows[#rows+1] = { kind = kind, map = id, x = x, y = y, at = time(), item = item }
    db.questSpots[qid] = rows
    spotCount = spotCount + 1
end

local function ObjectLoot()
    if not (GetNumLootItems and GetLootSlotInfo and GetLootSourceInfo) then return end
    local open
    for slot = 1, Num(GetNumLootItems()) or 0 do
        local _, _, _, _, _, _, questItem, quest = GetLootSlotInfo(slot)
        local guid, _, other = GetLootSourceInfo(slot)
        if not secret(questItem) and questItem == true and Str(guid)
            and guid:match("^GameObject%-") and other == nil then
            quest = Num(quest)
            if quest and quest > 0 then
                RecordSpot("object", quest)
            elseif GetLootSlotLink then
                -- Without an explicit ID keep the association with open quests.
                -- The desktop requires a matching item objective before offering it.
                local link = Str(GetLootSlotLink(slot))
                local item = link and tonumber(link:match("item:(%d+)"))
                if item then
                    if not open then
                        open = {}
                        ScanQuests(open)
                    end
                    for id in pairs(open) do RecordSpot("object", id, item) end
                end
            end
        end
    end
end

local ticker
local function EnterWorld()
    pcall(SavePosition)
    if (C_QuestLog and C_QuestLog.GetAllCompletedQuestIDs) or GetQuestsCompleted then
        Soon("completed", function() pcall(ScanCompleted) end, 3)
    end
    if not ticker and C_Timer and C_Timer.NewTicker then
        ticker = C_Timer.NewTicker(60, function() pcall(SavePosition) end)
    end
end

-- Only save active raid names and their absolute resets, never group IDs.
-- Publish a complete read at once and keep the previous snapshot on failure.
local function SaveRaids()
    if not (GetNumSavedInstances and GetSavedInstanceInfo) then return end
    local n = Num(GetNumSavedInstances())
    if not n or n < 0 or n > 200 then return end
    local now, rows = time(), {}
    for i = 1, n do
        local name, _, reset, _, locked, _, _, raid = GetSavedInstanceInfo(i)
        if secret(locked) or secret(raid) or type(raid) ~= "boolean" then return end
        if raid and type(locked) ~= "boolean" then return end
        if raid and locked then
            if not Str(name) or not Num(reset) then return end
            if reset > 0 then rows[name] = math.max(rows[name] or 0, now + reset) end
        end
    end
    local c = Me()
    if c then c.raidLockouts = rows end
end

---------------------------------------------------------------------------
-- Flight times. The clock runs from the moment the game says the player is on
-- a taxi until it says they are not. Only whole flights are kept: one ended
-- early, or broken by a loading screen, a summons or a reload, is only counted.
-- The desktop program checks that the landing was at the destination.
---------------------------------------------------------------------------
local Flights = { LIMIT = 500, FLIER = 110300, BOARDING = 10, STEP = 0.2 }

function Flights.Store()
    local db = DB()
    if type(db.flights) ~= "table" then db.flights = {} end
    local store = db.flights
    if type(store.rows) ~= "table" then store.rows = {} end
    if type(store.skipped) ~= "table" then store.skipped = {} end
    return store
end

-- The open flight map: where the player stands, and what each slot leads to.
function Flights.ReadMap()
    if not (C_TaxiMap and C_TaxiMap.GetAllTaxiNodes and GetTaxiMapID) then return end
    local nodes = Safe(C_TaxiMap.GetAllTaxiNodes, Num(Safe(GetTaxiMapID)) or 0)
    if type(nodes) ~= "table" then return end
    local current = Enum and Enum.FlightPathState and Enum.FlightPathState.Current or 0
    local map = { slots = {}, routes = {} }
    for _, node in ipairs(nodes) do
        local id, slot = Num(node.nodeID), Num(node.slotIndex)
        if id and slot then map.slots[slot] = id end
        if id and Num(node.state) == current then map.from = id end
    end
    for slot in pairs(map.slots) do
        local hops = Num(Safe(GetNumRoutes, slot))
        if hops and hops > 0 then
            local via = {}
            for hop = 2, hops do
                via[hop - 1] = map.slots[Num(Safe(TaxiGetNodeSlot, slot, hop, true)) or false]
            end
            map.routes[slot] = { hops = hops, via = #via == hops - 1 and via or nil }
        end
    end
    return map.from and map
end

function Flights.Stop(reason)
    local flight = Flights.current
    if not flight then return end
    Flights.current = nil
    if flight.ticker then flight.ticker:Cancel() end
    if reason and flight.start then
        local skipped = Flights.Store().skipped
        skipped[reason] = (skipped[reason] or 0) + 1
    end
end

function Flights.Land()
    local flight = Flights.current
    local seconds = GetTime() - flight.start
    if flight.broken or seconds < 5 or seconds > 3600 then
        return Flights.Stop(flight.broken or "length")
    end
    Flights.Stop()
    local row = { at = time(), from = flight.from, to = flight.to, hops = flight.hops, via = flight.via,
                  seconds = math.floor(seconds * 10 + 0.5) / 10, side = flight.side,
                  flier = flight.flier, build = flight.build }
    local id = C_Map and C_Map.GetBestMapForUnit and Num(Safe(C_Map.GetBestMapForUnit, "player"))
    local ok, x, y = pcall(MapXY, id)
    if ok and x then
        row.land = { map = id, x = math.floor(x * 1e4 + 0.5) / 1e4, y = math.floor(y * 1e4 + 0.5) / 1e4 }
    end
    local store = Flights.Store()
    store.rows[#store.rows + 1] = row
    while #store.rows > Flights.LIMIT do
        table.remove(store.rows, 1)
        store.dropped = (Num(store.dropped) or 0) + 1
    end
end

function Flights.Tick()
    local flight = Flights.current
    if not flight then return end
    local flying = Safe(UnitOnTaxi, "player") == true
    if flight.start then
        if not flying then Flights.Land() end
    elseif flying then
        flight.start = GetTime()
    elseif GetTime() - flight.asked > Flights.BOARDING then
        Flights.Stop()                          -- the flight was never taken
    end
end

-- Runs after the game's own TakeTaxiNode. It never changes what that does.
function Flights.Take(slot)
    Flights.Stop()
    slot = Num(slot)
    if not slot or Flights.Store().off or not (UnitOnTaxi and C_Timer and C_Timer.NewTicker) then return end
    local map = Flights.ReadMap()
    if not (map and map.slots[slot]) then map = Flights.map end
    local to = map and map.slots[slot]
    if not to or to == map.from then return end
    local c, faction = Me(), Safe(UnitFactionGroup, "player")
    local flight = { from = map.from, to = to, asked = GetTime(),
                     side = faction == "Alliance" and 1 or faction == "Horde" and 2 or nil }
    local route = map.routes[slot]
    if route then flight.hops, flight.via = route.hops, route.via end
    if c and type(c.legacySpent) == "table" then
        flight.flier = (Num(c.legacySpent[Flights.FLIER]) or 0) > 0
    end
    local ok, version, build = pcall(GetBuildInfo)
    if ok and Str(version) then flight.build = version .. (Str(build) and "." .. build or "") end
    Flights.current = flight
    flight.ticker = C_Timer.NewTicker(Flights.STEP, function() pcall(Flights.Tick) end)
end

function Flights.Switch(on)
    Flights.Store().off = not on or nil
    if not on then Flights.Stop() end
end

function Flights.Break(reason)
    if Flights.current then Flights.current.broken = Flights.current.broken or reason end
end

if hooksecurefunc then
    if TakeTaxiNode then
        pcall(hooksecurefunc, "TakeTaxiNode", function(slot) pcall(Flights.Take, slot) end)
    end
    if TaxiRequestEarlyLanding then
        pcall(hooksecurefunc, "TaxiRequestEarlyLanding", function() Flights.Break("early") end)
    end
    if C_SummonInfo and C_SummonInfo.ConfirmSummon then
        pcall(hooksecurefunc, C_SummonInfo, "ConfirmSummon", function() Flights.Break("teleport") end)
    end
end

-- For the files that load after this one.
legacyIDs.Level, legacyIDs.Off, legacyIDs.Flights = Level, Off, Flights
legacyIDs.Num, legacyIDs.Str, legacyIDs.Safe, legacyIDs.MapXY = Num, Str, Safe, MapXY
legacyIDs.DB, legacyIDs.Print, legacyIDs.Name, legacyIDs.Me, legacyIDs.Soon = DB, Print, Name, Me, Soon

local handlers = {
    PLAYER_LEAVING_WORLD = function() Flights.Break("loading") end,
    PLAYER_CONTROL_GAINED = function() pcall(Flights.Tick) end,
    UPDATE_INSTANCE_INFO = function() pcall(SaveRaids) end,
    ACHIEVEMENT_EARNED = function() QueueLegacy(60) end,
    CRITERIA_UPDATE = function() QueueLegacy(60) end,
    TRAIT_CONFIG_UPDATED = function()
        pcall(ScanAllocation)
        pcall(Talents.Scan)
    end,
    ACTIVE_TALENT_GROUP_CHANGED = function() pcall(Talents.Scan) end,
    PLAYER_LOGIN = function()
        if RequestRaidInfo and (Level() or 0) >= 60 then
            pcall(RequestRaidInfo)
        end
        retryAllocation = true
        QueueLegacy()
        pcall(ScanAllocation)
        Soon("talents", function() pcall(Talents.Scan) end, 4)
        Soon("skills", ScanSkills, 3)
        Soon("played", AskPlayed, 10)
        Soon("quests", ScanQuests, 5)
    end,
    -- Forever sends only the ID. Other clients can prepend a log index.
    QUEST_ACCEPTED = function(first, second) pcall(RecordSpot, "start", Num(second) or first) end,
    QUEST_TURNED_IN = function(id)
        pcall(TurnedIn, id)
        pcall(RecordSpot, "end", id)
    end,
    LOOT_OPENED = function() pcall(ObjectLoot) end,
    QUEST_LOG_UPDATE = function() Soon("quests", ScanQuests, 3) end,
    TAXIMAP_OPENED = function()
        local ok, map = pcall(Flights.ReadMap)
        Flights.map = ok and map or nil
        Soon("taxi", function() pcall(ScanTaxi) end, 0.2)
    end,
    TIME_PLAYED_MSG = TimePlayed,
    PLAYER_LEVEL_UP = LevelUp,
    PLAYER_ENTERING_WORLD = EnterWorld,
    ZONE_CHANGED_NEW_AREA = function() pcall(SavePosition) end,
    ZONE_CHANGED = function() pcall(SavePosition) end,
    ZONE_CHANGED_INDOORS = function() pcall(SavePosition) end,
    PLAYER_CAMPING = function() pcall(SavePosition) end,
    UNIT_SPELLCAST_SUCCEEDED = function(unit)
        -- Let same-zone hearths settle even when there was no area event.
        if not secret(unit) and unit == "player" then
            Soon("position", function() pcall(SavePosition) end, 2)
        end
    end,
    PLAYER_LOGOUT = function()
        pcall(Flights.Stop, "reload")
        pcall(SavePosition)
        SavePlayed()
        if shared and shared.Limit then shared.Limit(DB()) end
    end,
    SKILL_LINES_CHANGED = function()
        Soon("skills", ScanSkills, 1)
        RefreshColours(false)
    end,
    TRADE_SKILL_SHOW = function() Soon("recipes", ScanRecipes) end,
    TRADE_SKILL_LIST_UPDATE = function()
        if recipesReady then
            Soon("recipe batch", ScanRecipes, 30)
        else
            Soon("recipes", ScanRecipes)
        end
        RefreshColours(true)
    end,
    NEW_RECIPE_LEARNED = function() Soon("recipes", ScanRecipes) end,
    LEARNED_SPELL_IN_TAB = function() Soon("recipes", ScanRecipes) end,
    TRADE_SKILL_DATA_SOURCE_CHANGED = function() Soon("recipes", ScanRecipes) end,
    MERCHANT_SHOW = MerchantShow,
    MERCHANT_CLOSED = function() merchant = nil end,
    MERCHANT_UPDATE = function()
        local session = merchant
        if session then Soon(session, function() ScanVendor(session) end, 1, true) end
    end,
    TRAINER_SHOW = function() Soon("trainer", ScanTrainer) end,
    TRAINER_UPDATE = function() if not scanningTrainer then Soon("trainer", ScanTrainer) end end,
}
for event in pairs(handlers) do
    if event ~= "UNIT_SPELLCAST_SUCCEEDED" or not frame.RegisterUnitEvent or
            not _G.pcall(frame.RegisterUnitEvent, frame, event, "player") then
        _G.pcall(frame.RegisterEvent, frame, event)
    end
end
frame:SetScript("OnEvent", function(_, event, ...)
    if shared and shared.Run then shared.Run(event, handlers[event], ...)
    else handlers[event](...) end
end)

local function Count(t)
    local n = 0
    for _ in pairs(t or {}) do n = n + 1 end
    return n
end

SLASH_FOREVERALTSTATUS1 = "/fas"
SLASH_FOREVERALTSTATUS2 = "/foreveraltstatus"
SlashCmdList.FOREVERALTSTATUS = function(msg)
    local command = (msg or ""):lower():match("^%s*(.-)%s*$")
    if command == "" and legacyIDs.Todo then return legacyIDs.Todo.Toggle() end
    if command == "options" and legacyIDs.Options then return legacyIDs.Options.Open() end
    if command == "help" and legacyIDs.Options then return legacyIDs.Options.Help() end
    if command == "quiet" and legacyIDs.Todo then return legacyIDs.Todo.Quiet() end
    local word, name = (msg or ""):match("^%s*[Ww][Aa][Ll][Kk]%s*(%S*)%s*(.-)%s*$")
    if word and legacyIDs.Walk then return legacyIDs.Walk.Command(word, name) end
    if (command == "test error" or command == "clear test") and legacyIDs.TestError then
        return legacyIDs.TestError(command == "clear test")
    end
    if command == "status" and legacyIDs.Status then legacyIDs.Status.Report() end
    if command == "status" and legacyIDs.Diagnostics then
        legacyIDs.Diagnostics()
        if legacyIDs.Ledger then legacyIDs.Ledger.Report() end
    end
    if command == "flights on" or command == "flights off" then
        local off = command == "flights off"
        Flights.Switch(not off)
        Print(off and "Flights are not timed. The ones already recorded are kept." or "Flights are timed.")
        return
    elseif command == "debug off" then
        vendorStats = nil
        Print("Vendor counters off")
        return
    elseif command == "debug" then
        vendorStats = vendorStats or {calls=0, items=0, longest=0, changes=0}
        Print(string.format("Vendor scans %d, items %d, repriced %d, longest %.3f ms (/fas debug off resets)",
                            vendorStats.calls, vendorStats.items, vendorStats.changes, vendorStats.longest))
        return
    end
    local db = DB()
    local id = tonumber(msg or "")
    if id then
        local r = db.vendor[id]
        if r then
            local others = Count(db.quotes[id]) - 1
            Print(string.format("%s: %s for %d, from %s (%s)%s", r.name,
                GetCoinTextureString and GetCoinTextureString(r.price) or (r.price .. "c"),
                r.stack or 1, r.vendor or "?", r.zone or "?",
                others > 0 and string.format(", the cheapest of %d vendors", others + 1) or ""))
        else
            Print("no vendor price recorded for item " .. id .. " yet")
        end
        return
    end
    if (msg or ""):lower() == "trainer" then        -- what the game reports here
        local function show(label, f, ...)
            local ok, a, b, c = pcall(f or error, ...)
            Print(label .. ": " .. (f and (ok and (tostring(a) .. ", " .. tostring(b)
                .. ", " .. tostring(c)) or ("error " .. tostring(a))) or "missing"))
        end
        show("C_Trainer.GetTrainerType", C_Trainer and C_Trainer.GetTrainerType)
        Print("Enum.TrainerType.Tradeskills: " .. tostring(Enum and Enum.TrainerType
            and Enum.TrainerType.Tradeskills))
        show("IsTradeskillTrainer", IsTradeskillTrainer)
        show("GetNumTrainerServices", GetNumTrainerServices)
        show("GetTrainerServiceSkillLine(1)", GetTrainerServiceSkillLine, 1)
        for i = 1, math.min(3, GetNumTrainerServices and GetNumTrainerServices() or 0) do
            show("service " .. i, GetTrainerServiceInfo, i)
            show("  skill needed", GetTrainerServiceSkillReq, i)
        end
        ScanTrainer()
        Print(Count(db.trainers) .. " profession trainers recorded so far")
        return
    end
    if command ~= "status" and legacyIDs.Options then return legacyIDs.Options.Help(command) end
    local c = Me()
    local recipes = 0
    for _, p in pairs(c and c.recipes or {}) do recipes = recipes + Count(p.list) end
    Print(string.format("%d characters, %d vendor prices, %d profession trainers. "
        .. "This character: %d skills, %d recipes, %d flight points.",
        Count(db.chars), Count(db.vendor), Count(db.trainers), Count(c and c.skills), recipes,
        Count(c and c.taxi)))
    local flights = Flights.Store()
    Print(#flights.rows .. " flights timed" .. (flights.off and " (switched off)" or "") .. ".")
    if legacyIDs.Options then legacyIDs.Options.Report() end
    Print("Open each profession window once to record its recipes, and each "
        .. "profession trainer once to record what it teaches. At a trainer, /fas trainer "
        .. "shows what the game reports there.")
end

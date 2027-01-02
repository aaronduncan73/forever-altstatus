-- Your to-do list in the game: /fas, or this addon's line in the menu of addons beside the minimap.
--
-- The program on the computer makes the list, and puts it in the game as an addon of its own, ForeverAltStatus_List. That one
-- holds nothing but ForeverAltStatusList = {
--     v = 1, made = time() of the moment the program wrote it,
--     order = { "First Last", ... }: whoever has the most to gain from being played comes first,
--     chars = { ["First Last"] = {
--         name = what the program calls them, class = "MAGE", level, guid, place, rested = true while their rested XP is full,
--         at = time() of the last thing the program knows of them,
--         todo = { { key, what, where, bad = true when something will be lost }, ... } } },
-- }.
-- Saved here: ForeverAltStatusDB.ticked = { ["First Last"] = { [key] = time() } }, which the program reads as well, to take a
-- reminder off the list; quiet = true after /fas quiet; window = where the window was left.
local _, shared = ...
local DB, Safe, Str, Print = shared.DB, shared.Safe, shared.Str, shared.Print
local WIDTH, HEIGHT, INDENT = 400, 440, 24
local ROOM = WIDTH - 52                 -- beside the scroll bar
local WHITE, GREY, RED = { 1, 1, 1 }, { .5, .5, .5 }, { 1, .35, .35 }

local Todo = { rows = {}, unfolded = {}, seen = {} }
shared.Todo = Todo

local function List()
    local list = ForeverAltStatusList
    return type(list) == "table" and list.v == 1 and type(list.chars) == "table" and list or nil
end

-- Whoever is playing, as the list names them, and what it holds for them.
local function Mine(list)
    local guid, name = Str(Safe(UnitGUID, "player")), shared.Name()
    for who, char in pairs(list.chars) do
        if guid and char.guid == guid then return who, char end
    end
    return name, list.chars[name or ""]
end

---------------------------------------------------------------------------
-- What is ticked off
---------------------------------------------------------------------------
local function Ticks(who)
    local db = DB()
    if type(db.ticked) ~= "table" then db.ticked = {} end
    if type(db.ticked[who]) ~= "table" then db.ticked[who] = {} end
    return db.ticked[who]
end

-- Once the character was saved after that, the program knows better than the tick.
local function Done(who, char, entry)
    local ticked = DB().ticked
    local when = type(ticked) == "table" and type(ticked[who]) == "table" and ticked[who][entry.key]
    return type(when) == "number" and when > (char.at or 0)
end

local function Left(who, char)
    local left = 0
    for _, entry in ipairs(char.todo) do
        if not Done(who, char, entry) then left = left + 1 end
    end
    return left
end

-- Forget the ticks that have done their work.
local function Tidy(list)
    local ticked = type(DB().ticked) == "table" and DB().ticked or {}
    for who in pairs(ticked) do
        local char, keep = list.chars[who], {}
        for _, entry in ipairs(char and char.todo or {}) do
            if Done(who, char, entry) then keep[entry.key] = ticked[who][entry.key] end
        end
        ticked[who] = next(keep) and keep or nil
    end
end

---------------------------------------------------------------------------
-- The window
---------------------------------------------------------------------------
local function Words(parent, font)
    local words = parent:CreateFontString(nil, "ARTWORK", font)
    words:SetJustifyH("LEFT")
    return words
end

local function Build()
    local frame = CreateFrame("Frame", "ForeverAltStatusTodoFrame", UIParent, "BasicFrameTemplateWithInset")
    frame:SetSize(WIDTH, HEIGHT)
    local at = type(DB().window) == "table" and DB().window or {}
    frame:SetPoint(at[1] or "CENTER", UIParent, at[2] or "CENTER", at[3] or 0, at[4] or 0)
    frame:SetFrameStrata("HIGH")
    frame:SetToplevel(true)
    frame:SetMovable(true)
    frame:SetClampedToScreen(true)
    frame:EnableMouse(true)
    frame:RegisterForDrag("LeftButton")
    frame:SetScript("OnDragStart", frame.StartMoving)
    frame:SetScript("OnDragStop", function()
        frame:StopMovingOrSizing()
        local point, _, relative, x, y = frame:GetPoint(1)
        DB().window = { point, relative, x, y }
    end)
    tinsert(UISpecialFrames, "ForeverAltStatusTodoFrame")       -- Escape closes it
    local title = Words(frame, "GameFontHighlight")
    title:SetPoint("TOP", 0, -5)
    title:SetText("Forever Alt Status")
    local scroll = CreateFrame("ScrollFrame", nil, frame, "UIPanelScrollFrameTemplate")
    scroll:SetPoint("TOPLEFT", 14, -32)
    scroll:SetPoint("BOTTOMRIGHT", -34, 40)
    Todo.content = CreateFrame("Frame", nil, scroll)
    Todo.content:SetSize(ROOM, 1)
    scroll:SetScrollChild(Todo.content)
    Todo.foot = Words(frame, "GameFontDisableSmall")
    Todo.foot:SetPoint("BOTTOMLEFT", 14, 12)
    Todo.foot:SetWidth(WIDTH - 28)
    frame:SetScript("OnShow", function() Todo.Draw() end)
    frame:Hide()
    Todo.frame = frame
end

local function Row(n)
    local row = Todo.rows[n]
    if row then return row end
    row = CreateFrame("Button", nil, Todo.content)
    row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
    row.box, row.tick = row:CreateTexture(nil, "ARTWORK"), row:CreateTexture(nil, "OVERLAY")
    row.what, row.more = Words(row, "GameFontHighlight"), Words(row, "GameFontDisableSmall")
    row.tick:SetTexture("Interface\\Buttons\\UI-CheckBox-Check")
    row.tick:SetAllPoints(row.box)
    row.more:SetPoint("TOPLEFT", row.what, "BOTTOMLEFT", 0, -2)
    row:SetScript("OnClick", function() if row.click then row.click() end end)
    Todo.rows[n] = row
    return row
end

-- Rows are filled from the top. `line` = { what, more, colour, box = its texture, ticked, inset, gap above it, click }.
local function Fill(lines)
    local down = 0
    for n, line in ipairs(lines) do
        local row, left = Row(n), line.inset or 0
        down = down + (line.gap or 0)
        local text = left + (line.box and INDENT or 0)
        row.click = line.click
        row:EnableMouse(line.click ~= nil)
        row.box:SetShown(line.box ~= nil)
        row.tick:SetShown(line.ticked == true)
        if line.box then row.box:SetTexture(line.box) end
        row.box:SetSize(line.small and 14 or 20, line.small and 14 or 20)
        row.box:SetPoint("TOPLEFT", left + (line.small and 3 or 0), line.small and -4 or -1)
        row.what:SetPoint("TOPLEFT", text, -4)
        row.what:SetWidth(ROOM - text)
        row.what:SetText(line.what)
        row.what:SetTextColor(unpack(line.colour or WHITE))
        row.more:SetWidth(ROOM - text)
        row.more:SetText(line.more or "")
        row.more:SetShown((line.more or "") ~= "")
        local height = 8 + row.what:GetStringHeight() + ((line.more or "") ~= "" and 2 + row.more:GetStringHeight() or 0)
        row:SetSize(ROOM, height)
        row:SetPoint("TOPLEFT", 0, -down)
        row:Show()
        down = down + height
    end
    for n = #lines + 1, #Todo.rows do Todo.rows[n]:Hide() end
    Todo.content:SetHeight(math.max(1, down))
end

local function ClassColour(class)
    local colour = RAID_CLASS_COLORS and RAID_CLASS_COLORS[class or ""]
    return colour and { colour.r, colour.g, colour.b } or WHITE
end

local function Things(count)
    return count == 0 and "nothing to do" or count == 1 and "1 thing to do" or count .. " things to do"
end

local function Entries(lines, who, char, inset)
    for _, entry in ipairs(char.todo) do
        local done = Done(who, char, entry)
        lines[#lines + 1] = {
            what = entry.what, more = entry.where, inset = inset, box = "Interface\\Buttons\\UI-CheckBox-Up", ticked = done,
            colour = done and GREY or entry.bad and RED or WHITE,
            click = function()
                Ticks(who)[entry.key] = not done and time() or nil
                Todo.Draw()
            end }
    end
end

local function Head(who, char)
    return string.format("%s  %s", char.name or who, char.level or "")
end

function Todo.Draw()
    local list = List()
    if not list or not Todo.frame then return end
    local me, mine = Mine(list)
    local lines = {}
    if mine then
        lines[1] = { what = Head(me, mine), more = Things(Left(me, mine)), colour = ClassColour(mine.class) }
        Entries(lines, me, mine)
    else
        lines[1] = { what = me or "", more = "Not in the list yet. Log out once, so that the program can read this character." }
    end
    local own = #lines
    for _, who in ipairs(list.order or {}) do
        local char = list.chars[who]
        if char and char ~= mine and (char.todo[1] or char.rested) then
            local open = Todo.unfolded[who]
            local more = { Things(Left(who, char)) }
            if char.rested then more[#more + 1] = "rested XP is full" end
            if (char.place or "") ~= "" then more[#more + 1] = char.place end
            lines[#lines + 1] = {
                what = Head(who, char), more = table.concat(more, "  ·  "), colour = ClassColour(char.class), small = true,
                gap = #lines == own and 12 or nil,
                box = open and "Interface\\Buttons\\UI-MinusButton-Up" or "Interface\\Buttons\\UI-PlusButton-Up",
                click = function()
                    Todo.unfolded[who] = not open or nil
                    Todo.Draw()
                end }
            if open then Entries(lines, who, char, INDENT) end
        end
    end
    Fill(lines)
    local old = mine and (Todo.seen[me] or 0) > (mine.at or 0) + 60
    Todo.foot:SetText(old and "From before you last played this character. With the program open, /reload shows the newest list."
        or "Click a line to tick it off. Made by the program on your computer, " .. date("%d %b, %H:%M", list.made) .. ".")
end

function Todo.Toggle()
    if not List() then
        return Print("Your to-do list can be here too. In Forever Alt Status on your computer, click Show in the game under the "
            .. "characters, then type /reload here. /fas help lists what else you can type.")
    end
    if not Todo.frame then Build() end
    if Todo.frame:IsShown() then Todo.frame:Hide() else Todo.frame:Show() end
end

function ForeverAltStatus_OnAddonCompartmentClick(_, button)
    if button == "RightButton" and shared.Options then shared.Options.Open() else Todo.Toggle() end
end

---------------------------------------------------------------------------
-- At login
---------------------------------------------------------------------------
function Todo.Quiet()
    DB().quiet = not DB().quiet or nil
    Print(DB().quiet and "Nothing is said at login any more. /fas quiet brings it back." or "At login, this says how much there is to do.")
end

function Todo.Hello()
    local list = List()
    local me, mine = nil, nil
    if list then me, mine = Mine(list) end
    local left = mine and Left(me, mine) or 0
    if left > 0 and not DB().quiet then
        Print(string.format("%s on %s. /fas shows the list.", Things(left), mine.name or me))
    end
end

local frame = CreateFrame("Frame")
local handlers = {
    -- What was saved is here now, and nothing has been noted since.
    ADDON_LOADED = function(name)
        if name ~= "ForeverAltStatus" then return end
        for who, char in pairs(DB().chars) do
            Todo.seen[who] = type(char) == "table" and tonumber(char.seen) or nil
        end
    end,
    PLAYER_ENTERING_WORLD = function(login)
        if List() then pcall(Tidy, List()) end
        if login then shared.Soon("todo", Todo.Hello, 8) end
    end,
}
for event in pairs(handlers) do pcall(frame.RegisterEvent, frame, event) end
frame:SetScript("OnEvent", function(_, event, ...) handlers[event](...) end)

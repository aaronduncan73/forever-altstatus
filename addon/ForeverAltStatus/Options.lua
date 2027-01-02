-- What the addon records, each part with a switch: /fas options, the page in the game's own options, and a right-click on
-- the addon's line in the menu beside the minimap. Also /fas help.
--
-- Saved for everybody together: ForeverAltStatusDB.off = { [part] = true for each that is switched off }, or nothing.
-- Flights and the line at login kept the places they had before: flights.off (ForeverAltStatus.lua) and quiet (Todo.lua).
-- A part that is off records nothing more. What it has recorded stays.
local addon, A = ...
local DB, Print = A.DB, A.Print
local PROJECT = "https://github.com/aaronduncan73/forever-altstatus"

local Options = {}
A.Options = Options

-- part, its name, what it is
local PARTS = {
    { "play", "Where your play goes", "Time, XP, gold, kills, how long quests take, and dungeon runs." },
    { "items", "Bags, bank and mail", "What is in them. Your gear and gold are always noted." },
    { "shops", "Vendors and trainers", "What vendors charge, and what profession trainers teach." },
    { "flights", "Flight times", "How long each whole flight takes." },
    { "spots", "Places of quests", "Where you took a quest, handed it in, or found something for it." },
    { "boxes", "Mailboxes", "Where the ones stand that you open." },
}
local LOGIN = { "hello", "Say at login how much there is to do", "One line in the chat, when your to-do list has something for you." }

function Options.Shown(part)
    if part == "hello" then return not DB().quiet end
    return not A.Off(part)
end

-- Returns true when it only starts again with the next login or /reload.
function Options.Set(part, on)
    local db = DB()
    if part == "hello" then db.quiet = not on or nil return end
    if part == "flights" then return A.Flights.Switch(on) end
    local off = type(db.off) == "table" and db.off or {}
    off[part] = not on or nil
    db.off = next(off) and off or nil
    if part ~= "play" then return end
    if not on then A.Ledger.Close() end
    return on and not A.Ledger.data
end

-- For /fas status, the names of what is off.
function Options.Report()
    local names = {}
    for _, part in ipairs(PARTS) do
        if A.Off(part[1]) then names[#names + 1] = part[2] end
    end
    if #names > 0 then Print("Switched off: " .. table.concat(names, ", ") .. ". /fas options changes that.") end
    if not A.Off("play") and not A.Ledger.data then Print("Where your play goes is recorded again after /reload.") end
end

---------------------------------------------------------------------------
-- The page
---------------------------------------------------------------------------
local function Words(parent, font, text, under, gap)
    local words = parent:CreateFontString(nil, "ARTWORK", font)
    words:SetJustifyH("LEFT")
    words:SetWidth(560)
    if under then words:SetPoint("TOPLEFT", under, "BOTTOMLEFT", 0, -gap) else words:SetPoint("TOPLEFT", 16, -16) end
    words:SetText(text)
    return words
end

local function Build()
    local page = CreateFrame("Frame")
    page:Hide()
    page.boxes = {}
    local title = Words(page, "GameFontNormalLarge", "Forever Alt Status")
    local about = Words(page, "GameFontHighlightSmall", "Notes your characters for the program on your computer. "
        .. "Level, gear, gold, quests and professions are always noted. The rest you can switch off, for all your characters:", title, 8)
    local down = 0
    local function switch(part)
        local box = CreateFrame("CheckButton", nil, page, "UICheckButtonTemplate")
        box:SetSize(26, 26)
        box:SetPoint("TOPLEFT", about, "BOTTOMLEFT", 0, -10 - down)
        local name = page:CreateFontString(nil, "ARTWORK", "GameFontHighlight")
        name:SetPoint("TOPLEFT", box, "TOPRIGHT", 4, -2)
        name:SetText(part[2])
        local what = page:CreateFontString(nil, "ARTWORK", "GameFontDisableSmall")
        what:SetPoint("TOPLEFT", name, "BOTTOMLEFT", 0, -2)
        what:SetText(part[3])
        box:SetScript("OnClick", function(self)
            local later = Options.Set(part[1], self:GetChecked() and true or false)
            page.foot:SetText(later and "That starts after /reload, or when you next log in." or "")
        end)
        page.boxes[part[1]] = box
        down = down + 38
    end
    for _, part in ipairs(PARTS) do switch(part) end
    down = down + 10
    switch(LOGIN)
    page.foot = Words(page, "GameFontNormalSmall", "", about, 16 + down)
    Words(page, "GameFontDisableSmall", "What was recorded before stays. /fas help lists what you can type.\nThe program, and its licences: "
        .. PROJECT, page.foot, 10)
    page:SetScript("OnShow", function() Options.Draw() end)
    Options.page = page
end

function Options.Draw()
    for part, box in pairs(Options.page.boxes) do box:SetChecked(Options.Shown(part)) end
    Options.page.foot:SetText("")
end

-- The game calls this page's frame itself, so it only has to be there.
local function Register()
    if Options.page then return end
    Build()
    if Settings and Settings.RegisterCanvasLayoutCategory and Settings.RegisterAddOnCategory then
        local category = Settings.RegisterCanvasLayoutCategory(Options.page, "Forever Alt Status")
        Settings.RegisterAddOnCategory(category)
        Options.category = category
    end
end

function Options.Open()
    local category = Options.category
    if not (category and Settings.OpenToCategory) then return Print("This game version has no page for it. /fas help lists what you can type.") end
    -- The game doesn't let an addon open its options during a fight.
    if A.Safe(InCombatLockdown) then return Print("The options open after the fight.") end
    local ok, id = pcall(category.GetID, category)
    if not (ok and pcall(Settings.OpenToCategory, id)) then Print("Look for Forever Alt Status in the game's Options, under AddOns.") end
end

---------------------------------------------------------------------------
-- What can be typed
---------------------------------------------------------------------------
local COMMANDS = {
    { "/fas", "your to-do list" },
    { "/fas options", "choose what is recorded" },
    { "/fas status", "what is recorded, and what went wrong" },
    { "/fas quiet", "the line at login, off or on" },
    { "/fas flights off", "stop timing flights (on: start)" },
    { "/fas walk start", "record a walk (stop, pause, discard)" },
    { "/fas 2678", "what a vendor charges for that item ID" },
}

function Options.Help(unknown)
    Print(unknown and "There is no /fas " .. unknown:gsub("|", "||"):sub(1, 30) .. ". You can type:" or "You can type:")
    for _, line in ipairs(COMMANDS) do print("  |cffffd100" .. line[1] .. "|r  " .. line[2]) end
end

local frame = CreateFrame("Frame")
pcall(frame.RegisterEvent, frame, "ADDON_LOADED")
frame:SetScript("OnEvent", function(_, _, name)
    if name == addon then A.Run("options", Register) end
end)

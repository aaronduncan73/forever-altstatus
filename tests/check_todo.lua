-- Offline Lua 5.1 test of the to-do list in the game (/fas). Run from the repository root.
-- Every part of a window knows only the functions that the game's own has, so a wrong name fails here.
local PARTS = {
    Region = { "SetPoint", "SetSize", "SetWidth", "SetHeight", "SetAllPoints", "Show", "Hide", "SetShown", "IsShown", "GetPoint" },
    FontString = { "SetText", "SetTextColor", "SetJustifyH", "GetStringHeight" },
    Texture = { "SetTexture" },
    Frame = { "RegisterEvent", "SetScript", "CreateFontString", "CreateTexture", "SetFrameStrata", "SetToplevel", "SetMovable",
              "SetClampedToScreen", "EnableMouse", "RegisterForDrag", "StartMoving", "StopMovingOrSizing" },
    Button = { "SetHighlightTexture" }, ScrollFrame = { "SetScrollChild" } }
local frames, timers, now, said = {}, {}, 5000, {}
local does = {}
function does:SetPoint(point, ...) self.points[point] = { ... } end
function does:GetPoint() return "TOPLEFT", UIParent, "TOPLEFT", 30, -40 end
function does:SetSize(width, height) self.width, self.height = width, height end
function does:SetWidth(width) self.width = width end
function does:SetHeight(height) self.height = height end
function does:SetShown(shown)
    local was = self.shown
    self.shown = shown and true or false
    if self.shown and not was and self.OnShow then self.OnShow(self) end
end
function does:Show() self:SetShown(true) end
function does:Hide() self:SetShown(false) end
function does:IsShown() return self.shown end
function does:SetScript(name, run) self[name] = run end
function does:RegisterEvent(name) self.events[name] = true end
function does:SetText(text) self.text = text end
function does:SetTexture(path) self.path = path end
function does:SetTextColor(red) self.red = red end
function does:EnableMouse(on) self.mouse = on end
function does:GetStringHeight() return 12 * math.ceil(#self.text * 6 / assert(self.width, "no width to wrap at")) end
local function part(kind, ...)
    local known = {}
    for _, group in ipairs({ "Region", kind, ... }) do
        for _, name in ipairs(PARTS[group]) do known[name] = does[name] or function() end end
    end
    return setmetatable({ shown = true, points = {}, events = {} }, { __index = known })
end
function CreateFrame(kind, name, _, template)
    assert(not template or template == "BasicFrameTemplateWithInset" or template == "UIPanelScrollFrameTemplate", template)
    local frame = part("Frame", kind)
    frames[#frames + 1] = frame
    if name then _G[name] = frame end
    return frame
end
function does.CreateFontString() return part("FontString") end
function does.CreateTexture() return part("Texture") end
UIParent, UISpecialFrames, tinsert, date = {}, {}, table.insert, os.date
C_Timer = { After = function(_, fn) timers[#timers + 1] = fn end }
RAID_CLASS_COLORS = { MAGE = { r = .25, g = .78, b = .92 } }
SlashCmdList = {}
function print(text) said[#said + 1] = text end
function time() return now end
local who, guid = { "Ada", "Vale" }, "Player-1-0000000A"
function UnitName() return who[1], who[2] end
function UnitGUID() return guid end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 26 end
local function same(a, b) assert(a == b, tostring(a) .. " isn't " .. tostring(b)) end
local function send(event, ...)
    for _, frame in ipairs(frames) do if frame.events[event] then frame.OnEvent(frame, event, ...) end end
    local due = timers
    timers = {}
    for _, fn in ipairs(due) do fn() end
end
local function fas(text) said = {} SlashCmdList.FOREVERALTSTATUS(text or "") return said[1] end

-- Saved by the game before: Ada was last here at 4000. Two lines were ticked off after the program last read her, one before.
ForeverAltStatusDB = { chars = { ["Ada Vale"] = { seen = 4000 } },
                       ticked = { ["Ada Vale"] = { ["note:Buy arrows"] = 3990, bags = 1000, gone = 3995 }, ["Old One"] = { bags = 1 } } }
local ns = {}
for _, name in ipairs({ "LegacyIDs", "ForeverAltStatus", "Todo" }) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
send("ADDON_LOADED", "ForeverAltStatus")

-- Without a list it says how to get one, and no window opens.
assert(fas():find("click Show in the game", 1, true), said[1])
assert(not ForeverAltStatusTodoFrame)

-- The list, as the program writes it.
local function entry(key, what, where, bad) return { key = key, what = what, where = where, bad = bad } end
local function list(at, todo)
    ForeverAltStatusList = { v = 1, made = 4100, order = { "Bram Stone", "Ada Vale", "Cy Moss" }, chars = {
        ["Ada Vale"] = { name = "Ada", class = "MAGE", level = 26, guid = "Player-1-0000000A", at = at, place = "Darkshire", todo = todo },
        ["Bram Stone"] = { name = "Bram", class = "NONE", level = 9, guid = "", at = 100, place = "Goldshire", rested = true,
                           todo = { entry("mail", "Mail: 1 letter runs out in 2 days", nil, true) } },
        ["Cy Moss"] = { name = "Cy", class = "MAGE", level = 3, guid = "", at = 100, place = "", rested = false, todo = {} } } }
end
list(3980, { entry("bags", "Make room: no free bag slots"), entry("note:Buy arrows", "Buy arrows", "Your reminder"), entry("spells", "Learn 2 new spells: 4s",
                                                                                                                       "Zaldimar Wefhellt, Goldshire") })

-- At login: old ticks are forgotten, and one line says how much there is to do. Not after /reload, and not once it was told to be quiet.
said = {}
send("PLAYER_ENTERING_WORLD", true, false)
same(#said, 1)
assert(said[1]:find("2 things to do on Ada. /fas shows the list.", 1, true), said[1])
same(ForeverAltStatusDB.ticked["Ada Vale"]["note:Buy arrows"], 3990)
assert(not ForeverAltStatusDB.ticked["Ada Vale"].bags and not ForeverAltStatusDB.ticked["Ada Vale"].gone and not ForeverAltStatusDB.ticked["Old One"])
said = {}
send("PLAYER_ENTERING_WORLD", false, true)
same(#said, 0)
assert(fas("quiet"):find("Nothing is said at login", 1, true))
said = {}
send("PLAYER_ENTERING_WORLD", true, false)
same(#said, 0)
assert(fas(" QUIET "):find("At login, this says", 1, true))

-- The window: whoever is playing first, then the others that something waits for.
same(fas(), nil)
local window, rows, foot = ForeverAltStatusTodoFrame, ns.Todo.rows, ns.Todo.foot
local function shown()
    local out = {}
    for n, row in ipairs(rows) do if row.shown then out[n] = row.what.text end end
    return table.concat(out, " / ")
end
same(window.shown, true) same(UISpecialFrames[1], "ForeverAltStatusTodoFrame")
same(shown(), "Ada  26 / Make room: no free bag slots / Buy arrows / Learn 2 new spells: 4s / Bram  9")
same(rows[1].more.text, "2 things to do") same(rows[1].mouse, false) same(rows[1].what.red, .25)
same(rows[2].more.shown, false) same(rows[2].tick.shown, false)
same(rows[3].tick.shown, true) same(rows[3].what.red, .5)
same(rows[4].more.text, "Zaldimar Wefhellt, Goldshire")
same(rows[5].more.text, "1 thing to do  ·  rested XP is full  ·  Goldshire")
assert(foot.text:find("Click a line to tick it off. Made by the program on your computer, ", 1, true), foot.text)
local down = 0
for n, row in ipairs(rows) do                                   -- one below the other, with some room above the others
    same(-row.points.TOPLEFT[2], down + (n == 5 and 12 or 0))
    down = row.height - row.points.TOPLEFT[2]
end
same(ns.Todo.content.height, down)

-- A click ticks a line off, and another takes that back. Another character unfolds.
now = 5010
rows[2].OnClick() same(rows[2].tick.shown, true) same(ForeverAltStatusDB.ticked["Ada Vale"].bags, 5010) same(rows[1].more.text, "1 thing to do")
rows[2].OnClick() same(rows[2].tick.shown, false) same(ForeverAltStatusDB.ticked["Ada Vale"].bags, nil)
rows[5].OnClick()
same(rows[6].what.text, "Mail: 1 letter runs out in 2 days") same(rows[6].what.red, 1) same(rows[6].points.TOPLEFT[1], 0)
assert(rows[6].what.points.TOPLEFT[1] > rows[4].what.points.TOPLEFT[1])
rows[6].OnClick() same(rows[5].more.text, "nothing to do  ·  rested XP is full  ·  Goldshire")
rows[5].OnClick() same(rows[6].shown, false)
fas() same(window.shown, false)
ForeverAltStatus_OnAddonCompartmentClick() same(window.shown, true)

-- Dragged: it opens there again.
window.OnDragStop()
same(table.concat(ForeverAltStatusDB.window, " "), "TOPLEFT TOPLEFT 30 -40")

-- She logged out at 6000 and the program read that: what was ticked off then counts no more.
-- Another login later the program wasn't open, and it says that its list is from before.
list(6000, { entry("bags", "Make room: no free bag slots") })
ForeverAltStatusDB.ticked = { ["Ada Vale"] = { bags = 5990 } }
ns.Todo.Draw()
same(rows[2].tick.shown, false) same(shown(), "Ada  26 / Make room: no free bag slots / Bram  9")
ForeverAltStatusDB.chars["Ada Vale"].seen = 9000
send("ADDON_LOADED", "Another") ns.Todo.Draw()
assert(foot.text:find("Click a line", 1, true))
send("ADDON_LOADED", "ForeverAltStatus") ns.Todo.Draw()
assert(foot.text:find("From before you last played this character.", 1, true), foot.text)

-- Two characters can have one name: the game's own number tells them apart. Somebody new isn't in the list yet.
ForeverAltStatusList.chars["Ada (OTHER)"] = { name = "Ada (OTHER)", class = "MAGE", level = 40, guid = "Player-1-0000000B", todo = {} }
guid = "Player-1-0000000B"
ns.Todo.Draw() same(rows[1].what.text, "Ada (OTHER)  40") same(rows[1].more.text, "nothing to do")
who, guid = { "New" }, nil
ns.Todo.Draw() same(rows[1].what.text, "New")
assert(rows[1].more.text:find("Not in the list yet", 1, true))

-- A list from a later program than this addon knows is no list.
ForeverAltStatusList.v = 2
assert(fas():find("click Show in the game", 1, true))
io.write("The to-do list in the game: at login, its window, ticking off, other characters and an old list passed\n")

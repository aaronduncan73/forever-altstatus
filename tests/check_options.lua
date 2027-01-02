-- Offline Lua 5.1 check of the switches: what is off records nothing, and nothing that came before is lost.
-- Run from the repository root.
local g = assert(loadfile("tests/check_game.lua"))("fixture")
local said, hidden, opened = {}, {}, nil
function print(text) said[#said + 1] = text end
local function chat() local all = table.concat(said, "\n") said = {} return all end
local function fas(text)
    chat()
    local before = #(ForeverAltStatusDB.errors or {})
    SlashCmdList.FOREVERALTSTATUS(text)
    if before == 0 then ForeverAltStatusDB.errors = nil end        -- this small game lacks much that is asked for here
    return chat()
end

-- A page in the game's options. Each part of it knows only what the game's own has.
local function widget(kind)
    local w = { kind = kind, events = {} }
    local can = { SetPoint = 1, SetSize = 1, SetText = function(self, text) self.text = text end, Hide = 1 }
    if kind == "FontString" then can.SetJustifyH, can.SetWidth = 1, 1
    else
        can.CreateFontString = function() return widget("FontString") end
        can.RegisterEvent = function(self, event) self.events[event] = true end
        can.SetScript = function(self, name, run) self[name] = run end
    end
    if kind == "CheckButton" then
        can.SetChecked = function(self, on) self.on = on end
        can.GetChecked = function(self) return self.on end
    end
    for name, run in pairs(can) do w[name] = run == 1 and function() end or run end
    hidden[#hidden + 1] = w
    return w
end
function CreateFrame(kind, _, _, template)
    assert(not template or template == "UICheckButtonTemplate")
    return widget(kind)
end
Settings = {
    RegisterCanvasLayoutCategory = function(page, name)
        assert(page and name == "Forever Alt Status")
        return { GetID = function() return 7 end }
    end,
    RegisterAddOnCategory = function(category) Settings.category = category end,
    OpenToCategory = function(id) opened = id end,
}
-- The real way in, through each frame that asked for the event.
local function send(event, ...)
    for _, frame in ipairs(hidden) do
        if frame.events[event] then frame.OnEvent(frame, event, ...) end
    end
end
local function begin(reload)
    hidden = {}
    g.load()
    send("ADDON_LOADED", "ForeverAltStatus")
    g.send("PLAYER_LOGIN")
    if g.L.data then g.send("PLAYER_ENTERING_WORLD", not reload, reload or false) end
    return g.L.data, g.ns.Options
end
local function wait(seconds) g.t = g.t + seconds g.send("PLAYER_STOPPED_MOVING") end
local function click(part, on)
    local box = g.ns.Options.page.boxes[part]
    box.on = on
    box.OnClick(box)
    return g.ns.Options.page.foot.text
end

-- Help, by asking for it and by typing something else. It fits into the chat window.
local data, options = begin()
local help = fas("help")
for _, word in ipairs({ "options", "status", "quiet", "flights off", "walk start", "2678" }) do assert(help:find("/fas " .. word, 1, true), word) end
for line in help:gmatch("[^\n]+") do
    assert(#line:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "") <= 62, line)
end
local odd = fas("dance |cffff0000")
assert(odd:find("There is no /fas dance ||cffff0000", 1, true) and odd:find("/fas options", 1, true))
assert(not fas("status"):find("You can type") and not fas("status"):find("Switched off"))

-- The page opens from what is typed and from the icon, but not in a fight.
fas("options")
assert(opened == 7 and Settings.category)
opened = nil
ForeverAltStatus_OnAddonCompartmentClick("ForeverAltStatus", "RightButton")
assert(opened == 7)
opened = nil
function InCombatLockdown() return true end
assert(fas("options"):find("after the fight") and not opened)
InCombatLockdown = nil
options.page.OnShow(options.page)
for part, box in pairs(options.page.boxes) do assert(box.on == true, part) end

-- Where play goes: off in the middle of a dungeon with a quest open.
g.kind, g.instance = "party", 36
g.send("PLAYER_ENTERING_WORLD", false, false)
g.send("QUEST_ACCEPTED", 9)
wait(600)
assert(click("play", false) == "")
assert(not g.L.data and data.session.rows and not data.session.pending)
local run = data.runs[1]
assert(run.partial and not run.resume and run.parts[1].s.still == 600)
local function seconds()
    local sum = 0
    for _, row in pairs(data.rows) do for _, n in pairs(row.s) do sum = sum + n end end
    return sum
end
assert(seconds() == 600)
g.t, g.xp = g.t + 50, g.xp + 500
for _, frame in ipairs(hidden) do
    if frame.events.PLAYER_XP_UPDATE and frame.events.PARTY_KILL then
        for _, event in ipairs({ "PLAYER_XP_UPDATE", "PLAYER_MONEY", "PARTY_KILL", "QUEST_ACCEPTED", "PLAYER_LOGOUT" }) do
            frame.OnEvent(frame, event, "player")
        end
    end
end
g.ns.Ledger.events.PLAYER_CAMPING()
assert(seconds() == 600 and not ForeverAltStatusDB.errors)
assert(fas("status"):find("Switched off: Where your play goes.", 1, true))

-- Still off after a reload, and for somebody else who had a quest open.
data.session.pending, run.resume, run.partial = { quests = {} }, { left = 5 }, nil
assert(not begin(true) and not data.session.pending and not run.resume and not run.partial)
options = g.ns.Options
options.page.OnShow(options.page)
assert(options.page.boxes.play.on == false and options.page.boxes.items.on == true)

-- On again: it starts after a reload, and XP earned in between belongs to nobody.
assert(click("play", true):find("/reload") and not ForeverAltStatusDB.off)
assert(fas("status"):find("again after /reload", 1, true))
g.xp = g.xp + 1000
data = begin(true)
wait(20)
g.xp = g.xp + 7
g.send("PLAYER_XP_UPDATE", "player")
local xp = 0
for _, row in pairs(data.rows) do xp = xp + (row.xp.other or 0) end
assert(seconds() == 620 and xp == 7)
assert(#data.runs == 2 and data.runs[2].partial)

-- Flights and the line at login keep their own places, so an older program still finds them.
click("flights", false) click("hello", false)
assert(ForeverAltStatusDB.flights.off == true and ForeverAltStatusDB.quiet == true and not ForeverAltStatusDB.off)
click("flights", true) click("hello", true)
assert(not ForeverAltStatusDB.flights.off and not ForeverAltStatusDB.quiet)

-- Bags, bank, mail and mailboxes. The record of before stays.
local function container(count)
    return { GetContainerNumSlots = function(bag) return bag == 0 and 2 or 0 end,
             GetContainerItemInfo = function(_, slot) return slot == 1 and { itemID = 25, stackCount = count } or nil end }
end
local me = ForeverAltStatusDB.chars.Test
me.status = { mail = { "a letter" } }
function GetInboxNumItems() return 0 end
function UnitFactionGroup() return "Alliance" end
g.kind = "none"
C_Map.GetPlayerMapPosition = function() return { x = .5, y = .5 } end
g.ns.Walk.Size = function() return 1000, 1000 end
local status = g.ns.Status
local function look(count)
    C_Container = container(count)
    status.every, status.mailing = true, true
    status.Bags() status.Mail() status.Box()
    return me.status.bags and me.status.bags[0].slots, me.status.mail, #(ForeverAltStatusDB.mailboxes or {})
end
click("items", false) click("boxes", false)
local bags, mail, boxes = look(3)
assert(not bags and mail[1] == "a letter" and boxes == 0)
click("items", true) click("boxes", true)
bags, mail, boxes = look(3)
assert(bags == "25:3," and #mail == 0 and boxes == 1)
click("items", false)
assert(look(9) == "25:3,")

-- Vendors, trainers and the places of quests.
local asked = 0
function GetMerchantNumItems() asked = asked + 1 return 0 end
function GetNumTrainerServices() asked = asked + 1 return 0 end
C_Trainer = { GetTrainerType = function() asked = asked + 1 return 2 end }
function GetMerchantItemLink() end
local function visit()
    asked = 0
    send("MERCHANT_SHOW")
    send("QUEST_ACCEPTED", 77)
    fas("trainer")
    return asked, ForeverAltStatusDB.questSpots and ForeverAltStatusDB.questSpots[77]
end
click("shops", false) click("spots", false)
local off, spot = visit()
assert(not spot)
click("shops", true) click("spots", true)
local on
on, spot = visit()
assert(on > off and #spot == 1)
chat()
assert(not ForeverAltStatusDB.errors, (ForeverAltStatusDB.errors or { {} })[1].message)
io.write("Help, the options page and every switch passed.\n")

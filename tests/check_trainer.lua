-- Offline Lua 5.1 test of what profession trainers teach. Run from the repository root.
local frame = {}
function CreateFrame() return frame end
function frame:RegisterEvent(name) self[name] = true end
function frame:SetScript(_, handler) self.send = handler end
SlashCmdList = {}
local said = {}
function print(text) said[#said + 1] = text end
function time() return 1000 end
function UnitName() return "Ada", "Vale" end
Enum = { TrainerType = { General = 0, Talents = 1, Tradeskills = 2 } }
local kind = 2
C_Trainer = { GetTrainerType = function() return kind end }

-- What the trainer shows depends on the player's filters, as in the game.
local SERVICES = {
    { "Journeyman", "used" },                                                  -- a rank: no skill named
    { "Tailoring", "header" },
    { "Bolt of Woolen Cloth", "available", "Tailoring", 75, 100, "|Hitem:2997::::|h" },
    { "Heavy Woolen Cloak", "unavailable", "Tailoring", 100, 300 },
    { "Linen Belt", "used", "Tailoring", 15, 50, "|Hitem:7026::::|h" },
    { "Fishing Pole", "available", "Fishing", 1, 40 } }
local filters, wants = { available = true, unavailable = false, used = false }, "boolean"
function GetTrainerServiceTypeFilter(name) return filters[name] end
function SetTrainerServiceTypeFilter(name, on)
    assert(type(on) == wants, "Missing on/off parameter")
    filters[name] = on == true or on == 1
    frame.send(frame, "TRAINER_UPDATE")            -- the game says so at once
end
local function shown()
    local rows = {}
    for _, row in ipairs(SERVICES) do if row[2] == "header" or filters[row[2]] then rows[#rows + 1] = row end end
    return rows
end
function GetNumTrainerServices() return #shown() end
function GetTrainerServiceInfo(i) return shown()[i][1], shown()[i][2] end
function GetTrainerServiceSkillReq(i) return shown()[i][3], shown()[i][4] end
function GetTrainerServiceCost(i) return shown()[i][5] end
function GetTrainerServiceItemLink(i) return shown()[i][6] end
assert(loadfile("addon/ForeverAltStatus/ForeverAltStatus.lua"))("ForeverAltStatus", {})
local function open() frame.send(frame, "TRAINER_SHOW") return ForeverAltStatusDB and ForeverAltStatusDB.trainers or {} end
local function same(a, b) assert(a == b, tostring(a) .. " isn't " .. tostring(b)) end
local function untouched() return filters.available and not filters.unavailable and not filters.used end

-- A class trainer isn't noted, by either of the two things a client can say about it.
kind = 0
local classes = SERVICES
SERVICES = { { "Frostbolt", "available", nil, nil, 100 } }
assert(not next(open())) assert(untouched())
SERVICES, kind = classes, 2

-- Every service, whatever the filters hide, and the filters are left as they were.
local sewing = open().Tailoring
same(sewing["Bolt of Woolen Cloth"].item, 2997) same(sewing["Bolt of Woolen Cloth"].skill, 75)
same(sewing["Bolt of Woolen Cloth"].cost, 100) same(sewing["Bolt of Woolen Cloth"].seen, 1000)
same(sewing["Heavy Woolen Cloak"].skill, 100) assert(not sewing["Heavy Woolen Cloak"].item)
same(sewing["Linen Belt"].item, 7026)
assert(sewing.Journeyman, "a rank belongs to what most of the list is about") assert(not sewing.Tailoring)
same(ForeverAltStatusDB.trainers.Fishing["Fishing Pole"].cost, 40)
assert(untouched(), "the player's filters are put back")

-- An older client wants 1 and 0, and says in another way what kind of trainer this is.
ForeverAltStatusDB, wants, C_Trainer = nil, "number", nil
function IsTradeskillTrainer() return true end
assert(open().Tailoring["Heavy Woolen Cloak"]) assert(untouched())
ForeverAltStatusDB, IsTradeskillTrainer = nil, nil
assert(open().Tailoring["Heavy Woolen Cloak"], "a service that needs a profession is enough") assert(untouched())

-- When reading fails the player's filters are still put back, it says so, and the next visit works.
local info = GetTrainerServiceInfo
function GetTrainerServiceInfo() error("busy") end
ForeverAltStatusDB = nil
assert(not next(open())) assert(untouched()) assert(said[#said]:find("could not read this trainer"))
GetTrainerServiceInfo = info
assert(open().Tailoring["Linen Belt"])
io.write("Trainers: filters opened and put back, class trainers, ranks, older clients and a failed read passed\n")

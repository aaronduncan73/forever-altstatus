-- Known flight points: only learned nodes are kept, unlearned ones removed.
local frame = {}
function CreateFrame() return frame end
function frame:RegisterEvent(event) self[event] = true end
function frame:SetScript(_, handler) self.send = handler end
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 18 end
function time() return 500 end
function GetTime() return 30 end
SlashCmdList = {}
Enum = { FlightPathState = { Current = 0, Reachable = 1, Unreachable = 2 } }
function GetTaxiMapID() return 1415 end
local nodes = {
    { name = "Sentinel Hill, Westfall", nodeID = 4, state = 0 },
    { name = "Stormwind, Elwynn", nodeID = 2, state = 1 },
    { name = "Light's Hope Chapel, Eastern Plaguelands", nodeID = 67, state = 2 },
    { name = "zzOLDRiverglades, Farholde Keep", nodeID = 3207, state = 1 },
}
C_TaxiMap = { GetAllTaxiNodes = function() return nodes end }
local ns = {}
for _, name in ipairs({"LegacyIDs", "ForeverAltStatus"}) do
    assert(loadfile("addon/ForeverAltStatus/" .. name .. ".lua"))("ForeverAltStatus", ns)
end
ForeverAltStatusDB = ForeverAltStatusDB or {}
ForeverAltStatusDB.chars = ForeverAltStatusDB.chars or {}
-- A record saved by 1.9.0, which kept every node on the map.
ForeverAltStatusDB.chars.Ada = { taxi = {
    ["Light's Hope Chapel, Eastern Plaguelands"] = 67,
    ["zzOLDRiverglades, Farholde Keep"] = 3207,
    ["Booty Bay, Stranglethorn"] = 19,
} }
assert(frame.TAXIMAP_OPENED)
frame.send(frame, "TAXIMAP_OPENED")
local t = ForeverAltStatusDB.chars.Ada.taxi
assert(t["Sentinel Hill, Westfall"] == 4)
assert(t["Stormwind, Elwynn"] == 2)
assert(t["Light's Hope Chapel, Eastern Plaguelands"] == nil)
assert(t["zzOLDRiverglades, Farholde Keep"] == nil)
-- Not on this map: kept until a map that lists it says otherwise.
assert(t["Booty Bay, Stranglethorn"] == 19)
assert(ForeverAltStatusDB.chars.Ada.taxiAt == 500)
print("taxi checks passed")

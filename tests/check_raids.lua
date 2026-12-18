local f = {}
function CreateFrame() return f end
function f:RegisterEvent(event) self[event] = true end
function f:SetScript(_, handler) self.send = handler end
function UnitName() return "Ada" end
function UnitClass() return "Mage", "MAGE" end
function UnitLevel() return 60 end
function time() return 500 end
SlashCmdList = {}
assert(loadfile("addon/ForeverAltStatus/ForeverAltStatus.lua"))("ForeverAltStatus", {})
assert(f.UPDATE_INSTANCE_INFO)
f:send("UPDATE_INSTANCE_INFO") -- unsupported client
function GetNumSavedInstances() return 4 end
function GetSavedInstanceInfo(i)
    return "Raid"..i, 9999, i == 2 and 0 or 100, 1, i ~= 3, false, 0, i ~= 4
end
f:send("UPDATE_INSTANCE_INFO")
local c = ForeverAltStatusDB.chars.Ada
local old = c.raidLockouts
assert(old.Raid1 == 600 and not old.Raid2 and not old.Raid3 and not old.Raid4)
function GetSavedInstanceInfo() error("unavailable") end
f:send("UPDATE_INSTANCE_INFO")
assert(c.raidLockouts == old)
function GetNumSavedInstances() return 0 end
f:send("UPDATE_INSTANCE_INFO")
assert(next(c.raidLockouts) == nil)
print("raid snapshot OK")

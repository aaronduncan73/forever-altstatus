-- Synthetic merchant session, no client required. Lua 5.1.
local frame, ticks, vendor, zone = {}, {}, "Ada", "Duskwood"
local now, price, calls, walked, longest = 0, 100, 0, 0, 0
local output = print
local message = ""
function print(s) message = s end
function UnitName() return vendor end
function GetRealZoneText() return zone end
function time() return 100 + math.floor(now) end
function GetTime() return now end
function debugprofilestop() return os.clock() * 1000 end
function GetMerchantNumItems() calls = calls + 1 return 40 end
function GetMerchantItemLink(i)
    walked = walked + 1
    return "item:" .. i
end
function GetMerchantItemInfo(i)
    return "Test", nil, i == 1 and price or 300, 1
end
function CreateFrame() return frame end
function frame:RegisterEvent(n) self[n] = true end
function frame:SetScript(_, cb) self.send = cb end
SlashCmdList = {}
C_Timer = {After=function(delay, cb)
    ticks[#ticks+1] = {at=now+delay, cb=cb}
end}
local function timed(cb)
    local t = debugprofilestop()
    cb()
    longest = math.max(longest, debugprofilestop()-t)
end
local function advance(to)
    while ticks[1] and ticks[1].at <= to do
        local tick = table.remove(ticks, 1)
        now = tick.at
        timed(tick.cb)
    end
    now = to
end
local ns = {}
assert(loadfile("addon/ForeverAltStatus/Storage.lua"))("ForeverAltStatus", ns)
assert(loadfile("addon/ForeverAltStatus/ForeverAltStatus.lua"))("ForeverAltStatus", ns)
local function send(event)
    timed(function() frame:send(event) end)
end
SlashCmdList.FOREVERALTSTATUS("debug")
send("MERCHANT_SHOW")
local db = ForeverAltStatusDB
assert(db.vendor[1].price == 100)
for i=1,12 do
    advance(i/10)
    price = 100 + i
    send("MERCHANT_UPDATE")
end
advance(2.19)
local early = calls
advance(2.21)
output(string.format("Open + 12 updates: %d scans, %d items, longest callback %.3f ms",
                     calls, walked, longest))
assert(early == 1 and calls == 2 and walked == 80)
assert(db.vendor[1].price == 112)
SlashCmdList.FOREVERALTSTATUS("debug")
assert(message:match("Vendor scans 2, items 80, repriced 41, longest"))
output(message)
send("MERCHANT_UPDATE")
advance(3.3)
assert(calls == 3 and db.vendor[1].seen == 103)
price = 2
send("MERCHANT_UPDATE")
send("MERCHANT_CLOSED")
advance(5)
assert(calls == 3 and db.vendor[1].price == 112)
send("MERCHANT_SHOW")
send("MERCHANT_UPDATE")
vendor, price = "Bram", 1
send("MERCHANT_SHOW")
price = 3
advance(6.2)
assert(calls == 5 and db.vendor[1].price == 1)
assert(db.quotes[1]["Ada|Duskwood"].price == 2)
send("MERCHANT_UPDATE")
zone = "Elwynn"
advance(7.3)
assert(calls == 5 and not db.quotes[1]["Bram|Elwynn"])
send("MERCHANT_CLOSED")
SlashCmdList.FOREVERALTSTATUS("debug off")
assert(not db.vendorStats)
output("Stock bursts, buy, stale sessions, zone change and close passed")

for i=1,5 do
    vendor,price="Vendor"..i,10*i
    send("MERCHANT_SHOW")
end
local n=0
for _ in pairs(db.quotes[1]) do n=n+1 end
assert(n==3)
local best=db.vendor[1]
vendor,zone,price=best.vendor,best.zone,500
send("MERCHANT_SHOW")
assert(db.vendor[1].price==2)

-- VendorPrices: remember what each vendor charges, so the offline Alt status
-- window (Get-AltStatus.ps1 -Gui) can show the cost of
-- vendor-bought reagents. Nothing to do in game: open any vendor and every
-- item it sells for plain gold is noted (cheapest price seen wins).
--
-- Saved as VendorPricesDB.items[itemID] = {
--     name, price (copper for one purchase), stack (items per purchase),
--     vendor, zone, seen (time) }
--
-- /vendorprices         how many items are recorded
-- /vendorprices 2678    what is recorded for one item ID

local addonName = ...
local frame = CreateFrame("Frame")

local function Print(msg)
    print("|cff33ff99" .. addonName .. "|r: " .. msg)
end

-- Classic-era clients have GetMerchantItemInfo; newer ones moved it to
-- C_MerchantFrame.GetItemInfo, which returns a table. Accept either.
local function ItemInfo(index)
    if C_MerchantFrame and C_MerchantFrame.GetItemInfo then
        local info = C_MerchantFrame.GetItemInfo(index)
        if info then
            return info.name, info.price, info.stackCount, info.numAvailable, info.hasExtendedCost
        end
        return nil
    end
    local name, _, price, stack, available, _, _, extended = GetMerchantItemInfo(index)
    return name, price, stack, available, extended
end

local function Scan()
    VendorPricesDB = VendorPricesDB or {}
    VendorPricesDB.items = VendorPricesDB.items or {}
    local items = VendorPricesDB.items
    local vendor = UnitName("npc") or "?"
    local zone = GetRealZoneText and GetRealZoneText() or ""
    for i = 1, GetMerchantNumItems() do
        local link = GetMerchantItemLink(i)
        local id = link and tonumber(link:match("item:(%d+)"))
        local name, price, stack, available, extended = ItemInfo(i)
        -- Gold-only items. Limited stock (available ~= -1) is still a vendor
        -- price, so keep it too; only token/honour costs are skipped.
        if id and name and price and price > 0 and not extended then
            stack = (stack and stack > 0) and stack or 1
            local old = items[id]
            if not old or (price / stack) <= (old.price / (old.stack or 1)) then
                items[id] = { name = name, price = price, stack = stack,
                              vendor = vendor, zone = zone, seen = time() }
            else
                old.seen = time()
            end
        end
    end
end

frame:RegisterEvent("MERCHANT_SHOW")
frame:RegisterEvent("MERCHANT_UPDATE")
frame:SetScript("OnEvent", function()
    -- Item data can arrive a moment after the window opens; MERCHANT_UPDATE
    -- fires then, so scanning on both catches everything.
    Scan()
end)

SLASH_VENDORPRICES1 = "/vendorprices"
SlashCmdList.VENDORPRICES = function(msg)
    local items = (VendorPricesDB and VendorPricesDB.items) or {}
    local id = tonumber(msg or "")
    if id then
        local r = items[id]
        if r then
            Print(string.format("%s: %s for %d, from %s (%s)", r.name,
                GetCoinTextureString and GetCoinTextureString(r.price) or (r.price .. "c"),
                r.stack or 1, r.vendor or "?", r.zone or "?"))
        else
            Print("nothing recorded for item " .. id .. " yet")
        end
        return
    end
    local n = 0
    for _ in pairs(items) do n = n + 1 end
    Print(n .. " vendor item prices recorded. Visit any vendor to add more.")
end

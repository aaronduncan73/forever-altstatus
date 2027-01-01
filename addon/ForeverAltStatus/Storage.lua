-- Layout 2 adds addon, game, errors and chars[who].ledger. Old fields stay readable.
-- Histories use append or touched timestamps. Snapshot collections have finite game
-- domains and defensive ceilings at save. Never discard fields from a newer layout.
local addon, A = ...
local raw = pcall
local hidden = issecretvalue or function() return false end
local current, measured, calls = "general", 0, 0
local fallback = "1.23.0"
local function addonVersion()
    local read = C_AddOns and C_AddOns.GetAddOnMetadata or GetAddOnMetadata
    if read then
        local ok, value = raw(read, addon, "Version")
        if ok and not hidden(value) and type(value)=="string" and value~="" then return value end
    end
    return fallback
end
local version, migrated = addonVersion(), nil

local function stamp()
    local ok, t = raw(time)
    return ok and not hidden(t) and type(t) == "number" and t or 0
end

function A.Append(rows, row, limit)
    while #rows >= limit do table.remove(rows, 1) end
    rows[#rows+1] = row
    return row
end

-- Retain only the first failure for a task, never stack traces or input arguments.
local function fault(where, value)
    local db = ForeverAltStatusDB
    if type(db) ~= "table" then return end
    db.errors = db.errors or {}
    local at = stamp()
    for _, e in ipairs(db.errors) do
        if e.job == where and (e.addon or db.addon) == version then
            e.count, e.last, e.addon = e.count + 1, at, version
            return
        end
    end
    local msg = "Game function failed"
    if not hidden(value) and type(value) == "string" then
        msg = value:gsub("^.-:%d+:%s*", ""):gsub("[\r\n|]", " "):sub(1,160)
        if msg:find("[/\\]") then msg = "Game function failed (path omitted)" end
    end
    A.Append(db.errors, {job=where, count=1, at=at, last=at, addon=version, message=msg}, 50)
end

local function checked(ok, ...)
    if not ok then raw(fault, current, ...) end
    return ok, ...
end

function A.Try(fn, ...)
    return checked(raw(fn, ...))
end

local function clock()
    if not debugprofilestop then return end
    local ok, v = raw(debugprofilestop)
    if ok and not hidden(v) and type(v) == "number" then return v end
end

function A.Run(job, fn, ...)
    local outer, start = current, clock()
    current = job
    local ok, answer = A.Try(fn, ...)
    current = outer
    local finish = start and clock()
    if outer == "general" and finish and finish >= start then
        calls, measured = calls + 1, measured + finish - start
    end
    return ok, answer, finish and finish >= start and finish-start or nil
end

-- Explicit, reversible self-test. It never displaces a genuine diagnostic.
function A.TestError(clear)
    local db = A.DB()
    local errors = db.errors or {}
    local job = "diagnostic test"
    if clear then
        for i,e in ipairs(errors) do
            if e.job == job then table.remove(errors,i) break end
        end
        A.Print("Diagnostic test cleared.")
    elseif #errors < 50 and db.v == 2 then
        A.Run(job, error, "Deliberate test", 0)
        A.Print("Test recorded. Check /fas status, then /fas clear test.")
    else
        A.Print("Test skipped. Existing diagnostics retained.")
    end
end

function A.Diagnostics()
    local errors, summary = A.DB().errors or {}, {}
    for _, e in ipairs(errors) do summary[#summary+1] = e.job .. " (" .. e.count .. ")" end
    A.Print(#errors == 0 and "No recorded errors." or (#errors .. " jobs with errors: " .. table.concat(summary, ", ")))
    A.Print(calls > 0 and string.format("%.3f ms/handler, %.1f ms over %d calls.", measured/calls, measured, calls)
            or "Handler timing unavailable.")
end

function A.TrimQuotes(quotes)
    local keys = {}
    for k in pairs(quotes) do keys[#keys+1] = k end
    if #keys <= 3 then return end
    table.sort(keys, function(a,b)
        local x,y = quotes[a], quotes[b]
        local p,q = x.price / (x.stack or 1), y.price / (y.stack or 1)
        if p ~= q then return p < q end
        if x.seen ~= y.seen then return (x.seen or 0) > (y.seen or 0) end
        return tostring(a) < tostring(b)
    end)
    for i=4,#keys do quotes[keys[i]]=nil end
end

function A.Upgrade(db)
    if migrated == db or (db.v or 1) > 2 then return end
    if (db.v or 1) < 2 then
        for _, rows in pairs(db.quotes) do A.TrimQuotes(rows) end
    end
    -- A failure before the first DB() call already belongs to the new version.
    if db.errors then
        for i=#db.errors,1,-1 do
            if (db.errors[i].addon or db.addon) ~= version then table.remove(db.errors,i) end
        end
    end
    db.v, db.addon = 2, version
    if GetBuildInfo then
        local ok, game, build = A.Try(GetBuildInfo)
        if ok and A.Str(game) then db.game = game .. (A.Str(build) and "." .. build or "") end
    end
    migrated = db
end

-- Explicit limits for key-indexed saved collections. Ties use a stable key.
local function cap(rows, limit)
    if type(rows) ~= "table" then return end
    local n = 0
    for _ in pairs(rows) do n = n + 1 end
    if n <= limit then return end
    local keys = {}
    for k,v in pairs(rows) do
        local at = type(v) == "table" and (v.seen or v.at or v.updated)
        keys[#keys+1] = {key=k, at=type(at) == "number" and at or 0}
    end
    table.sort(keys,function(a,b)
        if a.at ~= b.at then return a.at > b.at end
        return tostring(a.key) < tostring(b.key)
    end)
    for i=limit+1,n do rows[keys[i].key] = nil end
end

local root = {chars=256, vendor=100000, quotes=100000, trainers=100, categories=4096,
              items=100000, factions=4096, questSpots=20000, ticked=256, mailboxes=300, errors=50}
local personal = {skills=512, professions=100, professionHigh=100, recipes=100, completed=50000,
                  quests=100, objectives=100, levels=100, taxi=1000, legacySpent=4096, raidLockouts=100, legacyNodes=4096, talents=16}

-- Expose the production ceilings to the offline save check.
A.SnapshotLimits = {root=root,personal=personal}

local function status(s)
    if not s then return end
    cap(s.gear, 32)
    cap(s.mail, 1000)
    cap(s.reps, 4096)
    for _, field in ipairs({"bags","bank"}) do
        cap(s[field], 100)
        for _, bag in pairs(s[field] or {}) do cap(bag.links, 512) end
    end
end

local function legacy(state)
    if not state then return end
    cap(state.achievements, 10000)
    cap(state.listed, 10000)
    cap(state.seen, 256)
    cap(state.explored, 256)
    cap(state.credit, 10000)
    for _, row in pairs(state.achievements or {}) do cap(row.criteria, 1024) end
    for _, rows in pairs(state.explored or {}) do cap(rows, 10000) end
    for _, rows in pairs(state.seen or {}) do cap(rows, 10000) end
end

function A.Limit(db)
    if db.v ~= 2 then return end
    legacy(db.legacy)
    for name,n in pairs(root) do cap(db[name], n) end
    for _, rows in pairs(db.ticked or {}) do cap(rows, 1000) end
    for _, rows in pairs(db.trainers) do cap(rows, 10000) end
    for _, c in pairs(db.chars) do
        status(c.status)
        for name,n in pairs(personal) do cap(c[name], n) end
        for _, book in pairs(c.recipes or {}) do cap(book.list, 10000) end
    end
end

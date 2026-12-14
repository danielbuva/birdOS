-- Build only, in the staged reader tree. Run the same pinned parser and
-- LuaJIT as the target. Never compile user input or load writable caches.
package.path = "frontend/?.lua;./?.lua"
local gettext = require("gettext")
local function literal(value)
    if type(value) == "number" then return tostring(value) end
    if type(value) == "string" then return string.format("%q", value) end
    assert(type(value) == "table")
    local keys, entries = {}, {}
    for key in pairs(value) do keys[#keys+1] = key end
    table.sort(keys)
    for i, key in ipairs(keys) do
        entries[i] = "[" .. literal(key) .. "]=" .. literal(value[key])
    end
    return "{" .. table.concat(entries, ",") .. "}"
end

local function compare(a, b)
    if type(a) ~= "table" then assert(a == b) return end
    for k, v in pairs(a) do compare(v, b[k]) end
    for k in pairs(b) do assert(a[k] ~= nil) end
end

for _, lang in ipairs(arg) do
    assert(lang:match("^[a-zA-Z_]+$"))
    gettext.getPlural = nil
    assert(gettext.changeLang(lang) ~= false and gettext.current_lang == lang)
    local plural = gettext.getPlural
    assert(not debug.getupvalue(plural, 1))
    -- Only data literals and the upstream validated plural calculation.
    local source = "return " .. literal(gettext.translation) .. "," .. literal(gettext.context)
        .. ",assert(loadstring(" .. literal(string.dump(plural, "sd")) .. "))"
    local bytes = string.dump(assert(loadstring(source)), "sd")
    local path = "l10n/" .. lang .. "/koreader.lj"
    local f = assert(io.open(path, "wb"))
    assert(f:write(bytes))
    assert(f:close())
    local translation, context, rule = assert(loadfile(path, "b"))()
    compare(gettext.translation, translation)
    compare(gettext.context, context)
    for n = 0, 1000 do assert(rule(n) == plural(n)) end
    for _, n in ipairs({10000, 100000, 1000000, 1000001}) do assert(rule(n) == plural(n)) end
end

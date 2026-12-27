require("setupkoenv")
-- Build only. Use the pinned LRU, disk cache and tile codec in a fresh
-- test directory. No SDL window or personal reader profile is involved.
if os.getenv("BIRD_READER_CACHE") then
    local lfs = require("libs/libkoreader-lfs")
    local md5 = require("ffi/sha2").md5
    local root = assert(os.getenv("KO_HOME")) .. "/probe"
    local folder = root .. "/cache/"
    assert(lfs.mkdir(root) and lfs.mkdir(folder))
    G_defaults = {readSetting=function(_, name)
        if name == "DGLOBAL_CACHE_FREE_PROPORTION" then return 0.1 end
        return 8 * 1024 * 1024
    end}
    package.loaded["document/canvascontext"] = {
        getWidth=function() return 720 end, getHeight=function() return 480 end,
    }
    package.loaded.datastorage = {getDataDir=function() return root end}
    local cache = require("document/doccache")
    local Tile = require("document/tilecacheitem")
    local BB = require("ffi/blitbuffer")
    local function page(key, n)
        local tile = Tile:new{persistent=true, doc_path="book.pdf", size=512,
            pageno=n, created_ts=10, excerpt={x=0,y=0}, bb=BB.new(8,8)}
        tile.bb:fill(BB.Color8(123))
        cache:insert(key, tile)
        return tile.cache_key
    end
    cache:serialize("novel.epub")
    assert(not cache.cached)
    local top = page("top", 5)
    page("lower", 6)
    page("hint", 7)
    local path = folder .. md5("top")
    cache:serialize("other.pdf", top)
    cache:serialize("book.pdf", top, 11)
    assert(not lfs.attributes(path))
    cache:serialize("book.pdf", top, 10)
    assert(lfs.attributes(path) and not lfs.attributes(folder .. md5("lower")))
    cache:clear()
    local reopened = assert(cache:check("top", Tile))
    assert(reopened.pageno == 5 and reopened.cache_key == top)
    cache:clear()
    cache:clearDiskCache()
    cache:serialize("book.pdf", top)
    assert(not lfs.attributes(path))
    -- A file can disappear between enumeration and loading.
    assert(io.open(path, "wb")):close()
    cache:refreshSnapshot()
    assert(os.remove(path))
    assert(not cache:check("top", Tile))
    local function seed(name)
        local f = assert(io.open(folder .. name, "wb"))
        assert(f:write(string.rep("x", 2048)))
        assert(f:close())
    end
    seed(md5("old"))
    seed("retained")
    cache:refreshSnapshot()
    cache.size = 1500
    cache:serialize("book.pdf", page("latest", 9))
    assert(lfs.attributes(folder .. md5("latest")))
    assert(lfs.attributes(folder .. "retained") and not lfs.attributes(folder .. md5("old")))
    print("Reader cache ownership and reopen passed")
    return
end
-- What the reader keeps about a book is data. It can arrive with somebody
-- else's book, so nothing in it may run. KO_HOME must be empty.
if os.getenv("BIRD_READER_DATA") then
    local lfs = require("libs/libkoreader-lfs")
    local ffiutil = require("ffi/util")
    local home = assert(os.getenv("KO_HOME"))
    local books = home .. "/books"
    assert(lfs.mkdir(books) and lfs.mkdir(books .. "/a.sdr"))
    G_defaults = require("luadefaults"):open()
    local LuaSettings = require("luasettings")
    G_reader_settings = LuaSettings:open(home .. "/settings.reader.lua")
    local DocSettings = require("docsettings")
    local function put(path, text)
        local f = assert(io.open(path, "wb"))
        assert(f:write(text))
        assert(f:close())
        return path
    end
    local book = put(books .. "/a.epub", "book")
    local notes = books .. "/a.sdr/metadata.epub.lua"
    local custom = books .. "/a.sdr/custom_metadata.lua"

    -- A position written by the reader comes back, also from its backup and
    -- from files made by other versions.
    local saved = DocSettings:open(book)
    saved:saveSetting("last_xpointer", "/body/p[3]/text().7")
    saved:saveSetting("percent_finished", 0.25)
    saved:saveSetting("annotations", {{text="a \"quote\"\nand é", page=-3, on=true}})
    assert(saved:flush())
    local function same()
        local again = DocSettings:open(book)
        assert(again:readSetting("last_xpointer") == "/body/p[3]/text().7")
        assert(again:readSetting("percent_finished") == 0.25)
        local note = again:readSetting("annotations")[1]
        assert(note.text == "a \"quote\"\nand é" and note.page == -3 and note.on == true)
    end
    same()
    assert(os.rename(notes, notes .. ".old"))
    same()
    assert(os.rename(notes .. ".old", notes))
    local f = assert(io.open(notes, "rb"))
    local text = f:read("*a")
    f:close()
    put(notes, "-- we can read Lua syntax here!\n" .. text)
    same()
    put(notes, "\239\187\191" .. text)
    same()

    -- Each of these is refused and leaves no trace.
    local refused = {
        "_G.bird_ran = true return {a=1}",
        "return {a=1, b=function() end}",
        "local t = {a=1} function t.b() end return t",
        "return {a=os.time()}",
        "return {a=require('ffi')}",
        "return 'text'",
        string.dump(function() bird_ran = true return {a=1} end),
        string.dump(function() return {a=1} end),
    }
    local function clean(data, what)
        assert(rawget(_G, "bird_ran") == nil, "ran: " .. what)
        assert(data.a == nil and data.b == nil, "accepted: " .. what)
    end
    for i, code in ipairs(refused) do
        for _, path in ipairs({notes, notes .. ".old", books .. "/a.sdr/a.epub.lua",
                               book .. ".kpdfview.lua"}) do
            os.remove(notes)
            put(path, code)
            clean(DocSettings:open(book).data, i .. " " .. path)
            os.remove(path)
        end
        put(custom, code)
        clean(DocSettings.openSettingsFile(custom).data, i .. " custom")
        os.remove(custom)
        local plain = put(home .. "/plain.lua", code)
        clean(LuaSettings:open(plain).data, i .. " settings")
        put(plain .. ".old", code)
        clean(LuaSettings:open(plain).data, i .. " settings backup")
        os.remove(plain)
        os.remove(plain .. ".old")
    end

    -- A name set by a file stays in that file.
    put(notes, "bird_ran = true return {c=1}")
    local kept = DocSettings:open(book).data
    clean(kept, "a name")
    assert(kept.c == 1)

    -- Forgetting a book clears its page cache and no other file.
    local cache = home .. "/cache/cr3cache"
    assert(lfs.mkdir(cache))
    local function forget(path)
        put(notes, string.format("return {a=1, cache_file_path=%q}", path))
        DocSettings.updateLocation(book)
        assert(not lfs.attributes(notes))
        lfs.mkdir(books .. "/a.sdr")
    end
    local page = put(cache .. "/a.epub.1.cr3", "page")
    forget(page)
    assert(not lfs.attributes(page))
    local other = put(books .. "/other", "keep")
    forget(other)
    forget(cache .. "/../../books/other")
    assert(lfs.attributes(other))

    -- A dictionary may bring a function that tidies its text, and only that.
    local tidy = put(home .. "/dict.lua", [[
        local n = 0
        return function(html)
            n = n + 1
            return (html:gsub("<hr>", string.format("<hr/>%d", n)))
        end]])
    assert(LuaSettings.readTextFunction(tidy)("a<hr>", "/") == "a<hr/>1")
    put(tidy, "bird_ran = true return function(s) string.gsub = nil return tostring(os or io or require or _G or getmetatable) end")
    assert(LuaSettings.readTextFunction(tidy)("") == "nil" and string.gsub)
    assert(rawget(_G, "bird_ran") == nil)
    put(tidy, string.dump(function() return tostring end))
    assert(not LuaSettings.readTextFunction(tidy))

    -- Plugins' own starting values are part of the reader and may be compiled.
    -- A card can hold an untouched copy of them, which is made again as data.
    local settings = require("datastorage"):getSettingsDir()
    package.loaded.device = setmetatable({}, {__index=function()
        return function() return false end
    end})
    for _, name in ipairs({"gestures", "hotkeys"}) do
        local defaults = "plugins/" .. name .. ".koplugin/defaults.lua"
        local copy = settings .. "/" .. name .. ".lua"
        ffiutil.copyFile(defaults, copy)
        local opened = LuaSettings:openWithDefaults(copy, defaults)
        local expected = dofile(defaults)
        assert(next(expected))
        for mode in pairs(expected) do assert(type(opened.data[mode]) == "table") end
        for mode in pairs(expected) do assert(type(LuaSettings:open(copy).data[mode]) == "table") end
        put(copy, "return {mine=true}")
        assert(LuaSettings:openWithDefaults(copy, defaults).data.mine)
    end
    print("Reader data is read as data")
    return
end
if os.getenv("BIRD_READER_INPUT") then
    local gettext = require("gettext")
    local language = require("ui/language")
    local choices = language:getLangMenuTable().sub_item_table
    assert(choices[1].text == language:getLanguageName("C"))
    local vi = io.open("l10n/vi/koreader.lj", "rb")
    if vi then
        vi:close()
        for _, id in ipairs({"vi", "vi_VN"}) do
            gettext.changeLang(id)
            assert(gettext.current_lang == id and gettext("Language") == "Ngôn ngữ")
        end
    else
        assert(not io.open("l10n/vi_VN/koreader.lj", "rb"))
    end
    local spanish = io.open("l10n/es/koreader.lj", "rb")
    if spanish then
        spanish:close()
        gettext.changeLang("es")
        assert(gettext.current_lang == "es" and gettext("Language") == "Idioma")
        assert(gettext.getPlural(1) == 0 and gettext.getPlural(2) == 1)
    end
    for _, target in ipairs({"C", "missing"}) do
        -- Even an English-only image must discard a previous plural rule.
        gettext.getPlural = function() return 0 end
        local japanese = io.open("l10n/ja/koreader.lj", "rb")
            or io.open("l10n/ja/koreader.po", "rb")
        if japanese then
            japanese:close()
            gettext.changeLang("ja")
            assert(gettext.current_lang == "ja" and gettext.getPlural(2) == 0)
        end
        gettext.changeLang(target)
        assert(gettext.current_lang == "C")
        for n = 0, 2 do
            assert(gettext.ngettext("one", "many", n) == (n == 1 and "one" or "many"))
        end
    end
    assert(gettext.changeLang("../koreader") == false)
    assert(gettext.changeLang("missing") == false)
    assert(gettext.current_lang == "C" and gettext("Language") == "Language")
end
local ffi = require("ffi")
local mupdf = require("ffi/mupdf")
local dc = require("ffi/drawcontext").new()
local html = "<html><body><h1>birdOS</h1><p>Reader test</p></body></html>"
local doc = mupdf.openDocumentFromText(html, "text/html")
doc:layoutDocument(720, 480, 18)
assert(doc:getPages() == 1)
local page = doc:openPage(1)
local pixels = page:draw_new(dc, 720, 480, 0, 0)
local bytes = ffi.string(pixels.data, 720 * 480)
assert(bytes:find("[^\255]") and bytes:find("\255"))
if os.getenv("BIRD_READER_PIXELS") then
    local output = assert(io.open(os.getenv("BIRD_READER_PIXELS"), "wb"))
    assert(output:write(bytes))
    assert(output:close())
end
pixels:free()
page:close()
doc:close()
print("MuPDF rendered a nonempty page")
-- Two comics in the older RAR form, made for this: "É 2" is black and comes first in the file, "É 1" is white.
-- One keeps its names in Unicode, one in the letters of an old PC. The first stayed shut and the second ended the
-- reader until bird-comic-names.patch and bird-names.patch.
for _, comic in ipairs({
    "526172211a0700cf907300000d00000000000000104e74008239000f0000000f0000000285e09b6600002158143019002000" ..
    "00005f20322e70626d0000aac900200032002e00a8700062006d005034203820380affffffffffffffff7d8674008239000f" ..
    "0000000f00000002f0e0fd220000215814301900200000005f20312e70626d0000aac900200031002e00a8700062006d0050" ..
    "34203820380a0000000000000000c43d7b00400700",
    "526172211a0700cf907300000d0000000000000089a074008027000f0000000f0000000285e09b6600002158143007002000" ..
    "00009020322e70626d5034203820380affffffffffffffff5a2474008027000f0000000f00000002f0e0fd22000021581430" ..
    "0700200000009020312e70626d5034203820380a0000000000000000c43d7b00400700",
}) do
    local file = comic:gsub("%x%x", function(byte) return string.char(tonumber(byte, 16)) end)
    doc = mupdf.openDocumentFromText(file, "a.cbr")
    assert(doc:getPages() == 2)
    for n, shade in ipairs({255, 0}) do
        page = doc:openPage(n)
        pixels = page:draw_new(dc, 4, 4, 0, 0)
        assert(ffi.cast("unsigned char *", pixels.data)[2 * pixels.stride + 2] == shade, "a comic's page is wrong")
        pixels:free()
        page:close()
    end
    doc:close()
end
print("MuPDF opened two comics")
local cre = require("libs/libkoreader-cre")
cre.initCache(assert(os.getenv("KO_HOME")), 1024*1024, true, 40)
cre.registerFont("./fonts/freefont/FreeSerif.ttf")
local reader = cre.newDocView(720, 480, 1)
assert(reader:loadDocument(arg[1], false))
reader:renderDocument()
assert(reader:getPages() > 0)
reader:close()
print("CoolReader laid out text")

-- Exercise KOReader's real event queue with SDL's virtual joystick backend.
if not os.getenv("BIRD_READER_INPUT") then return end
local S = require("ffi/SDL2_0")
local SDL = require("ffi/util").loadSDL2()
ffi.cdef[[
typedef struct {
    uint16_t version, type, naxes, nbuttons, nhats, vendor_id, product_id, padding;
    uint32_t button_mask, axis_mask;
    const char *name;
    void *userdata;
    void *callbacks[6];
} SDL_VirtualJoystickDesc;
int SDL_JoystickAttachVirtualEx(const SDL_VirtualJoystickDesc *);
SDL_GameController *SDL_GameControllerFromInstanceID(SDL_JoystickID);
int SDL_JoystickDetachVirtual(int);
int SDL_JoystickSetVirtualButton(SDL_Joystick *, int, uint8_t);
]]
assert(SDL.SDL_Init(SDL.SDL_INIT_GAMECONTROLLER) == 0)
S.w, S.win_w, S.h, S.win_h = 720, 720, 480, 480
local function drain()
    local events = {}
    while true do
        local ok, result = S.waitForEvent(0, 1000)
        if ok then
            for _, ev in ipairs(result) do table.insert(events, ev) end
        elseif result == ffi.C.ETIME then
            return events
        end
    end
end
local function attach(name, kind)
    local desc = ffi.new("SDL_VirtualJoystickDesc", {version=1, type=kind or 0, nbuttons=17, name=name})
    local index = SDL.SDL_JoystickAttachVirtualEx(desc)
    assert(index >= 0)
    local joystick = SDL.SDL_JoystickOpen(index)
    assert(joystick ~= nil)
    drain()
    return index, joystick
end
local function key(joystick, button, value, code)
    assert(SDL.SDL_JoystickSetVirtualButton(joystick, button, value) == 0)
    local events = drain()
    if not code then assert(#events == 0) return end
    assert(#events == 1 and events[1].code == code and events[1].value == value,
           ("button %d expected %d, got %s"):format(button, code, events[1] and events[1].code or "none"))
end
local other, pad = attach("External")
for _ = 1, 2 do
    local id, h700 = attach("H700 Gamepad", 1)
    local instance = SDL.SDL_JoystickInstanceID(h700)
    assert(S.controller ~= nil and SDL.SDL_GameControllerFromInstanceID(instance) == S.controller)
    for button, code in pairs({[1]=13, [3]=13, [4]=1073741904, [5]=1073741903,
        [6]=1073741904, [7]=1073741903, [8]=27, [9]=1073741882, [13]=1073741906,
        [14]=1073741905, [15]=1073741887, [16]=1073741888}) do
        key(h700, button, 1, code)
        key(h700, button, 0, code)
    end
    key(h700, 0, 1)
    key(h700, 0, 0)
    key(pad, 1, 1, 27)
    key(pad, 1, 0)
    SDL.SDL_JoystickClose(h700)
    assert(SDL.SDL_JoystickDetachVirtual(id) == 0)
    drain()
    assert(SDL.SDL_GameControllerFromInstanceID(instance) == nil, "removed controller still open")
    assert(S.controller == nil)
end
SDL.SDL_JoystickClose(pad)
assert(SDL.SDL_JoystickDetachVirtual(other) == 0)
-- An exit request is not a key: KOReader discards those while opening a book.
ffi.cdef("int raise(int);")
assert(ffi.C.raise(15) == 0)
local quit = drain()
assert(#quit == 1 and quit[1].type == ffi.C.EV_SDL and quit[1].code == SDL.SDL_QUIT)
SDL.SDL_Quit()
print("Reader controller reconnect and external input passed")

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

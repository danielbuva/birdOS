"""Private image composition. Never run against a writable user profile."""
from pathlib import Path
import re
import subprocess
import sys

# UI resources only. Keep content fonts, dictionaries, subtitle tracks,
# keyboard layouts and the emulated PSP's language independent.
# One selection can need several regional or direction variants.
CATALOGS = {
    "en": ("C", "en_US"), "en-GB": ("en_GB", "en_US"),
    "ar": ("ar", "ar_AE"), "ca": ("ca", "ca_ES"),
    "cs": ("cs", "cz_CZ"), "de": ("de", "de_DE"),
    "es": ("es", "es_ES es_LA"), "fa": ("fa", "fa_IR"),
    "fi": ("fi", "fi_FI"), "fr": ("fr", "fr_FR"),
    "he": ("he", "he_IL"), "hr": ("hr", "hr_HR"),
    "hu": ("hu", "hu_HU"), "it": ("it_IT", "it_IT"),
    "ja": ("ja", "ja_JP"), "ko": ("ko_KR", "ko_KR"),
    "nl": ("nl_NL", "nl_NL"), "pl": ("pl", "pl_PL"),
    "pt-BR": ("pt_BR", "pt_BR"), "pt-PT": ("pt_PT", "pt_PT"),
    "ro": ("ro", "ro_RO"), "ru": ("ru", "ru_RU"),
    "sv": ("sv", "sv_SE"), "tr": ("tr", "tr_TR"),
    "uk": ("uk", "uk_UA"), "vi": ("vi", "vi_VN"),
    "zh-Hans": ("zh_CN", "zh_CN"), "zh-Hant": ("zh_TW", "zh_TW"),
    "bg": ("bg_BG", "bg_BG"), "el": ("el", "gr_EL"),
    "gl": ("gl", "gl_ES"), "lt": ("lt_LT", "lt-LT"),
    "nb": ("nb_NO", "no_NO"), "ro-MD": ("ro_MD", "ro_RO"),
    # An empty side has no upstream resource. Always keep English there.
    "eo": ("eo", ""), "eu": ("eu", ""),
    "hi": ("hi", ""), "ka": ("ka", ""), "lv": ("lv", ""),
    "sk": ("sk", ""), "sr": ("sr", ""),
    "az": ("", "az_AZ"), "jv": ("", "jv_ID"), "lo": ("", "lo_LA"),
    "duri": ("", "dr_ID"), "ku": ("", "ku_SO"),
    "th": ("", "th_TH"), "tl": ("", "tg_PH"),
    "km": ("", "km_KH"), "nn": ("", "nn_NO"),
    # Keep these reader catalogs for existing preferences. The upstream
    # menu does not offer them, so do not synthesize menu entries.
    "be": ("be", "be_BY"), "da": ("da", "da_DK"),
    "id": ("id", "id_ID"), "ms": ("ms", "ms_MY"),
}
HIDDEN_READER = {"be", "da", "id", "ms"}
# Pinned koreader-translations f00869ff: no picker or visible menu entry.
# The unpruned multilingual image still serves these saved preferences.
LEGACY_READER = {"af_ZA", "bn", "cy", "et", "ia", "ie", "or", "si"}
MENU_ITEM = re.compile(r'^ +self:genLanguageSubItem\("([^"]+)"\),$', re.M)


def selection(spec):
    if spec == "all":
        return None
    tags = spec.split(",")
    if len(tags) != len(set(tags)) or not set(tags) <= CATALOGS.keys():
        raise ValueError("choose all or a list of distinct supported languages")
    pairs = [CATALOGS[tag] for tag in {"en", *tags}]
    return {k for k, _ in pairs if k}, {p for _, codes in pairs for p in codes.split()}


def check_repertoire(usr):
    # Check the actual pinned trees before pruning. A provider update
    # should not silently make a language exclusive to the full image.
    reader, psp = selection(",".join(CATALOGS))
    ko = usr / "lib/koreader"
    items = MENU_ITEM.findall((ko / "frontend/ui/language.lua").read_text())
    files = {p.stem for p in (usr / "config/ppsspp/assets/lang").glob("*.ini")}
    catalogs = {p.parent.name for p in (ko / "l10n").glob("*/koreader.po")}
    if (files != psp or set(items) != (reader - HIDDEN_READER) | {"vi_VN"}
            or not (reader - {"C"}) <= catalogs):
        raise ValueError("review pinned language choices and regional aliases")


def compose(usr, spec):
    selected = selection(spec)
    ko = usr / "lib/koreader"
    # Match UI direction to gettext when a saved catalog is unavailable,
    # including after a change to the upstream multilingual repertoire.
    main = ko / "reader.lua"
    before = "    _.changeLang(lang_locale)"
    code = main.read_text()
    if code.count(before) != 1:
        raise ValueError("review KOReader language and bidi setup")
    if selected is not None:
        filter_catalogs(usr, ko, *selected)
    main.write_text(code.replace(before, "    if _.changeLang(lang_locale) == false then lang_locale = 'C' end"))


def filter_catalogs(usr, ko, reader, psp):
    lang = usr / "config/ppsspp/assets/lang"
    menu = ko / "frontend/ui/language.lua"
    source = menu.read_text()
    catalogs = {f.parent.name: f for f in (ko / "l10n").glob("*/koreader.po")}
    ini = {f.stem: f for f in lang.glob("*.ini")}
    if not (reader - HIDDEN_READER <= set(MENU_ITEM.findall(source)) and reader - {"C"} <= catalogs.keys()
            and psp <= ini.keys()):
        raise ValueError("missing pinned translation or language menu entry")
    menu.write_text(MENU_ITEM.sub(lambda m: m[0] if m[1] in reader else "", source))
    for key, path in catalogs.items():
        if key not in reader:
            path.unlink()
            path.parent.rmdir()
    for key, path in ini.items():
        if key not in psp:
            path.unlink()


def prepare(ko):
    # The cross sysroot and builder are both AArch64. Invoke the explicit
    # loader to avoid using the host libc or a different LuaJIT ABI.
    files = sorted((ko / "l10n").glob("*/koreader.po"))
    if files:
        lib = "/work/root/target/usr/lib"
        subprocess.run([lib + "/ld-linux-aarch64.so.1", "--library-path", lib, "./luajit",
                        "/recipe/reader-catalogs.lua", *(f.parent.name for f in files)],
                       cwd=ko, check=True, env={"LC_ALL": "C"})
    compiled_reader(ko)
    for path in files:
        path.unlink()
    # Two existing menu IDs, one translation. Also serve saved vi_VN
    # preferences on selective builds that offer just the primary ID.
    vietnamese = ko / "l10n/vi/koreader.lj"
    if vietnamese.is_file():
        alias = ko / "l10n/vi_VN/koreader.lj"
        alias.parent.mkdir()
        alias.hardlink_to(vietnamese)


def compiled_reader(ko):
    path = ko / "frontend/gettext.lua"
    source = path.read_text()
    # reader.patch now resets the plural rule before every early return.
    # Retain the same correction for verified older base reader trees.
    reset = '    GetText.current_lang = "C"'
    if source.count(reset) != 1:
        raise ValueError("review reader language fallback")
    corrected = "    GetText.getPlural = nil\n" + reset
    if corrected not in source:
        source = source.replace(reset, corrected)
    marker = '    local file = GetText.dirname .. "/" .. new_lang .. "/" .. GetText.textdomain .. ".po"'
    if source.count(marker) != 1:
        raise ValueError("review reader catalog lookup")
    # Only fixed, read-only SYSTEM catalogs may contain executable chunks.
    # Plugin domains and user directories retain the unmodified data parser.
    path.write_text(source.replace(marker, '''    if GetText.dirname == "l10n" and GetText.textdomain == "koreader" then
        if not new_lang:match("^[a-zA-Z_]+$") then return false end
        local catalog = loadfile("/usr/lib/koreader/l10n/" .. new_lang .. "/koreader.lj", "b")
        if not catalog then return false end
        GetText.translation, GetText.context, GetText.getPlural = catalog()
        GetText.current_lang = new_lang
        return
    end
''' + marker))


if __name__ == "__main__":
    # Limit pruning to the disposable Buildroot staging directory.
    if Path.cwd() != Path("/work/root/build/buildroot-fs/squashfs/target"):
        raise SystemExit("expected private SquashFS stage")
    check_repertoire(Path("usr"))
    compose(Path("usr"), sys.argv[1])
    prepare(Path("usr/lib/koreader"))

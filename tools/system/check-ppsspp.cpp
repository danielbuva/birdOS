// Guest test only. Link the pinned app's actual VFS, INI and translation code.
#include "Common/Data/Text/I18n.h"
#include "Common/File/VFS/VFS.h"
#include "Common/File/VFS/DirectoryReader.h"
#include <cstdio>

int main(int argc, char **argv) {
    if (argc != 4)
        return 2;
    g_VFS.Register("", new DirectoryReader(Path("/storage/.config/ppsspp/assets")));
    bool loaded = g_i18nrepo.LoadIni(argv[1]);
    auto dialog = g_i18nrepo.GetCategory(I18NCat::DIALOG);
    auto title = dialog->T("Settings");
    auto fallback = dialog->T("birdOS untranslated", "Fallback");
    std::string expected_id = argv[2];
    if (loaded != !expected_id.empty() || g_i18nrepo.LanguageID() != expected_id ||
        title != argv[3] || fallback != "Fallback") {
        std::fprintf(stderr, "PPSSPP language %s, loaded %d, got %s / %s\n",
                     argv[1], loaded, std::string(title).c_str(), std::string(fallback).c_str());
        return 1;
    }
    return 0;
}

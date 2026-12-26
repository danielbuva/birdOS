/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What a PSP game needs before it starts: PPSSPP's own settings, nine lines of
 * them as birdOS wants them, and the folder for positions. start_ppsspp.sh does
 * the same when bird-run declines, but a game started that way keeps no
 * position, because nobody writes it to the card behind the menu
 * (bird-psp-resume.h). So the first PSP game on a card and the first after
 * somebody changed one of these lines in PPSSPP lost their place. bird-run
 * brings them in order itself. Only the usual settings come here: with an
 * option in system.cfg default_settings() has already declined. */
#ifndef BIRD_PSP_READY_H
#define BIRD_PSP_READY_H
#ifndef PSP_FOLDER
#define PSP_FOLDER "/storage/.config/ppsspp"
#define PSP_DEFAULTS "/usr/share/ppsspp-defaults"
#define PSP_STATES "/storage/roms/savestates"
#endif
#define PSP_CONFIG PSP_FOLDER "/PSP/SYSTEM/ppsspp.ini"

static bool psp_states(void)
{
    mkdir(PSP_STATES, 0755);
    mkdir(PSP_STATES "/psp", 0755);
    mkdir(PSP_STATES "/psp/ppsspp-sa", 0755);
    return present(PSP_STATES "/psp/ppsspp-sa");
}

/* The defaults are a link into the PPSSPP part, which is read-only. Build 21 copied
 * that link instead of the files: such a card kept no settings and no position. */
static bool psp_link(void)
{
    struct stat st;
    return !lstat(PSP_FOLDER, &st) && S_ISLNK(st.st_mode);
}

/* The whole folder or none: a copy that was cut off is never taken for one. */
static bool psp_first(void)
{
    int status;
    pid_t pid = spawn((char *const[]){ "/bin/sh", "-c",
        "rm -rf " PSP_FOLDER ".new && cp -rL " PSP_DEFAULTS " " PSP_FOLDER ".new && mv " PSP_FOLDER ".new " PSP_FOLDER, NULL });
    return pid > 0 && waitpid(pid, &status, 0) == pid && !status;
}

static bool psp_ready(void)
{
    static char text[1 << 18], fixed[2 * sizeof(text)];
    static const char *const forced[] = {
        "AutoFrameSkip = True", "AudioSyncMode = 0", "GraphicsBackend = 0 (OPENGL)", "InternalResolution = 1",
        "iShowStatusFlags = 0", "SkipBufferEffects = False", "VSyncInterval = False",
        "CPUSpeed = 0", "AchievementsEnable = False",
    };
    size_t used = 0;
    bool same = true;
    if (psp_link() && unlink(PSP_FOLDER))
        return false;
    if (!present(PSP_FOLDER) && !psp_first())
        return false;
    if (load(PSP_CONFIG, text, sizeof(text)) < 0)
        return false;
    for (const char *line = text; *line;) {
        size_t n = strcspn(line, "\r\n"), whole = n + strspn(line + n, "\r\n");
        const char *want = NULL;
        for (size_t i = 0; i < sizeof(forced) / sizeof(*forced); i++) {
            size_t key = strcspn(forced[i], " ");
            if (n > key && !strncmp(line, forced[i], key) && strchr(" =", line[key]) &&
                (n != strlen(forced[i]) || strncmp(line, forced[i], n)))
                want = forced[i];
        }
        if (used + whole + 64 > sizeof(fixed))
            return false;
        if (want) {
            same = false;
            used = (size_t)(stpcpy(fixed + used, want) - fixed);
            memcpy(fixed + used, line + n, whole - n);
            used += whole - n;
        } else {
            memcpy(fixed + used, line, whole);
            used += whole;
        }
        line += whole;
    }
    fixed[used] = 0;
    return same || store(PSP_CONFIG, fixed);
}
#endif

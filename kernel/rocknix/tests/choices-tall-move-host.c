/* SPDX-License-Identifier: GPL-2.0-or-later
 * Ordinary selections only, original catalog and translations. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

static u8 saved[RG34XX_FB_BYTES];

static unsigned moves(void)
{
    unsigned count=0;
    for(u32 row=0;row<CHOICES_ROWS;row++) {
        if(!choices_row(row)) continue;
        for(u32 direction=0;direction<2;direction++) {
            selection=row;
            reset_selected_text_scroll();
            draw_screen();
            assert(choices_input(direction?BTN_DPAD_DOWN:BTN_DPAD_UP));
            assert(choices_row(selection));
            u32 wanted=row;
            do wanted=(wanted+(direction?1U:CHOICES_ROWS-1U))%CHOICES_ROWS;
            while(!choices_row(wanted));
            assert(selection==wanted);
            memcpy(saved,film_screen,sizeof(saved));
#if RG34XX_FB_HEIGHT < 720U
            /* The established ordinary selection path repaints content and
             * footer, not the whole screen. Compare from the same old frame. */
            selection=row;
            reset_selected_text_scroll();
            draw_screen();
            selection=wanted;
            CHOICES_REDRAW(0);
#else
            draw_screen();
#endif
            if(memcmp(saved,film_screen,sizeof(saved))) {
                fprintf(stderr,"choices raster mismatch language=%u row=%u dir=%u small=%u starts=%u core=%u power=%u extras=%u title=%u\n",
                        language,row,direction,choices.small,choices.starts,choices.core,choices.power,choices.extras,choices.title);
                exit(1);
            }
            count++;
        }
    }
    return count;
}

int main(int argc,char **argv)
{
    assert(argc==2);
    film_root=argv[1];fb=film_screen;framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready=1;catalog_load_result=1;pictures_mode=PICTURES_OFF;
    u32 gba=0;
    for(u32 i=0;i<catalog.system_count;i++)
        if(!strcmp(catalog_system_name(i),"GAME BOY ADVANCE"))gba=i;
    assert(gba && catalog.entry_count);
    unsigned count=0;
    for(u32 l=0;l<menu_setting[SETTING_LANGUAGE].count;l++) {
        assert(use_language(l));
        view=VIEW_CHOICES;
        memset(&choices,0,sizeof(choices));choices.item=catalog_system_first(gba);
        choices.emulators=&play_systems[4];
        assert(choices_pair());
        /* Actual GBA choice forms; no settings are written. Include both
         * note options, all power values, disabled rows and wrap directions. */
        for(choices.small=0;choices.small<=1;choices.small++)
            for(choices.starts=0;choices.starts<=1;choices.starts++)
                for(choices.core=0;choices.core<=2;choices.core++)
                    for(choices.power=0;choices.power<CHOICES_POWERS;choices.power++)
                        for(choices.extras=0;choices.extras<=1;choices.extras++)
                            for(choices.title=0;choices.title<=1;choices.title++)
                                count+=moves();
        memset(&choices,0,sizeof(choices));choices.item=catalog_system_first(gba);
        count+=moves(); /* one provider, fixed emulator heading */
        choices.emulators=&play_systems[0];
        assert(!choices_pair());
        for(choices.small=0;choices.small<=1;choices.small++)
            for(choices.starts=0;choices.starts<=1;choices.starts++)
                for(choices.power=0;choices.power<CHOICES_POWERS;choices.power++)
                    count+=moves();
    }
    printf("Choices %ux%u: %u exact movement/reference frame comparisons\n",RG34XX_FB_WIDTH,RG34XX_FB_HEIGHT,count);
    return !count;
}

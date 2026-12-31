/* V3: isolated first full menu paint after ordinary fixture initialization.
 * No OS startup, real card, device or framebuffer access. */
#define main original_launcher_fixture
#include "launcher-runtime-host.c"
#undef main
#include <assert.h>
#include "guest-peak-rss.h"

__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}

int main(int argc,char **argv)
{
    assert(argc==2);
    setup_test_framebuffer(1U,fake_framebuffer);
    memset(fake_framebuffer,0x5a,RG34XX_FB_BYTES);
    setup_main_view();
    storage_ready=1;favorites_loaded=1;
    clear_favorites();
    runtime_dir_fd=storage_dir_fd=config_dir_fd=FAKE_FD;
    reset_fake_file(FAKE_FD,0,0);
#if defined(BIRD_FIRST_SERVED_PAGE) || defined(BIRD_FIRST_WIFI_PAGE)
    /* Ordinary served-page data from fictional names. Receive it
     * through the existing fake-file fixture, without a transport or bus.
     * The measured interval is the full menu picture, not page acquisition. */
#define FIRST_FIELD(s) s "\0"
#define FIRST_ROW(head,text,label,a,x,note) FIRST_FIELD(head) FIRST_FIELD(text) FIRST_FIELD(label) FIRST_FIELD(a) FIRST_FIELD(x) FIRST_FIELD(note)
#ifdef BIRD_FIRST_WIFI_PAGE
    const u32 first_node=MENU_NODE_MANAGE_NETWORK_WIFI;
    static const char page[] = FIRST_FIELD("wifi") FIRST_FIELD("") FIRST_FIELD("")
        FIRST_ROW("T0s","WI-FI  ON","WI-FI","TURN OFF","SCAN AGAIN","SAVED NETWORKS ARE KEPT")
        FIRST_ROW("H4n00000001","ORIGINAL HOME  CONNECTED","ORIGINAL HOME","DETAILS","FORGET","")
        FIRST_ROW("A0","KNOWN NETWORKS","KNOWN NETWORKS","","","")
        FIRST_ROW("H2n00000002","ORIGINAL NETWORK B","ORIGINAL NETWORK B","CONNECT","FORGET","")
        FIRST_ROW("A0","OTHER NETWORKS","OTHER NETWORKS","","","")
        FIRST_ROW("H3n00000003","ORIGINAL NETWORK C  OPEN","ORIGINAL NETWORK C","JOIN","SCAN AGAIN","OPEN NETWORK, NO PASSWORD");
#else
    const u32 first_node=MENU_NODE_MANAGE_NETWORK_BLUETOOTH;
    static const char page[] = FIRST_FIELD("bluetooth") FIRST_FIELD("") FIRST_FIELD("")
        FIRST_ROW("T0s","BLUETOOTH  ON","BLUETOOTH","TURN OFF","","")
        FIRST_ROW("H002:00:00:00:00:01","ORIGINAL PAD  CONNECTED","ORIGINAL PAD","DISCONNECT","FORGET","")
        FIRST_ROW("A0","KNOWN DEVICES","KNOWN DEVICES","","","")
        FIRST_ROW("H002:00:00:00:00:02","ORIGINAL PAD B","ORIGINAL PAD B","CONNECT","FORGET","")
        FIRST_ROW("A0","OTHER DEVICES","OTHER DEVICES","","","")
        FIRST_ROW("H002:00:00:00:00:03","ORIGINAL PAD C","ORIGINAL PAD C","PAIR","","");
#endif
#undef FIRST_ROW
#undef FIRST_FIELD
    page_line(first_node,"LOADING",NULL);
    page_state=PAGE_ASKED;
    fake_payload=page;fake_payload_bytes=sizeof(page);
    page_take();
    assert(page_state==PAGE_SHOWN && menu_row_count==6U && selection==0U);
#ifdef BIRD_FIRST_WIFI_PAGE
    assert(!strcmp(served[0].label,"WI-FI") && !strcmp(served[1].label,"ORIGINAL HOME"));
    assert(served[1].bars==4U && served[3].bars==2U && served[5].bars==3U);
#else
    assert(!strcmp(served[0].label,"BLUETOOTH") && !strcmp(served[1].label,"ORIGINAL PAD"));
#endif
    /* Force a full picture as for the existing Home test. */
    setup_test_framebuffer(1U,fake_framebuffer);
    memset(fake_framebuffer,0x5a,RG34XX_FB_BYTES);
#endif
#ifdef BIRD_PROFILE
    bird_profile_reset();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
#endif
    measure_begin();
    draw_screen();
    measure_end();
    guest_peak_rss();
#if defined(BIRD_FIRST_SERVED_PAGE) || defined(BIRD_FIRST_WIFI_PAGE)
    assert(view==VIEW_MENU && menu_page==first_node && selection==0U);
#else
    assert(view==VIEW_MENU && menu_page==MENU_NODE_HOME && selection==0U);
#endif
#ifdef BIRD_PROFILE
    const struct bird_profile_render_totals *r=&bird_profile.render[PROFILE_RENDER_STARTUP_FULL];
    assert(r->commits==1U && r->physical_bytes%4U==0 && r->visible_bytes%4U==0);
    printf("pixels=%lu visible=%lu physical=%lu commits=%lu\n",
           (unsigned long)r->logical_pixels,(unsigned long)(r->visible_bytes/4U),
           (unsigned long)(r->physical_bytes/4U),(unsigned long)r->commits);
#endif
    assert(dirty_framebuffer_matches_full(1U,"first picture differs from full redraw"));
    FILE *fp=fopen(argv[1],"wb");assert(fp);
    assert(fwrite(fake_framebuffer,1,RG34XX_FB_BYTES,fp)==RG34XX_FB_BYTES);
    assert(!fclose(fp));
    return 0;
}

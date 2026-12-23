/* Disposable measure-only fixture, includes existing production-source harness. */
#define main existing_launcher_fixture_main
#include "launcher-runtime-host.c"
#undef main

/* Trace PCs from nm. Separate process per action avoids cross-action state. */
__attribute__((noinline,used)) void measure_begin(void) { __asm__ volatile("" ::: "memory"); }
__attribute__((noinline,used)) void measure_end(void) { __asm__ volatile("" ::: "memory"); }

int main(int argc, char **argv) {
    struct navigation_batch batch;
    struct input_event event = {.type=EV_KEY,.value=1};
    u32 initial_view, initial_selection=0, final_view, final_selection;
    int action;
    if (argc != 3) return 2;
    if (!strcmp(argv[1],"move")) {
        initial_view=final_view=VIEW_MENU; final_selection=1;
        event.code=BTN_DPAD_DOWN;
    } else if (!strcmp(argv[1],"wrap")) {
        initial_view=final_view=VIEW_MENU; final_selection=MENU_TILES-1U;
        event.code=BTN_DPAD_UP;
    } else if (!strcmp(argv[1],"page")) {
        initial_view=final_view=VIEW_SYSTEMS; final_selection=SYSTEM_ROWS;
        event.code=H700_BTN_TR;
    } else if (!strcmp(argv[1],"select")) {
        initial_view=VIEW_MENU; final_view=TEST_PAGE(MENU_NODE_PLAY); final_selection=0;
        event.code=BTN_EAST;
    } else if (!strcmp(argv[1],"back")) {
        initial_view=TEST_PAGE(MENU_NODE_PLAY); final_view=VIEW_MENU; final_selection=0;
        event.code=BTN_SOUTH;
    } else return 2;
    setup_navigation_test(&batch,initial_view);
    selection=initial_selection; reset_selected_text_scroll(); draw_screen();
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    fake_syscall_trace_count=0;
    measure_begin();
    action=handle_batched_input_event(&batch,&event);
    finish_navigation_batch(&batch);
    measure_end();
    if (action != ACTION_NONE || (view | (view == VIEW_MENU ? menu_page << 8 : 0U)) != final_view || selection != final_selection) {
        fprintf(stderr,"unexpected state: action=%d view=%u selection=%u\n", action,view,selection); return 1;
    }
#ifdef BIRD_PROFILE
    {
        u64 bytes=0,visible=0,commits=0,pre=0;
        for (unsigned i=0;i<PROFILE_RENDER_REASON_COUNT;i++) {
            bytes+=bird_profile.render[i].physical_bytes;
            visible+=bird_profile.render[i].visible_bytes;
            commits+=bird_profile.render[i].commits;
        }
        for(unsigned i=0;i<PROFILE_SYSCALL_KIND_COUNT;i++) pre+=bird_profile.event_pre_barrier_syscall_kind[i];
        printf("%s bytes=%lu visible=%lu commits=%lu wrappers=%lu prebarrier_wrappers=%lu\n",argv[1],(unsigned long)bytes,(unsigned long)visible,(unsigned long)commits,(unsigned long)bird_profile.syscalls,(unsigned long)pre);
        if(commits!=1 || bird_profile.input_to_barrier_samples!=1) return 1;
    }
#endif
    if (!dirty_framebuffer_matches_full(1U,"measured pixels differ from full render")) return 1;
    FILE *fp=fopen(argv[2],"wb");
    if(!fp) return 1;
    int written=fwrite(fake_framebuffer,1,RG34XX_FB_BYTES,fp)==RG34XX_FB_BYTES;
    return fclose(fp)||!written;
}

/* Host fixture API. A frame is independent: start it before a full render,
 * optionally set the intended text box for the next group of calls. */
#ifndef BIRD_SCREEN_TEXT_AUDIT_H
#define BIRD_SCREEN_TEXT_AUDIT_H
#include <stdbool.h>
struct screen_text_result {
    unsigned runs, screen, box, overlaps, missing, substitutes, cuts, allowed_cuts;
};
void screen_text_frame(const char *name);
void screen_text_box(int x,int y,int w,int h);
void screen_text_allow_cut(bool allow);
struct screen_text_result screen_text_result(void);
void screen_text_report(const char *fixture,int state);
#endif

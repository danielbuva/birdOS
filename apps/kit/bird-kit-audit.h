/* Optional host-only observer for native text rendering. No production caller
 * defines KIT_TEXT_AUDIT. The observer owns all accounting and diagnostics. */
#ifndef BIRD_KIT_AUDIT_H
#define BIRD_KIT_AUDIT_H
#ifdef KIT_TEXT_AUDIT
void kit_audit_begin(int x,int y,int scale,const char *text,int cells);
void kit_audit_end(void);
void kit_audit_paint(int x,int y,int w,int h);
void kit_audit_fallback(unsigned code,unsigned replacement,int wide);
void kit_audit_cut(const char *text,int shown,int total);
#endif
#endif

/* SPDX-License-Identifier: GPL-2.0-or-later
 * Original small graphical/input/audio diagnostic for birdOS testing.
 * Header and vector initialization pattern from NgpCraft's MIT hello
 * template, Copyright (c) 2026 NgpCraft Tixul. No BIOS font or art.
 * Required 28-byte cartridge format marker does not claim SNK authorship.
 * The reused startup/driver MIT notices are retained below.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef void __interrupt Isr(void);
extern void main(void);
typedef void (*Entry)(void);
const char cart_licensed[28] = " LICENSED BY SNK CORPORATION";
const Entry cart_entry = main;
const short cart_id = 0;
const short cart_system = 0x1000;
const char cart_title[12] = "BIRD FRAME  ";
const long cart_reserved[4] = {0,0,0,0};
/* Polling Z80 driver from Tixul/NgpCraft_base_template, MIT.
MIT License

Copyright (c) 2026 NgpCraft Tixul (hello startup template)
Copyright (c) 2026 NGPC Template NgpCraft Tixu (Z80 driver)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

*/
#ifndef FRAME_NGP_SILENT
static const u8 s_z80drv[] = {
    0xC3, 0x13, 0x00,           /* jp 0x0013              */
    0x00,                       /* count                  */
    0x00, 0x00, 0x00,           /* buf[0..2]              */
    0x00, 0x00, 0x00,           /* buf[3..5]              */
    0x00, 0x00, 0x00,           /* buf[6..8]              */
    0x00, 0x00, 0x00,           /* buf[9..11]             */
    0x00, 0x00, 0x00,           /* buf[12..14]            */
    /* 0x0013: */
    0xF3,                       /* di                     */
    0x31, 0x00, 0x10,           /* ld sp, 0x1000          */
    /* loop (0x0017): */
    0x3A, 0x03, 0x00,           /* ld a, (0x0003)         */
    0xB7,                       /* or a                   */
    0x28, 0xFA,                 /* jr z, loop (-6)        */
    0x47,                       /* ld b, a                */
    0x21, 0x04, 0x00,           /* ld hl, 0x0004          */
    /* cmd_loop (0x0021): */
    0x7E,                       /* ld a, (hl)             */
    0x32, 0x01, 0x40,           /* ld (0x4001), a         */
    0x32, 0x00, 0x40,           /* ld (0x4000), a         */
    0x23,                       /* inc hl                 */
    0x7E,                       /* ld a, (hl)             */
    0x32, 0x01, 0x40,           /* ld (0x4001), a         */
    0x32, 0x00, 0x40,           /* ld (0x4000), a         */
    0x23,                       /* inc hl                 */
    0x7E,                       /* ld a, (hl)             */
    0x32, 0x01, 0x40,           /* ld (0x4001), a         */
    0x32, 0x00, 0x40,           /* ld (0x4000), a         */
    0x23,                       /* inc hl                 */
    0x10, 0xE6,                 /* djnz cmd_loop (-26)    */
    0xAF,                       /* xor a                  */
    0x32, 0x03, 0x00,           /* ld (0x0003), a         */
    0x18, 0xD6                  /* jr loop (-42)          */
};
#endif
#define WATCHDOG (*(volatile u8 *)0x006F)
#define JOY (*(volatile u8 *)0x6F82)
#define VECTORS ((Isr **)0x6FB8)
#define WIN_X (*(volatile u8 *)0x8002)
#define WIN_Y (*(volatile u8 *)0x8003)
#define WIN_W (*(volatile u8 *)0x8004)
#define WIN_H (*(volatile u8 *)0x8005)
#define BG_COLOUR (*(volatile u16 *)0x83E0)
#define PLANE1_PAL ((volatile u16 *)0x8280)
#define PLANE1_MAP ((volatile u16 *)0x9000)
#define PLANE2_MAP ((volatile u16 *)0x9800)
#define TILES ((volatile u16 *)0xA000)
#define SOUNDCPU_CTRL (*(volatile u16 *)0x00B8)
#define SND_RAM ((volatile u8 *)0x7000)
#define SND_COUNT (*(volatile u8 *)0x7003)
#define SND_BUF ((volatile u8 *)0x7004)
#define RGB(r,g,b) (((u16)(r)&15)|(((u16)(g)&15)<<4)|(((u16)(b)&15)<<8))
static volatile u8 x, y, tick, bar;
void __interrupt isr_none(void) {}
void __interrupt isr_vblank(void)
{
    u8 keys;
    WATCHDOG = 0x4E;
    keys = JOY;
    ++tick;
    PLANE1_MAP[(u16)y * 32 + x] = 0;
    if ((tick & 3) == 0) {
        if ((keys & 1) && y > 1) --y;
        if ((keys & 2) && y < 17) ++y;
        if ((keys & 4) && x > 1) --x;
        if ((keys & 8) && x < 18) ++x;
        PLANE1_MAP[bar] = 0;
        ++bar;
        if (bar == 20) bar = 0;
        PLANE1_MAP[bar] = 2;
    }
    PLANE1_MAP[(u16)y * 32 + x] = (keys & 16) ? 2 : 1;
#ifndef FRAME_NGP_SILENT
    if ((tick & 7)==0 && SND_COUNT==0) {
        u16 n = (keys & 16) ? 120 : 240;
        SND_BUF[0] = 0x80 | (u8)(n & 15);
        SND_BUF[1] = (u8)((n >> 4) & 63);
        SND_BUF[2] = 0x90 | ((tick & 32) ? 15 : 6);
        SND_COUNT = 1;
    }
#endif
}
void main(void)
{
    u8 i;
    u16 n;
    __asm(" di");
    for (i=0;i<18;i++) VECTORS[i] = isr_none;
    VECTORS[5] = isr_vblank;
    WIN_X=0; WIN_Y=0; WIN_W=160; WIN_H=152;
    BG_COLOUR=RGB(1,2,6);
    PLANE1_PAL[1]=RGB(15,2,1); PLANE1_PAL[2]=RGB(1,15,3); PLANE1_PAL[3]=RGB(2,4,15);
    for (i=0;i<8;i++) {
        TILES[i]=0;
        TILES[8+i]=(i & 1) ? 0xAAAA : 0x5555;
        TILES[16+i]=0xFFFF;
    }
    for (n=0;n<1024;n++) { PLANE1_MAP[n]=0; PLANE2_MAP[n]=0; }
    x=9; y=8; tick=0; bar=0;
    PLANE1_MAP[(u16)y*32+x]=1; PLANE1_MAP[bar]=2;
#ifndef FRAME_NGP_SILENT
    SOUNDCPU_CTRL=0xAAAA;
    for (n=0;n<sizeof(s_z80drv);n++) SND_RAM[n]=s_z80drv[n];
    SOUNDCPU_CTRL=0x5555;
#endif
    WATCHDOG=0x4E;
    __asm(" ei");
    for (;;) {}
}

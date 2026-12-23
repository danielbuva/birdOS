/* Original DOS diagnostic, CC0. 8086 COM; load offset 0100h.
 * Video: moving cyan bar and red count bar; input: any BIOS key advances
 * the red bar and changes tone; audio: PIT channel 2 / PC speaker.
 * No file I/O, DOS shell, RTC, external data, or boot code. Runs until the
 * frontend closes the test content. Uses only BIOS video/keyboard and
 * ordinary DOS game display/sound registers within the emulator.
 */
.code16
.arch i8086
.intel_syntax noprefix
.section .text
.global _start
_start:
    push cs
    pop ds
    cld
    mov ax, 0x0013              /* VGA 320x200, 256 indexed colors */
    int 0x10
    push cs
    pop ds
loop_frame:
    mov dx, 0x03da              /* wait for low then rising retrace */
wait_low:
    in al, dx
    test al, 8
    jnz wait_low
wait_high:
    in al, dx
    test al, 8
    jz wait_high

    mov ah, 1                   /* BIOS keyboard: nonblocking poll */
    int 0x16
    push cs
    pop ds
    jz no_key
    xor ah, ah                  /* consume one queued key */
    int 0x16
    push cs
    pop ds
    inc byte ptr [keys]
    and byte ptr [keys], 31
no_key:
    inc word ptr [ticks]
    add word ptr [phase], 2
    cmp word ptr [phase], 304
    jbe position_ok
    mov word ptr [phase], 0
position_ok:
    mov ax, 0xa000
    mov es, ax
    cld
    xor ax, ax
    mov di, 34 * 320
    mov cx, 8 * 160            /* clear previous motion rectangle */
    rep stosw
    mov di, 100 * 320
    mov cx, 8 * 160            /* clear previous input counter */
    rep stosw

    mov di, 34 * 320
    add di, word ptr [phase]
    mov bx, 16
    mov bp, 8
    mov al, 11                 /* cyan motion bar, 16 pixels wide */
    call draw_bar

    mov di, 100 * 320
    xor bx, bx
    mov bl, byte ptr [keys]
    inc bx
    shl bx, 1
    shl bx, 1
    shl bx, 1                  /* counter width = (keys+1)*8 <= 256 */
    mov bp, 8
    mov al, 12                 /* red count bar */
    call draw_bar

    mov ax, word ptr [ticks]
    mov cl, 4
    shr ax, cl
    xor bx, bx
    mov bl, byte ptr [keys]
    add ax, bx
    and ax, 15
    mov bx, 96
    mul bx
    add ax, 2000               /* divisor 2000..3440; ~596..347 Hz */
    cmp ax, word ptr [tone]
    jne change_tone
    jmp loop_frame
change_tone:
    mov word ptr [tone], ax
    mov al, 0xb6               /* only PIT channel 2, square wave */
    out 0x43, al
    mov ax, word ptr [tone]
    out 0x42, al
    mov al, ah
    out 0x42, al
    in al, 0x61                /* keep unrelated port bits */
    or al, 3
    out 0x61, al
    jmp loop_frame

/* Draw bp rows, bx pixels per row, duplicated color AL. Caller sets DI. */
draw_bar:
    mov cx, bx
    rep stosb
    add di, 320
    sub di, bx
    dec bp
    jnz draw_bar
    ret

phase: .word 0
keys:  .byte 0
ticks: .word 0
tone:  .word 0xffff

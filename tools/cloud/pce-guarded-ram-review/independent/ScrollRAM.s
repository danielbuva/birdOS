; SPDX-License-Identifier: GPL-2.0-or-later
; Independent HuCard diagnostic: polled VBlank, 512x256 tiled checkerboard,
; alternating RAM-heavy and RAM-light periods of 128 frames each, and a
; fixed nonmusical 4kHz sound-hardware test signal. No Frame.pce code/data.
; The 4kHz fixed-tone register values and square-wave initialization below
; are adapted from pce-devel/PCE_Soundtest beep.c,
; a3c987d6caefe90d7abbd082002a823d22946af4, MIT license:
; Copyright (c) 2021 David Shadoff
; Permission is hereby granted, free of charge, to any person obtaining a copy
; of this software and associated documentation files (the "Software"), to deal
; in the Software without restriction, including without limitation the rights
; to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
; copies of the Software, and to permit persons to whom the Software is
; furnished to do so, subject to the following conditions:
; The above copyright notice and this permission notice shall be included in all
; copies or substantial portions of the Software.
; THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
; IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
; FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
; AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
; LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
; OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
; SOFTWARE.
.segment "CODE"
.org $e000

; Absolute WRAM references are intentional. Interrupts remain masked.
frame_lo = $2100
frame_hi = $2101
mix = $2102

reset:
    sei
    cld
    csh
    ldx #$ff
    txs
    lda #$ff
    tam #$01
    lda #$f8
    tam #$02
    stz frame_lo
    stz frame_hi
    stz mix
    stz $0c01
    lda #$07
    sta $1402

    ; Initialize VDC with display disabled; 64x32 BAT, 256px active width.
    ldx #0
vdc_init:
    lda vdc_settings,x
    cmp #$ff
    beq tiles
    sta a:$0000
    inx
    lda vdc_settings,x
    sta a:$0002
    inx
    lda vdc_settings,x
    sta a:$0003
    inx
    bra vdc_init

tiles:
    ; pattern tiles $100 and $101 live at word addresses $1000 and $1010.
    st0 #$00
    st1 #$00
    st2 #$10
    st0 #$02
    ldx #0
tile_load:
    lda patterns,x
    sta a:$0002
    inx
    lda patterns,x
    sta a:$0003
    inx
    cpx #64
    bne tile_load

    ; Fill the BAT in repeating 4-column x 2-row cells.
    st0 #$00
    st1 #$00
    st2 #$00
    st0 #$02
    ldy #31
map_row:
    ldx #63
map_col:
    txa
    lsr a
    lsr a
    sta mix
    tya
    lsr a
    eor mix
    and #1
    sta a:$0002
    st2 #$01
    dex
    bpl map_col
    dey
    bpl map_row

    ; Two contrasting flat colors plus backdrop; RGB values are raw VCE words.
    stz $0400
    stz $0402
    stz $0403
    ldx #0
palette_load:
    lda palette,x
    sta $0404
    inx
    lda palette,x
    sta $0405
    inx
    cpx #8
    bne palette_load

    ; Initialize the data region with an index-dependent pattern.
    ; A separate loop in steady state stresses eight WRAM pages.
    ldx #0
seed:
    txa
    sta $2400,x
    eor #$f3
    sta $2500,x
    eor #$8a
    sta $2600,x
    eor #$5d
    sta $2700,x
    eor #$a4
    sta $2800,x
    eor #$c9
    sta $2900,x
    eor #$36
    sta $2a00,x
    eor #$17
    sta $2b00,x
    inx
    bne seed

    ; Fixed test-tone setup from David Shadoff's MIT-licensed beep.c.
    lda #2
    sta $0800
    lda #$ff
    sta $0801
    lda #$1c                    ; 4kHz nonmusical hardware tone
    sta $0802
    stz $0803
    stz $0804
    lda #$1f
    ldx #16
tone_high:
    sta $0806
    dex
    bne tone_high
    lda #0
    ldx #16
tone_low:
    sta $0806
    dex
    bne tone_low
    lda #$ff
    sta $0805
    lda #$9f
    sta $0804

    ; VBlank status interrupt bit enabled for polling, CPU IRQ still disabled.
    st0 #$05
    st1 #$88
    st2 #$00

wait_frame:
    lda a:$0000
    and #$20
    beq wait_frame
    inc frame_lo
    bne new_frame
    inc frame_hi
new_frame:
    ; Real horizontal and vertical hardware scroll.
    st0 #$07
    lda frame_lo
    sta a:$0002
    lda frame_hi
    and #1
    sta a:$0003
    st0 #$08
    lda frame_lo
    lsr a
    sta a:$0002
    stz a:$0003

    ; Change palette color with the phase; scope phase activity from video.
    lda #1
    sta $0402
    stz $0403
    lda frame_lo
    and #$80
    bne light
    lda #$27
    sta $0404
    stz $0405

    ; Heavy phase: exactly 2048 indexed WRAM reads and writes per frame.
    ; Group-dependent XOR preserves evolving values, not just dead stores.
    ; The final accumulator contributes to the phase marker and saved state.
    ldx #0
    lda frame_lo
heavy_loop:
    eor $2400,x
    sta $2400,x
    eor $2500,x
    sta $2500,x
    eor $2600,x
    sta $2600,x
    eor $2700,x
    sta $2700,x
    eor $2800,x
    sta $2800,x
    eor $2900,x
    sta $2900,x
    eor $2a00,x
    sta $2a00,x
    eor $2b00,x
    sta $2b00,x
    inx
    bne heavy_loop
    sta mix
    bra signal

light:
    lda #$c6
    sta $0404
    stz $0405
    ; Deliberately no large-memory loop in this phase.
    lda frame_lo
    eor frame_hi
    sta mix

signal:
    ; Use the checksum as a separate palette value.
    lda #2
    sta $0402
    stz $0403
    lda mix
    sta $0404
    stz $0405

    ; A known fixed-frequency tone, on/off periods to expose both PCM states.
    lda frame_lo
    and #$40
    bne mute
    lda #$9f
    bra tone
mute:
    lda #0
tone:
    sta $0804
    jmp wait_frame

vdc_settings:
    .byte $05,$00,$00,$09,$10,$00,$0a,$02,$02,$0b,$1f,$03
    .byte $0c,$02,$0f,$0d,$ef,$00,$0e,$04,$00,$0f,$00,$00
    .byte $07,$00,$00,$08,$00,$00,$ff

patterns:
    .repeat 8
    .word $00ff
    .endrepeat
    .repeat 8
    .word $0000
    .endrepeat
    .repeat 8
    .word $ff00
    .endrepeat
    .repeat 8
    .word $0000
    .endrepeat
palette:
    .word $000,$027,$1c0,$1ff
unused_interrupt:
    rti
    .res $fff6-*, $ff
    .word unused_interrupt, unused_interrupt, unused_interrupt, unused_interrupt, reset

; SPDX-License-Identifier: GPL-2.0-or-later
; Original Lynx RAM-loaded 65C02 video diagnostic. No bootstrap/firmware.
.setcpu "65C02"
.segment "CODE"
ptr = $00
row = $02
phase = $03
packed = $04
tmp = $05
green = $FDA0
br = $FDB0

start:
    sei
    cld
    ldx #$FF
    txs
    stz $FD92           ; ordinary display DMA disabled during setup
    stz $FD01
    stz $FD09

    lda #$80            ; initialize two independent 8160-byte buffers
    sta ptr+1
    stz phase
    jsr paint
    lda #$A0
    sta ptr+1
    lda #5
    sta phase
    jsr paint

    ldx #0
palette_loop:
    txa
    clc
    adc #PAL_PHASE
    and #15
    sta tmp             ; red = (pen + palette phase) mod 16
    txa
    asl a
    asl a
    clc
    adc #PAL_PHASE      ; 4 * pen + phase
    clc
    adc tmp             ; 5 * pen + 2 * phase
    and #15
    sta green,x
    txa
    asl a
    clc
    adc #1
    clc
    adc #PAL_PHASE      ; 2 * pen + phase + 1
    and #15
    asl a
    asl a
    asl a
    asl a               ; blue in upper nibble, red in lower nibble
    ora tmp
    sta br,x
    inx
    cpx #16
    bne palette_loop

    stz $FD94
    lda #DISPLAY_PAGE
    sta $FD95
    ; 159 us * 105 scanlines: normal nominal 60 Hz programming.
    ; Use the documented reload/enable and timer chaining bits; no IRQs.
    lda #$9E
    sta $FD00
    sta $FD02
    lda #$68
    sta $FD08
    sta $FD0A
    lda #$29
    sta $FD93
    lda #$18
    sta $FD01
    lda #$1F
    sta $FD09
    lda #$0D
    sta $FD92           ; color, 4-bit pen indices, ordinary non-flipped DMA
done:
    jmp done

paint:
    stz ptr
    stz row
row_loop:
    ldy #0
pair_loop:
    tya
    clc
    adc row
    clc
    adc phase
    and #15
    asl a
    asl a
    asl a
    asl a
    sta packed          ; even pixel
    lda row
    asl a
    clc
    adc phase
    clc
    adc #7
    sta tmp
    tya
    clc
    adc tmp
    and #15
    ora packed          ; odd pixel
    sta (ptr),y
    iny
    cpy #80
    bne pair_loop
    lda ptr
    clc
    adc #80
    sta ptr
    bcc next_row
    inc ptr+1
next_row:
    inc row
    lda row
    cmp #102
    bne row_loop
    rts

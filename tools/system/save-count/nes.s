; ca65 nes.s && ld65 -C (32 KB at $8000). Counts pictures into the battery memory, see rom.py.
.segment "CODE"
.org $E000
start:  sei
        cld
        ldx #$FF
        txs
        lda #0
        sta $2000
        sta $2001
w0:     bit $2002
        bpl w0
w00:    bit $2002
        bpl w00
        ldx #3
cmp4:   lda $6000,x
        cmp magic,x
        bne first
        dex
        bpl cmp4
        bmi known
first:  lda #0
        sta 0
        tay
        lda #$60
        sta 1
        ldx #$20
        lda #0
clear:  sta (0),y
        iny
        bne clear
        inc 1
        dex
        bne clear
        ldx #3
name:   lda magic,x
        sta $6000,x
        dex
        bpl name
known:  inc $6004
        bne copy
        inc $6005
        bne copy
        inc $6006
        bne copy
        inc $6007
copy:   ldx #3
c0:     lda $6008,x
        sta $10,x
        dex
        bpl c0
picture:
        bit $2002
        bpl picture
        inc $10
        bne store
        inc $11
        bne store
        inc $12
        bne store
        inc $13
store:  ldx #3
s0:     lda $10,x
        sta $6008,x
        dex
        bpl s0
        lda $10
        asl
        asl
        asl
        asl
        sta 0
        lda $10
        lsr
        lsr
        lsr
        lsr
        ora #$70
        sta 1
        lda $11
        eor $10
        ldy #15
f0:     sta (0),y
        dey
        bpl f0
        ldx #3
s1:     lda $10,x
        sta $600C,x
        dex
        bpl s1
        lda #$3F
        sta $2006
        lda #0
        sta $2006
        lda $10
        lsr
        lsr
        lsr
        and #$2F
        sta $2007
        jmp picture
magic:  .byte "BIRD"

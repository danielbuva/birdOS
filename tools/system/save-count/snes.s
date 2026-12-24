; ca65 snes.s. Emulation mode all the way: only the long addresses and the data bank are the 65816's own.
.setcpu "65816"
.a8
.i8
.segment "CODE"
.org $8000
start:  sei
        cld
        ldx #$FF
        txs
        lda #$70
        pha
        plb             ; $0000 to $7FFF is the battery memory from here on
        lda #$0F
        sta f:$002100
        lda a:$0000
        cmp #'B'
        bne first
        lda a:$0001
        cmp #'I'
        bne first
        lda a:$0002
        cmp #'R'
        bne first
        lda a:$0003
        cmp #'D'
        beq known
first:  lda #0
        sta 0
        sta 1
        tay
        ldx #$20
clear:  sta (0),y
        iny
        bne clear
        inc 1
        dex
        bne clear
        lda #'B'
        sta a:$0000
        lda #'I'
        sta a:$0001
        lda #'R'
        sta a:$0002
        lda #'D'
        sta a:$0003
known:  inc a:$0004
        bne copy
        inc a:$0005
        bne copy
        inc a:$0006
        bne copy
        inc a:$0007
copy:   ldx #3
c0:     lda a:$0008,x
        sta $10,x
        dex
        bpl c0
picture:
        lda f:$004212
        bmi picture
wait:   lda f:$004212
        bpl wait
        inc $10
        bne store
        inc $11
        bne store
        inc $12
        bne store
        inc $13
store:  ldx #3
s0:     lda $10,x
        sta a:$0008,x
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
        ora #$10
        sta 1
        lda $11
        eor $10
        ldy #15
f0:     sta (0),y
        dey
        bpl f0
        ldx #3
s1:     lda $10,x
        sta a:$000C,x
        dex
        bpl s1
        lda #0
        sta f:$002121
        lda $10
        sta f:$002122
        lda $11
        and #$7F
        sta f:$002122
        jmp picture

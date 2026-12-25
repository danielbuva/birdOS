| m68k-linux-gnu-as -m68000 md.s, text at $200. The battery memory is the odd bytes from $200001.
        .text
start:  move.b  0xA10001,%d0
        andi.b  #15,%d0
        beq.s   notmss
        move.l  #0x53454741,0xA14000
notmss: lea     0x200001,%a0
        lea     0xC00004,%a5
        move.b  #1,0xA130F1
        move.w  #0x8004,(%a5)
        move.w  #0x8144,(%a5)
        move.w  #0x8700,(%a5)
        move.w  #0x8C81,(%a5)
        movep.l 0(%a0),%d0
        cmpi.l  #0x42495244,%d0
        beq.s   known
        move.l  %a0,%a1
        move.w  #8191,%d1
clear:  move.b  #0,(%a1)
        addq.l  #2,%a1
        dbra    %d1,clear
        move.l  #0x42495244,%d0
        movep.l %d0,0(%a0)
known:  movep.l 8(%a0),%d0
        addq.l  #1,%d0
        movep.l %d0,8(%a0)
        movep.l 16(%a0),%d7
picture:
        move.w  (%a5),%d0
        btst    #3,%d0
        bne.s   picture
wait:   move.w  (%a5),%d0
        btst    #3,%d0
        beq.s   wait
        addq.l  #1,%d7
        movep.l %d7,16(%a0)
        moveq   #0,%d1
        move.b  %d7,%d1
        lsl.l   #5,%d1
        lea     8192(%a0),%a1
        add.l   %d1,%a1
        move.l  %d7,%d2
        lsr.l   #8,%d2
        eor.b   %d7,%d2
        moveq   #15,%d3
fill:   move.b  %d2,(%a1)
        addq.l  #2,%a1
        dbra    %d3,fill
        movep.l %d7,24(%a0)
        move.l  #0xC0000000,(%a5)
        move.w  %d7,-4(%a5)
        bra.s   picture

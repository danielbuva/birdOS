/* Loads the cartridge into memory, points every exception at trap() with the registers saved, and calls start(). */
.set noreorder
.set noat
.section .boot,"ax"
.globl _boot
_boot:  lui $8,0xA460
        lui $9,0x0000
        ori $9,$9,0x0400
        sw $9,0($8)
        lui $9,0x1000
        ori $9,$9,0x1000
        sw $9,4($8)
        lui $9,0x0000
        ori $9,$9,0x7fff
        sw $9,12($8)
1:      lw $9,16($8)
        andi $9,$9,3
        bnez $9,1b
        nop
        li $9,2
        sw $9,16($8)
        lui $8,%hi(_go)
        addiu $8,$8,%lo(_go)
        jr $8
        nop
.section .text.first,"ax"
_go:    la $8,vec
        lui $9,0xA000
        li $10,16
2:      lw $11,0($8)
        sw $11,0x180($9)
        sw $11,0x080($9)
        sw $11,0x000($9)
        addiu $8,$8,4
        addiu $9,$9,4
        addiu $10,$10,-1
        bnez $10,2b
        nop
        lui $29,0x8030
        j start
        nop
vec:    la $26,save
        jr $26
        nop
        .fill 13,4,0
save:   lui $27,0x800F
        .irp r,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,28,29,30,31
        sd $\r,8*\r($27)
        .endr
        mflo $26
        sd $26,0($27)
        mfhi $26
        sd $26,256($27)
        lui $29,0x8038
        jal trap
        move $4,$27
        lui $27,0x800F
        ld $26,0($27)
        mtlo $26
        ld $26,256($27)
        mthi $26
        .irp r,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,28,29,30,31
        ld $\r,8*\r($27)
        .endr
        eret
        nop

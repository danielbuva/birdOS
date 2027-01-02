# SPDX-License-Identifier: CC0-1.0
"""Optional independent ordinary 68000 CPU+modeled register bus witness."""

def run(rom,loop,states):
    import unicorn as u
    from unicorn.m68k_const import UC_CPU_M68K_M68000,UC_M68K_REG_SR,UC_M68K_REG_A7
    cpu=u.Uc(u.UC_ARCH_M68K,u.UC_MODE_BIG_ENDIAN);cpu.ctl_set_cpu_model(UC_CPU_M68K_M68000)
    for base,size in ((0,0x20000),(0xa10000,0x1000),(0xa14000,0x1000),(0xc00000,0x1000),(0xff0000,0x10000)):
        cpu.mem_map(base,size)
    cpu.mem_write(0,rom);cpu.reg_write(UC_M68K_REG_SR,0x2700);cpu.reg_write(UC_M68K_REG_A7,0xfffffc)
    frame=-1;th=1;control=0;phase=0;current=set();writes=[];rows=[];pictures=[];reads=[];ptr=None;kind=None;initial=True
    regs=[0]*24;vram=bytearray(65536);cram=bytearray(128);vsram=bytearray(80)
    def picture():
        assert regs[1]&0x44==0x44 and regs[12]==0 and regs[16]==1 and regs[11]==0
        assert regs[15]==2 and not any(vsram)
        base=(regs[2]&0x38)<<10
        # Decode the ordinary initialized plane-A nametable/tiles/palette. The
        # cart uses no sprites, scrolling, or visible plane-B tiles.
        assert not any(vram[0xe000:0xf000]) and not any(vram[0xd000:0xd008])
        assert not any(vram[0xf000:0xf004])
        out=bytearray()
        for y in range(224):
            for x in range(256):
                at=base+2*((y//8)*64+x//8);entry=int.from_bytes(vram[at:at+2],"big");assert entry in (0,1)
                row=entry*32+(y%8)*4+(x%8)//2;val=(vram[row]>>(0 if x&1 else 4))&15
                color=int.from_bytes(cram[val*2:val*2+2],"big");assert color in (0,0xeee)
                out.append(color!=0)
        return bytes(out)
    def code(uc,addr,size,_):
        nonlocal frame,phase,current,initial
        if addr==loop:
            if frame>=0:
                rows.append(tuple(writes));pictures.append(picture());writes.clear()
            frame+=1
            if frame==len(states):uc.emu_stop();return
            initial=False;current=set(states[frame]);phase=0
    def read(uc,access,address,size,value,_):
        nonlocal phase
        if address==0xa10001 and size==1:uc.mem_write(address,b'\x01')
        elif address==0xc00004 and size==2:
            v=(8 if phase else 0) if not initial else 0
            if not initial:phase+=1
            uc.mem_write(address,v.to_bytes(2,'big'))
        elif address==0xa10003 and size==1:
            assert control==0x40
            # Independent normal three-button bus table. TH low forces bits2/3 low.
            labels=('up','down','left','right','b','c') if th else ('up','down',None,None,'a','start')
            result=0x80|(th<<6)|sum((label is not None and label not in current)<<i for i,label in enumerate(labels))
            reads.append((frame,th,result));uc.mem_write(address,bytes([result]))
    def write(uc,access,address,size,value,_):
        nonlocal th,control,ptr,kind
        if address==0xa10009 and size==1:control=value
        elif address==0xa10003 and size==1:th=(value>>6)&1
        elif address==0xc00004 and size==2 and value&0xc000==0x8000:
            regs[(value>>8)&31]=value&255
        elif address==0xc00004 and size==4:
            ptr=(value>>16)&0x3fff|(value&3)<<14;kind=(value>>30)&3|(value>>2)&0x3c
        elif address==0xc00000 and size==2 and kind in (1,3,5):
            target={1:vram,3:cram,5:vsram}[kind];at=ptr%len(target)
            target[at:at+2]=value.to_bytes(2,"big")
            if not initial and kind==1:writes.append((ptr,value))
            ptr=(ptr+regs[15])&0xffff
    cpu.hook_add(u.UC_HOOK_CODE,code)
    cpu.hook_add(u.UC_HOOK_MEM_READ,read)
    cpu.hook_add(u.UC_HOOK_MEM_WRITE,write)
    cpu.emu_start(0x200,0x20000,count=250000)
    assert frame==len(states),frame
    assert len(rows)==len(states)
    assert len(reads)==len(states)*2 and all(x[1]==(1 if i%2==0 else 0) for i,x in enumerate(reads)),reads
    return rows,pictures,reads

"""Virtual camera only. Never export the instrumented test firmware."""
from boot import *
def run(d,case='save',bank=None,ready=False):
    fw,t,h,reg,L=build()
    if bank is None:bank=samples()
    if not (d/'flash.bin').exists():
        blank=d/'blank.bin';blank.write_bytes(fw.pack())
        subprocess.run([sys.executable,'-BI',UP/'emu/mkflash.py',blank,'--out',d],check=True,stdout=subprocess.DEVNULL)
    sd=card(d,bank,photo=False)
    if len(bank)==2 and case in ('save','reordered','negative','torn'):
        with sd.open('r+b') as f:
            start=8192*512;f.seek(start+36)
            folder=start+512*(32+2*int.from_bytes(f.read(4),'little'))+3*32768
            for i,raw in enumerate(bank):
                f.seek(folder+32*(i+2));f.write(b'POSITIVEM9F' if raw[4]==1 else b'NEGATIVEM9F')
    opt={}
    if ready:
        # VM lacks DSP ready events. Skip only the first event wait, preserving
        # queued archives, worker timing, settings and mount. Stub peripherals.
        z=bytearray(h)
        loc=rt.vm_transport(z,reg,cold=True)
        assert z[0x6c910-BASE:0x6c914-BASE]==send_cpu.branch(0x6c910,0x6bf5c,True)[1]
        z[0x6c910-BASE:0x6c914-BASE]=bytes(4)
        (d/'test.bin').write_bytes(z);opt['M9_APP']=str(d/'test.bin')
    keys=''
    if case in ('save','negative'):
        idx=2 if case=='negative' else (1 if len(bank)==2 else 3)
        keys='menu@6500,up@10000,set@14000'+''.join(',down@%d'%(16500+i*2000) for i in range(idx))+',set@23000'
        opt.update(M9_POWEROFF_MS='26500',M9_MCU_SEND='29000:a0')
    trace=[0x6c92a,0x6c930,0x75030,0x751bc,0x38a76,0x3897a,MATCH,L['T']['set'],L['T']['claim'],L['T']['free'],L['T']['send'],L['N']['loaded']]
    p=launch(d,keys,sd,limit=116000000 if keys else 48000000,div=3,M9_DUMP=str(d/'mem'),M9_TRACE_PCS=','.join('%x'%x for x in trace),**opt)
    try: log=p.communicate(timeout=150)[0]
    finally:
        if p.poll() is None:p.terminate();p.wait()
    print(case,[x.split(' insns')[0][-34:] for x in log.splitlines() if 'reached ' in x][:24],log[-440:] if p.returncode else '')
    assert p.returncode==0
    with (d/'mem').open('rb') as f:
        def rd(addr,n=4):f.seek(addr);return f.read(n)
        def word(addr):return unpack_from('<I',rd(addr))[0]
        ctx=word(L['D']['ctx_ptr']);state=unpack_from('<4I',rd(ctx,16)) if ctx else (0,)*4;style=word(STYLE)
        box=unpack_from('<7I',rd(BOX,28));print(hex(ctx),state,style,box,flush=True)
        actual=rd(PROC_RAM+ARCHIVE_SIZE-RESERVE-len(t),len(t))
        query=rd(paired.QUERY_AT,37)
        if ready:
            dev=word(BFIF_PTR);record=rd(loc,80)
            print('transport',unpack_from('<20I',record))
            assert word(loc)==48 and word(loc+52)==24
            assert unpack_from('<6I',record,56)==(dev+0x433c,dev+0x43c8)*3
            assert unpack_from('<II',record,4)==(word(dev+BFIF_ARCH),(word(dev+BFIF_ARCH+8)+255)&~255)
            pos=0
            for addr,size in struct.iter_unpack('<II',record[12:52]):
                assert addr==PROC_RAM+pos and size==min(0xf0000,ARCHIVE_SIZE-pos)
                pos+=size
            assert pos==ARCHIVE_SIZE and box[3]==0xffffffff
    if keys:
        nv=(d/'nv').read_bytes();v=fields(nv)
        print('saved',unpack_from('<I',nv,4)[0]+4,v.get(TAG))
        assert v[TAG]==bank[idx-1][32:40] and style==0 and actual==t
    return state,style,box,actual,query

def cycle(d):
    bank=samples()
    fw,t,h,reg,L=build()
    assert h[0x210c6-BASE:0x210ca-BASE]==bytes(4) and b'JP?1' not in h
    chips,archive,_=sim.cpu.speed_test.components(fw)
    assert not any(sim.cpu.b.jpeg_module(chip) for chip in chips)
    assert not any(t[:2*SIZE])
    run(d,'save',bank)
    state,style,box,data,q=run(d,'reordered',bank[::-1],True)
    assert state[:3]==(1,3,1) and style==1 and data==select(t,bank[2])[2]
    assert q[paired.TOKEN:paired.TOKEN+8]==data[-268:-260]
    for case,files in [('truncated',[bank[2][:-1],bank[1]]),('empty',[])]:
        state,style,box,payload,query=run(d,case,files,True)
        assert style==0 and state[2]==0 and payload==t
    print('virtual power cycle, reordered, missing and truncated OK')

def stress(d):
    from playback import check
    fw,t,h,reg,L=build()
    check(d,h,[2,1,0])
    chips,arc,_=sim.cpu.speed_test.components(fw)
    dev,buf,ctx,D=0x140000,0x230000,0x180000,packets.DATA
    bank=samples()
    for case in ('late','removed','during','tx_fail','finish_fail','wake','pending','off','negative','positive'):
        raw=bank[1 if case=='negative' else 2]
        name,mode,expected=select(t,raw)
        a=Asm(packets.START);a.li('SP',0x300000)
        pieces=[(BASE,h),(BFIF_PTR,pack('<I',dev)),(L['D']['ctx_ptr'],pack('<I',ctx)),
                (ctx,pack('<4I',1,3,3,0)),(BOX,raw[32:40]+pack('<II',1,0 if case=='late' else buf)),
                (dev+BFIF_ARCH+4,pack('<III',PROC_RAM,0,ARCHIVE_SIZE))]
        for site,off in [(0xc0030,0),(FREE,4),(0x6c8a4,8),(0x6c104,12)]:
            s=Asm(site);s.li('P0',D+off);s.ld32('R0','P0');s.add7('R0',1);s.st32('P0',0,'R0')
            if case=='during' and off==12:
                s.link(16);s.call(CANCEL);s.unlink()
            s.li('R0',-18 if (off==8 and case=='tx_fail') or (off==12 and case=='finish_fail') else 0);s.rts()
            pieces.append((site,s.assemble()))
        if case=='removed':call(a,CANCEL)
        for i in range(2 if case=='wake' else 1):
            call(a,L['T']['gate'],dev);call(a,L['T']['finish'],dev)
        if case=='late':
            # Deliver a matching card entry after the worker closed the slot.
            pieces.append((ctx+8,bytes(4)))
            a.li('P3',ctx);a.li('R6',3);call(a,MATCH,buf)
            call(a,COPY,D+88,ctx,16)
            call(a,L['T']['set'],0,0x1033,0)
        if case in ('pending','off'):
            pieces.append((ctx+C_ITEMS+20,bank[1][:40]))
            for i in range(200):call(a,L['T']['set'],0,0x1033,i%2)
            if case=='off':call(a,L['T']['set'],0,0x1033,0)
        call(a,COPY,D+16,BOX,28);call(a,COPY,D+44,STYLE,4)
        call(a,COPY,D+48,paired.QUERY_AT,37)
        call(a,COPY,D+128,PROC_RAM+len(arc)-RESERVE-len(t),len(t))
        out=packets.run(d,'bf547',a,pieces,1600000,[(PROC_RAM,arc),(buf,raw+bytes(3))])
        times=2 if case=='wake' else 1
        assert unpack_from('<4I',out)==(150 if case=='late' else 0,int(case!='late'),times,times)
        got=unpack_from('<I',out,44)[0]
        if case=='late':
            assert unpack_from('<4I',out,88)==(1,3,0,0)
            assert out[16:24]==bytes(8) and unpack_from('<I',out,28)[0]==0xffffffff
        assert got==(mode if case in ('wake','negative','positive') else 0),(case,got)
        assert out[128:128+len(t)]==(t if case in ('late','removed') else expected)
        if case in ('pending','off'):assert out[16:24]==(bank[1][32:40] if case=='pending' else bytes(8))
        print(case,'OK',flush=True)
        if case in ('negative','positive'):
            # Feed the actual latched value into the JPEG fixture. Its synthetic
            # second frame is Off, independent of the cold-start selector.
            def latch(asm,value):
                asm.li('P0',STYLE);asm.li('R0',got if value else 0);asm.st32('P0',0,'R0')
            with paired.patch.object(send_cpu,'menu',latch):
                row,current=paired.check_pair(d,fw,out[128:128+len(t)],select(t,bank[0])[2],out[48:85],mode)
            tables=m9fw.find(fw.tree,'LUTS/PROCESS/LUTS').data
            for k in range(4):
                fusion_test.execute(d,chips[k//2],k,current,tables,row+bytes(31),True,
                                    style_cube=decode(raw)[2],short=True)
            print(name,'four cores OK')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        if 'stress' in sys.argv:
            packets.SIM=pro_test.b_core_sim(d)
            stress(d)
        else: cycle(d)

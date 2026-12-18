"""Offline handoff between BF547 UI, stock broadcast and BF561 simulators."""
from film import *
import paired
from burst import call,save,RTS

def broadcast(d,host,archive,payload,fail=False):
    # Isolated BF547 only. Use the native queue, both command-7 destinations
    # and the native transfer loop. Substitute RTOS, SPI and DMA peripherals.
    dev,vt,src,D=0x140000,0x14b000,0x5abe80,packets.DATA
    a=Asm(packets.START);a.li('SP',0x300000)
    pieces=[(BASE,host),(dev+0x41f8,pack('<I',vt)),(vt+8,pack('<II',packets.FUNC,packets.FUNC)),
            (packets.FUNC,RTS),(D,pack('<II',D+32,D+128))]
    for x in (0x6bf5c,0x68e94,0x9233c,0x919b8,0xbfa3c,0xbfa24,0x92304,0x91f6c,0x91f34):
        s=Asm(x);s.li('R0',0);s.rts();pieces.append((x,s.assemble()))
    for x,v in [(0x6c7f8,0x18),(0x6c800,0)]:
        s=Asm(x);(s.hi if v else s.lo)('R7',v);pieces.append((x,s.assemble()))
    for x,off in [(0x694b0,0),(0x92290,4)]:
        s=Asm(x);s.li('P0',D+off);s.ld32('P1','P0')
        s.st32('P1',0,'R0');s.st32('P1',4,'R1');s.st32('P1',8,'R2')
        s.add7('P1',12);s.st32('P0',0,'P1')
        s.li('R0',0)
        if fail and not off:
            s.li('R3',D+56);s.mov('R2','P1');s.cmp('R2','==','R3')
            s.li('R3',-18);s.movcc('R0','R3')
        s.rts();pieces.append((x,s.assemble()))
    offset=len(archive)-RESERVE-len(payload)
    assert offset==unpack_from('<I',archive,g.ENTRY)[0]
    call(a,0xbf61c,src+offset,0x200000,len(payload))
    a.li('R0',len(archive));a.st32('SP',12,'R0')
    call(a,0x6c004,dev,1,src);call(a,0x6c6f8,dev,1);save(a,D+8)
    # Mirror only the portion changed by the BF547 for comparison.
    call(a,0xbf61c,D+512,src+offset,len(payload))
    out=packets.run(d,'bf547',a,pieces,1200000,[(src,archive),(0x200000,payload)])
    q,end,rc=unpack_from('<IIi',out)
    cmds=list(struct.iter_unpack('<III',out[32:q-D]))
    assert cmds[:2]==[(dev+port,7,9) for port in (0x433c,0x43c8)],cmds
    if fail:
        assert rc<0 and end==D+128,(rc,end)
        return None
    assert rc>=0,rc
    chunks=list(struct.iter_unpack('<III',out[128:end-D]))
    sent=0
    for _,addr,n in chunks:
        assert addr==src+sent and 0<n<=0xf0000 and n%256==0
        sent+=n
    assert sent==len(archive)
    assert out[512:512+len(payload)]==payload
    print('BF547 broadcast',len(chunks),'DMA blocks',sent,'bytes',flush=True)
    return out[512:512+len(payload)]

def exercise(simulate,indices=(3,2,0)):
    with tempfile.TemporaryDirectory() as tmp, paired.patch.object(
            packets,'SIM',pro_test.b_core_sim(Path(tmp))):
        run_cases(simulate,indices)

def run_cases(simulate,indices):
    bank=samples()
    keys='menu@6500,up@10000,set@14000'
    for index in indices:
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            files=[bank[0],bank[1][:-1],*bank[1:]] if index else [bank[1][:-1]]
            moves=''.join(',down@%d'%(16500+i*2000) for i in range(index))
            fw,state,titles,stage,t,query=simulate(d,keys+moves+',set@23000',90000000,files)
            if not index:
                assert state==(1,0,0,0) and not titles and not any(stage)
                continue
            name,mode,expected=select(t,bank[index-1])
            assert titles==[decode(raw)[0] for raw in bank]
            assert state==(1,3,index,mode) and stage==expected
            paired.bind(fw)
            chips,arc,h=sim.cpu.speed_test.components(fw)
            if index==3:assert broadcast(d,h,arc,stage,True) is None
            data=broadcast(d,h,arc,stage)
            row,current=paired.check_pair(d,fw,data,select(t,bank[0])[2],query,state[3])
            tables=m9fw.find(fw.tree,'LUTS/PROCESS/LUTS').data
            for k in range(4):
                fusion_test.execute(d,chips[k//2],k,current,tables,row+bytes(31),True,
                                    style_cube=decode(bank[index-1])[2],short=True)
            print(name,'four cores OK',flush=True)

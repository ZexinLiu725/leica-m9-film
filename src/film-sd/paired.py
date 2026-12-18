"""Bind the existing dual-DSP preflight to the requested film payload."""
from film import *
from unittest.mock import patch

QUERY_AT=0x4a9b4
TOKEN=21

def bind(fw):
    # Keep the original archive and job integrity tests. A passing DSP must
    # also have exactly the two requested PROCESS check words in its own RAM.
    _,arc,h=sim.cpu.speed_test.components(fw)
    assert h[QUERY_AT-BASE:QUERY_AT-BASE+37]==pair_guard.QUERY
    base=pair_guard.PROBE
    start=base+210
    a=Asm(start);a.if_cc('out',neg=True)
    a.li('P1',g.ARCH+len(arc)-RESERVE-268)
    a.mov('P2','P0');a.add7('P2',TOKEN);a.li('R2',8)
    a.label('loop')
    a.data(fast_gr.assemble('R1=B[P1++] (Z); R3=B[P2++] (Z);'))
    a.cmp('R1','==','R3');a.if_cc('out',neg=True)
    a.add7('R2',-1);a.cmp('R2','==',0);a.if_cc('loop',neg=True)
    a.label('out');a.li('R1',ord('G'));a.jump_s(base+132)
    body=a.assemble()
    assert len(body)<=46
    for i in range(2):
        node=m9fw.find(fw.tree,'BF561/bf'+str(i))
        raw=bytearray(node.data);p=g.offset(raw,base,256)
        assert raw[p+122:p+132]==bytes.fromhex('110801e1470041e10000')
        assert not any(raw[p+210:p+256])
        raw[p+124:p+128]=send_cpu.branch(base+124,start)[1]
        raw[p+210:p+210+len(body)]=body
        node.data=bytes(raw)

def check_pair(d,fw,payload,previous,requested=None,mode=1):
    chips,arc,h=sim.cpu.speed_test.components(fw)
    prefix=arc[:-RESERVE-len(payload)]
    def archive(data):return prefix+data+bytes(RESERVE)
    current=archive(payload)
    old=archive(previous)
    query=bytearray(pair_guard.QUERY);query[TOKEN:TOKEN+8]=payload[-268:-260]
    if requested is not None:
        assert requested==query
        query=requested
    host=bytearray(h);host[QUERY_AT-BASE:QUERY_AT-BASE+37]=query
    assert mode in (1,2) and not any(payload[(2-mode)*SIZE:(3-mode)*SIZE])
    with patch.object(pair_guard,'QUERY',bytes(query)):
        answers=[]
        for i,chip in enumerate(chips):
            good=pair_guard.probe(d,chip,i,current)
            damaged=pair_guard.probe(d,chip,i,current,damaged=True)
            # This changes only the assertion in the simulator harness.
            with patch.object(pair_guard,'YES',pair_guard.NO):
                stale=pair_guard.probe(d,chip,i,old)
            answers.append((good,stale,damaged,None))
        for left,right in [(0,0),(1,0),(0,1),(1,1),(2,0),(0,2),(3,0),(0,3)]:
            row=send_cpu.send(d,[(BASE,bytes(host))],pro=True,defer=True,enabled=mode,
                 checks=[answers[0][left],answers[1][right]])[0]
            assert row[13]&0xc0==(0 if left or right else (64 if mode==1 else 192))
            if not left and not right:valid=row
    print('both current, stale left, stale right, both stale and damaged: OK')
    return valid,current

if __name__=='__main__':
    fw,t=engine();bind(fw)
    bank=samples()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);packets.SIM=pro_test.b_core_sim(d)
        check_pair(d,fw,select(t,bank[2])[2],select(t,bank[0])[2])

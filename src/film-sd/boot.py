"""Offline cold-start alternative. Never send an archive from the UI."""
import runtime_vm as rt
from runtime_vm import *
from runtime_vm import _addc
from bench import fields

TAG=0xf904
BOX=0xbc9c4
# key[8], ready, pointer (0 waiting, -1 closed), cancelled, candidate mode, tx status
MOUNT=REG_SET[0]
MATCH=REG_READ[0]+284
CANCEL=REG_DATA[0]+520
CLI=bytes.fromhex('3300')
STI=bytes.fromhex('4300')
def regions(n,dc,pc,rc,sc,D,P,R,S):
    # The persistent selection is the two file check words, never a slot number.
    nv=Asm(CONFIRM[0]); nv.label('save')
    nv.push(7);nv.link(16);nv.mov('R7','R0');nv.li('R1',TAG);nv.li('R2',8)
    nv.li('R3',BOX);nv.st32('SP',12,'R3');nv.call(0x773bc)
    nv.mov('R0','R7');nv.unlink();nv.pop(7);nv.jump_l(0xcb8ee)
    nv.label('load');nv.cmp('R7','<',0);nv.if_cc('loaded')
    nv.link(16);nv.li('R3',BOX);nv.st32('SP',12,'R3')
    nv.mov('R0','R4');nv.li('R1',TAG);nv.li('R2',8);nv.call(0x77300);nv.unlink()
    nv.label('loaded');nv.li('P0',BOX);nv.li('R0',1);nv.st32('P0',8,'R0');nv.jump_l(0xcb940)
    # Only the mount task reads files. Publish a private immutable copy.
    assert len(rc)<=MATCH-REG_READ[0],len(rc)
    rc=rc.ljust(MATCH-REG_READ[0],b'\0')
    b=Asm(MATCH);b.push(7,5);b.link(16);b.mov('R7','R0');b.li('P5',BOX)
    b.ld32('R1','P5',16);b.cmp('R1','==',0);b.if_cc('ret',neg=True)
    b.ld32('R1','P5',12);b.cmp('R1','==',0);b.if_cc('ret',neg=True)
    b.add7('R0',32);b.mov('R1','P5');b.li('R2',8);b.call(MEMCMP)
    b.cmp('R0','==',0);b.if_cc('ret',neg=True)
    b.li('R0',LENGTH+3);b.call(MALLOC);b.cmp('R0','==',0);b.if_cc('ret')
    b.mov('R1','R7');b.li('R2',LENGTH+3);b.call(COPY)
    b.data(CLI);b.ld32('R1','P5',12);b.cmp('R1','==',0);b.if_cc('late',neg=True)
    b.st32('P3',8,'R6');b.st32('P5',12,'R0');b.data(STI);b.jump_s('ret')
    b.label('late');b.data(STI);b.call(FREE)
    b.label('ret');b.unlink();b.pop(7,5);b.rts()
    d=Asm(CANCEL);d.label('cancel');d.li('P0',BOX);d.li('R0',1);d.st32('P0',16,'R0');d.rts()
    assert REG_DATA[0]+len(dc)<=CANCEL
    a=Asm(MOUNT);a.label('mount');a.push(7,3);a.link(16);a.li('P5',BOX)
    a.ld32('R0','P5',12);a.cmp('R0','==',0);a.if_cc('exit',neg=True)
    a.ld32('R0','P5');a.ld32('R1','P5',4);a.or_('R0','R0','R1')
    a.cmp('R0','==',0);a.if_cc('exit')
    a.call(P['ctx_ensure']);a.cmp('R0','==',0);a.if_cc('exit')
    a.mov('P3','R0');a.call(S['scan'])
    a.ld32('R0','P5',12);a.cmp('R0','==',0);a.if_cc('exit',neg=True)
    a.call(CANCEL)
    a.label('exit');a.unlink();a.pop(7,3);a.rts()

    # Menu changes only pending identity. Disarm current style until next boot.
    a.label('set');a.li('P0',D['ctx_ptr']);a.ld32('P1','P0')
    a.cmp('P1','==',0);a.if_cc('return')
    a.ld32('R0','P1',4);a.cmp('R0','<u','R2');a.if_cc('return')
    # Explicit Off must also forget a missing or late file, even if the
    # displayed index already fell back to zero during boot.
    a.cmp('R2','==',0);a.if_cc('change')
    a.ld32('R0','P1',8);a.cmp('R0','==','R2');a.if_cc('return')
    a.label('change')
    a.li('P0',BOX);a.li('R0',0);a.li('R1',0)
    a.cmp('R2','==',0);a.if_cc('publish')
    a.mov('R3','R2');a.shl('R3',6);a.mov('P2','R3');a.add('P2','P2','P1')
    for pos,reg in [(0,'R0'),(4,'R1')]:a.ld32(reg,'P2',C_ITEMS-STRIDE+20+32+pos)
    a.label('publish');a.li('P2',STYLE);a.data(CLI)
    a.st32('P0',0,'R0');a.st32('P0',4,'R1');a.st32('P1',8,'R2')
    a.li('R0',1);a.st32('P0',16,'R0');a.li('R0',0);a.st32('P2',0,'R0');a.data(STI)
    a.label('return');a.li('R0',0);a.rts()

    # First native transfer only. No SD access or mutex while waiting.
    a.label('gate');a.push(4,3);a.link(16);a.mov('R7','R0');a.li('P5',BOX);a.li('R6',150)
    a.label('poll');a.ld32('R0','P5',12);a.cmp('R0','==',0);a.if_cc('claim',neg=True)
    a.ld32('R0','P5',16);a.cmp('R0','==',0);a.if_cc('claim',neg=True)
    a.ld32('R0','P5',8);a.cmp('R0','==',0);a.if_cc('sleep')
    a.ld32('R0','P5');a.ld32('R1','P5',4);a.or_('R0','R0','R1');a.cmp('R0','==',0);a.if_cc('claim')
    a.label('sleep');a.li('R0',2);a.li('R1',0);a.call(0xc0030);a.add7('R6',-1);a.cmp('R6','==',0);a.if_cc('poll',neg=True)
    a.label('claim');a.li('R1',-1);a.data(CLI);a.ld32('R6','P5',12);a.st32('P5',12,'R1');a.data(STI)
    a.cmp('R6','<',0);a.if_cc('send');a.cmp('R6','==',0);a.if_cc('send')
    a.ld32('R0','P5',16);a.cmp('R0','==',0);a.if_cc('free',neg=True)
    a.mov('P4','R7');a.ld32('R0','P4',BFIF_ARCH+4);a.li('R1',PROC_RAM)
    a.cmp('R0','==','R1');a.if_cc('free',neg=True)
    a.ld32('R0','P4',BFIF_ARCH+12);a.li('R1',ARCHIVE_SIZE)
    a.cmp('R0','==','R1');a.if_cc('free',neg=True)
    a.call(P['grpos_entry']);a.cmp('R0','==',0);a.if_cc('free')
    a.mov('P4','R6');a.ld32('R2','P4',4);a.mov('R1','R6')
    a.call(P['apply_grpos']);a.ld32('R0','P4',4);a.st32('P5',20,'R0')
    a.label('free');a.mov('R0','R6');a.call(FREE)
    a.label('send');a.mov('R0','R7');a.call(0x6c8a4);a.st32('P5',24,'R0')
    a.unlink();a.pop(4,3);a.rts()
    a.label('finish');a.link(16);a.call(0x6c104)
    a.li('P0',BOX);a.li('P1',STYLE);a.li('R2',0);a.data(CLI)
    a.ld32('R1','P0',24);a.or_('R1','R1','R0');a.cmp('R1','<',0);a.if_cc('commit')
    a.ld32('R1','P0',16);a.cmp('R1','==',0);a.if_cc('commit',neg=True)
    a.ld32('R2','P0',20)
    a.label('commit');a.st32('P1',0,'R2');a.data(STI);a.unlink();a.rts()
    regions=[(REG_DATA,dc.ljust(CANCEL-REG_DATA[0],b'\0')+d.assemble(),'data'),
             (REG_PATCH,pc[:P['acq_unlock']-REG_PATCH[0]],'apply'),
             (REG_READ,rc+b.assemble(),'read'),(REG_SCAN,sc,'scan'),
             (REG_SET,a.assemble(),'boot'),(CONFIRM,nv.assemble(),'nv'),((BOX,BOX+80),bytes(80),'mailbox')]
    for (lo,hi),code,name in regions:assert len(code)<=hi-lo,(name,len(code),hi-lo)
    return regions,dict(D=D,P=P,S=S,R=R,T=a.labels,N=nv.labels)

def install(h,L):
    for pc,old,tgt in [(0x751bc,0xcb8ee,L['N']['save']),(0x75030,0xcb940,L['N']['load']),
                       (0x6c92a,0x6c8a4,L['T']['gate']),(0x6c930,0x6c104,L['T']['finish'])]:
        assert h[pc-BASE:pc-BASE+4]==send_cpu.branch(pc,old,True)[1]
        h[pc-BASE:pc-BASE+4]=send_cpu.branch(pc,tgt,True)[1]

def build():
    fw,t=engine();paired.bind(fw)
    h,regions,L=rt.patch_host(fw,t,sys.modules[__name__])
    m9fw.find(fw.tree,'BF547').data=h
    blob=fw.pack();fw=m9fw.Firmware(blob)
    assert not m9fw.check_limits(fw)[1] and fw.pack()==blob
    return fw,t,h,regions,L

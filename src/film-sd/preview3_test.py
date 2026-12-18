"""BF547 fixture. Mocks only heap and the boundary of the native header writer."""
from preview3 import *
from PIL import Image
import numpy as np
import radial_cpu
from color_cpu import tetra
from io import BytesIO
D=packets.DATA
BUF=0x400000
REC=0x160000
def fixture(d,blob,mode,fault='',slot=2,live=False):
    fw=m9fw.Firmware(blob)
    _,arc,h=sim.cpu.speed_test.components(fw)
    raw=(rc2/'FILM'/('POSITIVE.M9F' if mode==1 else 'NEGATIVE.M9F')).read_bytes()
    payload=select(arc[TABLE-PROC_RAM:-RESERVE],raw)[2]
    arc=arc[:TABLE-PROC_RAM]+payload+bytes(RESERVE)
    if fault=='archive':arc=bytes(4)+arc[4:]
    src=0x181c700+slot*0x64500
    pixels=(root.parents[1]/'2026-12-12/source-photos/徕卡m9/L1005883.JPG').read_bytes()
    image=np.asarray(Image.open(BytesIO(pixels[5864:]))).reshape(-1,3).copy()
    image[-256:]=np.arange(256)[:,None]
    a=Asm(packets.START);a.li('SP',0x300000);a.link(48)
    a.li('P5',D+256)
    args=[0x200200,0x200000,0x45400,src if fault!='pointer' else 0,95,2,REC+0x360,0xff900000,0x4000,0]
    for i,x in enumerate(args):
        if i<3:a.li('R'+str(i),x)
        else:a.li('R3',x);a.st32('SP',4*i,'R3')
    target=0x1027f00+(9+slot)*N*3 if live else BUF
    if live:
        a.li('P5',REC);a.li('P4',D+32);a.li('R6',target if fault!='pointer' else target+32)
        a.li('R0',-1 if fault=='dma' else 0);a.jump_l(0x5a846)
    else:a.call(WRAP)
    a.label('after');a.li('P0',D);a.st32('P0',40,'R0');a.st32('P0',44,'P5')
    a.unlink()
    capture=Asm(0x83fd0);capture.li('P0',D)
    for i in range(10):
        if i<3:capture.st32('P0',4*i,'R'+str(i))
        else:capture.ld32('R3','SP',4*i);capture.st32('P0',4*i,'R3')
    capture.li('R0',-21);capture.rts()
    alloc=Asm(MALLOC);alloc.li('P0',D);alloc.st32('P0',48,'R0');alloc.li('R0',0 if fault=='oom' else BUF-13);alloc.rts()
    free=Asm(FREE);free.li('P0',D);free.st32('P0',52,'R0');free.rts()
    pieces=[(BASE,h),(SLOT+slot*8,pack('<II',REC+int(fault=='stale')*4,mode)),
            (BOX+20,pack('<I',mode if fault!='mode' else 3-mode)),(D+264,pack('<I',D+512)),(D+512,pack('<I',REC)),
            (REC+0x35c,pack('<I',slot if fault!='index' else 7)),(REC+0x139,b'\x02'),(REC+0x137,bytes([5 if fault=='mono' else 2])),
            (0x83fd0,capture.assemble()),(MALLOC,alloc.assemble()),(FREE,free.assemble())]
    for kind,off in [('space',0x13a),('small',0x24),('quality',0x139)]:
        if fault==kind:pieces.append((REC+off,b'\x01'))
    orig=image.tobytes()
    if live:a.assemble();pieces.extend([(REC+12,pack('<I',int(fault!='dng'))),send_cpu.branch(0x5a84c,a.labels['after'])])
    high=[(PROC_RAM,arc),(src,orig),(target-32,b'X'*32+(orig if live else b'X'*(N*3))+b'X'*32)]
    result=packets.run(d,'bf547',a,pieces,15000000,high)
    words=unpack_from('<14I',result)
    if mode and not fault:
        args[3]=BUF
    if live:assert words[10:14]==(D+32,REC,0,0)
    else:
        assert words[:10]==tuple(args),(fault,words,args)
        assert words[10:12]==(0xffffffeb,D+256)
        assert words[12]==(N*3+31 if mode and fault in ('','oom') else 0)
        assert words[13]==(BUF-13 if mode and not fault else 0)
    with (d/f'bf547{len(pieces)}.mem').open('rb') as f:
        f.seek(src);assert f.read(len(orig))==orig
        f.seek(target-32);assert f.read(32)==b'X'*32
        actual=f.read(N*3);assert f.read(32)==b'X'*32
    if mode and not fault:
        ref=tetra(image,raw[40:-256],27,fast_gr.KNOTS)
        if mode==1:
            y,x=np.ogrid[:214,:320]
            radius=((x*32-5104)**2+(y*32-3408)**2)>>11
            ref[:214*320]=radial_cpu.apply(ref[:214*320],raw[-256:],radius,gradient=True)
        assert actual==ref.tobytes(),(np.frombuffer(actual,'u1')!=ref.ravel()).sum()
    else:assert actual==(orig if live else b'X'*(N*3))
    print('gallery' if live else 'EXIF',mode,slot,fault or 'normal','ok',flush=True)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        blob,_=candidate3()
        for m,s in [(1,0),(2,6),(0,1)]:fixture(Path(tmp),blob,m,slot=s)
        for f in ['oom','stale','mode','index','pointer','mono','small','space','quality','archive']:fixture(Path(tmp),blob,1,f)
        for m,s in [(1,6),(2,0),(0,1)]:fixture(Path(tmp),blob,m,slot=s,live=True)
        for f in ['dma','dng','stale','mode','index','pointer','mono','small','space','quality','archive']:fixture(Path(tmp),blob,1,f,live=True)

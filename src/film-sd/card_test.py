"""Virtual camera only. The fixture terminates inside the first gallery scan.
Never export this instrumented image as an updater."""
from film import *
from virtual_update import launch,mksd,UP,subprocess
from burst import call

START=0x5b448
OPEN,READ,CLOSE=0xa7c8c,0xa81cc,0xa7a0c
MALLOC,COPY=0xc5540,0xbf61c

def read_file(a, *, menu_safe=False):
    # R0: path; R1: aligned scratch of LENGTH + 3. Return validated mode or 0.
    a.label('read')
    a.push(4,3);a.link(16)
    a.mov('P4','R1');a.li('R1',0xf4f6c);a.call(OPEN)
    a.mov('R7','R0');a.cmp('R0','==',0);a.if_cc('fail')
    a.mov('R1','P4');a.li('R2',LENGTH+1);a.call(READ)
    a.mov('R6','R0');a.mov('R0','R7');a.call(CLOSE)
    a.li('R1',LENGTH);a.cmp('R6','==','R1');a.if_cc('fail',neg=True)
    a.ld32('R0','P4');a.li('R1',int.from_bytes(b'FS01','little'))
    a.cmp('R0','==','R1');a.if_cc('fail',neg=True)
    a.ld32('R4','P4',4);a.add7('R4',-1);a.cmp('R4','<=u',1);a.if_cc('fail',neg=True)
    a.ldb('R0','P4',8);a.cmp('R0','==',0);a.if_cc('fail')
    a.ldb('R0','P4',31);a.cmp('R0','==',0);a.if_cc('fail',neg=True)
    if menu_safe:
        # Only display simple printable labels. Byte 31 is a verified NUL.
        a.mov('P0','P4');a.add7('P0',8);a.li('R1',94);a.li('R2',37)
        a.label('character');a.ldb('R0','P0');a.cmp('R0','==',0);a.if_cc('title_end')
        a.cmp('R0','==','R2');a.if_cc('fail')
        a.add7('R0',-32);a.cmp('R1','<u','R0');a.if_cc('fail')
        a.add7('P0',1);a.jump_s('character')
        a.label('title_end')
    a.ld32('R6','P4',32);a.ld32('R7','P4',36)
    a.li('R0',0);a.st32('P4',32,'R0');a.st32('P4',36,'R0')
    a.li('R3',LENGTH-256);a.mov('R2','P4');a.add('R2','R2','R3');a.mov('P0','R2')
    a.li('R3',256);a.li('R1',127);a.cmp('R4','==',1);a.movcc('R1','R0')
    a.label('range')
    a.ldb('R2','P0');a.cmp('R1','<u','R2');a.if_cc('fail')
    a.add7('P0',1);a.add7('R3',-1);a.cmp('R3','==',0);a.if_cc('range',neg=True)
    for i in range(3):a.stb('P0',i,'R0')
    a.mov('P0','P4');a.li('R1',0);a.li('R3',(LENGTH+3)//4)
    a.label('sum')
    a.ld32('R2','P0');a.add7('P0',4)
    a.add('R0','R0','R2');a.add('R1','R1','R0')
    a.add7('R3',-1);a.cmp('R3','==',0);a.if_cc('sum',neg=True)
    a.cmp('R0','==','R6');a.if_cc('fail',neg=True)
    a.cmp('R1','==','R7');a.if_cc('fail',neg=True)
    a.st32('P4',32,'R6');a.st32('P4',36,'R7')
    a.mov('R0','R4');a.add7('R0',1);a.jump_s('exit')
    a.label('fail');a.li('R0',0)
    a.label('exit');a.unlink();a.pop(4,3);a.rts()

def fixture(count):
    a=Asm(START);a.link(16)
    # Preserve separate read buffers only in this test so the DSP fixture
    # can consume the actual validated bytes, without reopening the files.
    a.li('R0',(LENGTH+3)*count);a.call(MALLOC);a.mov('P5','R0')
    a.la('P0','address');a.st32('P0',0,'R0')
    a.cmp('R0','==',0);a.if_cc('done')
    a.la('P3','paths');a.la('P4','result');a.li('R5',count)
    a.label('loop')
    a.mov('R0','P3');a.mov('R1','P5');a.call('read')
    a.st32('P4',0,'R0');a.cmp('R0','==',0);a.if_cc('next')
    a.mov('R0','P4');a.add7('R0',4);a.mov('R1','P5');a.add7('R1',8)
    a.li('R2',24);a.call(COPY)
    a.label('next')
    a.mov('R0','P5');a.li('R1',LENGTH+3);a.add('R0','R0','R1');a.mov('P5','R0')
    a.add7('P4',28);a.add7('P3',20);a.add7('R5',-1);a.cmp('R5','==',0);a.if_cc('loop',neg=True)
    a.label('done');a.nop();a.label('stop');a.jump_s('stop')
    read_file(a)
    a.align();a.label('paths')
    for i in range(count):
        a.data(('\\FILM\\F%07d.M9F'%i).encode().ljust(20,b'\0'))
    a.align();a.label('address');a.data(bytes(4))
    a.label('result');a.data(bytes(28*count))
    code=a.assemble()
    assert START+len(code)<0x5bdac
    return code,a.labels

def card(d,files,*,photo=True):
    sd=d/'virtual.img'
    free=mksd.fat32_image(str(sd),4096,'FILMLAB')-1
    with sd.open('r+b') as f:
        start=8192*512;f.seek(start+36);fat=int.from_bytes(f.read(4),'little')
        base=start+512*(32+2*fat)
        def entry(cl,slot,name,ref,size=0):
            f.seek(base+(cl-2)*32768+32*slot)
            f.write(pack('<11sB14xHI',name.ljust(11).encode(),32 if size else 16,ref,size))
        entry(2,1,'DCIM',3);entry(3,2,'100LEICA',4);entry(2,2,'FILM',5)
        for cl in [3,4,5]:
            entry(cl,0,'.',cl);entry(cl,1,'..',3 if cl==4 else 0)
        chain=[0xfffffff]*3
        def add(cl,slot,name,data):
            ref=len(chain)+3;entry(cl,slot,name,ref,len(data))
            f.seek(base+(ref-2)*32768);f.write(data)
            chain.extend(list(range(ref+1,ref+(len(data)+32767)//32768))+[0xfffffff])
        if photo:add(4,2,'L1006361JPG',(root.parent/'Neon-P2/L1006361.jpg').read_bytes())
        for i,file in enumerate(files):add(5,i+2,'F%07dM9F'%i,file)
        for i in range(2):
            f.seek(start+(1+i*6)*512+488);f.write(pack('<II',free-len(chain),3+len(chain)))
            f.seek(start+(32+i*fat)*512+12);f.write(pack('<%dI'%len(chain),*chain))
    return sd

def run(d):
    fw,template=engine()
    bank=samples()
    trial=bank[0]
    bank.extend([trial[:-1],trial+b'x',trial[:80]+bytes([trial[80]^1])+trial[81:]])
    sd=card(d,bank)
    code,labels=fixture(len(bank)+1)
    host=bytearray(m9fw.find(fw.tree,'BF547').data)
    site=0x5ab78
    host[site-BASE:site-BASE+4]=send_cpu.branch(site,START)[1]
    host[START-BASE:START-BASE+len(code)]=code
    app=d/'test.bin';app.write_bytes(host)
    blank=d/'blank.bin';blank.write_bytes(fw.pack())
    subprocess.run([sys.executable,'-BI',UP/'emu/mkflash.py',blank,'--out',d],check=True,stdout=subprocess.DEVNULL)
    p=launch(d,'',sd,limit=85000000,div=4,M9_APP=str(app),M9_DUMP=str(d/'mem'),
             M9_TRACE_PCS=','.join('%x'%k for k in (START,labels['read'],labels['done'])))
    try: log=p.communicate(timeout=100)[0]
    finally:
        if p.poll() is None:p.terminate();p.wait()
    assert p.returncode==0 and ('reached %08x'%labels['done']) in log,log[-900:]
    with (d/'mem').open('rb') as f:
        f.seek(labels['address'])
        addr=unpack_from('<I',f.read(4))[0]
        assert 0<addr<0x4000000-(LENGTH+3)*(len(bank)+1)
        f.seek(labels['result'])
        got=[struct.unpack('<I24s',f.read(28)) for _ in range(len(bank)+1)]
        f.seek(addr)
        recovered=[f.read(LENGTH+3)[:LENGTH] for _ in got]
    rows=[(mode,title.rstrip(b'\0').decode()) for mode,title in got]
    print('BF547 SD',rows)
    assert rows==[(1,'Positive P2'),(2,'Negative'),(1,'Positive P3')]+[(0,'')]*4
    chips,archive,host=sim.cpu.speed_test.components(fw)
    luts=m9fw.find(fw.tree,'LUTS/PROCESS/LUTS').data
    packets.SIM=pro_test.b_core_sim(d)
    for idx,(mode,title) in enumerate(rows):
        if not mode:continue
        raw=recovered[idx]
        assert raw==bank[idx]
        name,slot,payload=select(template,raw)
        assert (name,slot)==(title,mode)
        arc=archive[:-len(template)-RESERVE]+payload+bytes(RESERVE)
        cube=raw[HEADER.size:-256]
        reply=[pair_guard.probe(d,chip,i,arc) for i,chip in enumerate(chips)]
        cmd=send_cpu.send(d,[(BASE,host)],pro=True,defer=True,enabled=mode,checks=reply)[0]
        assert cmd[13] in (66,67) if mode==1 else cmd[13] in (194,195)
        for k in range(4):
            fusion_test.execute(d,chips[k//2],k,arc,luts,cmd+bytes(31),True,style_cube=cube,short=True)
        print(name,'BF547 card bytes -> host staging -> BF561 RGB/MCU OK')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))

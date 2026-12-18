"""RC3 offline experiment. Frozen RC2 is the only input. Never edit a card."""
from notice import *
import struct
MENU=0x8683c
WRAP=0x5ae38
KERN=0x93904
LIVE=0x7e89c
RAD=0x473c0
REGIONS=[(MENU,0x86954,'dcf_debug_list_files'),(WRAP,0x5b018,'imgstore_ctor_copy'),(KERN,0x93aa8,'usbd_ctor2')]
OPT=REG_DATA[0]+4
REGIONS.extend([(LIVE,0x7e9d8,'ptp_responder_ctor_dup'),(RAD,0x474e8,'prodtest_page_ctor_dup')])
LABEL='Loading films'
TABLE=PROC_RAM+ARCHIVE_SIZE-RESERVE-121532
N=320*216
SLOT=0xbca30
def menu():
    a=Asm(MENU)
    # Only the mount task touches the filesystem. 2 scanning, 3 observed
    # by a live getter, 1 fully published, 0 no card yet.
    a.label('get')
    a.li('P0',REG_DATA[0]);a.data(CLI);a.ld32('P1','P0')
    a.li('R0',0);a.cmp('P1','==',0);a.if_cc('out')
    a.ld32('R1','P1');a.cmp('R1','==',1);a.if_cc('ready')
    a.cmp('R1','==',2);a.if_cc('out',neg=True)
    a.li('R1',3);a.st32('P1',0,'R1');a.jump_s('out')
    a.label('ready')
    a.ld32('R0','P1',8);a.ld32('R1','P1',4);a.add7('R1',1)
    a.li('P0',OPTIONS);a.ld32('P0','P0',4);a.cmp('P0','==',0);a.if_cc('out')
    for off in (0x4c,0x9c):a.st32('P0',off,'R1')
    a.label('out');a.data(STI);a.mov('P0','R2');a.st32('P0',0,'R0');a.li('R0',0);a.rts()
    a.label('set');a.ld32('R0','P1');a.cmp('R0','==',1);a.if_cc('allow')
    a.li('R0',0);a.rts()
    a.label('allow');a.ld32('R0','P1',4);a.jump_l(0xd2606)
    a.label('begin');a.li('P0',OPT);a.la('R0','label');a.st32('P0',0,'R0')
    a.li('R0',2);a.st32('P3',0,'R0');a.data(STI);a.jump_l(0xd2086)
    a.label('publish');a.data(CLI);a.ld32('R2','P3')
    a.cmp('R2','==',0);a.if_cc('unlock')
    a.li('P0',OPT);a.li('R0',0xf45cc);a.st32('P0',0,'R0')
    a.st32('P3',4,'R6');a.li('R0',1);a.st32('P3',0,'R0')
    a.li('P0',OPTIONS);a.ld32('P1','P0',4);a.cmp('P1','==',0);a.if_cc('unlock')
    a.mov('R0','R6');a.add7('R0',1)
    for off in (0x4c,0x9c):a.st32('P1',off,'R0')
    a.label('unlock');a.jump_l(0xd2200)
    a.label('notify')
    a.li('P0',0xe2f6c);a.ld32('R0','P0');a.cmp('R0','==',0);a.if_cc('done')
    a.li('R0',0x18);a.li('R1',0);a.li('R2',0);a.call(0x5326c)
    a.label('done');a.jump_l(0xd222c)
    a.label('reset');a.li('P0',OPT);a.li('R0',0xf45cc);a.st32('P0',0,'R0');a.jump_l(CANCEL)
    a.label('label');a.data(LABEL.encode()+b'\0')
    return a.assemble(),a.labels

def patch_host3(h,preview=True):
    h=bytearray(h)
    def put(pc,b):
        h[pc-BASE:pc-BASE+len(b)]=b
    def replace(pc,old,t,call=False):
        assert h[pc-BASE:pc-BASE+4]==(send_cpu.branch(pc,old,call)[1] if isinstance(old,int) else old),hex(pc)
        put(pc,send_cpu.branch(pc,t,call)[1])
    code,L=menu()
    for (lo,hi,name),b in zip(REGIONS,[code]+(list(preview_code()) if preview else [])):
        assert h[lo-BASE:hi-BASE]==send_cpu.STOCK[lo-BASE:hi-BASE] and len(b)<=hi-lo,(name,len(b))
        put(lo,b)
    replace(0xbca80,0xd2024,L['get'])
    replace(0xd2602,bytes.fromhex('08e40100'),L['set'])
    replace(0xbd5f0,CANCEL,L['reset'],True)
    # Run scan even if Off, or if DSP startup has already closed the transfer.
    replace(0xd25ba,bytes.fromhex('28e40300'),0xd25d0)
    replace(0xd2080,bytes.fromhex('18e60000'),L['begin'])
    replace(0xd21f8,bytes.fromhex('18e40000'),L['publish'])
    tail=Asm(0xd2200);tail.cmp('R2','==',3);tail.if_cc('idle',neg=True)
    tail.li('P0',BOX);tail.li('R0',1);tail.st32('P0',28,'R0');tail.data(STI);tail.jump_l(L['notify'])
    tail.label('idle');tail.data(STI);tail.jump_l(0xd222c)
    assert len(tail.assemble())<=44
    put(0xd2200,tail.assemble())
    # The row count and the already-open popup's geometry are separate.
    # Re-layout only on the UI thread and only once for an observed slow scan.
    draw=Asm(KERN+272);draw.li('P0',OPTIONS);draw.ld32('R1','P0',4)
    draw.cmp('R0','==','R1');draw.if_cc('original',neg=True)
    draw.li('P0',BOX);draw.ld32('R1','P0',28);draw.cmp('R1','==',0);draw.if_cc('original')
    draw.li('R1',0);draw.st32('P0',28,'R1')
    draw.link(32);draw.st32('FP',-4,'R0');draw.mov('P0','R0')
    draw.ld32('R1','P0',0x14);draw.ld32('R2','P0',0x18)
    for off in (0x1c,0x20):
        draw.ld32('R3','P0',off);draw.st32('SP',off-16,'R3')
    draw.call(0x538f4);draw.ld32('R0','FP',-4);draw.add7('R0',0x28);draw.add7('R0',0x28)
    draw.li('P0',REG_DATA[0]);draw.ld32('P0','P0');draw.ld32('R1','P0',8);draw.li('R2',1)
    draw.call(0x54b70);draw.ld32('R0','FP',-4);draw.unlink()
    draw.label('original');draw.jump_l(0x284d0)
    assert len(draw.assemble())<=148 and unpack_from('<I',h,0xfcf78-BASE)[0]==0x284d0
    put(KERN+272,draw.assemble());put(0xfcf78,pack('<I',KERN+272))
    if preview:
        replace(0x39af6,0x83fd0,WRAP,True)
        replace(0x5a846,bytes.fromhex('443021e1'),LIVE)
        put(0x5a84a,bytes(2))
    return bytes(h),L

def candidate3(preview=True):
    fw=m9fw.Firmware((rc2/pkg).read_bytes())
    node=m9fw.find(fw.tree,'BF547')
    node.data,L=patch_host3(node.data,preview)
    m9fw.apply_mod(fw,{'text_add':{k:{LABEL:v} for k,v in [('zh_s','读取中'),('zh','讀取中')]}},root)
    blob=fw.pack();again=m9fw.Firmware(blob)
    assert again.pack()==blob and not m9fw.check_limits(again)[1]
    assert m9fw.find(again.tree,'BF547').data==node.data
    return blob,L

def preview_code():
    # imgw_jpeg_begin: keep the caller's seven stack args and source pixels
    # intact. On any mismatch tail-call the original header writer.
    a=Asm(WRAP)
    a.ld32('P0','P5',8);a.ld32('P0','P0')
    a.ld32('R3','P0',0x35c);a.cmp('R3','<=u',6);a.if_cc('stock',neg=True)
    a.shl('R3',3);a.li('P2',SLOT);a.mov('P1','R3');a.add('P2','P2','P1')
    a.ld32('P1','P2');a.cmp('P1','==','P0');a.if_cc('stock',neg=True)
    a.ld32('R3','P2',4);a.add7('R3',-1);a.cmp('R3','<=u',1);a.if_cc('stock',neg=True)
    a.ld32('R3','P0',0x35c);a.li('P1',0x64500);a.mov('P2','R2');a.mov('R2','P1')
    a.mul('R3','R2');a.mov('R2','P2');a.li('P1',0x181c700);a.mov('P2','R3')
    a.add('P1','P1','P2');a.ld32('P2','SP',12);a.cmp('P1','==','P2');a.if_cc('stock',neg=True)
    for off in (0x13a,0x24):
        a.ldb('R3','P0',off);a.cmp('R3','==',0);a.if_cc('stock',neg=True)
    a.ldb('R3','P0',0x137);a.cmp('R3','<=u',4);a.if_cc('stock',neg=True)
    a.ldb('R3','P0',0x139);a.add7('R3',-2);a.cmp('R3','<=u',1);a.if_cc('stock',neg=True)
    a.ld32('R3','P0',0x35c);a.shl('R3',3);a.mov('P1','R3');a.li('P2',SLOT);a.add('P2','P2','P1')
    a.ld32('R3','P2',4);a.li('P0',BOX);a.ld32('P0','P0',20)
    a.mov('P1','R3');a.cmp('P0','==','P1');a.if_cc('prepare')
    a.label('stock');a.jump_l(0x83fd0)
    a.label('prepare')
    a.link(64)
    for i in range(4):a.st32('FP',-4*(i+1),'R'+str(i))
    a.call(0xc09aa);a.li('R1',TABLE);a.cmp('R0','==','R1');a.if_cc('fallback',neg=True)
    a.li('R0',N*3+31);a.call(MALLOC);a.cmp('R0','==',0);a.if_cc('fallback')
    a.st32('FP',-20,'R0');a.add7('R0',31);a.li('R1',-32);a.and_('R0','R0','R1')
    a.st32('SP',12,'R0');a.ld32('R1','FP',20)
    # The stock producer uses MDMA. Discard any clean lines left from an older slot.
    a.mov('P2','R1');a.li('R2',N*3//32)
    a.label('invalidate');a.data(fast_gr.assemble('FLUSHINV[P2];'));a.add7('P2',32)
    a.add7('R2',-1);a.cmp('R2','==',0);a.if_cc('invalidate',neg=True);a.ssync()
    a.li('R2',N*3);a.call(COPY)
    a.ld32('R3','FP',-16);a.cmp('R3','==',1);a.li('R2',TABLE);a.li('R1',TABLE+SIZE);a.movcc('R2','R1',neg=True)
    live,filter_pc=live_code()
    a.ld32('R0','SP',12);a.call(filter_pc)
    for i in range(16,40,4):a.ld32('R0','FP',8+i);a.st32('SP',i,'R0')
    def restore():
        for i in range(3):a.ld32('R'+str(i),'FP',-4*(i+1))
    restore();a.call(0x83fd0);a.st32('FP',-4,'R0');a.ld32('R0','FP',-20);a.call(FREE)
    a.ld32('R0','FP',-4);a.unlink();a.rts()
    a.label('fallback');restore();a.unlink();a.jump_l(0x83fd0)
    b=a.assemble();a.verify()
    return b,fast_gr.kernel(TABLE,compact=True,dual=True),live,radial()

def live_code():
    # The not-yet-stored gallery has its own seven 320 x 216 buffers.
    # Run only after a successful stock DMA and only in a known gallery slot.
    a=Asm(LIVE)
    a.cmp('R0','<',0);a.if_cc('resume')
    a.ld32('R0','P5',12);a.cmp('R0','==',1);a.if_cc('resume',neg=True)
    a.ld32('R0','P5',0x35c);a.cmp('R0','<=u',6);a.if_cc('resume',neg=True)
    a.shl('R0',3);a.li('P2',SLOT);a.mov('P0','R0');a.add('P2','P2','P0')
    a.ld32('P0','P2');a.cmp('P0','==','P5');a.if_cc('resume',neg=True)
    for off in (0x13a,0x24):
        a.ldb('R0','P5',off);a.cmp('R0','==',0);a.if_cc('resume',neg=True)
    a.ldb('R0','P5',0x137);a.cmp('R0','<=u',4);a.if_cc('resume',neg=True)
    a.ldb('R0','P5',0x139);a.add7('R0',-2);a.cmp('R0','<=u',1);a.if_cc('resume',neg=True)
    a.ld32('R0','P2',4);a.li('P0',BOX);a.ld32('R1','P0',20);a.cmp('R0','==','R1');a.if_cc('resume',neg=True)
    a.add7('R0',-1);a.cmp('R0','<=u',1);a.if_cc('resume',neg=True)
    a.st32('SP',12,'R0')
    a.li('R0',0x1027f00+9*N*3);a.li('R1',N*3);a.li('R2',7)
    a.label('slot');a.cmp('R0','==','R6');a.if_cc('valid')
    a.add('R0','R0','R1');a.add7('R2',-1);a.cmp('R2','==',0);a.if_cc('slot',neg=True);a.jump_s('resume')
    a.label('valid');a.call(0xc09aa);a.li('R1',TABLE);a.cmp('R0','==','R1');a.if_cc('resume',neg=True)
    a.ld32('R0','SP',12);a.cmp('R0','==',0);a.li('R2',TABLE);a.li('R1',TABLE+SIZE);a.movcc('R2','R1',neg=True)
    a.mov('R0','R6');a.call('filter')
    a.label('resume');a.mov('R0','P4');a.li('R1',0x214);a.jump_l(0x5a84c)
    a.label('filter');a.link(24);a.st32('FP',-4,'R0');a.st32('FP',-8,'R2')
    a.li('R1',N);a.call(KERN)
    a.ld32('R0','FP',-8);a.li('R1',TABLE);a.cmp('R0','==','R1');a.if_cc('clean',neg=True)
    a.ld32('R0','FP',-4);a.call(RAD)
    a.label('clean');a.ld32('P2','FP',-4);a.li('R1',N*3//32)
    a.label('flush');a.flush('P2');a.add7('P2',32);a.add7('R1',-1);a.cmp('R1','==',0);a.if_cc('flush',neg=True)
    a.ssync();a.unlink();a.rts()
    code=a.assemble();a.verify()
    return code,a.labels['filter']

def radial():
    # Same GRD3 brightness/warmth bins as the JPEG. Scale coordinates to
    # 320 x 214 active pixels. The last two padding rows are left alone.
    addr=PROC_RAM+ARCHIVE_SIZE-RESERVE-260
    return fast_gr.assemble(f'''
    [--SP]=(R7:4,P5:3);
    P2=R0; P4=R0; P5.L={addr&65535}; P5.H={addr>>16};
    R6=-3408; P3=214; P1=320;
    LSETUP(row,rowend) LC0=P3;
    row: R4=-5104;
    R7=R6; R7*=R6; [--SP]=R6; P1=320;
    LSETUP(pixel,last) LC1=P1;
    pixel: R0=B[P2++] (Z);
    R5=R4.L*R4.L (IS) || R1=B[P2++] (Z);
    R5=R5+R7 (NS) || R2=B[P2++] (Z);
    R3=R0+R2; R3=R3+R1; R3=R3+R1; R3>>=5; R3<<=2;
    P0=R3; R3=R0-R2; R6=R1-R2; R6<<=1;
    R3=MIN(R3,R6); R6=0; R3=MAX(R3,R6); R6=63; R3=MIN(R3,R6); R3>>=4;
    P1=R3; P0=P0+P1; P0=P5+(P0<<1);
    R5=R5>>11 || R3=B[P0++] (Z);
    R5=R5.L*R3.L (IS) || R3=B[P0] (Z);
    R3+=4; R3<<=13; R3=R3-R5; R3>>>=16;
    R6=0; R5=255;
    R0=R0+R3; R0=MAX(R0,R6); R0=MIN(R0,R5);
    R1=R1+R3 (NS) || B[P4++]=R0;
    R1=MAX(R1,R6); R1=MIN(R1,R5);
    R2=R2+R3 (NS) || B[P4++]=R1;
    R2=MAX(R2,R6); R2=MIN(R2,R5);
    B[P4++]=R2; last: R4+=32;
    R6=[SP++]; rowend: R6+=32;
    (R7:4,P5:3)=[SP++]; RTS;
    ''')

def verify_space():
    sys.path.insert(0,str(UP/'tools'))
    import deadcode
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'BF547'
        p.write_bytes(m9fw.find(m9fw.Firmware((rc2/pkg).read_bytes()).tree,'BF547').data)
        dis=p.with_suffix('.dis')
        with dis.open('wb') as f:
            subprocess.run([TOOLS/'binutils/objdump','-D','-b','binary','-m','bfin','--adjust-vma=0x20000',p],stdout=f,check=True)
        with patch.multiple(deadcode,BIN=p,DIS=dis,SPARE=REGIONS),patch.object(sys,'argv',['deadcode','--check']):
            try:deadcode.main()
            except SystemExit as exc:
                if exc.code:raise

def update3():
    verify_space()
    blob,L=candidate3()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        subprocess.run([sys.executable,'-BI',UP/'emu/mkflash.py',rc2/pkg,'--out',d],check=True,stdout=subprocess.DEVNULL)
        (d/pkg).write_bytes(blob)
        with patch.object(build41,'dest',d/pkg),patch.object(build41.vu,'card',build41.card):
            app=build41.vu.update(d,blob)
        assert app==m9fw.find(m9fw.Firmware(blob).tree,'BF547').data
        print('RC2 -> RC3 OK',flush=True)
        stock=build41.vu.STOCK.read_bytes()
        assert build41.vu.update(d,stock)==m9fw.find(m9fw.Firmware(stock).tree,'BF547').data
        print('RC3 -> stock OK',flush=True)

def package3():
    if not __debug__: raise RuntimeError('Assertions required')
    blob,_=candidate3()
    old=m9fw.Firmware((rc2/pkg).read_bytes())
    new=m9fw.Firmware(blob)
    assert sim.cpu.speed_test.components(old)[:2]==sim.cpu.speed_test.components(new)[:2]
    for sub in ['GUI/FONT1','GUI/FONT2']:
        font=m9fw.find(new.tree,sub).data
        assert all(m9fw.font_has(font,ord(c)) for c in '读取中讀取')
    folder=rc2.with_name('Film-SD-RC3')
    folder.mkdir()
    (folder/'FILM').mkdir()
    for name in ['POSITIVE.M9F','NEGATIVE.M9F']:
        source=rc2/'FILM'/name
        target=folder/'FILM'/name
        shutil.copyfile(source,target)
        assert source.read_bytes()==target.read_bytes()
    with (folder/pkg).open('xb') as f:f.write(blob)
    assert (folder/pkg).read_bytes()==blob
    print(folder,len(blob))

if __name__=='__main__':package3()

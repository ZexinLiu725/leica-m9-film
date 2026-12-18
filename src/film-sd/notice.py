"""Build RC2 from the frozen cold-start RC1. Only the menu and notice change."""
from candidate_sd import *
from bench import TOOLS
pkg='M9-2_012.UPD'
rc2=out.with_name('Film-SD-RC2')
START,END=0x71160,0x712f0  # unreferenced ccdcal_dump
ID=0x40
MSG='Restart the camera to apply\nthe selected film simulation.\n\nSET: OK'
TR={'zh_s':'请重新开机以应用所选胶片模拟\n\n按 SET 确定',
    'zh':'請重新開機以套用所選膠片模擬\n\n按 SET 確定'}

def code():
    a=Asm(START)
    a.label('changed')
    a.st32('P2',0,'R0');a.data(STI)
    a.cmp('R2','==',0);a.if_cc('done')
    a.li('P2',0xe2f6c);a.ld32('R0','P2',0)
    a.cmp('R0','==',0);a.if_cc('done')
    # Use the native UI timer after the list closes, as in pixguide.
    a.label('notify');a.link(32)
    a.li('R1',0x369b0);a.add('R0','R0','R1')
    for pos,value in [(12,1),(16,0x14),(20,ID),(24,0)]:
        a.li('R1',value);a.st32('SP',pos,'R1')
    a.li('R1',0x4e20);a.li('R2',10);a.call(0x81a6c);a.unlink()
    a.label('done');a.li('R0',0);a.rts()

    # Extend pixguide's temporary definition 0. Its original restore path
    # runs on the next stock open. Never replace the stock update definitions.
    a.label('find');a.li('R2',ID);a.cmp('R1','==','R2');a.if_cc('ours')
    a.jump_l(0xd2dca)
    a.label('ours');a.link(16);a.st32('FP',-8,'R0')
    a.ld32('R0','FP',4);a.li('R2',0x40f40);a.cmp('R0','==','R2');a.if_cc('copy',neg=True)
    a.label('opened');a.call(0xd2cfe)
    a.ld32('R0','FP',-8);a.li('P2',0xd306c);a.st32('P2',0,'R0');a.call(0xd2c56)
    a.label('copy');a.la('P1','def');a.li('P0',0x102068);a.li('R0',44);a.call(0xd2b80)
    a.li('R0',0);a.unlink();a.rts()
    a.label('answer');a.mov('P2','R0');a.ld32('R1','P2',0x64);a.li('R2',ID)
    a.cmp('R1','==','R2');a.if_cc('close');a.jump_l(0xd2edc)
    a.label('close');a.li('R0',-1);a.rts()
    a.align(4);a.label('def')
    a.data((lambda:pack('<11I',ID,2,0,1,0,1,0xbca14,0,0,a.labels['msg'],0)),44)
    a.label('msg');a.data(MSG.encode()+b'\0');a.align(2)
    data=a.assemble();a.verify();assert START+len(data)<=END
    return data,a.labels

def make():
    fw=m9fw.Firmware((out/pkg).read_bytes())
    host=m9fw.find(fw.tree,'BF547');h=bytearray(host.data)
    data,L=code()
    assert h[START-BASE:END-BASE]==send_cpu.STOCK[START-BASE:END-BASE]
    assert h[0xbca14-BASE:0xbca24-BASE]==b'Film Simulation\0'
    h[START-BASE:START-BASE+len(data)]=data
    for pc,old,new in [(0xd2654,bytes.fromhex('10e60000'),'changed'),(0x40cb8,send_cpu.branch(0x40cb8,0xd2dca)[1],'find'),(0x41614,send_cpu.branch(0x41614,0xd2edc)[1],'answer')]:
        assert h[pc-BASE:pc-BASE+4]==old
        h[pc-BASE:pc-BASE+4]=send_cpu.branch(pc,L[new])[1]
    host.data=bytes(h)
    for k in ('FONT1','FONT2'):
        font=m9fw.find(fw.tree,'GUI/'+k).data
        missing={c for s in TR.values() for c in s if not c.isspace() and not m9fw.font_has(font,ord(c))}
        assert not missing,missing
    m9fw.apply_mod(fw,{'text_add':{k:{MSG:v} for k,v in TR.items()}},root)
    blob=fw.pack();new=m9fw.Firmware(blob)
    assert not m9fw.check_limits(new)[1] and new.pack()==blob
    assert m9fw.find(new.tree,'BF547').data==h
    assert sim.cpu.speed_test.components(new)[:2]==sim.cpu.speed_test.components(m9fw.Firmware((out/pkg).read_bytes()))[:2]
    return blob,L

def test_ui(d,mode='select'):
    blob,L=make()
    (d/pkg).write_bytes(blob)
    subprocess.run([sys.executable,'-BI',UP/'emu/mkflash.py',d/pkg,'--out',d],check=True,stdout=subprocess.DEVNULL)
    bank=[(out/'FILM'/x).read_bytes() for x in ('POSITIVE.M9F','NEGATIVE.M9F')]
    sd=card(d,bank,photo=False)
    keys='menu@6500,up@10000,set@14000,down@16500,set@23000,set@28000'
    shots='21000,26500,31500'
    if mode=='cycle':
        keys+=',set@34000,set@38000,set@43000,down@46000,set@49000,set@54000,set@59000,up@62000,up@65000,set@68000'
        shots+=',41000,52000,57000,72000'
    trace=[0xd25f2,0x40f34,0x41a98]+[L[x] for x in ('notify','opened','answer','close')]
    end=74000 if mode=='cycle' else 33500
    p=launch(d,keys,sd,limit=(end+10500)*4000,div=3,M9_SHOTS=shots,M9_TRACE_PCS=','.join('%x'%x for x in trace),M9_POWEROFF_MS=str(end),M9_MCU_SEND=f'{end+2500}:a0')
    try:log=p.communicate(timeout=200)[0]
    finally:
        if p.poll() is None:p.terminate();p.wait()
    print('\n'.join(s for s in log.splitlines() if 'reached ' in s or 'framebuffer' in s),log[-320:])
    assert not p.returncode
    print(fields((d/'nv').read_bytes()).get(TAG))
    for rgb in d.glob('shot*.rgb'):
        subprocess.run([sys.executable,'-BI',UP/'emu/fb2png.py',rgb,rgb.with_suffix('.png'),'--addr','0','--scale','1'],check=True)

def upgrade():
    blob,_=make()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        subprocess.run([sys.executable,'-BI',UP/'emu/mkflash.py',out/pkg,'--out',d],check=True)
        (d/pkg).write_bytes(blob)
        with patch.object(build41,'dest',d/pkg),patch.object(build41.vu,'card',build41.card):
            app=build41.vu.update(d,blob)
        assert app==m9fw.find(m9fw.Firmware(blob).tree,'BF547').data
        print('RC1 -> RC2 OK',flush=True)
        stock=build41.vu.STOCK.read_bytes()
        assert build41.vu.update(d,stock)==m9fw.find(m9fw.Firmware(stock).tree,'BF547').data
        print('RC2 -> stock OK',flush=True)

def prepare_rc2():
    if not __debug__:raise RuntimeError('Assertions required')
    blob,_=make()
    sys.path.insert(0,str(UP/'tools'))
    import deadcode
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'BF547'
        p.write_bytes(m9fw.find(m9fw.Firmware((out/pkg).read_bytes()).tree,'BF547').data)
        dis=p.with_suffix('.dis')
        with dis.open('wb') as f:
            subprocess.run([TOOLS/'binutils/objdump','-D','-b','binary','-m','bfin','--adjust-vma=0x20000',p],stdout=f,check=True)
        with patch.multiple(deadcode,BIN=p,DIS=dis,SPARE=[(START,END,'ccdcal_dump')]),patch.object(sys,'argv',['deadcode','--check']):
            try:deadcode.main()
            except SystemExit as exc:
                if exc.code:raise
    rc2.mkdir()
    (rc2/'FILM').mkdir()
    for name in ('POSITIVE.M9F','NEGATIVE.M9F'):
        src=out/'FILM'/name
        dst=rc2/'FILM'/name
        shutil.copyfile(src,dst)
        assert dst.read_bytes()==src.read_bytes()
    with (rc2/pkg).open('xb') as f:f.write(blob)
    assert (rc2/pkg).read_bytes()==blob
    print(rc2,len(blob),[(p.name,n) for p,n in catalog(rc2/'FILM')])

if __name__=='__main__':prepare_rc2()

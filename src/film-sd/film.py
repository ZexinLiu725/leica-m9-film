"""Offline film bank. No flash export and no writes to removable media."""
from pathlib import Path
import sys, tempfile, struct
from struct import pack, unpack_from
root=Path(__file__).resolve().parent
sys.path[:0]=[str(root.parent/k) for k in ('Playback-JPEG','Positive-P3')]
from playback import m9fw, dest, here, BASE, Asm
from build41 import sim
import positive, pro_gr as g, fast_gr, pair_guard, packets, pro_test, fusion_test, send_cpu

SIZE=fast_gr.SIZE
RESERVE=2*fast_gr.STRIDE
MASK=0xffffffff
KEY='Film Simulation'
LANG={'zh_s':'胶片模拟','zh':'膠片模擬'}
HEADER=struct.Struct('<4sI24sII')
LENGTH=HEADER.size+SIZE+256

def sums(buf):
    # The two existing BF561 integrity accumulators use little-endian words.
    a=b=0
    for v, in struct.iter_unpack('<I',buf):
        a=(a+v)&MASK
        b=(b+a)&MASK
    return a,b

def encode(name,mode,cube,spatial=bytes(256)):
    raw=name.encode()
    assert 0<len(raw)<24 and mode in (1,2) and len(cube)==SIZE and len(spatial)==256
    assert mode==1 or not any(spatial)
    body=HEADER.pack(b'FS01',mode,raw,0,0)+cube+spatial
    return body[:32]+pack('<II',*sums(body+bytes(3)))+body[40:]

def decode(buf):
    if len(buf)!=LENGTH: raise ValueError('length')
    tag,mode,title,a,b=HEADER.unpack_from(buf)
    if tag!=b'FS01' or mode not in (1,2): raise ValueError('format')
    if sums(buf[:32]+bytes(8)+buf[40:]+bytes(3))!=(a,b): raise ValueError('damaged')
    name,sep,pad=title.partition(b'\0')
    name=name.decode()
    if not sep or any(pad) or not name or not name.isprintable(): raise ValueError('title')
    if max(buf[-256:])>127 or (mode==2 and any(buf[-256:])): raise ValueError('profile')
    return name,mode,buf[40:-256],buf[-256:]

def catalog(folder):
    for path in sorted(folder.glob('*.M9F')):
        try:
            with path.open('rb') as f: name,*_=decode(f.read(LENGTH+1))
        except (ValueError,OSError): continue
        yield path,name

def empty(payload):
    # Preserve only the nonuniform interpolation index and engine marker.
    return bytes(fast_gr.INDEX)+payload[fast_gr.INDEX:fast_gr.INDEX+3072]+bytes(356)+b'GRD3'

def select(template,buf):
    try: name,mode,cube,spatial=decode(buf)
    except ValueError: return 'Off',0,template
    data=bytearray(template)
    data[(mode-1)*SIZE:mode*SIZE]=cube
    data[-260:-4]=spatial
    # Two check words in the reserved padding; the DSP checks the entire
    # codeword for zero residues, including the interpolation index.
    a,b=sums(data)
    offset=len(data)-268
    first=(a*((len(data)-offset)//4-1)-b)&MASK
    struct.pack_into('<II',data,offset,first,(-a-first)&MASK)
    assert sums(data)==(0,0)
    return name,mode,bytes(data)

def engine():
    fw=m9fw.Firmware((here/dest.name).read_bytes())
    host=m9fw.find(fw.tree,'BF547')
    h=bytearray(host.data)
    assert h[0x9ca14:0x9ca26]==b'Positive\0Negative\0'
    assert h[0x2a8b4:0x2a8bc]==b'GR Film\0'
    h[0x9ca14:0x9ca26]=KEY.encode().ljust(18,b'\0')
    h[0x2a8b4:0x2a8bc]=bytes(8)
    struct.pack_into('<I',h,0xb368,0xbca14)
    # Only Off until a verified card entry is committed.
    h[0x9c9c4+20:0x9c9c4+60]=bytes(40)
    # A legacy saved slot must never activate a different card's profile.
    for pc,old,stock in [(0x75030,0x4a8ea,0xcb940),(0x751bc,0x4a8bc,0xcb8ee)]:
        assert h[pc-BASE:pc-BASE+4]==send_cpu.branch(pc,old,True)[1]
        h[pc-BASE:pc-BASE+4]=send_cpu.branch(pc,stock,True)[1]
    host.data=bytes(h)
    for text in LANG.values():
        for k in ('FONT1','FONT2'):
            font=m9fw.find(fw.tree,'GUI/'+k).data
            assert all(m9fw.font_has(font,ord(ch)) for ch in text)
    m9fw.apply_mod(fw,{'text_add':{k:{KEY:v} for k,v in LANG.items()}},root)
    node=m9fw.find(fw.tree,'LUTS/PROCESS/GRPOS')
    old=node.data[:-RESERVE]
    template=empty(old)
    assert len(template)==len(old) and sums(template)!=(0,0)
    node.data=template+bytes(RESERVE)
    _,archive,_=sim.cpu.speed_test.components(fw)
    off=unpack_from('<I',archive,g.ENTRY)[0]
    assert archive[off:]==node.data
    for i in range(2):
        dsp=m9fw.find(fw.tree,'BF561/bf'+str(i))
        data=bytearray(dsp.data)
        pos=g.offset(data,g.CHECK,20)
        orig=data[pos:pos+20]+pack('<H',16)
        def code(payload):
            return g.checked_job(orig,g.ARCH+off,payload,True,RESERVE,True,warm_bits=6)
        prior=code(old)
        new=code(bytes(len(template)))
        assert data[pos:pos+len(prior)]==prior and len(new)<=len(prior)
        data[pos:pos+len(prior)]=new.ljust(len(prior),b'\0')
        dsp.data=bytes(data)
    blob=fw.pack()
    fw=m9fw.Firmware(blob)
    assert not m9fw.check_limits(fw)[1] and fw.pack()==blob
    names=m9fw.parse_trans(m9fw.find(fw.tree,'GUI/TRANS').data)[1]
    assert {m9fw.lang_code(k):dict(v)[KEY] for k,v in names if KEY in dict(v)}==LANG
    return fw,template

def samples():
    prev=sim.variant()[1]
    return [encode('Positive P2',1,*positive.p2()),encode('Negative',2,prev[1]),
            encode('Positive P3',1,*positive.model())]

def test(w):
    fw,template=engine()
    chips,archive,host=sim.cpu.speed_test.components(fw)
    tables=m9fw.find(fw.tree,'LUTS/PROCESS/LUTS').data
    prefix=archive[:-len(template)-RESERVE]
    bank=w/'FILM'
    bank.mkdir()
    files=samples()
    for idx,buf in enumerate(files): (bank/f'F{idx:07}.M9F').write_bytes(buf)
    for idx,bad in enumerate([b'',buf[:-1],buf+b'x',buf[:100]+bytes([buf[100]^1])+buf[101:]]):
        (bank/f'BAD{idx}.M9F').write_bytes(bad)
        assert select(template,bad)==('Off',0,template)
    paths=list(catalog(bank))
    assert len(paths)==3
    packets.SIM=pro_test.b_core_sim(w)
    for path,label in paths:
        name,mode,payload=select(template,path.read_bytes())
        assert name==label
        arc=prefix+payload+bytes(RESERVE)
        cube=payload[(mode-1)*SIZE:mode*SIZE]
        assert not any(payload[(2-mode)*SIZE:(3-mode)*SIZE])
        for i,chip in enumerate(chips):
            pair_guard.probe(w,chip,i,arc)
            pair_guard.probe(w,chip,i,arc,damaged=True)
        row=send_cpu.send(w,[(BASE,host)],pro=True,defer=True,enabled=mode)[0]
        for k in range(4):
            fusion_test.execute(w,chips[k//2],k,arc,tables,row+bytes(31),True,style_cube=cube,short=True)
        print(name,'paired preflight, corruption, 4 cores OK',flush=True)
    assert not any(template[:2*SIZE])
    print(KEY,LANG,'blank engine, card bank and Off OK')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory() as d: test(Path(d))

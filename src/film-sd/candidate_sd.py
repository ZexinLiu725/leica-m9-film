"""Build a local test candidate only. The updater and its media are simulated."""
from boot import *
import build41, boot_test
from unittest.mock import patch
import shutil
out=root.parent/'Film-SD-RC1'
def candidate():
    fw,t,h,reg,L=build()
    blob=fw.pack()
    assert m9fw.find(m9fw.Firmware(blob).tree,'BF547').data==h
    chips,arc,_=sim.cpu.speed_test.components(fw)
    assert not any(t[:2*SIZE]) and not any(sim.cpu.b.jpeg_module(b) for b in chips)
    assert h[0x210c6-BASE:0x210ca-BASE]==bytes(4) and b'JP?1' not in h
    assert all(raw[40:-256] not in fw.plain for raw in samples())
    for pc in [0x6c910,0x6c8a4,0x6c104,0x6c74c,0x6c772,0x6c860]:
        assert h[pc-BASE:pc-BASE+4]==send_cpu.STOCK[pc-BASE:pc-BASE+4]
    return blob
def prepare():
    blob=candidate()
    out.mkdir()
    (out/'FILM').mkdir()
    (out/'M9-2_012.UPD').write_bytes(blob)
    bank=samples()
    for fn,raw in [('POSITIVE.M9F',bank[2]),('NEGATIVE.M9F',bank[1])]:
        (out/'FILM'/fn).write_bytes(raw)
    print(out,len(blob),[(p.name,n) for p,n in catalog(out/'FILM')])
def verify():
    pkg=out/'M9-2_012.UPD'
    blob=pkg.read_bytes()
    assert blob==candidate()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        subprocess.run([sys.executable,'-BI',UP/'emu/mkflash.py',here/dest.name,'--out',d],check=True)
        with patch.object(build41,'dest',pkg),patch.object(build41.vu,'card',build41.card):
            app=build41.vu.update(d,blob)
        assert app==m9fw.find(m9fw.Firmware(blob).tree,'BF547').data
        print('virtual updater: final app and partitions OK',flush=True)
        bank=[(out/'FILM'/x).read_bytes() for x in ('POSITIVE.M9F','NEGATIVE.M9F')]
        assert bank==samples()[2:0:-1]
        boot_test.run(d,'save',bank)
        assert (d/'app.bin').read_bytes()==app
        saved=(d/'nv').read_bytes()
        state,style,box,data,q=boot_test.run(d,'reordered',bank[::-1],True)
        t=build()[1]
        assert style==1 and state[:3]==(1,2,2) and data==select(t,bank[0])[2]
        assert q[paired.TOKEN:paired.TOKEN+8]==data[-268:-260]
        assert (d/'nv').read_bytes()==saved
        print('virtual update + final pair + reordered reboot OK')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='verify':verify()

def interrupted():
    from boot_test import run
    fw,t,h,reg,L=build()
    bank=[(out/'FILM'/x).read_bytes() for x in ('POSITIVE.M9F','NEGATIVE.M9F')]
    assert fw.pack()==(out/'M9-2_012.UPD').read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        run(d,'negative',bank)
        saved=(d/'nv').read_bytes()
        assert fields(saved)[TAG]==bank[1][32:40]
        state,style,box,data,q=run(d,'reordered',bank,True)
        assert state[:3]==(1,2,2) and style==2 and data==select(t,bank[1])[2]
        # Simulate interrupted settings save, never interrupted firmware flashing.
        bad=bytearray(saved);pos=bad.index(pack('<HH',TAG,8)+bank[1][32:40])
        bad[pos+6:pos+12]=bytes([255])*6
        (d/'nv').write_bytes(bad)
        state,style,box,data,q=run(d,'torn',bank,True)
        assert style==0 and data==t and box[:2]==(0,0)
        print('damaged settings: Off OK')
        (d/'nv').write_bytes(saved)
        _,mode,cube,spatial=decode(bank[0])
        faults=[encode('%s',mode,cube,spatial),encode('BAD\nNAME',mode,cube,spatial),bank[1][:-1],bank[0]]
        state,style,box,data,q=run(d,'missing',faults,True)
        assert state[:3]==(1,1,0) and style==0 and data==t
        print('malformed labels, missing selection, truncated file: Off OK')

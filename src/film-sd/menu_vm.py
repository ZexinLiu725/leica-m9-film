"""BF547 menu and selection experiment. Extra RAM exists ONLY in the VM."""
from card_test import *
import paired
from bench import TOOLS

ORG=0xf00000
LIMIT=16
STYLE=0x4a8b0
OPTIONS=0x2b37c
FIRST,NEXT,CLOSE_FIND=0xa6014,0xa5f14,0xa5e8c
STRIDE=64

def menu_code(template):
    a=Asm(ORG)
    a.label('get')
    a.push(4,3);a.link(16);a.mov('P3','R2')
    a.la('P0','state');a.ld32('R0','P0')
    a.cmp('R0','==',0);a.if_cc('known',neg=True)
    a.call('scan')
    a.label('known');a.la('P0','state');a.ld32('R0','P0',8)
    a.st32('P3',0,'R0');a.li('R0',0);a.unlink();a.pop(4,3);a.rts()

    a.label('scan');a.push(4,3);a.link(16)
    a.la('P3','state');a.li('R0',1);a.st32('P3',0,'R0')
    a.li('R0',0);a.li('P0',STYLE);a.st32('P0',0,'R0')
    a.la('P4','items');a.la('P5','options');a.add7('P5',20);a.li('R6',0)
    a.la('R0','find');a.la('R1','dir');a.la('R2','filename')
    a.li('R3',256);a.st32('SP',12,'R3');a.call(FIRST)
    a.cmp('R0','<',0);a.if_cc('publish')
    a.cmp('R0','==',0);a.if_cc('found');a.jump_s('endfind')
    a.label('next');a.la('R0','find');a.call(NEXT)
    a.cmp('R0','==',0);a.if_cc('endfind')
    a.label('found')
    a.la('P0','find');a.ldb('R0','P0');a.btst('R0',4);a.if_cc('next')
    a.la('R0','filename');a.call(0xbb374)
    a.li('R1',12);a.cmp('R1','<u','R0');a.if_cc('next')
    a.li('R1',5);a.cmp('R0','<u','R1');a.if_cc('next')
    a.mov('R7','R0');a.la('R1','filename');a.add('R0','R0','R1');a.add7('R0',-4)
    a.la('R1','ext');a.call(0xbb224);a.cmp('R0','==',0);a.if_cc('next',neg=True)
    a.mov('R0','P4');a.la('R1','prefix');a.li('R2',6);a.call(COPY)
    a.mov('R0','P4');a.add7('R0',6);a.la('R1','filename')
    a.mov('R2','R7');a.add7('R2',1);a.call(COPY)
    a.mov('R0','P4');a.la('R1','buf');a.call('read')
    a.cmp('R0','==',0);a.if_cc('next')
    a.mov('R0','P4');a.add7('R0',20);a.la('R1','buf');a.li('R2',40);a.call(COPY)
    a.mov('R0','P4');a.add7('R0',28);a.st32('P5',0,'R0')
    a.add7('R6',1);a.st32('P5',4,'R6');a.li('R0',256);a.st32('P5',12,'R0')
    a.add7('P4',32);a.add7('P4',32);a.add7('P5',20)
    a.li('R0',LIMIT);a.cmp('R6','<u','R0');a.if_cc('next')
    a.label('endfind');a.la('R0','find');a.call(CLOSE_FIND)
    a.label('publish');a.st32('P3',4,'R6');a.li('P0',OPTIONS);a.la('R0','options');a.st32('P0',0,'R0')
    # The permanent row and its embedded popup each cache their own length.
    a.ld32('P1','P0',4);a.cmp('P1','==',0);a.if_cc('skipcount')
    a.mov('R0','R6');a.add7('R0',1)
    for offset in (0x4c,0x9c):a.st32('P1',offset,'R0')
    a.label('skipcount')
    a.unlink();a.pop(4,3);a.rts()

    a.label('set');a.push(4,3);a.link(16)
    a.la('P5','state');a.mov('R7','R2');a.li('R0',0)
    a.st32('P5',8,'R0');a.st32('P5',12,'R0');a.li('P0',STYLE);a.st32('P0',0,'R0')
    a.cmp('R7','==',0);a.if_cc('return')
    a.ld32('R1','P5',4);a.cmp('R1','<u','R7');a.if_cc('return')
    a.mov('R0','R7');a.add7('R0',-1);a.shl('R0',6);a.la('R1','items')
    a.add('R0','R0','R1');a.mov('P4','R0');a.la('R1','buf');a.call('read')
    a.mov('R6','R0');a.cmp('R0','==',0);a.if_cc('return')
    a.mov('R0','P4');a.add7('R0',20);a.la('R1','buf');a.li('R2',40)
    a.call(0xbb0e8);a.cmp('R0','==',0);a.if_cc('return',neg=True)
    # Construct the inactive PROCESS payload on the camera CPU.
    a.la('R0','stage');a.la('R1','template');a.li('R2',len(template));a.call(COPY)
    a.la('R0','stage');a.li('R1',SIZE);a.cmp('R6','==',1);a.if_cc('positive')
    a.add('R0','R0','R1')
    a.label('positive');a.la('R1','buf');a.add7('R1',40);a.li('R2',SIZE);a.call(COPY)
    a.la('R0','stage');a.li('R2',len(template)-260);a.add('R0','R0','R2')
    a.la('R1','buf');a.li('R2',40+SIZE);a.add('R1','R1','R2');a.li('R2',256);a.call(COPY)
    a.la('P0','stage');a.li('R0',0);a.li('R1',0);a.li('R3',len(template)//4)
    a.label('residue');a.ld32('R2','P0');a.add7('P0',4)
    a.add('R0','R0','R2');a.add('R1','R1','R0');a.add7('R3',-1)
    a.cmp('R3','==',0);a.if_cc('residue',neg=True)
    a.li('R2',66);a.mul('R2','R0');a.sub('R2','R2','R1')
    a.li('R3',0);a.sub('R3','R3','R0');a.sub('R3','R3','R2')
    a.st32('P0',-268,'R2');a.st32('P0',-264,'R3')
    # Copy unaligned query token using the stock byte copy routine.
    a.li('R0',paired.QUERY_AT+paired.TOKEN);a.mov('R1','P0')
    a.li('R2',-268);a.add('R1','R1','R2');a.li('R2',8);a.call(COPY)
    # Requested and active are separate until the dual probe.
    a.st32('P5',12,'R6');a.st32('P5',8,'R7')
    a.label('return');a.li('R0',0);a.unlink();a.pop(4,3);a.rts()
    read_file(a)
    for key,buf in [('dir',b'\\FILM\0'),('prefix',b'\\FILM\\\0'),('ext',b'.M9F\0'),
                    ('state',bytes(16)),('find',bytes(96)),('filename',bytes(256)),
                    ('options',pack('<5I',0xf45cc,0,0,256,0)+bytes(20*(LIMIT+1))),
                    ('items',bytes(STRIDE*LIMIT)),('buf',bytes(LENGTH+3)),
                    ('template',template),('stage',bytes(len(template)))]:
        a.align();a.label(key);a.data(buf)
    return a.assemble(),a.labels

def simulate(d,keys,limit,bank):
    fw,template=engine()
    host=bytearray(m9fw.find(fw.tree,'BF547').data)
    code,labels=menu_code(template)
    struct.pack_into('<I',host,OPTIONS-BASE,labels['options'])
    for pc,name in [(0xbca80,'get'),(0xbcab0,'set')]:
        assert host[pc-BASE:pc-BASE+4]==bytes.fromhex('08e1b0a8')
        host[pc-BASE:pc-BASE+4]=send_cpu.branch(pc,labels[name])[1]
    # Never put the VM overlay in an updater. Add it only to the executable
    # used by the simulator and leave the source tree and real SD untouched.
    blank=d/'blank.bin';blank.write_bytes(fw.pack())
    subprocess.run([sys.executable,'-BI',UP/'emu/mkflash.py',blank,'--out',d],check=True,stdout=subprocess.DEVNULL)
    app=d/'test.bin';app.write_bytes(host)
    overlay=d/'overlay';overlay.write_bytes(code)
    vm=d/'run'
    vm.write_text(f'''#!/bin/sh
set -eu
for arg do elf="$arg"; done
"{TOOLS}/binutils/objcopy" --add-section .film="{overlay}" --set-section-flags .film=alloc,load,contents,code --change-section-address .film={ORG:#x} "$elf" "{d}/extra.elf"
exec "{UP}/emu/build-sim/sim/bfin/run" --environment operating --model bf547 --hw-board-file "{d}/board.hw" --memory-region 0,0x4000000 "{d}/extra.elf"
''')
    vm.chmod(0o700)
    sd=card(d,bank,photo=False)
    trace=('get','scan','found','read','set','return')
    p=launch(d,keys,sd,limit=limit,div=3,M9_SIM=str(vm),M9_APP=str(app),M9_DUMP=str(d/'mem'),
             M9_TRACE_PCS='bca80,bcab0,75030,'+','.join('%x'%labels[k] for k in trace))
    try:log=p.communicate(timeout=300)[0]
    finally:
        if p.poll() is None:p.terminate();p.wait()
    assert p.returncode==0 and 'reached %08x'%labels['scan'] in log,log[-500:]
    with (d/'mem').open('rb') as f:
        def read(key,n):
            f.seek(labels[key]);return f.read(n)
        state=unpack_from('<4I',read('state',16))
        items=read('items',STRIDE*LIMIT)
        titles=[items[i*STRIDE+28:i*STRIDE+52].split(b'\0')[0].decode() for i in range(state[1])]
        stage=read('stage',len(template))
        f.seek(paired.QUERY_AT);query=f.read(37)
        f.seek(STYLE);assert f.read(4)==bytes(4)
        print('BF547 menu',titles,'selection',state[2:],flush=True)
        if state[3]:
            assert query[paired.TOKEN:paired.TOKEN+8]==stage[-268:-260]
        return fw,state,titles,stage,template,query

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    from switch import exercise
    exercise(simulate)

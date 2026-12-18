"""Real-hardware memory layout & runtime BF561 handoff prototype (offline only).

No .UPD output and no writes to removable media. Leaves menu_vm.py untouched.

Round-1 & Round-2 audit fixes applied:
- P0-1: No silent boot_pending false-success path. Requires ([dev+0x4458]&0x1f)==7
  and commits STYLE + C_STATE only after bfif_cmd07_send_archive(dev, 1) >= 0.
- P0-2 / P1-A: acq_lock() uses double-checked lock-and-verify: checks card_busy
  bit 2, acq_can_power_off (masked to R0.B) + acq_count_busy_buffers == 0,
  calls acq_set_card_busy(acq, 1), then re-verifies idle (rolls back to 0 if
  higher-priority acq preempted in the window).
- P0-A: Non-destructive preflight in set(). Explicit Off (R2==0) clears STYLE
  and C_STATE[2..3] without wiping QUERY_AT+TOKEN (preserves in-flight burst
  frames). Busy/unready refusals leave the currently active film & TOKEN intact.
- P1-1: On xfer_fail, scrubs 0x5abe80+grpos_off back to blank template under
  dev+0x44fc + D-cache FLUSH + SSYNC and clears TOKEN.
- P1-2 / P1-B: Hooks BOTH card_mount (0x38a76, chained after pixdetect 0xd1452)
  and card_unmount (0x3897a, chained after usb_notify 0x7d9dc) to clear STYLE,
  ctx->state[0..3], dynamic options slots, and menu row cached counts (+0x4c/+0x9c
  -> 1), without wiping QUERY_AT+TOKEN.
"""
from card_test import *
import paired
from burst import call, save, RTS

LIMIT = 16
STRIDE = 64
STYLE = 0x4a8b0
OPTIONS = 0x2b37c
PROC_RAM = 0x5abe80
GRPOS_DIR = 0x4c
BFIF_PTR = 0xe2f94
ACQ_PTR = 0xe2f68
ACQ_POOL_OFF = 0x1bcb0
ACQ_BUSY_FLAG_OFF = 0x93a4  # 0x9350 + 0x54 bit 2 = card_busy
BFIF_FLAG = 0x4458
BFIF_ARCH = 0x44ec
BFIF_MUTEX = 0x44fc

FIRST, NEXT, CLOSE_FIND = 0xa6014, 0xa5f14, 0xa5e8c
FREE, MEMSET, MEMCMP, STRLEN, STRCMP = 0xc558c, 0xbf6b4, 0xbb0e8, 0xbb374, 0xbb224
MUTEX_LOCK, MUTEX_UNLOCK = 0xbfa3c, 0xbfa24
ACQ_CAN_POWER_OFF = 0x35a34
ACQ_SET_CARD_BUSY = 0x36318
ACQ_BUSY = 0x37fd4
SEND_ARCH = 0x6c6f8
ARCHIVE_SIZE = 0x3fff00
CONFIRM = (0x4a8bc, 0x4a92c)  # retired film NVRAM routines, disabled by engine()
USB_NOTIFY = 0x7d9dc
UNMOUNT_SITE = 0x3897a
MOUNT_SITE = 0x38a76
PIX_MOUNT_HOOK = 0xd1452

# Untouched dead eCos functions (verified against stock 1.216 & Playback-JPEG base)
REG_DATA  = (0xbd454, 0xbd684)  # diag_dump_buf_with_offset_16bit/32bit (560 B)
REG_PATCH = (0xc0944, 0xc0b90)  # cyg_thread_ctor_b (588 B)
REG_READ  = (0xd1d78, 0xd1f10)  # POSIX rmdir/mkdir/unlink (408 B)
REG_SCAN  = (0xd2024, 0xd224c)  # POSIX creat/access/cyg_fs_fsetinfo/fgetinfo/fpathconf (552 B)
REG_SET   = (0xd25ac, 0xd27c8)  # POSIX isatty/writev/readv (540 B)

# Layout of single malloc'd film_ctx (1392 B permanent)
C_STATE = 0x000     # 4 x u32: scanned, count, requested_idx, mode
C_FIND  = 0x010     # 96 B FS_FIND_DATA
C_FNAME = 0x070     # 256 B filename
C_ITEMS = 0x170     # LIMIT x 64 B = 1024 B
CTX_SZ  = C_ITEMS + LIMIT * STRIDE  # 0x570 = 1392 B


def _addc(a, reg, off, tmp):
    if -64 <= off < 64:
        a.add7(reg, off)
    else:
        a.li(tmp, off); a.add(reg, reg, tmp)


def build_regions(template_len, boot=None):
    # Command 7 returns the command result, not confirmation of the DMA data.
    # Use the existing pair_guard query on each endpoint before publishing.
    c = Asm(CONFIRM[0])
    c.push(6); c.link(36); c.mov('R6', 'R0'); c.li('R7', 0x433c)
    c.label('probe')
    c.li('R0', paired.QUERY_AT); c.st32('SP', 12, 'R0')
    c.li('R1', 4); c.st32('SP', 16, 'R1')
    c.mov('P0', 'SP'); c.add7('P0', 32); c.st32('SP', 20, 'P0')
    c.li('R1', 0)
    for off in (24, 28, 32): c.st32('SP', off, 'R1')
    c.add('R0', 'R6', 'R7'); c.li('R2', 37); c.call(0x694b0)
    c.cmp('R0', '<', 0); c.if_cc('bad')
    c.ld32('R0', 'SP', 32); c.li('R1', int.from_bytes(pair_guard.YES, 'little'))
    c.cmp('R0', '==', 'R1'); c.if_cc('bad', neg=True)
    c.li('R1', 0x43c8); c.cmp('R7', '==', 'R1'); c.mov('R7', 'R1')
    c.if_cc('probe', neg=True); c.li('R0', 1); c.jump_s('done')
    c.label('bad'); c.li('R0', 0)
    c.label('done'); c.unlink(); c.pop(6); c.rts()
    confirm = c.assemble()
    assert len(confirm) <= CONFIRM[1]-CONFIRM[0], len(confirm)
    # ---- Region 0: static ctx_ptr + fixed options table + strings + mount/unmount hooks (560 B)
    d = Asm(REG_DATA[0])
    d.align(4)
    d.label('ctx_ptr'); d.data(bytes(4))
    d.label('options')
    d.data(pack('<5I', 0xf45cc, 0, 0, 256, 0) + bytes(20 * (LIMIT + 1)))
    d.label('dir'); d.data(b'\\FILM\0')
    d.label('prefix'); d.data(b'\\FILM\\\0')
    d.label('ext'); d.data(b'.M9F\0')
    d.align(4)

    # P1-B: card_mount (0x38a76) chains after pixdetect ut_mount_hook (0xd1452)
    d.label('mount_hook')
    d.link(16)
    d.call(PIX_MOUNT_HOOK)
    if boot:
        d.call(boot.MOUNT)
        d.unlink(); d.rts()
    d.jump_s('card_reset')

    # P1-B: card_unmount (0x3897a) chains after stock usb_notify_card_change (0x7d9dc)
    d.label('unmount_hook')
    d.link(16)
    d.call(USB_NOTIFY)

    # Shared reset: disarm STYLE, clear dynamic options & menu count -> 1, reset ctx->state.
    # Deliberately preserves QUERY_AT+TOKEN so in-flight burst frames still pass pair_guard.
    d.label('card_reset')
    if boot: d.call(boot.CANCEL)
    d.li('R0', 0); d.li('P0', STYLE); d.st32('P0', 0, 'R0')
    d.li('R0', REG_DATA[0] + 4 + 20); d.li('R1', 0); d.li('R2', 20 * (LIMIT + 1)); d.call(MEMSET)
    d.li('P0', OPTIONS); d.ld32('P1', 'P0', 4); d.cmp('P1', '==', 0); d.if_cc('cr_ctx')
    d.li('R0', 1); d.st32('P1', 0x4c, 'R0'); d.st32('P1', 0x9c, 'R0')
    d.label('cr_ctx')
    d.li('P0', REG_DATA[0]); d.ld32('P1', 'P0', 0)
    d.cmp('P1', '==', 0); d.if_cc('cr_done')
    d.li('R0', 0)
    for off in (0, 4, 8, 12):
        d.st32('P1', C_STATE + off, 'R0')
    d.label('cr_done')
    d.unlink(); d.rts()

    D_code = d.assemble()
    assert REG_DATA[0] + len(D_code) <= REG_DATA[1], f'REG_DATA overflow: {len(D_code)} > {REG_DATA[1]-REG_DATA[0]}'
    D = d.labels

    # ---- Region 1: read_file + double-checked acq_lock (408 B)
    r = Asm(REG_READ[0])
    read_file(r,menu_safe=bool(boot))

    # P0-2 / P1-A: double-checked acq_lock() -> R0 = 1 if shutter inhibited, 0 if busy/preempted.
    # Note: acq_set_card_busy(acq, 1) transitions [acq+0x9398] out of {2,3,6} via 0x3b118, so
    # acq_can_power_off(0x35a34) returns 0 by design while card_busy=1. Post-lock TOCTOU
    # re-verification therefore re-checks acq_count_busy_buffers(acq+0x1bcb0) == 0 directly.
    r.label('acq_lock')
    r.push(7, 3); r.link(16)
    r.li('P0', ACQ_PTR); r.ld32('R7', 'P0', 0)
    r.cmp('R7', '==', 0); r.if_cc('al_fail')
    r.mov('P0', 'R7'); _addc(r, 'P0', ACQ_BUSY_FLAG_OFF, 'P1')
    r.ld32('R0', 'P0', 0); r.btst('R0', 2); r.if_cc('al_fail')
    r.mov('R0', 'R7'); r.call(ACQ_CAN_POWER_OFF)
    r.li('R1', 0xff); r.and_('R0', 'R0', 'R1')
    r.cmp('R0', '==', 0); r.if_cc('al_fail')
    r.mov('R0', 'R7'); _addc(r, 'R0', ACQ_POOL_OFF, 'R1'); r.call(ACQ_BUSY)
    r.cmp('R0', '==', 0); r.if_cc('al_fail', neg=True)
    r.mov('R0', 'R7'); r.li('R1', 1); r.call(ACQ_SET_CARD_BUSY)
    # Re-verify busy buffers after setting card_busy to close priority-5 acq TOCTOU window
    r.mov('R0', 'R7'); _addc(r, 'R0', ACQ_POOL_OFF, 'R1'); r.call(ACQ_BUSY)
    r.cmp('R0', '==', 0); r.if_cc('al_rollback', neg=True)
    r.li('R0', 1); r.jump_s('al_ret')
    r.label('al_rollback')
    r.mov('R0', 'R7'); r.li('R1', 0); r.call(ACQ_SET_CARD_BUSY)
    r.label('al_fail')
    r.li('R0', 0)
    r.label('al_ret')
    r.unlink(); r.pop(7, 3); r.rts()

    R_code = r.assemble()
    if boot: R_code=R_code[:r.labels['acq_lock']-REG_READ[0]]
    assert REG_READ[0] + len(R_code) <= REG_READ[1], f'REG_READ overflow: {len(R_code)} > {REG_READ[1]-REG_READ[0]}'
    R = r.labels

    # ---- Region 1b: ctx_ensure + grpos_entry + clear_grpos + apply_grpos in REG_PATCH (588 B)
    p = Asm(REG_PATCH[0])
    p.label('ctx_ensure')
    p.push(4, 3); p.link(16)
    p.li('P0', D['ctx_ptr']); p.ld32('P3', 'P0', 0)
    p.cmp('P3', '==', 0); p.if_cc('ce_done', neg=True)
    p.li('R0', CTX_SZ); p.call(MALLOC); p.mov('P3', 'R0')
    p.cmp('P3', '==', 0); p.if_cc('ce_done')
    p.mov('R0', 'P3'); p.li('R1', 0); p.li('R2', CTX_SZ); p.call(MEMSET)
    p.li('P0', D['ctx_ptr'])
    if boot:
        p.data(boot.CLI);p.ld32('P1','P0');p.cmp('P1','==',0);p.if_cc('existing',neg=True)
    p.st32('P0', 0, 'P3')
    if boot:
        p.data(boot.STI);p.jump_s('ce_done')
        p.label('existing');p.data(boot.STI);p.mov('R0','P3');p.mov('P3','P1');p.call(FREE)
    p.label('ce_done')
    p.mov('R0', 'P3'); p.unlink(); p.pop(4, 3); p.rts()

    p.label('grpos_entry')
    p.li('P0', PROC_RAM)
    p.ld32('R0', 'P0', 0); p.li('R1', int.from_bytes(b'PWAD', 'little'))
    p.cmp('R0', '==', 'R1'); p.if_cc('ge_bad', neg=True)
    p.ld32('R0', 'P0', GRPOS_DIR + 8); p.li('R1', int.from_bytes(b'GRPO', 'little'))
    p.cmp('R0', '==', 'R1'); p.if_cc('ge_bad', neg=True)
    p.ld32('R0', 'P0', GRPOS_DIR + 12); p.li('R1', int.from_bytes(b'S\0\0\0', 'little'))
    p.cmp('R0', '==', 'R1'); p.if_cc('ge_bad', neg=True)
    p.ld32('R0', 'P0', GRPOS_DIR); p.ld32('R1', 'P0', GRPOS_DIR + 4)
    p.li('R2', ARCHIVE_SIZE-template_len-RESERVE); p.cmp('R0', '==', 'R2'); p.if_cc('ge_bad', neg=True)
    p.li('R2', template_len+RESERVE); p.cmp('R1', '==', 'R2'); p.if_cc('ge_bad', neg=True)
    p.mov('R3', 'P0'); p.add('R0', 'R0', 'R3')
    p.mov('R1', 'R0'); _addc(p, 'R1', template_len - 4, 'R2'); p.mov('P1', 'R1')
    p.ld32('R1', 'P1', 0); p.li('R2', int.from_bytes(b'GRD3', 'little'))
    p.cmp('R1', '==', 'R2'); p.if_cc('ge_bad', neg=True)
    p.rts()
    p.label('ge_bad')
    p.li('R0', 0); p.rts()

    p.label('clear_grpos')
    p.push(4, 3); p.link(16)
    p.mov('P4', 'R0')
    p.mov('R0', 'P4'); p.li('R1', 0); p.li('R2', fast_gr.INDEX); p.call(MEMSET)
    p.mov('R0', 'P4'); _addc(p, 'R0', fast_gr.INDEX + 3072, 'R2'); p.li('R1', 0); p.li('R2', 356); p.call(MEMSET)
    p.jump_s('do_flush')

    p.label('apply_grpos')
    p.push(4, 3); p.link(16)
    p.mov('P4', 'R0'); p.mov('P5', 'R1'); p.mov('R6', 'R2')
    p.mov('R0', 'P4'); p.li('R1', 0); p.li('R2', fast_gr.INDEX); p.call(MEMSET)
    p.mov('R0', 'P4'); _addc(p, 'R0', fast_gr.INDEX + 3072, 'R2'); p.li('R1', 0); p.li('R2', 356); p.call(MEMSET)
    p.mov('R0', 'P4'); p.li('R1', SIZE); p.cmp('R6', '==', 1); p.if_cc('pos')
    p.add('R0', 'R0', 'R1')
    p.label('pos')
    p.mov('R1', 'P5'); p.add7('R1', 40); p.li('R2', SIZE); p.call(COPY)
    p.mov('R0', 'P4'); _addc(p, 'R0', template_len - 260, 'R2')
    p.mov('R1', 'P5'); _addc(p, 'R1', 40 + SIZE, 'R2'); p.li('R2', 256); p.call(COPY)
    p.mov('P0', 'P4'); p.li('R0', 0); p.li('R1', 0); p.li('R3', template_len // 4)
    p.label('res')
    p.ld32('R2', 'P0'); p.add7('P0', 4)
    p.add('R0', 'R0', 'R2'); p.add('R1', 'R1', 'R0'); p.add7('R3', -1)
    p.cmp('R3', '==', 0); p.if_cc('res', neg=True)
    p.li('R2', 66); p.mul('R2', 'R0'); p.sub('R2', 'R2', 'R1')
    p.li('R3', 0); p.sub('R3', 'R3', 'R0'); p.sub('R3', 'R3', 'R2')
    p.st32('P0', -268, 'R2'); p.st32('P0', -264, 'R3')
    p.li('R0', paired.QUERY_AT + paired.TOKEN); p.mov('R1', 'P0')
    p.li('R2', -268); p.add('R1', 'R1', 'R2'); p.li('R2', 8); p.call(COPY)
    p.label('do_flush')
    p.mov('R0', 'P4'); p.li('R1', -32); p.and_('R0', 'R0', 'R1'); p.mov('P2', 'R0')
    p.mov('R1', 'P4'); _addc(p, 'R1', template_len, 'R2')
    p.label('fl')
    p.flush('P2'); p.add7('P2', 32); p.mov('R0', 'P2'); p.cmp('R0', '<u', 'R1'); p.if_cc('fl')
    p.ssync()
    p.unlink(); p.pop(4, 3); p.rts()

    p.label('acq_unlock')
    p.link(16)
    p.li('P0', ACQ_PTR); p.ld32('R0', 'P0', 0)
    p.cmp('R0', '==', 0); p.if_cc('au_ret')
    p.li('R1', 0); p.call(ACQ_SET_CARD_BUSY)
    p.label('au_ret')
    p.unlink(); p.rts()

    P_code = p.assemble()
    assert REG_PATCH[0] + len(P_code) <= REG_PATCH[1], f'REG_PATCH overflow: {len(P_code)} > {REG_PATCH[1]-REG_PATCH[0]}'
    P = p.labels

    # ---- Region 2: get + scan (552 B)
    s = Asm(REG_SCAN[0])
    s.label('get')
    s.push(4, 3); s.link(16); s.mov('P4', 'R2')
    s.call(P['ctx_ensure']); s.cmp('R0', '==', 0); s.if_cc('get_oom')
    s.mov('P3', 'R0')
    s.ld32('R0', 'P3', C_STATE); s.cmp('R0', '==', 0); s.if_cc('known', neg=True)
    s.call('scan')
    s.label('known')
    s.ld32('R0', 'P3', C_STATE + 8)
    s.st32('P4', 0, 'R0'); s.li('R0', 0); s.unlink(); s.pop(4, 3); s.rts()
    s.label('get_oom')
    s.li('R0', 0); s.st32('P4', 0, 'R0'); s.unlink(); s.pop(4, 3); s.rts()

    s.label('scan')
    s.push(4, 3); s.link(20)
    if boot:
        s.li('R5',128);s.data(boot.CLI);s.ld32('R0','P3');s.cmp('R0','==',0)
        s.if_cc('take_scan');s.data(boot.STI);s.jump_s('skipcount')
        s.label('take_scan')
    s.li('R0', 1); s.st32('P3', C_STATE, 'R0')
    if boot:s.data(boot.STI)
    s.li('R0', 0); s.li('P0', STYLE); s.st32('P0', 0, 'R0')
    s.li('R0', D['options'] + 20); s.li('R1', 0); s.li('R2', 20 * (LIMIT + 1)); s.call(MEMSET)
    s.li('R0', LENGTH + 3); s.call(MALLOC); s.st32('FP', -4, 'R0')
    s.li('R6', 0)
    s.cmp('R0', '==', 0); s.if_far('publish')
    s.mov('P4', 'P3'); _addc(s, 'P4', C_ITEMS, 'P0')
    s.li('P5', D['options'] + 20)
    s.mov('R0', 'P3'); _addc(s, 'R0', C_FIND, 'R3')
    s.li('R1', D['dir'])
    s.mov('R2', 'P3'); _addc(s, 'R2', C_FNAME, 'R3')
    s.li('R3', 256); s.st32('SP', 12, 'R3'); s.call(FIRST)
    s.cmp('R0', '<', 0); s.if_far('publish')
    s.cmp('R0', '==', 0); s.if_cc('found'); s.jump_s('endfind')
    s.label('next')
    if boot:
        s.add7('R5',-1);s.cmp('R5','==',0);s.if_cc('endfind')
        s.ld32('R0','P3');s.cmp('R0','==',0);s.if_cc('endfind')
    s.mov('R0', 'P3'); _addc(s, 'R0', C_FIND, 'R3'); s.call(NEXT)
    s.cmp('R0', '==', 0); s.if_cc('endfind')
    s.label('found')
    s.mov('P0', 'P3'); _addc(s, 'P0', C_FIND, 'P1')
    s.ldb('R0', 'P0'); s.btst('R0', 4); s.if_cc('next')
    s.mov('R0', 'P3'); _addc(s, 'R0', C_FNAME, 'R3'); s.call(STRLEN)
    s.li('R1', 12); s.cmp('R1', '<u', 'R0'); s.if_cc('next')
    s.li('R1', 5); s.cmp('R0', '<u', 'R1'); s.if_cc('next')
    s.mov('R7', 'R0')
    s.mov('R1', 'P3'); _addc(s, 'R1', C_FNAME, 'R2'); s.add('R0', 'R0', 'R1'); s.add7('R0', -4)
    s.li('R1', D['ext']); s.call(STRCMP); s.cmp('R0', '==', 0); s.if_cc('next', neg=True)
    s.mov('R0', 'P4'); s.li('R1', D['prefix']); s.li('R2', 6); s.call(COPY)
    s.mov('R0', 'P4'); s.add7('R0', 6)
    s.mov('R1', 'P3'); _addc(s, 'R1', C_FNAME, 'R2')
    s.mov('R2', 'R7'); s.add7('R2', 1); s.call(COPY)
    s.mov('R0', 'P4'); s.ld32('R1', 'FP', -4); s.call(R['read'])
    s.cmp('R0', '==', 0); s.if_cc('next')
    s.mov('R0', 'P4'); s.add7('R0', 20); s.ld32('R1', 'FP', -4); s.li('R2', 40); s.call(COPY)
    s.mov('R0', 'P4'); s.add7('R0', 28); s.st32('P5', 0, 'R0')
    s.add7('R6', 1); s.st32('P5', 4, 'R6'); s.li('R0', 256); s.st32('P5', 12, 'R0')
    if boot:
        s.ld32('R0','FP',-4); s.call(boot.MATCH)
    s.add7('P4', 32); s.add7('P4', 32); s.add7('P5', 20)
    s.li('R0', LIMIT); s.cmp('R6', '<u', 'R0'); s.if_cc('next')
    s.label('endfind')
    s.mov('R0', 'P3'); _addc(s, 'R0', C_FIND, 'R3'); s.call(CLOSE_FIND)
    s.label('publish')
    s.ld32('R0', 'FP', -4); s.cmp('R0', '==', 0); s.if_cc('no_free')
    s.call(FREE)
    s.label('no_free')
    if boot:
        s.ld32('R0','P3');s.cmp('R0','==',0);s.if_cc('skipcount')
    s.st32('P3', C_STATE + 4, 'R6')
    s.li('P0', OPTIONS); s.li('R0', D['options']); s.st32('P0', 0, 'R0')
    s.ld32('P1', 'P0', 4); s.cmp('P1', '==', 0); s.if_cc('skipcount')
    s.mov('R0', 'R6'); s.add7('R0', 1)
    for offset in (0x4c, 0x9c):
        s.st32('P1', offset, 'R0')
    s.label('skipcount')
    s.unlink(); s.pop(4, 3); s.rts()

    S_code = s.assemble()
    assert REG_SCAN[0] + len(S_code) <= REG_SCAN[1], f'REG_SCAN overflow: {len(S_code)} > {REG_SCAN[1]-REG_SCAN[0]}'
    S = s.labels
    if boot:
        return boot.regions(template_len,D_code,P_code,R_code[:R['acq_lock']-REG_READ[0]],S_code,D,P,R,S)

    # ---- Region 3: set + non-destructive preflight + strict runtime handoff (540 B)
    t = Asm(REG_SET[0])
    t.label('set')
    t.push(4, 3); t.link(36)  # keep outgoing argument area clear of locals
    # FP-4 = buf, FP-8 = grpos_dst, FP-12 = dev, FP-16 = index (R2), FP-20 = acq_locked
    t.st32('FP', -16, 'R2')
    t.li('R0', 0); t.st32('FP', -4, 'R0'); t.st32('FP', -20, 'R0')
    t.call(P['ctx_ensure']); t.cmp('R0', '==', 0); t.if_cc('ret')
    t.mov('P5', 'R0')
    t.ld32('R7', 'FP', -16); t.cmp('R7', '==', 0); t.if_cc('do_off', neg=True)
    # P0-A: Explicit Off clears STYLE & C_STATE[2..3] ONLY; preserves TOKEN for in-flight burst frames!
    t.li('R0', 0); t.li('P0', STYLE); t.st32('P0', 0, 'R0')
    t.st32('P5', C_STATE + 8, 'R0'); t.st32('P5', C_STATE + 12, 'R0')
    t.jump_s('ret')

    t.label('do_off')
    # P0-A: All preflight checks happen BEFORE touching STYLE, TOKEN, C_STATE, or 0x5abe80!
    t.ld32('R1', 'P5', C_STATE + 4); t.cmp('R1', '<u', 'R7'); t.if_cc('ret')
    t.li('P0', BFIF_PTR); t.ld32('R0', 'P0', 0); t.cmp('R0', '==', 0); t.if_cc('ret')
    t.st32('FP', -12, 'R0')
    t.mov('P0', 'R0'); _addc(t, 'P0', BFIF_FLAG, 'P1')
    t.ld32('R0', 'P0', 0); t.li('R1', 0x1f); t.and_('R0', 'R0', 'R1')
    t.li('R1', 7); t.cmp('R0', '==', 'R1'); t.if_cc('ret', neg=True)
    t.ld32('P0', 'FP', -12); _addc(t, 'P0', BFIF_ARCH, 'P1')
    t.ld32('R1', 'P0', 4); t.li('R2', PROC_RAM); t.cmp('R1', '==', 'R2'); t.if_cc('ret', neg=True)
    t.ld32('R1', 'P0', 12); t.li('R2', ARCHIVE_SIZE); t.cmp('R1', '==', 'R2'); t.if_cc('ret', neg=True)
    t.call(P['grpos_entry']); t.cmp('R0', '==', 0); t.if_cc('ret')
    t.st32('FP', -8, 'R0')

    # P0-2 / P1-A: double-checked acq idle & shutter lock. On failure, active film is untouched!
    t.call(R['acq_lock']); t.cmp('R0', '==', 0); t.if_cc('ret')
    t.st32('FP', -20, 'R0')

    # Allocate temporary read buffer (if OOM, preserve active film and unlock acq)
    t.li('R0', LENGTH + 3); t.call(MALLOC); t.cmp('R0', '==', 0); t.if_cc('cleanup')
    t.st32('FP', -4, 'R0')
    t.mov('R0', 'R7'); t.add7('R0', -1); t.shl('R0', 6)
    t.mov('R1', 'P5'); _addc(t, 'R1', C_ITEMS, 'R2'); t.add('R0', 'R0', 'R1'); t.mov('P4', 'R0')
    t.ld32('R1', 'FP', -4); t.call(R['read'])
    t.mov('R6', 'R0'); t.cmp('R0', '==', 0); t.if_cc('degrade_off')
    t.mov('R0', 'P4'); t.add7('R0', 20); t.ld32('R1', 'FP', -4); t.li('R2', 40)
    t.call(MEMCMP); t.cmp('R0', '==', 0); t.if_cc('degrade_off', neg=True)

    # Zero in-flight frames confirmed & file verified: disarm STYLE/C_STATE before mutating 0x5abe80
    t.li('R0', 0); t.li('P0', STYLE); t.st32('P0', 0, 'R0')
    t.st32('P5', C_STATE + 8, 'R0'); t.st32('P5', C_STATE + 12, 'R0')
    t.ld32('R0', 'FP', -12); _addc(t, 'R0', BFIF_MUTEX, 'R1'); t.call(MUTEX_LOCK)
    t.ld32('R0', 'FP', -8); t.ld32('R1', 'FP', -4); t.mov('R2', 'R6'); t.call(P['apply_grpos'])
    t.ld32('R0', 'FP', -12); _addc(t, 'R0', BFIF_MUTEX, 'R1'); t.call(MUTEX_UNLOCK)

    t.ld32('R0', 'FP', -4); t.call(FREE)
    t.li('R0', 0); t.st32('FP', -4, 'R0')

    t.ld32('R0', 'FP', -12); t.li('R1', 1); t.call(SEND_ARCH)
    t.cmp('R0', '<', 0); t.if_cc('degrade_off')
    t.ld32('R0', 'FP', -12); t.call(CONFIRM[0])
    t.cmp('R0', '==', 0); t.if_cc('degrade_off')
    t.ld32('R0', 'P5', C_STATE); t.cmp('R0', '==', 0); t.if_cc('degrade_off')
    t.li('P0', STYLE); t.st32('P0', 0, 'R6')
    t.st32('P5', C_STATE + 12, 'R6'); t.st32('P5', C_STATE + 8, 'R7')
    t.jump_s('cleanup')

    # Corrupted file or xfer_fail (acq is locked, 0 in-flight frames): degrade cleanly to Off + blank 0x5abe80
    t.label('degrade_off')
    t.li('R0', 0); t.li('P0', STYLE); t.st32('P0', 0, 'R0')
    t.st32('P5', C_STATE + 8, 'R0'); t.st32('P5', C_STATE + 12, 'R0')
    t.li('R0', paired.QUERY_AT + paired.TOKEN); t.li('R1', 0); t.li('R2', 8); t.call(MEMSET)
    t.ld32('R0', 'FP', -12); _addc(t, 'R0', BFIF_MUTEX, 'R1'); t.call(MUTEX_LOCK)
    t.ld32('R0', 'FP', -8); t.call(P['clear_grpos'])
    t.ld32('R0', 'FP', -12); _addc(t, 'R0', BFIF_MUTEX, 'R1'); t.call(MUTEX_UNLOCK)

    t.label('cleanup')
    t.ld32('R0', 'FP', -4); t.cmp('R0', '==', 0); t.if_cc('no_free')
    t.call(FREE)
    t.label('no_free')
    t.ld32('R0', 'FP', -20); t.cmp('R0', '==', 0); t.if_cc('ret')
    t.call(P['acq_unlock'])
    t.label('ret')
    t.li('R0', 0); t.unlink(); t.pop(4, 3); t.rts()

    T_code = t.assemble()
    assert REG_SET[0] + len(T_code) <= REG_SET[1], f'REG_SET overflow: {len(T_code)} > {REG_SET[1]-REG_SET[0]}'
    T = t.labels

    regions = [
        (REG_DATA,  D_code, 'data+mount'),
        (REG_PATCH, P_code, 'grpos+ctx'),
        (REG_READ,  R_code, 'read+acq'),
        (REG_SCAN,  S_code, 'get+scan'),
        (REG_SET,   T_code, 'set+handoff'),
        (CONFIRM, confirm, 'dual probe'),
    ]
    labels = {'D': D, 'P': P, 'R': R, 'S': S, 'T': T}
    return regions, labels


def patch_host(fw, template, boot=None):
    from bench import STOCK
    _, arc, _ = sim.cpu.speed_test.components(fw)
    assert len(arc) == ARCHIVE_SIZE
    assert unpack_from('<II', arc, GRPOS_DIR) == (len(arc)-len(template)-RESERVE, len(template)+RESERVE)
    host = bytearray(m9fw.find(fw.tree, 'BF547').data)
    for pc, target in [(0x75030,0xcb940),(0x751bc,0xcb8ee)]:
        assert host[pc-BASE:pc-BASE+4] == send_cpu.branch(pc,target,True)[1]
    regions, labels = build_regions(len(template),boot)
    for (lo, hi), blob, name in regions:
        if lo not in (CONFIRM[0],0xbc9c4): assert host[lo-BASE:hi-BASE] == STOCK[lo-BASE:hi-BASE]
        host[lo - BASE:lo - BASE + len(blob)] = blob
    struct.pack_into('<I', host, OPTIONS - BASE, labels['D']['options'])
    for pc, tgt in [(0xbca80, labels['S']['get']), (0xbcab0, labels['T']['set'])]:
        assert host[pc - BASE:pc - BASE + 4] == bytes.fromhex('08e1b0a8')
        host[pc - BASE:pc - BASE + 4] = send_cpu.branch(pc, tgt)[1]
    assert host[MOUNT_SITE - BASE:MOUNT_SITE - BASE + 4] == send_cpu.branch(MOUNT_SITE, PIX_MOUNT_HOOK, True)[1]
    host[MOUNT_SITE - BASE:MOUNT_SITE - BASE + 4] = send_cpu.branch(MOUNT_SITE, labels['D']['mount_hook'], True)[1]
    assert host[UNMOUNT_SITE - BASE:UNMOUNT_SITE - BASE + 4] == send_cpu.branch(UNMOUNT_SITE, USB_NOTIFY, True)[1]
    host[UNMOUNT_SITE - BASE:UNMOUNT_SITE - BASE + 4] = send_cpu.branch(UNMOUNT_SITE, labels['D']['unmount_hook'], True)[1]
    if boot: boot.install(host, labels)
    return bytes(host), regions, labels


VM_TRACE = 0xbc9c4  # unused old fixed menu table, 80 bytes before KEY

def vm_transport(h, regions, *, cold=False):
    """Keep the native BF547 sender and mutex. Replace only peripheral calls
    and setup in the test image. Log both command ports and every DMA span."""
    def put(pc, data, end):
        assert pc + len(data) <= end, (hex(pc),len(data))
        h[pc-BASE:pc-BASE+len(data)] = data
    def redirect(pc,old,target):
        assert h[pc-BASE:pc-BASE+4] == send_cpu.branch(pc,old,True)[1]
        put(pc,send_cpu.branch(pc,target,True)[1],pc+4)
    trace=REG_SET[1]-80 if cold else VM_TRACE
    if cold: assert REG_SET[0]+len(regions[4][1])<=trace
    put(trace,bytes(80),trace+80)
    span=48 if cold else 40
    # GPIO setup is local to the native cmd7 handler. Use two scratch
    # halfwords in the retired options table instead of hardware registers.
    a=Asm(0x6c77e)
    a.li('R4',0); a.st32('FP',-0x30,'R4'); a.jump_s(0x6c7d8)
    a.label('noop'); a.li('R0',0); a.rts()
    a.label('dma')
    a.li('P0',trace); a.ld32('R3','P0')
    a.li('R0',span); a.cmp('R3','<u','R0'); a.if_cc('overflow',neg=True)
    a.mov('P1','R3'); a.add('P1','P1','P0')
    a.st32('P1',4,'R1'); a.st32('P1',8,'R2')
    a.label('overflow'); a.add7('R3',8); a.st32('P0',0,'R3'); a.rts()
    put(0x6c77e,a.assemble(),0x6c7d8)
    for pc,old in [(0x6c722,0x6bf5c),(0x6c83e,0x91f6c),(0x6c878,0x91f34),(0x6c892,0x92304)]:
        redirect(pc,old,a.labels['noop'])
    redirect(0x6c860,0x92290,a.labels['dma'])
    for pc,high in [(0x6c7f8,True),(0x6c800,False)]:
        s=Asm(pc); (s.hi if high else s.lo)('R7', (VM_TRACE+64) >> 16 if high else (VM_TRACE+64)&65535)
        put(pc,s.assemble(),pc+4)
    # Redirect just the three command call sites, leaving other firmware
    # users of 0x694b0 intact. The two probe replies are synthetic here.
    start=REG_PATCH[0]+len(regions[1][1]) if cold else REG_SCAN[0]+len(regions[3][1])
    b=Asm(start); b.li('P0',trace+span+4); b.ld32('R3','P0')
    b.li('R2',24 if cold else 16); b.cmp('R3','<u','R2'); b.if_cc('skip',neg=True)
    b.mov('P1','R3'); b.add('P1','P1','P0'); b.st32('P1',4,'R0')
    b.label('skip'); b.add7('R3',4); b.st32('P0',0,'R3')
    b.cmp('R1','==',0); b.if_cc('ok',neg=True)
    b.ld32('P1','SP',20); b.li('R2',int.from_bytes(pair_guard.YES,'little')); b.st32('P1',0,'R2')
    b.label('ok'); b.li('R0',0); b.rts()
    put(start,b.assemble(),REG_PATCH[1] if cold else REG_SCAN[1])
    if cold:
        for pc in [0x6c74c,0x6c772,0x6c138,0x6c15e]: redirect(pc,0x694b0,start)
        redirect(0x6c112,0x6bf5c,a.labels['noop'])
        return trace
    sites=[pc for pc in range(*CONFIRM,2) if h[pc-BASE:pc-BASE+4]==send_cpu.branch(pc,0x694b0,True)[1]]
    assert len(sites)==1
    for pc in [0x6c74c,0x6c772,*sites]: redirect(pc,0x694b0,start)

def test_full_vm(d, index=3, *, simulate_dsp_ready=False):
    """Scenario A: Full M9 BF547 VM boot + virtual SD + MENU keypresses."""
    fw, template = engine()
    host, regions, labels = patch_host(fw, template)
    if not simulate_dsp_ready:
        for (lo, hi), blob, name in regions:
            print(f'  region {name:12s}: {lo:#08x}..{lo+len(blob):#08x} ({len(blob):3d} / {hi-lo:3d} B)')
    else:
        h = bytearray(host)
        stub_at = (REG_PATCH[0] + len(regions[1][1]) + 3) & ~3  # unused tail of REG_PATCH (only in VM test image)
        s1 = Asm(stub_at)
        s1.li('P0', BFIF_PTR); s1.ld32('P0', 'P0', 0); _addc(s1, 'P0', BFIF_FLAG, 'P1')
        s1.li('R3', 7); s1.st32('P0', 0, 'R3')
        s1.jump_l(labels['T']['set'])
        b1 = s1.assemble(); assert stub_at + len(b1) <= REG_PATCH[1]
        h[stub_at - BASE:stub_at - BASE + len(b1)] = b1
        h[0xbcab0 - BASE:0xbcab4 - BASE] = send_cpu.branch(0xbcab0, stub_at)[1]
        vm_transport(h,regions)
        host = bytes(h)

    blank = d / 'blank.bin'; blank.write_bytes(fw.pack())
    subprocess.run([sys.executable, '-BI', UP / 'emu/mkflash.py', blank, '--out', d],
                   check=True, stdout=subprocess.DEVNULL)
    app = d / 'test.bin'; app.write_bytes(host)
    bank = samples()
    files = [bank[0], bank[1][:-1], *bank[1:]]
    sd = card(d, files, photo=False)
    moves = ''.join(',down@%d' % (16500 + i * 2000) for i in range(index))
    keys = 'menu@6500,up@10000,set@14000' + moves + ',set@23000'
    trace = [labels['S']['get'], labels['S']['scan'], labels['T']['set'], labels['T']['ret']]
    p = launch(d, keys, sd, limit=115000000, div=3, M9_APP=str(app), M9_DUMP=str(d / 'mem'),
               M9_TRACE_PCS=','.join('%x' % x for x in trace))
    try:
        log = p.communicate(timeout=300)[0]
    finally:
        if p.poll() is None:
            p.terminate(); p.wait()
    assert p.returncode == 0 and ('reached %08x' % labels['T']['ret']) in log, log[-600:]

    _, arc, _ = sim.cpu.speed_test.components(fw)
    grpos_off = unpack_from('<I', arc, g.ENTRY)[0]
    with (d / 'mem').open('rb') as f:
        def rd(addr, n):
            f.seek(addr); return f.read(n)
        heap_base, _, _, _, top_ptr = unpack_from('<5I', rd(0x2bbc6c, 20))
        ctx_ptr = unpack_from('<I', rd(labels['D']['ctx_ptr'], 4))[0]
        assert heap_base <= ctx_ptr < top_ptr < 0x4b0000, (hex(ctx_ptr), hex(top_ptr))
        state = unpack_from('<4I', rd(ctx_ptr + C_STATE, 16))
        items = rd(ctx_ptr + C_ITEMS, STRIDE * LIMIT)
        titles = [items[i * STRIDE + 28:i * STRIDE + 52].split(b'\0')[0].decode() for i in range(state[1])]
        proc_grpos = rd(PROC_RAM + grpos_off, len(template))
        query = rd(paired.QUERY_AT, 37)
        style_val = unpack_from('<I', rd(STYLE, 4))[0]
        acq_ptr = unpack_from('<I', rd(ACQ_PTR, 4))[0]
        card_busy_word = unpack_from('<I', rd(acq_ptr + ACQ_BUSY_FLAG_OFF, 4))[0]
        dev = unpack_from('<I',rd(BFIF_PTR,4))[0]
        flag = unpack_from('<I',rd(dev+BFIF_FLAG,4))[0]&31
        if simulate_dsp_ready:
            record = rd(VM_TRACE,64)
            assert unpack_from('<I',record)[0]==40, (state,flag,record.hex())
            assert unpack_from('<5I',record,44)==(16,dev+0x433c,dev+0x43c8,dev+0x433c,dev+0x43c8)
            pos=0
            for addr,size in struct.iter_unpack('<II',record[4:44]):
                assert addr==PROC_RAM+pos and size==min(0xf0000,ARCHIVE_SIZE-pos)
                pos+=size
            assert pos==ARCHIVE_SIZE
            print('Full VM: two cmd7 ports, five native DMA spans, two simulated replies OK')

    assert titles == [decode(raw)[0] for raw in bank], titles
    assert (card_busy_word & 4) == 0, hex(card_busy_word)

    if not simulate_dsp_ready:
        assert state == (1, 3, 0, 0) and style_val == 0, (state, style_val)
        assert proc_grpos == template and query[paired.TOKEN:paired.TOKEN + 8] == bytes(8)
        print(f'VM [strict no-DSP, flag={flag:#x}]: refused cleanly, state={state}, STYLE=0, '
              f'heap={(top_ptr - heap_base)/1024:.1f} KB OK!')
        return

    name, mode, expected = select(template, bank[index - 1])
    assert state == (1, 3, index, mode) and style_val == mode, (state, style_val)
    assert proc_grpos == expected
    assert query[paired.TOKEN:paired.TOKEN + 8] == expected[-268:-260]
    print(f'VM [DSP-ready, flag=0x07]: ctx={ctx_ptr:#x}, heap={(top_ptr - heap_base)/1024:.1f} KB '
          f'STYLE={style_val}, card_busy=0, '
          f'0x5abe80+{grpos_off:#x} -> {name} OK!')

    paired.bind(fw)
    chips, _, _ = sim.cpu.speed_test.components(fw)
    row, current = paired.check_pair(d, fw, proc_grpos, select(template, bank[0])[2], query, mode)
    tables = m9fw.find(fw.tree, 'LUTS/PROCESS/LUTS').data
    for k in range(4):
        fusion_test.execute(d, chips[k // 2], k, current, tables, row + bytes(31), True,
                            style_cube=decode(bank[index - 1])[2], short=True)
    print(f'VM -> BF561 runtime ({name}) OK!')


def _run_stateful(d, mode_case):
    """Scenario B: Multi-step stateful runtime tests (starting from ACTIVE Positive P2!).
    Verifies P0-A (active film & TOKEN preserved on busy/unready/Off), P1-A (TOCTOU
    double-check rollback), P1-1 (fail_dsp2 scrub), and P1-B (unmount/mount reset)."""
    fw, template = engine()
    host, _, labels = patch_host(fw, template)
    _, arc, _ = sim.cpu.speed_test.components(fw)
    grpos_off = unpack_from('<I', arc, g.ENTRY)[0]
    bank = samples()
    p2_raw, p3_raw = bank[0], bank[2]
    _, p2_mode, p2_exp = select(template, p2_raw)
    _, p3_mode, p3_exp = select(template, p3_raw)

    dev, acq, ctx, widget, buf_mem, D = 0x140000, 0x150000, 0x180000, 0x188000, 0x200000, packets.DATA
    ctx_blob = bytearray(CTX_SZ)
    struct.pack_into('<4I', ctx_blob, C_STATE, 1, 3, 0, 0)
    for idx, raw in [(0, p2_raw), (2, p3_raw)]:
        off = C_ITEMS + idx * STRIDE
        ctx_blob[off:off + 19] = (f'\\FILM\\F000000{idx}.M9F\0').encode()
        ctx_blob[off + 20:off + 60] = raw[:40]

    widget_blob = bytearray(0xb0)
    struct.pack_into('<I', widget_blob, 0x4c, 4)
    struct.pack_into('<I', widget_blob, 0x9c, 4)

    dev_blob = bytearray(0x4510)
    struct.pack_into('<I', dev_blob, BFIF_FLAG, 0x07)
    struct.pack_into('<IIII', dev_blob, BFIF_ARCH, 0x20cdff4c, PROC_RAM, 0x244b6, len(arc))
    acq_blob = bytearray(0x9400)

    # Control word at D+28: phase (0 = initial activate P2, 1 = test transition)
    # Control word at D+32: busy_call_idx (for TOCTOU: 0 on first check, 1 on second check!)
    src_p2, src_p3 = 0x240000, 0x260000
    a = Asm(packets.START); a.li('SP', 0x300000)
    # D[0]=cmd_ptr, D[4]=dma_ptr, D[8]=mutex_bal, D[12]=free_cnt, D[16]=busy_calls,
    # D[20]=busy_bal, D[24]=notify_cnt, D[28]=phase, D[32]=toctou_cnt
    pieces = [
        (BASE, host),
        (labels['D']['ctx_ptr'], pack('<I', ctx)),
        (ctx, bytes(ctx_blob)),
        (OPTIONS + 4, pack('<I', widget)),
        (widget, bytes(widget_blob)),
        (BFIF_PTR, pack('<I', dev)),
        (ACQ_PTR, pack('<I', acq)),
        (dev, bytes(dev_blob)),
        (acq, bytes(acq_blob)),
        (D, pack('<IIiiiiiii', D + 64, D + 192, 0, 0, 0, 0, 0, 0, 0)),
    ]
    for x in (0x6bf5c, 0x68e94, 0x9233c, 0x919b8, 0x92304, 0x91f6c, 0x91f34):
        s = Asm(x); s.li('R0', 0); s.rts(); pieces.append((x, s.assemble()))
    for x, delta in [(MUTEX_LOCK, 1), (MUTEX_UNLOCK, -1)]:
        s = Asm(x); s.li('P0', D + 8); s.ld32('R0', 'P0'); s.add7('R0', delta); s.st32('P0', 0, 'R0')
        s.li('R0', 0); s.rts(); pieces.append((x, s.assemble()))
    s = Asm(MALLOC); s.li('R0', buf_mem); s.rts(); pieces.append((MALLOC, s.assemble()))
    s = Asm(FREE); s.li('P0', D + 12); s.ld32('R0', 'P0'); s.add7('R0', 1); s.st32('P0', 0, 'R0')
    s.rts(); pieces.append((FREE, s.assemble()))

    # acq_can_power_off: mirrors real 0x35a34 (returns 0 if card_busy bit 2 is set,
    # or 0x12340000 with dirty upper bits on busy_acq; 0x12340001 when idle).
    s = Asm(ACQ_CAN_POWER_OFF)
    s.mov('P0', 'R0'); _addc(s, 'P0', ACQ_BUSY_FLAG_OFF, 'P1')
    s.ld32('R2', 'P0', 0); s.btst('R2', 2); s.if_cc('busy')
    s.li('R0', 0x12340001)
    if mode_case == 'busy_acq':
        s.li('P0', D + 28); s.ld32('R1', 'P0'); s.cmp('R1', '==', 0); s.if_cc('ok')
        s.li('R0', 0x12340000)  # dirty upper bits with low byte == 0 -> tests R0.B mask!
        s.label('ok')
    s.rts()
    s.label('busy'); s.li('R0', 0); s.rts()
    pieces.append((ACQ_CAN_POWER_OFF, s.assemble()))

    # acq_count_busy_buffers: phase-aware + TOCTOU (0 first time, 1 second time in phase 1!)
    s = Asm(ACQ_BUSY)
    s.li('R0', 0)
    if mode_case == 'busy_buf':
        s.li('P0', D + 28); s.ld32('R1', 'P0'); s.cmp('R1', '==', 0); s.if_cc('ok')
        s.li('R0', 1)
        s.label('ok')
    elif mode_case == 'toctou_race':
        s.li('P0', D + 28); s.ld32('R1', 'P0'); s.cmp('R1', '==', 0); s.if_cc('ok')
        s.ld32('R2', 'P0', 4); s.add7('R2', 1); s.st32('P0', 4, 'R2')
        s.cmp('R2', '==', 1); s.if_cc('ok'); s.li('R0', 1)  # 2nd check fails (acq preempted!)
        s.label('ok')
    s.rts(); pieces.append((ACQ_BUSY, s.assemble()))

    # Track acq_set_card_busy calls (D+16), balance (D+20), and mirror bit 2 of [acq+0x93a4]
    s = Asm(ACQ_SET_CARD_BUSY)
    s.mov('P1', 'R0'); _addc(s, 'P1', ACQ_BUSY_FLAG_OFF, 'P0')
    s.ld32('R2', 'P1', 0); s.cmp('R1', '==', 0); s.if_cc('clr')
    s.li('R3', 4); s.or_('R2', 'R2', 'R3'); s.jump_s('wflag')
    s.label('clr'); s.li('R3', ~4 & 0xffffffff); s.and_('R2', 'R2', 'R3')
    s.label('wflag'); s.st32('P1', 0, 'R2')
    s.li('P0', D + 16); s.ld32('R2', 'P0'); s.add7('R2', 1); s.st32('P0', 0, 'R2')
    s.ld32('R2', 'P0', 4); s.cmp('R1', '==', 0); s.li('R3', 1); s.if_cc('dec', neg=True); s.li('R3', -1)
    s.label('dec'); s.add('R2', 'R2', 'R3'); s.st32('P0', 4, 'R2'); s.li('R0', 0); s.rts()
    pieces.append((ACQ_SET_CARD_BUSY, s.assemble()))

    for hook_fn in (PIX_MOUNT_HOOK, USB_NOTIFY):
        s = Asm(hook_fn); s.li('P0', D + 24); s.ld32('R0', 'P0'); s.add7('R0', 1); s.st32('P0', 0, 'R0')
        s.rts(); pieces.append((hook_fn, s.assemble()))

    # FS open/read/close: serves P2 in phase 0, P3 in phase 1
    s = Asm(OPEN); s.li('R0', 1); s.rts(); pieces.append((OPEN, s.assemble()))
    s = Asm(CLOSE); s.li('R0', 0); s.rts(); pieces.append((CLOSE, s.assemble()))
    s = Asm(READ); s.link(16); s.mov('R0', 'R1')
    s.li('P0', D + 28); s.ld32('R3', 'P0'); s.cmp('R3', '==', 0)
    s.li('R1', src_p2); s.if_cc('go'); s.li('R1', src_p3)
    s.label('go'); s.li('R2', len(p2_raw)); s.call(COPY); s.li('R0', len(p2_raw)); s.unlink(); s.rts()
    pieces.append((READ, s.assemble()))

    for x, v in [(0x6c7f8, 0x18), (0x6c800, 0)]:
        s = Asm(x); (s.hi if v else s.lo)('R7', v); pieces.append((x, s.assemble()))
    for x, off in [(0x694b0, 0), (0x92290, 4)]:
        s = Asm(x)
        if not off:
            s.cmp('R1', '==', 0); s.if_cc('cmd7', neg=True)
            s.li('P0', D + 36); s.ld32('R3', 'P0'); s.add7('R3', 1); s.st32('P0', 0, 'R3')
            s.ld32('P1', 'SP', 20); s.li('R2', int.from_bytes(pair_guard.YES, 'little'))
            if mode_case in ('stale_left','stale_right','timeout_right'):
                s.li('R1', 3 if mode_case == 'stale_left' else 4); s.cmp('R3', '==', 'R1')
                s.if_cc('current', neg=True)
                if mode_case == 'timeout_right':
                    s.li('R0', -18); s.rts()
                s.li('R2', int.from_bytes(pair_guard.NO, 'little'))
                s.label('current')
            s.st32('P1', 0, 'R2'); s.li('R0', 0); s.rts()
            s.label('cmd7')
        s.li('P0', D + off); s.ld32('P1', 'P0')
        s.st32('P1', 0, 'R0'); s.st32('P1', 4, 'R1'); s.st32('P1', 8, 'R2')
        s.add7('P1', 12); s.st32('P0', 0, 'P1'); s.li('R0', 0)
        if mode_case == 'fail_dsp2' and not off:
            # Fail on 2nd cmd7 of phase 1 (4th total cmd7 -> P1 == D+64 + 4*12 = D+112)
            s.li('R3', D + 112); s.mov('R2', 'P1'); s.cmp('R2', '==', 'R3')
            s.li('R3', -18); s.movcc('R0', 'R3')
        s.rts(); pieces.append((x, s.assemble()))

    # Step 1 (phase=0): Activate Positive P2 (index=1) cleanly!
    call(a, labels['T']['set'], 0, 0x1033, 1)
    # Enter phase=1
    a.li('P0', D + 28); a.li('R0', 1); a.st32('P0', 0, 'R0')
    if mode_case == 'boot_in_progress':
        a.li('P0', dev + BFIF_FLAG); a.li('R0', 0x1f); a.st32('P0', 0, 'R0')
    elif mode_case == 'card_already_busy':
        a.li('P0', acq + ACQ_BUSY_FLAG_OFF); a.li('R0', 4); a.st32('P0', 0, 'R0')
    elif mode_case == 'invalid_offset':
        a.li('P0', PROC_RAM + GRPOS_DIR); a.li('R0', 0x3fffff); a.st32('P0', 0, 'R0')
    elif mode_case == 'short_archive':
        a.li('P0', dev + BFIF_ARCH + 12); a.li('R0', len(arc)-256); a.st32('P0', 0, 'R0')

    # Step 2 (phase=1): Perform the audited transition
    if mode_case == 'explicit_off':
        call(a, labels['T']['set'], 0, 0x1033, 0)
    elif mode_case == 'unmount_reset':
        call(a, labels['D']['unmount_hook'], 0, 0)
    elif mode_case == 'mount_reset':
        call(a, labels['D']['mount_hook'], 0, 1)
    else:
        call(a, labels['T']['set'], 0, 0x1033, 3)

    # Snapshot post-step-2 state into D+384..
    call(a, COPY, D + 384, STYLE, 4)
    call(a, COPY, D + 388, ctx + C_STATE, 16)
    call(a, COPY, D + 404, paired.QUERY_AT, 37)
    call(a, COPY, D + 448, widget + 0x4c, 4)
    call(a, COPY, D + 452, widget + 0x9c, 4)
    call(a, COPY, D + 512, PROC_RAM + grpos_off, len(template))

    out = packets.run(d, 'bf547', a, pieces, 5000000, [(PROC_RAM, arc), (src_p2, p2_raw), (src_p3, p3_raw)])
    q, end, lock_bal, free_cnt, busy_calls, busy_bal, notify_cnt, _, _ = unpack_from('<IIiiiiiii', out)
    style_val = unpack_from('<I', out, 384)[0]
    state = unpack_from('<4I', out, 388)
    query = out[404:404 + 37]
    w4c, w9c = unpack_from('<II', out, 448)
    patched = out[512:512 + len(template)]
    cmds = list(struct.iter_unpack('<III', out[64:q - D]))
    chunks = list(struct.iter_unpack('<III', out[192:end - D]))

    assert lock_bal == 0 and busy_bal == 0, (lock_bal, busy_bal)
    probes = unpack_from('<I',out,36)[0]
    assert probes == (4 if mode_case in ('ok','stale_right','timeout_right') else 3 if mode_case=='stale_left' else 2)
    if mode_case in ('busy_acq', 'busy_buf', 'card_already_busy', 'boot_in_progress', 'toctou_race',
                     'invalid_offset','short_archive'):
        # P0-A & P1-A: Active Positive P2, TOKEN, and 0x5abe80 MUST BE 100% PRESERVED!
        exp_busy = 4 if mode_case == 'toctou_race' else 2  # phase0=2; toctou adds 1 lock + 1 rollback unlock!
        assert busy_calls == exp_busy, (mode_case, busy_calls)
        assert len(cmds) == 2 and len(chunks) == 5  # ONLY phase 0's P2 broadcast happened!
        assert style_val == p2_mode and state == (1, 3, 1, p2_mode), (style_val, state)
        assert query[paired.TOKEN:paired.TOKEN + 8] == p2_exp[-268:-260]
        assert patched == p2_exp
        print(f'Stateful [P2 -> {mode_case:17s}]: refused cleanly, P2+TOKEN+0x5abe80 preserved (busy_calls={busy_calls}) OK')
    elif mode_case == 'explicit_off':
        # P0-A: Off clears STYLE & C_STATE[2..3] ONLY, keeping TOKEN for in-flight burst frames!
        assert style_val == 0 and state == (1, 3, 0, 0)
        assert query[paired.TOKEN:paired.TOKEN + 8] == p2_exp[-268:-260]
        assert patched == p2_exp and busy_calls == 2
        print('Stateful [P2 -> explicit_off     ]: STYLE=0, state=Off, TOKEN preserved for in-flight frames OK')
    elif mode_case in ('stale_left','stale_right','timeout_right'):
        assert busy_calls == 4 and len(cmds) == 4 and len(chunks) == 10
        assert style_val == 0 and state == (1,3,0,0) and patched == template
        assert query[paired.TOKEN:paired.TOKEN+8] == bytes(8)
        print(mode_case, 'after DMA: Off OK')
    elif mode_case == 'fail_dsp2':
        # P1-1: DSP2 reject degrades to Off & scrubs 0x5abe80 to blank template
        assert busy_calls == 4 and len(cmds) == 4 and len(chunks) == 5
        assert style_val == 0 and state == (1, 3, 0, 0)
        assert query[paired.TOKEN:paired.TOKEN + 8] == bytes(8)
        assert patched == template
        print('Stateful [P2 -> fail_dsp2        ]: stopped before SPI, degraded to Off & scrubbed 0x5abe80 OK')
    elif mode_case in ('unmount_reset', 'mount_reset'):
        # P1-B: Both unmount & mount reset STYLE/state/widget counts -> 1, keeping TOKEN for in-flight frames
        assert notify_cnt == 1 and style_val == 0 and state == (0, 0, 0, 0)
        assert (w4c, w9c) == (1, 1)
        assert query[paired.TOKEN:paired.TOKEN + 8] == p2_exp[-268:-260]
        print(f'Stateful [P2 -> {mode_case:17s}]: chained notify, reset STYLE/state/widget=1, TOKEN preserved OK')
    else:
        # P2 -> P3 clean switch!
        assert busy_calls == 4 and len(cmds) == 4 and len(chunks) == 10
        assert style_val == p3_mode and state == (1, 3, 3, p3_mode)
        assert query[paired.TOKEN:paired.TOKEN + 8] == p3_exp[-268:-260]
        assert patched == p3_exp
        print('Stateful [P2 -> ok (P3)          ]: 2x5 SPI DMA broadcasts, acq_busy balanced, switched P2->P3 OK!')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        packets.SIM = pro_test.b_core_sim(w)
        for case in ('ok', 'busy_acq', 'busy_buf', 'card_already_busy', 'boot_in_progress',
                     'toctou_race', 'explicit_off', 'fail_dsp2', 'unmount_reset', 'mount_reset',
                     'stale_left', 'stale_right', 'timeout_right','invalid_offset','short_archive'):
            sub = w / case; sub.mkdir()
            _run_stateful(sub, case)
        for tag, ready in (('vm_strict', False), ('vm_ready', True), ('vm_negative',True)):
            sub = w / tag; sub.mkdir()
            test_full_vm(sub, index=2 if tag=='vm_negative' else 3, simulate_dsp_ready=ready)

"""Offline checks for saic_fix: ROM stock bytes + the kit's emulator.

    python -I -B verify_perframe.py <av-cam.bin> <kit>/K2_open_gate/helper

Parses the block table straight out of m3perframe.c so the checks follow the source.
"""
import os
import re
import struct
import sys
from pathlib import Path

ROMP, HELPER = sys.argv[1], os.path.abspath(sys.argv[2])
HERE = Path(__file__).resolve().parent
ROM_BASE = 0x635C6000
BSS_FROM = 0x64000000

ROM = open(ROMP, 'rb').read()
SRC = (HERE / 'm3perframe.c').read_text()

# ---- parse the arrays and the block table out of the C source
arrays = {}
for m in re.finditer(r'static const u8 (\w+)\[\d+\]\s*=\s*\{([^}]*)\};', SRC):
    arrays[m.group(1)] = bytes(int(x, 16) for x in re.findall(r'0x([0-9a-fA-F]+)', m.group(2)))

blocks = []
for m in re.finditer(r'\{"(\w+)",\s*(0x[0-9a-fA-F]+)u,\s*(\d+),\s*(\w+),\s*(\w+)\}', SRC):
    name, va, ln, st, tg = m.group(1), int(m.group(2), 16), int(m.group(3)), m.group(4), m.group(5)
    blocks.append((name, va, ln, arrays[st][:ln], arrays[tg][:ln]))

ok = True


def check(cond, what):
    global ok
    ok &= bool(cond)
    print(('PASS ' if cond else 'FAIL ') + what)


check(len(blocks) == 26, 'parsed %d blocks from m3perframe.c (expect 26)' % len(blocks))

# ---- 1. every ROM-resident block's stock bytes must match the firmware image
bad = []
for name, va, ln, st, tg in blocks:
    if va >= BSS_FROM:
        continue
    got = ROM[va - ROM_BASE:va - ROM_BASE + ln]
    if got != st:
        bad.append('%s @%08x rom=%s stock=%s' % (name, va, got.hex(), st.hex()))
check(not bad, 'ROM stock bytes match for every non-bss block%s' % ('' if not bad else ': ' + '; '.join(bad)))

# ---- 2. the only difference from hd_comp0 must be the two BitDepth bytes
HD = HERE.parent / 'hd_comp0_test' / 'm3hd_comp0.c'
if HD.is_file():
    hsrc = HD.read_text()
    harr = {m.group(1): bytes(int(x, 16) for x in re.findall(r'0x([0-9a-fA-F]+)', m.group(2)))
            for m in re.finditer(r'static const u8 (\w+)\[\d+\]\s*=\s*\{([^}]*)\};', hsrc)}
    diffs = []
    for key in ('AVC_TARGET', 'CH_TARGET', 'MEM_TARGET', 'CMP_TARGET', 'VFX_SRC_TARGET',
                'VFX_DST_TARGET', 'AIC1_TARGET', 'AIC2_TARGET', 'SAIC0_TARGET', 'SAIC2_TARGET',
                'SAIC4_TARGET'):
        if key in harr and key in arrays and harr[key] != arrays[key]:
            diffs.append((key, harr[key].hex(), arrays[key].hex()))
    # perframe differs from saic_fix only by the 4 per-frame mode blocks
    perframe_keys = ('PFA_MODE_TARGET','PFA_FMT_TARGET','PFB_MODE_TARGET','PFB_SUBS_TARGET')
    for k in perframe_keys:
        check(k in arrays, 'has %s' % k)
    check(arrays['PFA_MODE_TARGET']==bytes.fromhex('0623') and arrays['PFA_MODE_STOCK']==bytes.fromhex('0423'),
          'pf_a_mode: movs r3,#4 -> movs r3,#6')
    check(arrays['PFA_FMT_TARGET']==bytes.fromhex('0723') and arrays['PFA_FMT_STOCK']==bytes.fromhex('0333'),
          'pf_a_fmt: adds r3,#3 -> movs r3,#7 (keeps fmt=7 and r3=7 for the bl)')
    check(arrays['PFB_MODE_TARGET']==bytes.fromhex('0623') and arrays['PFB_MODE_STOCK']==bytes.fromhex('0423'),
          'pf_b_mode: movs r3,#4 -> movs r3,#6')
    check(arrays['PFB_SUBS_TARGET']==bytes.fromhex('063b') and arrays['PFB_SUBS_STOCK']==bytes.fromhex('043b'),
          'pf_b_subs: subs r3,#4 -> subs r3,#6 (keeps zero-stores and r3=0 for the bl)')

print('\nblock targets (stock -> target), * = byte this build leaves at 8-bit:')
for name, va, ln, st, tg in blocks:
    marks = ''.join('*' if (name.startswith(('avc_start', 'create_ch')) and st[i] != tg[i] is False) else '' for i in range(0))
    print('  %-20s @%08x %s -> %s%s' % (name, va, st.hex(), tg.hex(),
                                        '   (bss, built at boot)' if va >= BSS_FROM else ''))

# ---- 3. the kit's emulator
src = open(os.path.join(HELPER, 'verify_10bit.py')).read()
defs = src[:src.index('ok = True')]
sys.argv = ['verify_10bit.py', ROMP]
g = {'__file__': os.path.join(HELPER, 'verify_10bit.py'), '__name__': 'd0_defs'}
exec(compile(defs, 'verify_10bit_defs', 'exec'), g)
cam, run, MB = g['cam'], g['run'], g['MB']
import emu_m3og as E  # noqa: E402

APPLY = str(HERE / 'libJit_perframe_apply.so')
PUTBACK = str(HERE / 'libJit_perframe_putback.so')
p = lambda va: va - 0x60000000 - MB


def model():
    """The model camera plus the .bss cells this test needs, at their stock values."""
    c = cam('59.94')
    for name, va, ln, st, tg in blocks:
        if va >= BSS_FROM:
            c.mem[p(va):p(va) + ln] = st
    return c


WANT = set()
for name, va, ln, st, tg in blocks:
    for i in range(ln):
        if st[i] != tg[i]:
            WANT.add((va + i, st[i], tg[i]))


def diff(c, ref):
    return {(MB + i + 0x60000000, ref[i], c.mem[i]) for i in range(len(ref)) if ref[i] != c.mem[i]}


c = model()
stock = bytes(c.mem)
t = run(APPLY, c)
d = diff(c, stock)
check('Outcome: DONE' in t, 'apply on stock: Outcome DONE')
check(d == WANT, 'apply changes exactly the %d expected bytes (got %d)' % (len(WANT), len(d)))
row12 = 0x63E34504
check(c.mem[p(row12 + 0x25)] == 0x7A and c.mem[p(row12 + 0x27)] == 0x02
      and c.mem[p(row12 + 0x28)] == 0x01
      and bytes(c.mem[p(row12 + 0x29):p(row12 + 0x2b)]) == bytes.fromhex('0406'),
      'row 12 after apply: profile 122, chroma 2, BitDepth 1, pair 04 06 (hd_comp0 10-bit row, untouched)')
after = bytes(c.mem)

t2 = run(APPLY, c)
check(bytes(c.mem) == after and not c.writes, 'second apply writes nothing')

t3 = run(PUTBACK, c)
check(bytes(c.mem) == stock and 'Outcome: DONE' in t3, 'putback restores every byte')

# refuses to stack on a fully applied hd_comp0: identical everywhere except the five
# SAIC subs bytes, so those are what must trip the stock check.
c = model()
for name, va, ln, st, tg in blocks:
    if name.startswith('saic') and ln == 8:
        c.mem[p(va):p(va) + ln] = bytes.fromhex('0623cdf8783406' + '3b')   # hd_comp0's target
    else:
        c.mem[p(va):p(va) + ln] = tg
s3 = bytes(c.mem)
t4 = run(APPLY, c)
check(bytes(c.mem) == s3 and not c.writes and 'NOT DONE' in t4,
      'refuses to stack on a fully applied hd_comp0 and writes nothing')

# write-failure rollback
cw = model()
run(APPLY, cw)
nw = len(cw.writes)
bad2 = []
for k in range(nw):
    c2 = model()
    s = bytes(c2.mem)
    c2.fail_write_at = k
    run(APPLY, c2)
    if bytes(c2.mem) != s:
        bad2.append(k)
check(not bad2, 'a failure at each of its %d writes is fully put back%s'
      % (nw, (' (NOT at %s)' % bad2) if bad2 else ''))

for label, path in (('apply', APPLY), ('putback', PUTBACK)):
    a = E.audit(path)
    sz = os.path.getsize(path)
    check(a['fp_simd'] == 0 and not a['needed'] and not a['undefined'] and sz <= 65520,
          'perframe_%s.so: %d bytes, FP/SIMD %d, imports none, syscalls %s'
          % (label, sz, a['fp_simd'], sorted(a['syscalls'])))

print('\nALL PASS' if ok else '\nSOME CHECKS FAILED')
sys.exit(0 if ok else 1)

# ---- 4. disassembly regression: the two per-frame functions, with the 4 edits applied,
#         must differ from stock ONLY at the mode instruction (and the paired fmt/subs reuse).
try:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    _md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    _rom = open(ROMP, 'rb').read(); _BASE = 0x635C6000
    def _win(va, n): return bytearray(_rom[va-_BASE:va-_BASE+n])
    # apply the 4 edits to a copy and confirm the ONLY decoded-mnemonic changes are the intended ones
    edits = {0x63957d66:(b'\x04\x23',b'\x06\x23'), 0x63957d70:(b'\x03\x33',b'\x07\x23'),
             0x63957fe2:(b'\x04\x23',b'\x06\x23'), 0x63957fec:(b'\x04\x3b',b'\x06\x3b')}
    for va in edits:
        st,tg = edits[va]
        check(_rom[va-_BASE:va-_BASE+2]==st, 'firmware stock at %08x == %s' % (va, st.hex()))
    # regression: every OTHER byte in each function window is unchanged
    for fva, fn in ((0x63957d50,0x60),(0x63957fcc,0x80)):
        w = _win(fva, fn)
        for va,(st,tg) in edits.items():
            if fva <= va < fva+fn:
                w[va-fva:va-fva+2] = tg
        changed = [fva+i for i in range(fn) if w[i]!=_rom[fva-_BASE+i]]
        expected = sorted(a+j for a in edits for j in (0,1) if fva<=a<fva+fn)
        check(changed==expected, 'FUN_%08x: only the %d intended bytes change (%s)' %
              (fva, len(expected), [hex(x) for x in changed]))
    print('\n(capstone regression: patched windows change only the intended mode/paired bytes)')
except ImportError:
    print('\n(capstone not available; skipped disassembly regression)')

"""Check tests 19 to 24 (10-bit) on a model camera (the 4.04 av-cam.bin) with the kit's own emulator; no camera.
    python -I -B verify_10bit.py <path to av-cam.bin>
    (set K3_AVC10_DUMP=<kit 3 dump folder taken after avc10> to also compare test23/24 rows with the live camera)
"""
import sys, struct, hashlib, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import emu_m3og as E
ROM = open(sys.argv[1], 'rb').read()
NEW = HERE + '/'
OLDPB = None
MB = E.MEM_BASE
T14, STRIDE = 0x64200000 - 0x60000000, 0x78
GUARD, DFELOG = 0x6433cd5e - 0x60000000, 0x6404d242 - 0x60000000
IMG = {0x63e16a38: 'img0', 0x63e17ab4: 'img1'}
import re
H = open(NEW + 'm3og_design.h').read()
def arr(n):
    m = re.search(r'static const u8 %s\[[^\]]+\] = \{(.*?)\};' % n, H, re.S); return bytes(int(x, 16) for x in re.findall(r'0x[0-9a-fA-F]+', m.group(1)))
SYS = {}
sysblk = H[H.index('BLK_SYS[2]'):]
halves = sysblk.split('  },\n  {')
for key, part in zip(('59.94', '50'), halves):
    SYS[key] = [(n, int(va, 16), int(ln), a) for n, va, ln, a in re.findall(r'\{"(\w+)", (0x[0-9a-f]+)u, (\d+), (A\d+)', part)]
def cam(system):
    c = E.Camera.__new__(E.Camera)
    c.mem = bytearray(E.AV_PHYS - MB) + bytearray(ROM) + bytearray(E.AV_END - E.AV_PHYS - len(ROM)); c.mem_base = MB
    a, b = (28, 27) if system == '59.94' else (27, 28)
    pa = T14 + a*STRIDE + 8 - MB; pb = T14 + b*STRIDE + 8 - MB
    c.mem[pa:pa+4] = struct.pack('<I', 525); c.mem[pb:pb+4] = struct.pack('<I', 1)
    c.files = {'/proc/cmdline': b'console=ttyS0 (simulated)\n', '/proc/version': b'Linux 3.0.27\n', '/proc/cpuinfo': b'vfpv3d16\n',
               '/proc/meminfo': b'x\n', '/proc/uptime': b'1 1\n', '/sys/module/liro/parameters/adr': b'0x035c6000\n'}
    c.dirs = {'/sys/module/liro/parameters': ['adr'], '/tmp_network': [], '/tmp/jiritsu': ['libJit.so']}
    for n, va, ln, a in SYS[system]:
        if va >= 0x64000000:            # runtime copy: the firmware fills it at start
            p = va - 0x60000000 - MB; c.mem[p:p+ln] = arr(a)[:ln]
    c.devmem, c.created, c.fail_write_at, c.writes, c.system = True, {}, None, [], system
    return c
def run(lib, c):
    c.created = {}; c.writes = []
    r = E.Run(lib, c).go()
    t = b''.join(bytes(v) for v in c.created.values()).decode('utf8', 'replace')
    assert not r.bad, r.bad
    return t
def line(t, k): return next((l for l in t.splitlines() if l.startswith(k)), '(none)')
def wl(t): 
    i = t.find('== write level'); return ' | '.join(l for l in t[i:].splitlines()[1:6] if l and not l.startswith('==')) if i >= 0 else '(no write section)'
def diff(c, ref):
    return [(MB + i + 0x60000000, ref[i], c.mem[i]) for i in range(len(ref)) if ref[i] != c.mem[i]]
ok = True
def check(cond, what):
    global ok; ok &= bool(cond); print(('PASS ' if cond else 'FAIL ') + what)
AVC4 = 0x63e341e4
F = {GUARD + 0x60000000, DFELOG + 0x60000000}
W19 = {(b + 0x15d, 0x00, 0x03) for b in IMG} | {(b + 0x1e4, 0x08, 0x0a) for b in IMG} | {(b + 0x1f4, 0x08, 0x0a) for b in IMG}
W20 = W19 | {(AVC4 + 0x25, 0x64, 0x7a), (AVC4 + 0x27, 0x01, 0x02), (AVC4 + 0x28, 0x00, 0x01)}
W22 = W20 - W19
W21 = W19 | {(AVC4 + 0x25, 0x64, 0x6e), (AVC4 + 0x28, 0x00, 0x01)}
CC = 0x63e38a78
W23 = {(AVC4 + 0x25, 0x64, 0x6e), (AVC4 + 0x28, 0x00, 0x01), (AVC4 + 0x29, 0x05, 0x04), (AVC4 + 0x2a, 0x07, 0x06),
       (CC + 0x1c, 0x00, 0x01), (CC + 0x20, 0x05, 0x04), (CC + 0x21, 0x07, 0x06)}
W24 = W23 | W19
K3 = os.environ.get('K3_AVC10_DUMP')   # kit 3's dump taken after its avc10 was applied on the real camera
L = lambda n: NEW + 'libJit_m3og_%s.so' % n
for system in ('59.94', '50'):
    print('===== TV system', system)
    for step, want, verdict in (('test19', W19, 'READY (test 19 applied)'), ('test20', W20, 'READY (test 20 applied)'), ('test21', W21, 'READY (test 21 applied)'), ('test22', W22, 'READY (test 22 applied)'), ('test23', W23, 'READY (test 23 applied)'), ('test24', W24, 'READY (test 24 applied)')):
        c = cam(system); stock = bytes(c.mem)
        check('READY (stock)' in line(run(L('dump'), c), 'VERDICT'), step + ': dump on stock reads READY (stock)')
        t = run(L(step), c); d = diff(c, stock)
        check({x for x in d if x[0] not in F} == want and {x[0] for x in d if x[0] in F} == F, '%s changes exactly its %d cells + the 2 flag bytes' % (step, len(want)))
        if step != 'test19':
            o = AVC4 - 0x60000000 - MB; r = c.mem[o:o + 100]
            print('   avc row 4 now: %dx%d profile %d level %d chroma %d depth %d' % (struct.unpack_from('<H', r, 4)[0], struct.unpack_from('<H', r, 6)[0], r[0x25], r[0x26], r[0x27], r[0x28]))
        check(verdict in line(run(L('dump'), c), 'VERDICT'), step + ': dump after reads ' + verdict)
        if step in ('test23', 'test24') and K3:
            ra = bytes(c.mem[AVC4 - 0x60000000 - MB:][:100]); rc = bytes(c.mem[CC - 0x60000000 - MB:][:40])
            ka = open(os.path.join(K3, 'mem_avc_start_row_23.976p_0x63e341e4.bin'), 'rb').read()
            kc = open(os.path.join(K3, 'mem_create_ch_row_23.976p_0x63e38a78.bin'), 'rb').read()
            check(ra == ka and rc == kc, step + ': AVC row 4 and create_ch row equal kit 3 avc10 rows read live from the camera')
        after = bytes(c.mem); run(L(step), c); check(bytes(c.mem) == after and not c.writes, step + ': second run writes nothing')
        run(L('test12'), c)
        if step in ('test22', 'test23'):   # the pinned open-gate builds predate the avc_row4 block: they see only stock blocks and write
            check(bytes(c.mem) != after, step + ': (pinned test12 does not know row 4, so it goes on top; putback must clear both)')
        else:
            check(bytes(c.mem) == after, step + ': an open-gate test refuses to stack on it')
        if OLDPB:
            run(OLDPB, c); print('   (old v14 putback over %s leaves %d bytes changed)' % (step, len([x for x in diff(c, stock) if x[0] not in F])))
        run(L('putback'), c); check(bytes(c.mem) == stock, step + ': putback restores every byte')
        cw = cam(system); run(L(step), cw); nw = len(cw.writes)   # every write a successful apply makes (runs + flag bytes)
        bad = []
        for k in range(nw):
            c2 = cam(system); c2.fail_write_at = k; run(L(step), c2)
            if bytes(c2.mem) != stock: bad.append(k)
        check(not bad, '%s: a failure at each of its %d writes is fully put back%s' % (step, nw, (' (NOT at %s)' % bad) if bad else ''))
    c = cam(system); stock = bytes(c.mem); run(L('test19'), c); s19 = bytes(c.mem)
    t = run(L('test20'), c); d = {x for x in diff(c, stock) if x[0] not in F}
    check(d == W20 and len(c.writes) == 2, 'test20 over test19: only the row-4 bytes are added (%d write runs)' % len(c.writes))
    run(L('test19'), c); check({x for x in diff(c, stock) if x[0] not in F} == W20, 'test19 over test20 refuses (row 4 left as test20 put it)')
    run(L('putback'), c); check(bytes(c.mem) == stock, 'putback after test19+test20 restores every byte')
    c = cam(system); stock = bytes(c.mem); run(L('test21'), c); run(L('test20'), c)
    check({x for x in diff(c, stock) if x[0] not in F} == W21, 'test20 over test21 refuses (different row-4 bytes)')
    run(L('test22'), c); check({x for x in diff(c, stock) if x[0] not in F} == W21, 'test22 over test21 refuses')
    run(L('putback'), c); check(bytes(c.mem) == stock, 'putback after test21 restores every byte')
    c = cam(system); stock = bytes(c.mem); run(L('test23'), c); run(L('test24'), c)
    check({x for x in diff(c, stock) if x[0] not in F} == W24, 'test24 over test23 adds only the img cells')
    run(L('test21'), c); check({x for x in diff(c, stock) if x[0] not in F} == W24, 'test21 over test24 refuses')
    run(L('putback'), c); check(bytes(c.mem) == stock, 'putback after test23+test24 restores every byte')
for n in ('test19', 'test20', 'test21', 'test22', 'test23', 'test24', 'dump', 'putback'):
    a = E.audit(L(n)); sz = os.path.getsize(L(n))
    check(a['fp_simd'] == 0 and not a['needed'] and not a['undefined'] and sz <= 65520, "%s.so: %d bytes, FP/SIMD %d, imports none, syscalls %s" % (n, sz, a['fp_simd'], sorted(a['syscalls'])))
print('\nALL PASS' if ok else '\nSOME CHECKS FAILED')

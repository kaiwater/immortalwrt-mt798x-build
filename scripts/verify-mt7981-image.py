#!/usr/bin/env python3
"""L3 verification of final MT7981 OpenWrt images (9012b).

Checks final sysupgrade images (FIT .itb, WR30U stock tar, or raw squashfs)
against the OpenWrt tree's config, staging rootfs, module and firmware.
Fails closed on stale/missing/unextractable images.
"""
import argparse, glob, hashlib, json, os, re, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path

FW_HASHES = {
    'WIFI_RAM_CODE_MT7981.bin': '4066ca3118a0b550dbd7d36aa9bd33725a1a2fc4dfb569ae806cc90ee8a1e2e3',
    '7981_WACPU_RAM_CODE_release.bin': '0284e9639ddf861392562b0c68bc9830f0dd819a677728966148afaf6bb7e766',
    'mt7981_patch_e1_hdr.bin': '44d78cb3c8a5b51a7f2647b249eb109e773e1b7c4aa580ecfc54a6c1beeb1d65',
}
IMG_RE = re.compile(r'^immortalwrt-mediatek-filogic-(.+?)-(squashfs-sysupgrade|initramfs-kernel|initramfs-sysupgrade|factory)\.(itb|bin)$')

class VerifyError(Exception):
    pass

def fail(msg):
    raise VerifyError(msg)

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def run(cmd, timeout=120, check=True):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)
    if check and p.returncode != 0:
        fail('command failed rc=%d: %s\n%s\n%s' % (p.returncode, ' '.join(map(str, cmd)), p.stdout[-2000:], p.stderr[-2000:]))
    return p

def find_tool(tree, name):
    names = [name, name + '4'] if name == 'unsquashfs' else [name]
    cands = []
    w = shutil.which(name)
    if w:
        cands.append(w)
    hb = tree / 'staging_dir/host/bin'
    cands += [str(hb / n) for n in names]
    for c in dict.fromkeys(cands):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    fail('required host tool not found: ' + name)

def unsquash_root(rootimg, dest, tree):
    tool = None
    for candidate in [shutil.which('unsquashfs'), str(tree / 'staging_dir/host/bin/unsquashfs'), str(tree / 'staging_dir/host/bin/unsquashfs4')]:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            tool = candidate
            break
    if not tool:
        fail('unsquashfs tool not found')
    # Validate squashfs superblock first so corrupted images fail reliably.
    s = run([tool, '-s', str(rootimg)], check=False)
    if s.returncode != 0 and 'Squashfs' not in (s.stdout + s.stderr):
        fail('invalid squashfs image: ' + str(rootimg))
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    p = run([tool, '-d', str(dest), '-no-progress', '-no-xattrs', str(rootimg)], check=False)
    out = p.stdout + p.stderr
    if p.returncode not in (0, 2) or 'FATAL' in out or 'filesystem corruption' in out.lower():
        fail('unsquashfs failed rc=%d for %s: %s' % (p.returncode, rootimg, out[-1500:]))
    if not dest.is_dir() or not (dest / 'etc').is_dir():
        fail('unsquashfs produced incomplete rootfs: ' + str(rootimg))
    return dest

def parse_fit(image, tree):
    dump = find_tool(tree, 'dumpimage')
    p = run([dump, '-l', str(image)])
    text = p.stdout
    images = []
    for m in re.finditer(r' Image (\d+) \(([^)]+)\)(.*?)(?=\n Image \d+ \(|\n Default Configuration:|\n Configuration \d+ \(|\Z)', text, re.S):
        images.append((int(m.group(1)), m.group(2), m.group(3)))
    if not images:
        fail('no FIT images parsed from ' + str(image))
    root_idx = None
    kernel_ver = None
    profile_seen = None
    for idx, name, block in images:
        if 'Filesystem Image' in block or name.startswith('rootfs'):
            if root_idx is not None:
                fail('multiple rootfs images in FIT ' + str(image))
            root_idx = idx
        if 'Kernel Image' in block or name.startswith('kernel'):
            m = re.search(r'Linux-([0-9]+(?:\.[0-9]+)+)', block)
            if m:
                kernel_ver = m.group(1)
    for m in re.finditer(r'Description:\s+OpenWrt\s+(\S+)', text):
        profile_seen = m.group(1)
        break
    if root_idx is None:
        fail('FIT rootfs image not found in ' + str(image))
    if not kernel_ver:
        fail('FIT kernel version not found in ' + str(image))
    return dump, text, root_idx, kernel_ver, profile_seen

def extract_fit(image, work, tree):
    dump, text, root_idx, kernel_ver, profile_seen = parse_fit(image, tree)
    out = work / 'rootfs.sqsh'
    run([dump, '-T', 'flat_dt', '-p', str(root_idx), '-o', str(out), str(image)], timeout=120)
    if not out.is_file() or out.stat().st_size < 4096:
        fail('FIT rootfs extraction produced no data: ' + str(image))
    with open(out, 'rb') as f:
        if f.read(4) != b'hsqs':
            fail('extracted FIT rootfs is not squashfs: ' + str(image))
    return out, kernel_ver, profile_seen, text

def extract_tar(image, work, expected_profile, tree):
    with tarfile.open(image, 'r:*') as tf:
        names = tf.getnames()
        tops = sorted(set(n.split('/')[0] for n in names if n))
        expected_top = 'sysupgrade-' + expected_profile
        if expected_top not in tops:
            fail('tar image top dir %s does not match profile %s' % (tops, expected_profile))
        if len(tops) != 1:
            fail('tar image has unexpected top-level entries: %s' % tops)
        def get(name):
            m = tf.getmember(expected_top + '/' + name)
            if not m.isfile():
                fail('tar member not a regular file: ' + name)
            src = tf.extractfile(m)
            if src is None:
                fail('cannot read tar member: ' + name)
            return src.read()
        control = get('CONTROL').decode('utf-8', 'replace')
        m = re.search(r'^BOARD=(\S+)$', control, re.M)
        if not m or m.group(1) != expected_profile:
            fail('tar CONTROL BOARD mismatch for %s: %r' % (expected_profile, control[:200]))
        kernel = get('kernel')
        rootdata = get('root')
    kpath = work / 'kernel.fit'
    kpath.write_bytes(kernel)
    kver = None
    if kernel[:4] == b'\xd0\x0d\xfe\xed':
        dump = find_tool(tree, 'dumpimage')
        p = run([dump, '-l', str(kpath)], check=False)
        if p.returncode == 0:
            m = re.search(r'Linux-([0-9]+(?:\.[0-9]+)+)', p.stdout)
            if m:
                kver = m.group(1)
    if not kver:
        fail('tar kernel has no FIT kernel version: ' + str(image))
    if rootdata[:4] != b'hsqs':
        fail('tar root is not squashfs: ' + str(image))
    sqsh = work / 'rootfs.sqsh'
    sqsh.write_bytes(rootdata)
    return sqsh, kver, expected_profile

def find_one_module(root):
    mods = sorted(root.glob('lib/modules/*/mt_wifi.ko'))
    if len(mods) != 1:
        fail('expected exactly one lib/modules/*/mt_wifi.ko, found %d in %s' % (len(mods), root))
    return mods[0]

def verify_rootfs(root, tree, kernel_ver):
    staging = list((tree / 'build_dir').glob('target-aarch64_cortex-a53_musl/root-mediatek'))
    if len(staging) != 1 or not staging[0].is_dir():
        fail('staging root-mediatek not found')
    staging = staging[0]
    smod = find_one_module(staging)
    rmod = find_one_module(root)
    if rmod.parent.name != kernel_ver:
        fail('rootfs module kernel ABI %s != image kernel %s' % (rmod.parent.name, kernel_ver))
    if smod.parent.name != kernel_ver:
        fail('staging module kernel ABI %s != image kernel %s' % (smod.parent.name, kernel_ver))
    smod_hash = sha256_file(smod)
    rmod_hash = sha256_file(rmod)
    if smod_hash != rmod_hash:
        fail('final image mt_wifi.ko mismatch: image=%s staging=%s' % (rmod_hash, smod_hash))
    fw_hashes = {}
    for fn, expected in FW_HASHES.items():
        rp = root / 'lib/firmware' / fn
        sp = staging / 'lib/firmware' / fn
        if not rp.is_file():
            fail('missing firmware in final rootfs: ' + fn)
        if not sp.is_file():
            fail('missing firmware in staging rootfs: ' + fn)
        rh = sha256_file(rp)
        sh = sha256_file(sp)
        if rh != expected or sh != expected:
            fail('firmware hash mismatch %s: image=%s staging=%s expected=%s' % (fn, rh, sh, expected))
        fw_hashes[fn] = rh
    # Rootfs build metadata must match the tree files staged into the image.
    tr = tree / 'files/etc/wrt_release'
    rr = root / 'etc/wrt_release'
    if tr.is_file():
        if not rr.is_file():
            fail('final rootfs missing etc/wrt_release')
        if tr.read_bytes() != rr.read_bytes():
            fail('final rootfs etc/wrt_release differs from tree files/etc/wrt_release')
    return smod_hash, rmod_hash, fw_hashes

def verify_image(image, tree, expected_profile, kernel_ver, node, work):
    path = Path(image)
    data = path.read_bytes()[:4096]
    if data[:4] == b'\xd0\x0d\xfe\xed':
        kind = 'fit'
        root_sqsh, kver, profile_seen, fittext = extract_fit(path, work, tree)
        if profile_seen != expected_profile and ('OpenWrt ' + expected_profile) not in fittext:
            fail('FIT profile mismatch: expected %s got %s' % (expected_profile, profile_seen))
        kernel_ver = kver
    elif len(data) > 262 and data[257:262] == b'ustar':
        kind = 'tar'
        root_sqsh, kver, _ = extract_tar(path, work, expected_profile, tree)
        kernel_ver = kver
    elif data[:4] == b'hsqs':
        kind = 'squashfs'
        root_sqsh = work / 'rootfs.sqsh'
        shutil.copyfile(path, root_sqsh)
    else:
        fail('unsupported/unextractable image format: ' + str(path))
    root = unsquash_root(root_sqsh, work / 'root', tree)
    smod_hash, rmod_hash, fw_hashes = verify_rootfs(root, tree, kernel_ver)
    return {
        'device_profile': expected_profile,
        'image': path.name,
        'format': kind,
        'kernel_version': kernel_ver,
        'image_sha256': sha256_file(path),
        'module_sha256': rmod_hash,
        'staging_module_sha256': smod_hash,
        'firmware_sha256': fw_hashes,
    }

def verify_tree(tree, report_path=None):
    tree = Path(tree).resolve()
    cfgp = tree / '.config'
    if not cfgp.is_file():
        fail('missing .config')
    cfg = cfgp.read_text(errors='replace')
    profiles = set(re.findall(r'^CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_([^=]+)=y$', cfg, re.M))
    if not profiles:
        fail('no mediatek/filogic device profiles enabled in .config')
    for key, val in [('CONFIG_TARGET_BOARD', 'mediatek'), ('CONFIG_TARGET_SUBTARGET', 'filogic')]:
        if not re.search(r'^%s="%s"$' % (key, val), cfg, re.M):
            fail('%s mismatch' % key)
    bdir = tree / 'bin/targets/mediatek/filogic'
    if not bdir.is_dir():
        fail('missing output directory ' + str(bdir))
    sums_p = bdir / 'sha256sums'
    if not sums_p.is_file():
        fail('missing sha256sums in ' + str(bdir))
    sums = {}
    for line in sums_p.read_text(errors='replace').splitlines():
        m = re.match(r'^([0-9a-f]{64})\s+\*?(.+)$', line.strip())
        if m:
            sums[m.group(2)] = m.group(1)
    candidates = []
    for p in sorted(bdir.iterdir()):
        if not p.is_file():
            continue
        m = IMG_RE.match(p.name)
        if m:
            prof, kind, ext = m.groups()
            if prof not in profiles:
                fail('unexpected/stale image for non-selected profile: ' + p.name)
            if p.name not in sums:
                fail('image absent from sha256sums: ' + p.name)
            actual = sha256_file(p)
            if actual != sums[p.name]:
                fail('image sha256 mismatch vs sha256sums: ' + p.name)
            candidates.append((prof, kind, p, actual))
    images = []
    for prof in sorted(profiles):
        sysup = [c for c in candidates if c[0] == prof and c[1] == 'squashfs-sysupgrade']
        if len(sysup) != 1:
            fail('expected exactly one squashfs-sysupgrade image for %s, found %d' % (prof, len(sysup)))
        prof, kind, path, actual = sysup[0]
        with tempfile.TemporaryDirectory(prefix='verify-9012b-') as td:
            row = verify_image(path, tree, prof, None, None, Path(td))
        row['image_sha256'] = actual
        images.append(row)
        # Report other profile images (e.g. initramfs) as sha-verified presences.
        for p2, k2, path2, a2 in candidates:
            if p2 == prof and k2 != 'squashfs-sysupgrade':
                row['other_images'] = row.get('other_images', []) + [path2.name]
    git_commit = None
    try:
        p = subprocess.run(['git', '-C', str(tree), 'rev-parse', 'HEAD'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=15)
        if p.returncode == 0:
            git_commit = p.stdout.strip()
    except Exception:
        pass
    relp = tree / 'files/etc/wrt_release'
    build_stamp = None
    if relp.is_file():
        m = re.search(r"^BUILD_STAMP='([^']+)'", relp.read_text(errors='replace'), re.M)
        if m:
            build_stamp = m.group(1)
    report = {
        'verification_status': 'PASS',
        'target': 'mediatek',
        'subtarget': 'filogic',
        'git_commit': git_commit,
        'build_stamp': build_stamp,
        'config_sha256': sha256_file(cfgp),
        'images': images,
    }
    if report_path:
        rp = Path(report_path)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    else:
        rp = bdir / 'mt7981-image-verification.json'
        rp.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    print('PASS: 9012b final image verification (%d profiles)' % len(images), file=sys.stderr)
    return report

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tree', type=Path, help='OpenWrt tree after build')
    ap.add_argument('--report', type=Path, default=None)
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()
    try:
        verify_tree(args.tree, args.report)
    except VerifyError as e:
        print('FAIL: 9012b final image verification: ' + str(e), file=sys.stderr)
        sys.exit(1)

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Negative/positive self-test for verify-mt7981-image.py (9012b)."""
import argparse, hashlib, os, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path

FW = ['WIFI_RAM_CODE_MT7981.bin', '7981_WACPU_RAM_CODE_release.bin', 'mt7981_patch_e1_hdr.bin']
PROFILE = 'xiaomi_mi-router-wr30u-stock'
KVER = '6.12.122'

def require(ok, msg):
    if not ok:
        raise SystemExit('FAIL: ' + msg)

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def find_tool(real_tree, names):
    for root in [real_tree / 'staging_dir/host/bin']:
        for n in names:
            p = root / n
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
    for n in names:
        w = shutil.which(n)
        if w:
            return w
    raise SystemExit('FAIL: missing host tool: ' + '/'.join(names))

def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    if p.returncode != 0:
        raise SystemExit('FAIL: tool rc=%d: %s\n%s\n%s' % (p.returncode, ' '.join(map(str, cmd)), p.stdout, p.stderr))
    return p

def write_tar_image(path, top_profile, kernel_bytes, root_bytes):
    with tarfile.open(path, 'w') as tf:
        def add(name, data):
            import io
            ti = tarfile.TarInfo(name)
            ti.size = len(data); ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(data))
        add('sysupgrade-%s/CONTROL' % top_profile, ('BOARD=%s\n' % top_profile).encode())
        add('sysupgrade-%s/kernel' % top_profile, kernel_bytes)
        add('sysupgrade-%s/root' % top_profile, root_bytes)

def update_sums(bin_dir):
    lines = []
    for p in sorted(Path(bin_dir).iterdir()):
        if p.is_file() and p.name != 'sha256sums':
            lines.append('%s *%s' % (sha(p), p.name))
    (Path(bin_dir) / 'sha256sums').write_text('\n'.join(lines) + '\n')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('verifier')
    ap.add_argument('real_tree', type=Path)
    args = ap.parse_args()
    verifier = Path(args.verifier).resolve()
    real_tree = args.real_tree.resolve()
    mksq = find_tool(real_tree, ['mksquashfs', 'mksquashfs4'])
    mkim = find_tool(real_tree, ['mkimage'])
    fw_src = real_tree / 'build_dir/target-aarch64_cortex-a53_musl/root-mediatek/lib/firmware'
    for f in FW:
        require((fw_src / f).is_file(), 'real staging firmware missing: ' + f)
    rel = real_tree / 'files/etc/wrt_release'
    require(rel.is_file(), 'real files/etc/wrt_release missing')
    with tempfile.TemporaryDirectory(prefix='selftest-9012b-') as td:
        t = Path(td)
        # minimal FIT kernel accepted by dumpimage -l
        (t / 'kernel.bin').write_bytes(b'KERNEL-FIXTURE')
        (t / 'kernel.its').write_text('''/dts-v1/;
/ {
    description = "ARM64 OpenWrt FIT";
    images {
        kernel-1 {
            description = "ARM64 OpenWrt Linux-%s";
            data = /incbin/("kernel.bin");
            type = "kernel";
            arch = "arm64";
            os = "linux";
            compression = "none";
            load = <0x48000000>;
            entry = <0x48000000>;
        };
    };
    configurations {
        default = "config-1";
        config-1 {
            description = "OpenWrt %s";
            kernel = "kernel-1";
        };
    };
};
''' % (KVER, PROFILE))
        run([mkim, '-f', 'kernel.its', 'kernel.fit'], cwd=t)
        kernel_bytes = (t / 'kernel.fit').read_bytes()
        template_root = t / 'template_root'
        (template_root / 'etc').mkdir(parents=True)
        (template_root / 'lib/modules' / KVER).mkdir(parents=True)
        (template_root / 'lib/firmware').mkdir(parents=True)
        shutil.copyfile(rel, template_root / 'etc/wrt_release')
        (template_root / 'lib/modules' / KVER / 'mt_wifi.ko').write_bytes(b'NEW-MODULE-FIXTURE')
        for f in FW:
            shutil.copyfile(fw_src / f, template_root / 'lib/firmware' / f)

        def make_tree(name, root_mut=None, top_profile=None, image_profile=None, extra_stale=False,
                      corrupt_image=False, bad_sha=False):
            base = t / name
            (base / 'files/etc').mkdir(parents=True)
            shutil.copyfile(rel, base / 'files/etc/wrt_release')
            (base / '.config').write_text('CONFIG_TARGET_BOARD="mediatek"\nCONFIG_TARGET_SUBTARGET="filogic"\nCONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_%s=y\n' % PROFILE)
            st = base / 'build_dir/target-aarch64_cortex-a53_musl/root-mediatek'
            (st / 'lib/modules' / KVER).mkdir(parents=True)
            (st / 'lib/firmware').mkdir(parents=True)
            (st / 'lib/modules' / KVER / 'mt_wifi.ko').write_bytes(b'NEW-MODULE-FIXTURE')
            for f in FW:
                shutil.copyfile(fw_src / f, st / 'lib/firmware' / f)
            root = base / 'rootfs_src'
            shutil.copytree(template_root, root)
            if root_mut:
                root_mut(root)
            sqsh = base / 'root.sqsh'
            run([mksq, str(root), str(sqsh), '-noappend', '-no-progress', '-comp', 'gzip'])
            bdir = base / 'bin/targets/mediatek/filogic'
            bdir.mkdir(parents=True)
            img_prof = image_profile or PROFILE
            img = bdir / ('immortalwrt-mediatek-filogic-%s-squashfs-sysupgrade.bin' % img_prof)
            if corrupt_image:
                img.write_bytes(b'NOT-A-VALID-FIT-TAR-OR-SQUASHFS')
            else:
                write_tar_image(img, top_profile or PROFILE, kernel_bytes, sqsh.read_bytes())
            if extra_stale:
                stale = bdir / 'immortalwrt-mediatek-filogic-cmcc_rax3000me-256m-squashfs-sysupgrade.itb'
                stale.write_bytes(b'STALE-IMAGE')
            update_sums(bdir)
            if bad_sha:
                sums = (bdir / 'sha256sums').read_text().splitlines()
                sums = [('0' * 64 + ' *' + l.split('*', 1)[1]) if 'squashfs-sysupgrade' in l else l for l in sums]
                (bdir / 'sha256sums').write_text('\n'.join(sums) + '\n')
            return base

        def invoke(tree):
            p = subprocess.run([sys.executable, str(verifier), str(tree)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            return p.returncode, p.stdout, p.stderr

        # Positive
        base = make_tree('positive')
        rc, out, err = invoke(base)
        require(rc == 0, 'positive fixture failed: ' + err[-1000:])
        print('PASS: positive final image fixture', flush=True)

        cases = []
        def check_fail(name, tree, expect):
            rc, out, err = invoke(tree)
            require(rc != 0, name + ' unexpectedly passed')
            require(expect in err, name + ' wrong error: ' + err[-500:])
            print('PASS: negative ' + name, flush=True)

        # 1. old/different module in image; staging stays new (covers both module mismatch criteria)
        def old_mod(r):
            (r / 'lib/modules' / KVER / 'mt_wifi.ko').write_bytes(b'OLD-MODULE-FIXTURE')
        check_fail('old module in final image (staging correct)', make_tree('oldmod', root_mut=old_mod), 'mt_wifi.ko mismatch')

        # 2. missing firmware in final image
        def missing_fw(r):
            (r / 'lib/firmware' / FW[1]).unlink()
        check_fail('missing firmware in final image', make_tree('missingfw', root_mut=missing_fw), 'missing firmware in final rootfs')

        # 3. wrong device profile inside image
        check_fail('wrong device profile', make_tree('wrongprofile', top_profile='cmcc_rax3000me-256m'), 'tar image top dir')

        # 4. image vs sha256sums mismatch
        check_fail('image sha256sums mismatch', make_tree('badsha', bad_sha=True), 'image sha256 mismatch')

        # 5. unextractable final image
        check_fail('unextractable final image', make_tree('corrupt', corrupt_image=True), 'unsupported/unextractable')

        # 6. stale old image mixed into output dir
        check_fail('stale old image in output dir', make_tree('stale', extra_stale=True), 'unexpected/stale image')

        # 7. unselected profile image (wrong profile file)
        check_fail('non-selected profile image', make_tree('otherprof', image_profile='cmcc_rax3000me-256m'), 'unexpected/stale image')

    print('PASS: all 9012b negative/positive self-tests', flush=True)

if __name__ == '__main__':
    main()

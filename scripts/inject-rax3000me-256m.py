#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""为 chasey-dev/immortalwrt-mt798x-rebase 的 25.12 分支增加 RAX3000Me 256MiB NAND profile。

适用于硬件魔改 256MiB NAND 的 RAX3000Me（默认 DTS 只有 128MiB 布局）。

用法（在 make defconfig 之前，在源码树中运行）：
    python3 ../scripts/inject-rax3000me-256m.py .

然后启用：
    CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_cmcc_rax3000me-256m=y

依赖同仓库的 437-cmcc_rax3000m-nand-256m.patch（3000M 256MiB 版本生成），
复用它提供的 U-Boot DTS mt7981-cmcc-rax3000m-nand-256m.dts 和 Linux overlay。

注册内容：Linux device profile、U-Boot 变体、U-Boot defconfig/DTS/env。
不执行刷机；切换到 256MiB 布局需要同时更新 U-Boot/FIP 与 bootconf。
"""
import argparse
import re
import sys
from pathlib import Path

DEVICE = "cmcc_rax3000me-256m"
UBOOT = "mt7981_cmcc_rax3000me-nand-256m"
ENV_NAME = "cmcc_rax3000me-256m"
DTS_NAME = "mt7981b-cmcc-rax3000me-256m"
BEGIN = "# BEGIN local RAX3000Me 256MiB NAND v1\n"
END = "# END local RAX3000Me 256MiB NAND v1\n"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replace_one(text, old, new, label):
    require(text.count(old) == 1, f"{label}: expected exactly one {old!r}")
    return text.replace(old, new, 1)


def get_block(text, name):
    matches = re.findall(rf"^define {re.escape(name)}\n.*?^endef\n", text, re.M | re.S)
    require(len(matches) == 1, f"expected one exact block: {name}")
    return matches[0]


def remove_owned_block(text, label):
    if BEGIN not in text and END not in text:
        return text
    require(text.count(BEGIN) == text.count(END) == 1,
            f"{label}: invalid local injection markers")
    start = text.index(BEGIN)
    finish = text.index(END) + len(END)
    require(finish > start, f"{label}: reversed markers")
    return text[:start] + text[finish:]


def extract_added_file(patch, path):
    header = f"--- /dev/null\n+++ b/{path}\n"
    require(patch.count(header) == 1, f"upstream patch: missing/duplicate {path}")
    tail = patch.split(header, 1)[1]
    lines = tail.splitlines(keepends=True)
    match = re.fullmatch(r"@@ -0,0 \+1,(\d+) @@\n", lines[0])
    require(match is not None, f"upstream patch: unexpected hunk for {path}")
    count = int(match.group(1))
    body = lines[1:count + 1]
    require(len(body) == count and all(line.startswith("+") for line in body),
            f"upstream patch: incomplete new file {path}")
    return "".join(line[1:] for line in body)


def new_file_patch(files):
    chunks = []
    for path, body in files.items():
        require(body.endswith("\n"), f"missing final newline: {path}")
        lines = body.splitlines(keepends=True)
        chunks.append(f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n")
        chunks.extend("+" + line for line in lines)
    return "".join(chunks)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="OpenWrt source directory")
    args = parser.parse_args()
    root = args.source.resolve()

    image_path = root / "target/linux/mediatek/image/filogic.mk"
    uboot_path = root / "package/boot/uboot-mediatek/Makefile"
    patch_dir = root / "package/boot/uboot-mediatek/patches"
    dts_dir = root / "target/linux/mediatek/dts"
    patch474 = (patch_dir / "474-add-cmcc_rax3000me.patch").read_text()
    patch437 = (patch_dir / "437-cmcc_rax3000m-nand-256m.patch").read_text()
    image = image_path.read_text()
    uboot = uboot_path.read_text()

    require("mt7981-cmcc-rax3000m-nand-256m.dts" in patch437,
            "437 patch does not provide the 256MiB U-Boot DTS")
    require((dts_dir / "mt7981b-cmcc-rax3000me-nousb.dtso").is_file(),
            "missing RAX3000Me overlay")
    full_dts_src = Path(__file__).resolve().parent / "data" / f"{DTS_NAME}.dts"
    require(full_dts_src.is_file(), f"missing bundled DTS: {full_dts_src}")
    full_dts = full_dts_src.read_text()
    require("spi_nand" in full_dts and "0xfa80000" in full_dts,
            "bundled DTS does not contain the 256MiB NAND layout")

    clean_image = remove_owned_block(image, "filogic.mk")
    clean_uboot = remove_owned_block(uboot, "U-Boot Makefile")
    require(DEVICE not in clean_image, "device already exists outside this script's block")
    require(UBOOT not in clean_uboot, "U-Boot target already exists outside this script's block")

    profile = f"""define Device/{DEVICE}
  DEVICE_MODEL := RAX3000Me
  DEVICE_VARIANT := 256MiB NAND mod
  DEVICE_DTS := mt7981b-cmcc-rax3000me-256m
  $(call Device/cmcc_rax3000m_common)
  # The common recipe ships the 114MiB nand overlay, which would override the
  # ubi partition back to 0x7200000. The base DTS already carries the 256MiB
  # layout, so only keep the no-usb overlay (it is idempotent) to match the
  # stock U-Boot bootconf.
  DEVICE_DTS_OVERLAY := mt7981b-cmcc-rax3000me-nousb
  SUPPORTED_DEVICES := cmcc,rax3000me
  ARTIFACTS := nand-preloader.bin nand-bl31-uboot.fip
  ARTIFACT/nand-preloader.bin := mt7981-bl2 spim-nand-ddr4
  ARTIFACT/nand-bl31-uboot.fip := mt7981-bl31-uboot cmcc_rax3000me-nand-256m
endef
TARGET_DEVICES += {DEVICE}
"""
    image_out = replace_one(clean_image, "TARGET_DEVICES += cmcc_rax3000me\n",
                            "TARGET_DEVICES += cmcc_rax3000me\n" + BEGIN + profile + END,
                            "device registration")

    old_variant = get_block(clean_uboot, "U-Boot/mt7981_cmcc_rax3000me-nand-ddr4")
    variant = old_variant.replace("mt7981_cmcc_rax3000me-nand-ddr4", UBOOT)
    variant = replace_one(variant, "BUILD_DEVICES:=cmcc_rax3000me\n",
                          f"BUILD_DEVICES:={DEVICE}\n", "U-Boot BUILD_DEVICES")
    variant = replace_one(variant, "NAME:=CMCC RAX3000Me\n",
                          "NAME:=CMCC RAX3000Me (256MiB NAND)\n", "U-Boot name")
    target_list = re.search(r"^UBOOT_TARGETS :=[^\n]*\\\n(?:[^\n]*\\\n)*[^\n]*\n",
                            clean_uboot, re.M)
    require(target_list is not None, "missing UBOOT_TARGETS assignment")
    require("mt7981_cmcc_rax3000me-nand-ddr4" in target_list.group(0),
            "upstream NAND U-Boot registration missing")
    pos = target_list.end()
    uboot_out = (clean_uboot[:pos] + BEGIN + variant + f"UBOOT_TARGETS += {UBOOT}\n"
                 + END + clean_uboot[pos:])

    defconfig = extract_added_file(
        patch474, "configs/mt7981_cmcc_rax3000me-nand-ddr4_defconfig")
    defconfig = defconfig.replace("mt7981-cmcc-rax3000me-nand.dtb",
                                  "mt7981-cmcc-rax3000me-nand-256m.dtb")
    defconfig = defconfig.replace('CONFIG_DEFAULT_DEVICE_TREE="mt7981-cmcc-rax3000me-nand"',
                                  'CONFIG_DEFAULT_DEVICE_TREE="mt7981-cmcc-rax3000me-nand-256m"')
    defconfig = defconfig.replace("mt7981_cmcc_rax3000me-nand-ddr4",
                                  "mt7981_cmcc_rax3000me-nand-256m")
    defconfig = defconfig.replace('CONFIG_ENV_DEFAULT_ENV_TEXT_FILE="defenvs/cmcc_rax3000me-nand-ddr4_env"',
                                  f'CONFIG_ENV_DEFAULT_ENV_TEXT_FILE="defenvs/{ENV_NAME}_env"')
    # bootdelay_process() runs menu_show() *before* cli_process_fdt(), so an
    # autoboot menu would take over before /config/bootcmd is consulted.
    defconfig = replace_one(
        defconfig,
        "CONFIG_AUTOBOOT_MENU_SHOW=y",
        "# CONFIG_AUTOBOOT_MENU_SHOW is not set",
        "CONFIG_AUTOBOOT_MENU_SHOW (off, so /config/bootcmd wins)")

    env = extract_added_file(patch474, "defenvs/cmcc_rax3000me-nand-ddr4_env")
    env = replace_one(env,
                      "bootconf=config-1#mt7981b-cmcc-rax3000m-nand#mt7981b-cmcc-rax3000me-nousb",
                      "bootconf=config-1#mt7981b-cmcc-rax3000me-nousb",
                      "bootconf")
    # Never erase the whole UBI just because an env volume is missing. On this
    # board the existing UBI already holds a working recovery + fit; falling
    # back to `run ubi_format` (ubi detach ; mtd erase ubi) would destroy it.
    env = replace_one(
        env,
        "ubi_create_env=ubi check ubootenv || ubi create ubootenv 0x100000 dynamic "
        "|| run ubi_format ; ubi check ubootenv2 || ubi create ubootenv2 0x100000 "
        "dynamic || run ubi_format",
        "ubi_create_env=ubi check ubootenv || ubi create ubootenv 0x100000 dynamic ; "
        "ubi check ubootenv2 || ubi create ubootenv2 0x100000 dynamic",
        "ubi_create_env (drop ubi_format fallback)")
    env = replace_one(
        env,
        "_init_env=setenv _init_env ; run ubi_create_env ; saveenv ; saveenv",
        "_init_env=setenv _init_env ; echo env-init-skipped",
        "_init_env (migration build: never write env)")
    env = env.replace("immortalwrt-mediatek-filogic-cmcc_rax3000me-",
                      f"immortalwrt-mediatek-filogic-{DEVICE}-")
    env = env.replace("-nand-ddr4-preloader.bin", "-nand-preloader.bin")
    env = env.replace("-nand-ddr4-bl31-uboot.fip", "-nand-bl31-uboot.fip")

    # The reset button is the only entry point that does not depend on the
    # (stale) environment stored in UBI, so make sure U-Boot can actually read
    # it: upstream leaves CONFIG_BUTTON off, and without it `button reset`
    # silently fails.
    for opt in ("CONFIG_BUTTON=y", "CONFIG_BUTTON_GPIO=y", "CONFIG_CMD_BUTTON=y"):
        if opt not in defconfig.splitlines():
            defconfig += opt + "\n"

    boot_dts = """// SPDX-License-Identifier: GPL-2.0-only

/dts-v1/;
#include "mt7981-cmcc-rax3000m-nand-256m.dts"

/ {
\tmodel = "CMCC RAX3000Me (256MiB NAND)";
\tcompatible = "cmcc,rax3000me", "mediatek,mt7981";

\tconfig {
\t\tbootcmd = "setenv autostart no ; if button reset ; then if tftpboot $loadaddr $bootfile ; then if iminfo $loadaddr ; then bootm $loadaddr#config-1#mt7981b-cmcc-rax3000me-nousb ; fi ; fi ; fi ; run bootcmd";
\t};
};

&eth {
\tmediatek,switch = "auto";
};
"""

    boot_patch = new_file_patch({
        f"configs/{UBOOT}_defconfig": defconfig,
        "arch/arm/dts/mt7981-cmcc-rax3000me-nand-256m.dts": boot_dts,
        f"defenvs/{ENV_NAME}_env": env,
    })

    generated = {
        dts_dir / f"{DTS_NAME}.dts": full_dts,
        patch_dir / "475-add-cmcc_rax3000me-256m.patch": boot_patch,
    }
    for path, content in generated.items():
        require(not path.exists() or path.read_text() == content,
                f"existing generated file differs: {path}")

    outputs = {**generated, image_path: image_out, uboot_path: uboot_out}
    for path, content in outputs.items():
        if path.exists() and path.read_text() == content:
            print(f"unchanged: {path.relative_to(root)}")
        else:
            path.write_text(content)
            print(f"written: {path.relative_to(root)}")

    print(f"Registered {DEVICE}; enable CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_{DEVICE}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"ERROR: {exc}")

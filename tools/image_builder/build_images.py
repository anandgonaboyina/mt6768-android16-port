#!/usr/bin/env python3
"""Build Linux 4.14-compatible ext4 images (system.img, product.img) with exact
Android uid/gid/mode and null-terminated security.selinux xattrs via mke2fs + debugfs,
verify with e2fsck -fn, repack out/super_port.img with lpmake, and round-trip verify.
"""
import os
import re
import stat
import subprocess
import sys

WP = "/home/anand/RealmePadPort/Xpad30 v16.3 Port"
SYS_DIR = f"{WP}/build/system"
PROD_DIR = f"{WP}/build/product"
OUT_SYS = f"{WP}/out/system.img"
OUT_PROD = f"{WP}/out/product.img"
OUT_SUPER = f"{WP}/out/super_port.img"
VENDOR_IMG = os.path.realpath(f"{WP}/base_vendor_patched_att58.img")
LPMAKE = os.path.expanduser("~/.local/bin/lpmake")
LPDUMP = os.path.expanduser("~/.local/bin/lpdump")
LPUNPACK = os.path.expanduser("~/.local/bin/lpunpack")

# Exact RMP2102 partition sizes (1 MiB aligned; sum = 5,363,277,824 B <= 5,364,514,816 B safe)
VENDOR_SIZE = os.path.getsize(VENDOR_IMG)
assert VENDOR_SIZE == 449650688, f"unexpected vendor size {VENDOR_SIZE}"
PROD_SIZE = 340 * 1024 * 1024      # 356,515,840 B (-44 MiB shifted to system for GameSpace!)
SYS_SIZE = 4346 * 1024 * 1024      # 4,557,111,296 B (+44 MiB from product)
TOTAL = SYS_SIZE + PROD_SIZE + VENDOR_SIZE
assert TOTAL <= 5364514816, f"total {TOTAL} > safe target 5364514816"

EXT4_OPTS = (
    "ext_attr,dir_index,filetype,extent,sparse_super,large_file,huge_file,"
    "uninit_bg,dir_nlink,extra_isize,^has_journal,^metadata_csum,"
    "^metadata_csum_seed,^orphan_file,^64bit,^resize_inode"
)

def load_file_contexts(paths):
    rules = []
    for p in paths:
        if not os.path.exists(p):
            continue
        for raw in open(p, "r", encoding="utf-8", errors="replace"):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            pat = parts[0]
            ctx = parts[-1]
            ft = parts[1] if len(parts) >= 3 and parts[1].startswith("--") or (len(parts) >= 3 and parts[1] in ("-d", "-f", "-l", "-b", "-c", "-p", "-s")) else None
            if pat.startswith("/"):
                try:
                    rx = re.compile(f"^{pat}$")
                    # Android matches last/most-specific literal match; keep order and scan reversed
                    has_meta = any(c in pat for c in r".*+?[](){}|^$\\")
                    rules.append((has_meta, len(pat), ft, rx, ctx))
                except re.error:
                    pass
    # Prefer exact matches over regex, then longest pattern (later entries win on tie)
    rules.reverse()
    exact = [r for r in rules if not r[0]]
    regex = [r for r in rules if r[0]]
    exact.sort(key=lambda r: r[1], reverse=True)
    regex.sort(key=lambda r: r[1], reverse=True)
    return exact, regex

EXPLICIT_CTX = {
    "/system/bin/netbpfload": "u:object_r:bpfloader_exec:s0",
    "/system/bin/omx_hal_32": "u:object_r:mediacodec_exec:s0",
    "/system/bin/lights_hal_rmp": "u:object_r:hal_light_default_exec:s0",
    "/system/bin/linker": "u:object_r:system_linker_exec:s0",
    "/system/bin/linker64": "u:object_r:system_linker_exec:s0",
    "/system/etc/init/media_omx_sys.rc": "u:object_r:system_file:s0",
    "/system/etc/init/lights_sys.rc": "u:object_r:system_file:s0",
    "/system/etc/init/rmp2102_dt2w.rc": "u:object_r:system_file:s0",
    "/system/etc/bpf_414": "u:object_r:system_file:s0",
    "/system/tr_product": "u:object_r:system_file:s0",
    "/system_ext": "u:object_r:system_file:s0",
    "/tr_product": "u:object_r:system_file:s0",
    "/acct": "u:object_r:cgroup:s0",
    "/system/etc/cgroups.json": "u:object_r:cgroup_desc_file:s0",
    "/system/etc/selinux/plat_sepolicy_genfs_202504.cil": "u:object_r:sepolicy_file:s0",
    "/system/etc/selinux/plat_sepolicy_genfs_202604.cil": "u:object_r:sepolicy_file:s0",
    "/system/system_ext/etc/selinux/system_ext_sepolicy.cil": "u:object_r:sepolicy_file:s0",
    "/system/system_ext/etc/selinux/mapping/30.0.cil": "u:object_r:sepolicy_file:s0",
    "/system/system_ext/etc/selinux/mapping/30.0.compat.cil": "u:object_r:sepolicy_file:s0",
    "/system/system_ext/overlay/RMP2102X30Overlay.apk": "u:object_r:system_file:s0",
    "/system/tr_product/overlay/ZZ_RMP2102SettingsMaintainerOverlay.apk": "u:object_r:system_file:s0",
    "/system/system_ext/overlay/SystemUIOverlay.apk": "u:object_r:system_file:s0",
    "/product/etc/selinux/product_file_contexts": "u:object_r:file_contexts_file:s0",
    "/product/etc/selinux/product_hwservice_contexts": "u:object_r:hwservice_contexts_file:s0",
    "/product/etc/selinux/product_keystore2_key_contexts": "u:object_r:keystore2_key_contexts_file:s0",
    "/product/etc/selinux/product_mac_permissions.xml": "u:object_r:mac_perms_file:s0",
    "/product/etc/selinux/product_property_contexts": "u:object_r:property_contexts_file:s0",
    "/product/etc/selinux/product_seapp_contexts": "u:object_r:seapp_contexts_file:s0",
    "/product/etc/selinux/product_sepolicy.cil": "u:object_r:sepolicy_file:s0",
    "/product/etc/selinux/product_service_contexts": "u:object_r:service_contexts_file:s0",
    "/product/etc/selinux/product_tee_service_contexts": "u:object_r:tee_service_contexts_file:s0",
    "/": "u:object_r:rootfs:s0",
}

def match_ctx(android_path, mode, exact, regex, default_ctx):
    if android_path in EXPLICIT_CTX:
        return EXPLICIT_CTX[android_path]
    if android_path.startswith("/product/etc/selinux/mapping/") and android_path.endswith(".cil"):
        return "u:object_r:sepolicy_file:s0"
    ft_flag = "-d" if stat.S_ISDIR(mode) else ("-l" if stat.S_ISLNK(mode) else "--")
    for _, _, ft, rx, ctx in exact:
        if ft and ft != ft_flag:
            continue
        if rx.match(android_path):
            return ctx
    for _, _, ft, rx, ctx in regex:
        if ft and ft != ft_flag:
            continue
        if rx.match(android_path):
            return ctx
    return default_ctx

def android_owner_mode(android_path, lstat_res):
    m = lstat_res.st_mode
    ftype = stat.S_IFMT(m)
    if stat.S_ISLNK(m):
        return 0, 0, ftype | 0o755
    if android_path == "/system/bin/netbpfload":
        return 0, 0, ftype | 0o750
    if android_path == "/system/bin/run-as":
        return 0, 2000, ftype | 0o750
    if android_path.startswith("/system/bin/") or android_path.startswith("/system/system_ext/bin/") or android_path.startswith("/product/bin/"):
        if stat.S_ISDIR(m):
            return 0, 2000, ftype | 0o755
        if m & 0o111:
            return 0, 2000, ftype | 0o755
        return 0, 2000, ftype | 0o644
    if stat.S_ISDIR(m):
        return 0, 0, ftype | (stat.S_IMODE(m) & 0o777 or 0o755)
    # Regular files: preserve exec bit cleanly
    perm = 0o755 if (m & 0o111) else 0o644
    return 0, 0, ftype | perm

def build_ext4(src_dir, out_img, size_bytes, label, mount_prefix, fc_paths, default_ctx, root_ctx):
    print(f"\n=== Building {out_img} ({size_bytes/1048576:.1f} MiB, label={label}) ===")
    if os.path.exists(out_img):
        os.remove(out_img)
    # Count exact inodes + tiny headroom to minimize inode table overhead
    item_cnt = 0
    for r, ds, fs in os.walk(src_dir, followlinks=False):
        item_cnt += 1 + len(ds) + len(fs)
    inodes = max(256, ((item_cnt + 256) + 63) & ~63)
    print(f"  Items={item_cnt}, allocated inodes={inodes}")

    cmd = [
        "mke2fs", "-t", "ext4", "-b", "4096", "-I", "256", "-m", "0",
        "-N", str(inodes), "-L", label, "-O", EXT4_OPTS,
        "-d", src_dir, out_img, str(size_bytes // 4096)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout)
        print(res.stderr)
        sys.exit(res.returncode)

    exact, regex = load_file_contexts(fc_paths)
    cmds_path = f"/tmp/debugfs_{label.replace('/', '')}.cmds"
    lines = []
    # Root inode
    lines.append(f'sif / mode 040755')
    lines.append(f'sif / uid 0')
    lines.append(f'sif / gid 0')
    lines.append(f'ea_set / security.selinux "{root_ctx}\\000"')

    for root, dirs, files in os.walk(src_dir, followlinks=False):
        rel_root = os.path.relpath(root, src_dir)
        entries = list(dirs) + list(files)
        for name in entries:
            full = os.path.join(root, name)
            rel = name if rel_root == "." else f"{rel_root}/{name}"
            ext4_path = f"/{rel}"
            android_path = f"{mount_prefix}{ext4_path}" if mount_prefix else ext4_path
            st = os.lstat(full)
            uid, gid, mode = android_owner_mode(android_path, st)
            ctx = match_ctx(android_path, st.st_mode, exact, regex, default_ctx)
            # Quote path safely for debugfs (no quotes expected in Android paths)
            q = f'"{ext4_path}"'
            lines.append(f"sif {q} uid {uid}")
            lines.append(f"sif {q} gid {gid}")
            lines.append(f"sif {q} mode 0{oct(mode)[2:]}")
            lines.append(f'ea_set {q} security.selinux "{ctx}\\000"')

    open(cmds_path, "w").write("\n".join(lines) + "\n")
    print(f"  Applying {len(lines)} debugfs metadata/SELinux commands...")
    dres = subprocess.run(["debugfs", "-w", "-f", cmds_path, out_img], capture_output=True, text=True)
    if dres.returncode != 0:
        print("debugfs stderr:", dres.stderr[-1500:])
        sys.exit(dres.returncode)
    os.remove(cmds_path)

    # Check free blocks + e2fsck -fn
    eres = subprocess.run(["e2fsck", "-fn", out_img], capture_output=True, text=True)
    print(eres.stdout.strip())
    if eres.returncode != 0:
        print(eres.stderr)
        sys.exit(eres.returncode)
    print(f"  {label} e2fsck -fn rc=0!")

os.makedirs(f"{WP}/out", exist_ok=True)
fc_sys = [
    f"{SYS_DIR}/system/etc/selinux/plat_file_contexts",
    f"{SYS_DIR}/system/system_ext/etc/selinux/system_ext_file_contexts",
]
fc_prod = [
    f"{PROD_DIR}/etc/selinux/product_file_contexts",
    f"{SYS_DIR}/system/etc/selinux/plat_file_contexts",
]

build_ext4(SYS_DIR, OUT_SYS, SYS_SIZE, "/", "", fc_sys, "u:object_r:system_file:s0", "u:object_r:rootfs:s0")
build_ext4(PROD_DIR, OUT_PROD, PROD_SIZE, "product", "/product", fc_prod, "u:object_r:system_file:s0", "u:object_r:system_file:s0")

print(f"\n=== Repacking {OUT_SUPER} (total logical={TOTAL:,} B) ===")
if os.path.exists(OUT_SUPER):
    os.remove(OUT_SUPER)
lp_cmd = [
    LPMAKE,
    "--metadata-size", "65536",
    "--metadata-slots", "2",
    "--device", "super:5368709120",
    "--group", "main:5366611968",
    "--partition", f"system:readonly:{SYS_SIZE}:main",
    "--image", f"system={OUT_SYS}",
    "--partition", f"product:readonly:{PROD_SIZE}:main",
    "--image", f"product={OUT_PROD}",
    "--partition", f"vendor:readonly:{VENDOR_SIZE}:main",
    "--image", f"vendor={VENDOR_IMG}",
    "--sparse",
    "--output", OUT_SUPER,
]
res = subprocess.run(lp_cmd, capture_output=True, text=True)
if res.returncode != 0:
    print(res.stdout)
    print(res.stderr)
    sys.exit(res.returncode)
print(f"  lpmake OK! size={os.path.getsize(OUT_SUPER):,} B ({os.path.getsize(OUT_SUPER)/1048576:.1f} MiB)")

# Round-trip verify inside $WP/logs/_rt_tmp/ (never /tmp tmpfs!)
print("\n=== Round-Trip Verifying out/super_port.img ===")
rt_root = f"{WP}/logs/_rt_tmp"
rt_raw = f"{rt_root}/rt_raw.img"
rt_dir = f"{rt_root}/unpacked"
subprocess.run(["rm", "-rf", rt_root], check=True)
os.makedirs(rt_dir)
subprocess.run(["simg2img", OUT_SUPER, rt_raw], check=True)
print(subprocess.check_output([LPDUMP, rt_raw], text=True)[:900])
subprocess.run([LPUNPACK, rt_raw, rt_dir], check=True, stdout=subprocess.DEVNULL)
for p in ("system", "product", "vendor"):
    er = subprocess.run(["e2fsck", "-fn", f"{rt_dir}/{p}.img"], capture_output=True, text=True)
    print(f"  RT_{p.upper()}_E2FSCK_RC={er.returncode} | {er.stdout.strip().splitlines()[-1]}")
    assert er.returncode == 0
subprocess.run(["rm", "-rf", rt_root], check=True)
sha = subprocess.check_output(["sha256sum", OUT_SUPER], text=True).strip()
open(OUT_SUPER + ".sha256", "w").write(sha + "\n")
print(f"\nALL_ROUNDTRIP_VERIFIED=OK\n{sha}")

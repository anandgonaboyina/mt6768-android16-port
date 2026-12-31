# Technical Architecture — Android 16 on MT6768 (Linux `4.14.186`)

This document summarizes the low-level engineering decisions used to boot **Android 16 (SDK 36)** system images from two 64-bit-only donor ROMs (`XOS 16.3` / `HiOS 16.3`) on the **Realme Pad (`RMP2102` LTE / `RMP2103` Wi-Fi)** with its stock **Android 11 (SDK 30) vendor** and **non-GKI Linux `4.14.186` kernel**.

---

## 1. Partition Layout & Space Budgeting

Stock `fstab.mt6768` mounts **only three** dynamic logical partitions inside the `5,368,709,120` B (`5.0 GiB`) `super` partition (`main` group max: `5,366,611,968` B):
- `system` (`ext4`, ~`4.0 GiB`) — hosts merged `system`, `system_ext`, `tr_product`, and tiny `tr_*` metadata partitions to avoid modifying `boot.img` ramdisk.
- `product` (`ext4`, ~`600 MiB`) — UI, themes, AI components, and core Google apps.
- `vendor` (`ext4`, untouched stock `428.82 MiB` LTE / `412 MiB` Wi-Fi) — preserves full modem, Wi-Fi, camera, audio, display, and sensor compatibility.

Because donor images are compressed `EROFS`, unpacking them to Linux `4.14`-compatible `ext4` initially exceeded the `5.0 GiB` limit by **~1.0 GiB+**. Targeted debloating of hardware-absent/factory packages (NFC, fingerprint, pKVM `com.android.virt.apex`, unused VNDK versions) brought both ports cleanly inside the hard budget while keeping core AI, UI, and Play Store baked into `/system`.

---

## 2. Bridging 64-bit-Only System to 32-bit Vendor HALs

The Realme Pad stock vendor ships **6 critical 32-bit-only HAL binaries** (`audio.service.mediatek`, `cas@1.2`, `drm@1.3.widevine`, `media.omx@1.0`, `mtkcodecservice@1.1`, `vtservice_hidl`) plus `131 MiB` of 32-bit `vendor/lib/`.

Rather than copying the entire `95 MiB` Android 11 `system/lib/`:
- Ran recursive `readelf -d` dependency resolution across all 103 32-bit vendor ELF binaries.
- Injected **only the 9 missing shared libraries (`0.34 MiB`)**, the 32-bit `linker` (`1.05 MiB`), bionic (`libc`, `libdl`, `libdl_android`, `libm` — `0.98 MiB`), and `com.android.vndk.v30.apex` (`109 MiB`).
- Added a dedicated `/system/bin/omx_hal_32` wrapper and `media_omx_sys.rc` init service so `IOmx/default` and `IOmxStore/default` run cleanly on Android 16.

---

## 3. Linux `4.14` `ext4` Image Synthesis (Replacing `e2fsdroid`)

Stock Linux `4.14.186` does not mount `EROFS` or modern `ext4` features such as `metadata_csum` or `orphan_file`. Built [`tools/image_builder/build_images.py`](../tools/image_builder/build_images.py) using:
- `mke2fs` with exact flags:
  `ext_attr,dir_index,filetype,extent,sparse_super,large_file,huge_file,uninit_bg,dir_nlink,extra_isize,^has_journal,^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit,^resize_inode` (`-I 256 -b 4096 -m 0`)
- `debugfs -w -f` (`sif` + `ea_set`) to restore exact Android `uid`/`gid`/`mode` and `\0`-terminated `security.selinux` extended attributes, verified with `e2fsck -fn rc=0`.

---

## 4. Pure-Python `DEX-039` Bytecode Reindexing & Patching

To patch Android 16 `framework.jar` and `services.jar` reproducibly without heavy decompilation toolchains:
- Built [`tools/dex_patching/kaorios_dex_patch.py`](../tools/dex_patching/kaorios_dex_patch.py) to parse and rewrite `DEX-039` binaries cleanly:
  - Maintains canonical sort order across `string_ids`, `type_ids`, `proto_ids`, `field_ids`, and `method_ids`.
  - Sorts `annotation_set_item` entries by `type_idx` (required by ART verifier).
  - Preserves `HIDDENAPI` class-data restriction metadata.
  - Remaps `encoded_catch_handler` offsets (`try_item.handler_off`) when ULEB128 encoding widths grow.
  - Aligns all `ZIP_STORED` `.dex` entries on 4-byte boundaries (`offset % 4 == 0`) for mmap loading.
  - Validated on host with `dex2oat64` and `secilc` (`plat_sepolicy.cil` compiler) before flashing.

---

## 5. Hardware Adaptation & Compatibility Fixes

- **Display Backlight (`lights_hal_rmp`):** Stock vendor lights HAL wrote `0..255` to a `0..4095` sysfs backlight node (`6.2%` max brightness). Embedded the exact stock 256-entry `uint16_t` gamma lookup table inside a patched `/system/bin/lights_hal_rmp` wrapper.
- **Wake Latency (`libcomposer_ext.so`):** Patched `ClientImpl::Init` and `ClientImplAidl::Init` to return immediately (`-112`), cutting power-button wake delay from **`1,113 ms` → `433 ms`**.
- **eBPF & Networking (`netd` / `libtrankeytask.so`):** Kept full DNS (`resolv_init`) and verified `NetBpfLoad: success.` while disabling incompatible donor-specific BPF hooks.
- **Fast-Charge UI (`patch_services_charge_smart.py`):** Stock MT6768 A11 `healthd` reports `0 mA`/`0 mV` on AC wall chargers. Patched `services.jar` to trigger `18W` fast-charge UI exclusively on `plugged == 1` (AC wall charger), leaving `plugged == 2` (PC USB) as normal charging.
- **Non-GKI Root (`APatch` / `KernelPatch e00`):** Used `APatch` rather than GKI-only `KernelSU` LKM because the kernel is `4.14.186+` (`CONFIG_KALLSYMS=y`, `CONFIG_MODULES=y`, `CONFIG_OVERLAY_FS=y`). Both `RMP2102` and `RMP2103` stock and patched boot images are tracked separately.

---

## 6. SELinux & Runtime Resource Overlays (RRO)

- Every `plat_sepolicy.cil` modification is compiled and checked with host `secilc` (`rc=0`) before packing, respecting Android 16 `neverallow` rules (zero `avc: denied` on boot).
- Built lightweight static RRO APKs (`build_settings_maintainer_rro.py`, `build_autobrightness_rro.py`) and a programmatic standalone Maintainer APK (`build_maintainer_apk.py`) instead of modifying platform-signed OEM APKs where signature checks apply (`INTERACT_ACROSS_USERS_FULL`).

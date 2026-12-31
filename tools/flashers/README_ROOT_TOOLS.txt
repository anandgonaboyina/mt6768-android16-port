====================================================================
  PROJECT REALME PAD — OPTIONAL ROOT & INTEGRITY TOOLS
  Devices: Realme Pad RMP2102 (LTE) / RMP2103 (Wi-Fi)
  Permanent Folder:
    https://sourceforge.net/projects/project-realmepad/files/05_Root_And_Optional_Tools/
  Maintainer: Anand (@gAnandKumar) | https://t.me/project_realme_pad
====================================================================

1. FOLDER CONTENTS
------------------
- RMP2102_LTE/
    boot_stock_RMP2102_LTE.img   Stock non-root boot image (LTE only)
    boot_apatch_RMP2102_LTE.img  APatch-patched boot image (KernelPatch e00)
- RMP2103_WIFI/
    boot_stock_RMP2103_WIFI.img  Stock non-root boot image (Wi-Fi only)
    boot_apatch_RMP2103_WIFI.img APatch-patched boot image (KernelPatch e00)
- APKs/
    APatch_11307.apk             APatch Manager (matches KernelPatch e00)
    KeyAttestation-v2.0.4-Vision.apk  Key attestation checker (VisionR1 fork)
- Modules/
    Zygisk-Next-1.5.2-864-a4a72ce-release.zip

2. SAFETY WARNING — NEVER CROSS-FLASH BOOT IMAGES!
--------------------------------------------------
- RMP2102 (LTE) users: ONLY flash images from `RMP2102_LTE/`.
- RMP2103 (Wi-Fi) users: ONLY flash images from `RMP2103_WIFI/`.
- Flashing the wrong variant's boot/vendor image can break boot or hardware.
- Always keep the matching stock `boot_stock_*.img` handy to unroot anytime:
    fastboot flash boot boot_stock_<YOUR_MODEL>.img

3. WHY APATCH (INSTEAD OF KERNELSU LKM)?
----------------------------------------
Official KernelSU LKM requires a GKI 5.10+ kernel. Realme Pad runs
non-GKI Linux 4.14.186+. APatch (KernelPatch e00) patches the stock
4.14.186 boot.img directly and provides kernel-level root + module support.

4. APATCH SETUP & SECURITY WARNING (IMPORTANT!)
-----------------------------------------------
- The pre-patched `boot_apatch_*.img` uses the default test SuperKey:
      Rmp2102Test1
- SECURITY WARNING: Anyone who knows this test key can gain root on your
  device. For daily use, open APatch Manager -> Patch -> select your own
  matching `boot_stock_*.img` -> set a strong personal SuperKey -> flash
  the newly generated patched boot image!
- Flash command (from Bootloader or fastbootd):
      fastboot flash boot boot_apatch_<YOUR_MODEL>.img
- Tip for Kaorios Toolbox: Because Kaorios is built into /system, open
  APatch -> SuperUser tab -> tap (⋮) -> "Show system apps" to see and
  grant it root access.

5. PLAY INTEGRITY MODULES & CONFLICT NOTE
-----------------------------------------
- `AlwaysStrong` is intentionally NOT bundled in this public package
  because third-party pre-built zips can include private `keybox.xml`
  files. Always download the latest module directly from its official
  GitHub release:
    - AlwaysStrong:       https://github.com/evoker0/AlwaysStrong/releases
    - PlayIntegrityFork:  https://github.com/osm0sis/PlayIntegrityFork/releases
    - Zygisk-Next:        https://github.com/Dr-TSNG/ZygiskNext/releases
    - APatch:             https://github.com/bmax121/APatch/releases
    - KeyAttestation:     https://github.com/VisionR1/KeyAttestation/releases
- Note on Kaorios vs Zygisk modules: If you install Zygisk Next together
  with AlwaysStrong / TrickyStore / PlayIntegrityFork, turn OFF Kaorios
  Toolbox's built-in PIF / Keybox toggles to avoid conflicting hooks.
- Note on RKP: Realme Pad's stock Android 11 vendor does not include a
  KeyMint / IRemotelyProvisionedComponent HAL, so Kaorios's RKP oracle
  check is expected to report null on this hardware.
====================================================================

# Flashing & Root Safety Guide

> **Always download matching ROM/firmware files for your exact hardware variant.**  
> **NEVER cross-flash `RMP2102` (LTE) and `RMP2103` (Wi-Fi) `vendor`, `boot`, or `md1img` images.**

## Available Flasher Scripts (`tools/flashers/`)

- **Windows (LTE):** `flash_RMP2102_LTE.bat`
- **Windows (Wi-Fi):** `flash_RMP2103_WIFI.bat`
- **Linux (Helper):** `flash_all_in_one.sh`
- **Detailed guides:** `FLASH_INSTRUCTIONS.txt` and `README_ROOT_TOOLS.txt`

## Flash Modes (Windows `.bat`)

1. **`[1]` FULL Clean Flash (Mandatory for first-time users):** Flashes matching Stock Android 11 base firmware + permanent TWRP (`fastbootd`) + Android 16 port + clean data format. Works from any stock OTA version with no intermediate stock boot.
2. **`[2]` DIRTY Flash (Updates only):** Flashes `product.img`, `system.img`, and selected `boot` image while keeping `vendor` and `userdata` intact.
3. **`[3]` Port Only Clean:** For devices already on matching Stock A11 base + permanent TWRP.

## Root Option (`APatch` / `KernelPatch e00`)

- **`[N]` Non-Root (default):** Stock `boot.img` — recommended for normal and banking use.
- **`[R]` Rooted:** Flashes model-specific `boot_root.img` (`KernelPatch e00`). Fastboot cannot install APKs, so install `APatch_11307.apk` after boot and **re-patch your stock `boot.img` with a strong personal SuperKey** before daily use.
- **Unroot anytime:** `fastboot flash boot boot_stock_<YOUR_MODEL>.img`

## Partitions Never Touched by Any Script

`preloader`, `nvram`, `nvdata`, `nvcfg`, `proinfo`, `persist`.

## Public Assets & Verification

- HiOS 16, TWRP, Stock Base & Optional Root Tools: https://sourceforge.net/projects/project-realmepad/files/
- Verify downloaded SHA-1 hashes against [`checksums/FINAL_XOS_V2_SHA1SUMS.txt`](../checksums/FINAL_XOS_V2_SHA1SUMS.txt).

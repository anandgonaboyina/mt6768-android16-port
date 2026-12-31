# HiOS 16.3 Port Changelog (Tecno Camon 40 4G `CM5` → Realme Pad)

**Target:** `RMP2102` (LTE / `oppo8786`) & `RMP2103` (Wi-Fi / `oppo8786_wlan`)  
**Donor:** Tecno Camon 40 4G (`CM5`) — `HiOS 16.3.0.155SP15` (Android 16, SDK 36)  
**Base:** Stock Realme Pad Android 11 (Linux `4.14.186`, `VNDK 30`)

---

## Key Milestones

- **Size Budgeting & Extraction:** Unpacked donor `EROFS` images (`5.97 GiB` raw) and debloated factory/unused packages to fit cleanly inside Realme Pad's `5.0 GiB` `super` partition limit with `system`, `product`, and untouched stock `vendor`.
- **First Full Android 16 Boot (Attempt 27):** Achieved `sys.boot_completed=1`, `NetBpfLoad: success.`, working `resolv_init` DNS, and all 32-bit vendor HALs (`audio@6.0`, `drm@1.3 widevine`, `cas@1.2`, `vtservice_hidl`) on Linux `4.14.186`.
- **Storage, FUSE & Media (Attempts 34–36):** Patched `services.jar` HEVC decoder quirk to unlock User 0 storage/FUSE/screenshots/MediaProvider. Added standalone `omx_hal_32` wrapper so Chrome video playback and audio run with zero spam.
- **Display, Wake Latency & Backlight (Attempts 37–42):**
  - Patched `libcomposer_ext.so` (`1,113 ms → 433 ms` wake latency).
  - Fixed frozen brightness ramp in `services.jar` while preserving `1.0x` UI animations.
  - Deployed `lights_hal_rmp` with stock 256-entry `uint16_t` gamma table (`0..4095` full-range backlight).
- **Control Center Blur & UI Polish (Attempts 43–51):**
  - Baked Google Play Store (`Phonesky`) and Google app (`Velvet`) into `/system/system_ext/priv-app/`.
  - Patched `HardwareRenderer.tranStaticBlurEnabled()` to eliminate `EglTextureView` errors and restore real-time frosted glass blur in Light & Dark modes.
  - Enabled DT2W (`rmp2102_dt2w.rc`), Smart Panel, freeform/Thunderback props, and clean `plat_sepolicy.cil` rules (`0` AVCs).
- **Dolby Atmos, Battery Health & All-in-One Release (Attempts 52–59):**
  - Added native Dolby Atmos, battery charging controls, `18W` lockscreen animation, preselected sounds, and custom About Port & Maintainer card.
  - Packaged separate `RMP2102` (LTE) and `RMP2103` (Wi-Fi) All-in-One flashers and published builds to [SourceForge (`project-realmepad`)](https://sourceforge.net/projects/project-realmepad/files/).

# Android 16 (XOS 16.3 & HiOS 16.3) on MediaTek MT6768 — Realme Pad

> **Cross-generation binary ROM porting toolkit, bytecode patchers, HAL shims, Linux 4.14 ext4 image builders, and automated flashing pipelines** bringing **Android 16 (SDK 36)** onto the **Realme Pad (`RMP2102` LTE / `RMP2103` Wi-Fi)** running its **stock Android 11 (SDK 30) vendor and Linux `4.14.186` kernel** — with no vendor kernel/HAL source code.

<p align="left">
  <img alt="Android 16" src="https://img.shields.io/badge/Android-16%20(SDK%2036)-3DDC84?logo=android&logoColor=white" />
  <img alt="Kernel" src="https://img.shields.io/badge/Kernel-Linux%204.14.186%20(Non--GKI)-FCC624?logo=linux&logoColor=black" />
  <img alt="Platform" src="https://img.shields.io/badge/SoC-MediaTek%20MT6768%20%2F%20MT6769-0071C5" />
  <img alt="Python" src="https://img.shields.io/badge/Tooling-Python%203%20%7C%20Bash%20%7C%20Batch-3776AB?logo=python&logoColor=white" />
  <img alt="Live Demo Page" src="https://img.shields.io/badge/Live%20Demo-Watch%20Videos-ff6b35?logo=githubpages&logoColor=white" />
  <img alt="License" src="https://img.shields.io/badge/License-MIT%20(Scripts%20%26%20Docs)-blue" />
</p>

<p align="center">
  <a href="https://anandgonaboyina.github.io/mt6768-android16-port/#boot">
    <img src="media/videos/xos_boot_preview.gif" alt="Realme Pad booting directly into Infinix XOS 16.3 (Android 16)" width="300" />
  </a>
  <br/>
  <sub><b>Live Boot Preview:</b> Stock Realme bootloader logo → XOS 16.3 animation → Native Tablet Home Screen (Android 16 on Linux 4.14.186)<br/>
  ▶️ <a href="https://anandgonaboyina.github.io/mt6768-android16-port/#boot"><b>Watch Full Boot &amp; Hands-On Video (6.4 MB, muted)</b></a> ·
  <a href="https://anandgonaboyina.github.io/mt6768-android16-port/"><b>Open All Demo Videos</b></a></sub>
</p>

---

Built by **[Gonaboyina Anand Kumar](https://anandgonaboyina.vercel.app/)** (B.Tech **EEE**, NIT Goa) as a deep-dive systems engineering project spanning **Android internals, binary/DEX reverse engineering, Linux kernel constraints, SELinux policy design, and release automation**.

> **Note:** This repository contains **only original engineering scripts, patching tools, flashing automation, documentation, curated UI screenshots, and compressed muted demo clips**. No proprietary firmware images, vendor blobs, APKs, or private keys/keyboxes are redistributed here.

---

## Ported UI Demo Videos *(Streams Directly in Browser)*

All clips are compressed H.264 (`+faststart`) hosted via **[GitHub Pages (`video/mp4`)](https://anandgonaboyina.github.io/mt6768-android16-port/)** so they play directly in your browser without opening GitHub's code viewer:

| Demo Clip | What It Shows | Audio | Size *(was)* | Watch |
|---|---|---|---|---|
| **Behind the Scenes — Live Flashing & Logs** | Standing over laptop flashing partitions → sitting down debugging logs on Realme Pad | 🔊 Music kept | `4.5 MB` *(287 MB)* | [Play Video](https://anandgonaboyina.github.io/mt6768-android16-port/#bts) · [MP4](https://anandgonaboyina.github.io/mt6768-android16-port/media/videos/behind_the_scenes.mp4) |
| **Realme → XOS 16.3 Boot & Hands-On** | Trimmed to last ~3s of Realme logo → X animation → Infinix boot → Home Screen & UI | Muted | `6.4 MB` *(167 MB)* | [Play Video](https://anandgonaboyina.github.io/mt6768-android16-port/#boot) · [MP4](https://anandgonaboyina.github.io/mt6768-android16-port/media/videos/realme_to_xos_boot.mp4) |
| **XOS 16.3 Full UI Walkthrough** | Native 2-pane tablet Settings, AI tools, Game Space, Smart Panel, multitasking | Muted | `4.5 MB` *(80 MB)* | [Play Video](https://anandgonaboyina.github.io/mt6768-android16-port/#xos-demo) · [MP4](https://anandgonaboyina.github.io/mt6768-android16-port/media/videos/xos16_demo.mp4) |
| **HiOS 16.3 Demo 1** | Settings, system menus, Wi-Fi, Android 16 verification | Muted | `710 KB` *(7.9 MB)* | [Play Video](https://anandgonaboyina.github.io/mt6768-android16-port/#hios-demo-1) · [MP4](https://anandgonaboyina.github.io/mt6768-android16-port/media/videos/hios16_demo_1.mp4) |
| **HiOS 16.3 Demo 2** | Home screen, frosted Control Center, floating apps & responsiveness | Muted | `1.2 MB` *(22 MB)* | [Play Video](https://anandgonaboyina.github.io/mt6768-android16-port/#hios-demo-2) · [MP4](https://anandgonaboyina.github.io/mt6768-android16-port/media/videos/hios16_demo_2.mp4) |

<p align="center">
  <a href="https://anandgonaboyina.github.io/mt6768-android16-port/#bts">
    <img src="media/videos/bts_poster.jpg" alt="Behind the scenes flashing XOS 16.3 onto Realme Pad" width="520" />
  </a>
  <br/>
  <sub>▶️ <a href="https://anandgonaboyina.github.io/mt6768-android16-port/#bts"><b>Watch Behind-the-Scenes Flashing &amp; Debugging Reel (4.5 MB, with music)</b></a></sub>
</p>

---

## Project Overview

Two complete Android 16 system ports engineered on the same **MT6768 Android 11 vendor (`VNDK 30`)** foundation:

| Metric | **XOS 16.3 Port** *(Primary — Native Tablet UI)* | **HiOS 16.3 Port** *(First Proof-of-Concept)* |
|---|---|---|
| **Donor Device / ROM** | Infinix XPad 30 (`X1102D`) — `XOS 16.3.0.160SP02` | Tecno Camon 40 4G (`CM5`) — `HiOS 16.3.0.155SP15` |
| **Target Hardware** | Realme Pad `RMP2102` (LTE) & `RMP2103` (Wi-Fi) | Realme Pad `RMP2102` (LTE) & `RMP2103` (Wi-Fi) |
| **Android Gap Bridged** | **Android 11 (SDK 30) → Android 16 (SDK 36)** (+5 major OS generations) | **Android 11 (SDK 30) → Android 16 (SDK 36)** (+5 major OS generations) |
| **Kernel / Vendor Base** | Stock Linux `4.14.186` (`header_version=2`, `ext4`, `VNDK 30`) | Stock Linux `4.14.186` (`header_version=2`, `ext4`, `VNDK 30`) |
| **UI Layout** | Native **2-pane tablet UI**, dock, tablet SystemUI | Phone-UI adapted to tablet (`RRO` overlays + custom patches) |
| **Filesystem Conversion** | Donor `EROFS` → Linux 4.14-compatible `ext4` | Donor `EROFS` → Linux 4.14-compatible `ext4` |
| **Root Option** | Non-root stock `boot.img` or **APatch (`KernelPatch e00`)** | Stock non-root `boot.img` |
| **Distribution** | Private guided install (docs & flashers public) | Public on [SourceForge](https://sourceforge.net/projects/project-realmepad/files/) |

---

## System Architecture

```mermaid
flowchart TB
    subgraph Donor["Donor Android 16 ROM (EROFS, 64-bit Only)"]
        D_SYS["system + system_ext + tr_product"]
        D_PROD["product (UI, AI, GMS)"]
    end

    subgraph Pipeline["Custom Porting Pipeline (tools/)"]
        P1["EROFS Unpack & Size Budgeting\n(Fit within 5.0 GiB LP super limit)"]
        P2["Pure-Python DEX-039 Patcher\n(kaorios_dex_patch.py / services.jar)"]
        P3["Minimal 32-bit Vendor Runtime\n(0.34 MiB libs + linker + VNDK v30)"]
        P4["Linux 4.14 ext4 Builder\n(mke2fs + debugfs SELinux xattrs)"]
        P5["SELinux CIL Policy & RRO Builder\n(secilc-verified, 0 AVCs)"]
    end

    subgraph Base["Stock Realme Pad Base (MT6768, Linux 4.14.186)"]
        B_VEND["Stock A11 vendor.img (ext4, VNDK 30)\nRMP2102 LTE / RMP2103 Wi-Fi"]
        B_BOOT["Stock boot.img OR APatch KernelPatch e00"]
        B_REC["Permanent TWRP + Fixed fastbootd"]
    end

    D_SYS --> P1
    D_PROD --> P1
    P1 --> P2 --> P3 --> P4 --> P5
    P5 --> OUT["Flashable Dynamic Super Images\nsystem.img + product.img + vendor.img"]
    B_VEND --> OUT
    B_BOOT --> OUT
    B_REC --> OUT
```

---

## Key Engineering Challenges Solved

| # | Hard Problem | Root Cause | Solution Implemented |
|---|---|---|---|
| **1** | **64-bit-only Android 16 on 32-bit Vendor HALs** | Donor dropped all `32-bit` libs/`linker`; stock MT6768 vendor requires 6 critical 32-bit HALs (`audio`, `widevine DRM`, `cas`, `omx`, `mtkcodec`, `vtservice_hidl`). | Used `readelf` recursive dependency analysis to inject only **9 required 32-bit libs (`0.34 MiB`)** + 32-bit `linker` + bionic + `VNDK v30` instead of a 95 MiB bulk copy. |
| **2** | **Donor `EROFS` vs Linux `4.14.186` Kernel** | Stock Realme Pad kernel predates `EROFS` and modern `ext4` flags (`metadata_csum`, `orphan_file`). Host lacked `e2fsdroid`. | Built [`tools/image_builder/build_images.py`](tools/image_builder/build_images.py) using `mke2fs` (exact 4.14 feature flags) + `debugfs` to preserve Android `uid`/`gid`/`mode` and `\0`-terminated `security.selinux` xattrs. |
| **3** | **Programmatic `DEX-039` Bytecode Reindexing** | Modifying Android 16 `framework.jar` & `services.jar` without breaking ART verification, `HIDDENAPI` tables, or 4-byte `ZIP_STORED` alignment. | Authored [`tools/dex_patching/kaorios_dex_patch.py`](tools/dex_patching/kaorios_dex_patch.py) — a pure-Python DEX reindexer/verifier handling sorted ID tables, `annotation_set_item` ordering, `try_item` ULEB128 handler-offset remapping, and `dex2oat64` verification. |
| **4** | **Stock Backlight Stuck at 6.2% Brightness** | Stock vendor `lights-service` wrote `0..255` while hardware `max_brightness` is **`4095`**. | Patched & wrapped `lights_hal_rmp` in `/system`, embedding the exact stock 256-entry `uint16_t` gamma table for smooth `0..4095` brightness. |
| **5** | **Power-Button Wake Delay (`1,113 ms → 433 ms`)** | Missing `libcomposer_ext.so` vendor extension stalled HWC init. | Patched `ClientImpl::Init` and `ClientImplAidl::Init` return paths to fail fast (`0 ms`). |
| **6** | **Broken Screen Recorder, FUSE & Video Playback** | Legacy `OMX` service missing from A16 `/system`, `HEVC` encoder quirk in `services.jar`, and Android 16 `tranStaticBlurEnabled()` `EglTextureView` failures. | Deployed standalone 32-bit `omx_hal_32` wrapper, targeted Dalvik patches for FUSE/MediaProvider and real-time frosted glass blur (Light & Dark). |
| **7** | **Wall-Charger Fast-Charge Detection (`18W`)** | Stock MT6768 A11 `healthd` reports `0 mA` / `0 mV` on AC wall chargers (`plugged == 1`). | Patched `services.jar` via [`tools/dex_patching/patch_services_charge_smart.py`](tools/dex_patching/patch_services_charge_smart.py) to trigger `18W` UI signaling strictly on AC wall chargers while showing normal charging on PC USB (`plugged == 2`). |
| **8** | **Non-GKI Root (`Linux 4.14.186+`)** | Official `KernelSU` LKM targets GKI `5.10+` kernels only. | Integrated optional **`APatch` (`KernelPatch e00`)** boot-image patching for both `RMP2102` and `RMP2103` with separate stock vs rooted boot images. |
| **9** | **Safe End-User Flashing & Dirty Updates** | Naive flashing caused `Not enough space to resize partition` or cross-variant brick risk (`LTE` vs `Wi-Fi`). | Built interactive Windows `.bat` & Linux `.sh` flashers in [`tools/flashers/`](tools/flashers/) supporting Full Clean (All-in-One from any OTA), Dirty Flash (keeps data), and Root toggle — with strict `nvram`/`nvdata`/`proinfo`/`persist` protection and `oppo8786_wlan` variant guards. |

---

## Screenshots

### XOS 16.3 — Native Tablet UI (`Infinix XPad 30 X1102D` → Realme Pad)
*(Serial number redacted in `My Tablet` screenshot.)*

<table>
  <tr>
    <td align="center" width="33%"><img src="media/xos16/xos_my_tablet.jpg" alt="XOS 16.3 My Tablet" /><br/><sub><b>2-Pane Tablet Settings (Android 16)</b></sub></td>
    <td align="center" width="33%"><img src="media/xos16/xos_about_port.jpg" alt="About Port and Maintainer" /><br/><sub><b>Custom About Port &amp; Maintainer APK</b></sub></td>
    <td align="center" width="33%"><img src="media/xos16/xos_wallpapers.jpg" alt="Wallpapers and Personalization" /><br/><sub><b>Wallpapers &amp; Personalization</b></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="media/xos16/xos_infinix_ai.jpg" alt="Infinix AI Suite" /><br/><sub><b>Infinix AI Suite</b></sub></td>
    <td align="center"><img src="media/xos16/xos_ai_call_assistant.jpg" alt="AI Call Assistant" /><br/><sub><b>AI Call Assistant</b></sub></td>
    <td align="center"><img src="media/xos16/xos_smart_panel.jpg" alt="Smart Panel" /><br/><sub><b>Smart Panel &amp; Social Assistant</b></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="media/xos16/xos_floating_window.jpg" alt="Floating Window + Play Store" /><br/><sub><b>Floating Window &amp; Baked Play Store</b></sub></td>
    <td align="center"><img src="media/xos16/xos_game_mode.jpg" alt="Game Space" /><br/><sub><b>Game Space &amp; Voice Changer</b></sub></td>
    <td align="center"><img src="media/xos16/xos_battery.jpg" alt="Battery and Power Saving" /><br/><sub><b>Battery &amp; Charging Controls</b></sub></td>
  </tr>
</table>

### HiOS 16.3 (`Tecno Camon 40 4G CM5` → Realme Pad)
*(Serial number redacted in `My Phone` screenshot.)*

<table>
  <tr>
    <td align="center" width="33%"><img src="media/hios16/hios_home.jpg" alt="HiOS 16 Home Screen" /><br/><sub><b>Home Screen</b></sub></td>
    <td align="center" width="33%"><img src="media/hios16/hios_control_center.jpg" alt="HiOS 16 Control Center" /><br/><sub><b>Frosted Glass Control Center</b></sub></td>
    <td align="center" width="33%"><img src="media/hios16/hios_floating_windows.jpg" alt="HiOS 16 Multi-Window" /><br/><sub><b>Multi-Window / Floating Apps</b></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="media/hios16/hios_my_phone.jpg" alt="HiOS 16 Settings" /><br/><sub><b>Settings — Android 16</b></sub></td>
    <td align="center"><img src="media/hios16/hios_tecno_ai.jpg" alt="TECNO AI" /><br/><sub><b>TECNO AI Features</b></sub></td>
    <td align="center"><img src="media/hios16/hios_accessibility.jpg" alt="Accessibility & Features" /><br/><sub><b>Accessibility &amp; Gestures</b></sub></td>
  </tr>
</table>

---

## Repository Structure

```text
mt6768-android16-port/
├── docs/
│   ├── ARCHITECTURE.md            # Deep-dive technical architecture & debugging notes
│   ├── XOS_16.3_CHANGELOG.md      # XOS 16.3 milestone log (X1102D -> RMP2102/RMP2103)
│   ├── HIOS_16_CHANGELOG.md       # HiOS 16.3 milestone log (CM5 -> RMP2102/RMP2103)
│   └── FLASH_GUIDE.md             # Safe flashing, dirty update & root overview
├── tools/
│   ├── dex_patching/              # Pure-Python DEX-039 reindexer & Dalvik bytecode patchers
│   ├── image_builder/             # Linux 4.14 ext4 image, RRO overlay & APK builders
│   └── flashers/                  # Windows (.bat) & Linux (.sh) safe flashing automation
├── media/
│   ├── videos/                    # Muted, web-optimized boot & UI walkthrough videos + hero GIF
│   ├── xos16/                     # Curated XOS 16.3 screenshots (serial redacted)
│   └── hios16/                    # Curated HiOS 16.3 screenshots (serial redacted)
├── checksums/
│   └── FINAL_XOS_V2_SHA1SUMS.txt  # Release artifact SHA-1 verification hashes
├── LICENSE                        # MIT License (original scripts & documentation)
└── README.md
```

---

## Honest Engineering Limitations

Documenting root causes accurately matters as much as what works:
- **Face Unlock (`0%` enroll):** Stock Android 11 TEE (`TlcTeeKeyMaster`) returns `-1000` to Android 16 `keystore2` during enrollment.
- **No RKP / KeyMint HAL:** Stock A11 vendor lacks `IRemotelyProvisionedComponent`, so hardware remote key provisioning checks report null.
- **YouTube `1080p60` cap:** Hardware decoder ceiling on MT6768.
- **Charging animation overlay:** Donor animation renders on lockscreen only (gated inside platform-signed `TranSystemUI`).

---

## Skills & Technologies Demonstrated

- **Operating Systems & Embedded Linux:** Kernel/userspace ABI compatibility, `ext4`/`EROFS` internals, `cgroups`, `eBPF`, `SELinux` CIL policies, init RC scripting, `fastbootd` dynamic partitions
- **Binary & Bytecode Engineering:** `ELF`/`readelf` dependency analysis, ARM64 disassembly/patching, `DEX-039` file format parsing/reindexing, `zipalign`, `APK`/RRO construction
- **Systems Debugging:** `adb logcat`, `dmesg`, `tombstones`, `AVC` denial triage, `dex2oat64` verification, power/backlight hardware register profiling
- **Automation & Tooling:** Python 3, Bash, Windows Batch, FFmpeg media pipeline, Git, SourceForge `rsync` over SSH `ControlMaster`, SHA-1 release verification

---

## Maintainer & Links

**Gonaboyina Anand Kumar** — B.Tech Electrical & Electronics Engineering (EEE), **NIT Goa**

- **Portfolio:** [anandgonaboyina.vercel.app](https://anandgonaboyina.vercel.app/)
- **LinkedIn:** [anand-kumar-gonaboyina](https://www.linkedin.com/in/anand-kumar-gonaboyina-b63946378/)
- **YouTube (Anand Builds):** [@anandbuildstech](https://youtube.com/@anandbuildstech)
- **Telegram Community:** [t.me/project_realme_pad](https://t.me/project_realme_pad) · Direct: [@gAnandKumar](https://t.me/gAnandKumar)
- **Public Downloads (HiOS 16, TWRP, Stock Base, Root Tools):** [SourceForge — `project-realmepad`](https://sourceforge.net/projects/project-realmepad/files/)
- **Email:** `anandgonaboyina@gmail.com`

---

## Disclaimer & License

- All original scripts, build utilities, and documentation in this repository are licensed under the **MIT License** ([`LICENSE`](LICENSE)).
- Android, MediaTek, Realme, Infinix, and Tecno trademarks belong to their respective owners. No proprietary firmware or keyboxes are included.

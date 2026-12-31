#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "===================================================================="
echo "  Project Realme Pad - XOS 16.3 (Android 16) All-in-One Flasher (Linux)"
echo "  Supported: Realme Pad RMP2102 (LTE) / RMP2103 (Wi-Fi)"
echo "===================================================================="
echo
echo "  Single-step clean flash from ANY Stock Android 11 base/OTA version!"
echo "  Flashes: Stock A11 Base Firmware + Permanent TWRP + XOS 16.3"
echo "  NEVER touches: preloader, nvram, nvdata, nvcfg, proinfo, persist"
echo "  WARNING: Full clean install ERASES ALL USER DATA on the tablet!"
echo

command -v fastboot >/dev/null 2>&1 || { echo "[ERROR] fastboot not found in PATH!"; exit 1; }

find_fw() {
    local name="$1"
    if [[ -f "$SCRIPT_DIR/firmware/$name" ]]; then
        echo "$SCRIPT_DIR/firmware/$name"
    elif [[ -f "$SCRIPT_DIR/$name" ]]; then
        echo "$SCRIPT_DIR/$name"
    else
        return 1
    fi
}

resolve_img() {
    local name="$1" fallback="$2"
    if [[ -f "$SCRIPT_DIR/$name" ]]; then
        echo "$SCRIPT_DIR/$name"
    elif [[ -f "$fallback" ]]; then
        echo "$fallback"
    else
        return 1
    fi
}

SYS_IMG="$(resolve_img "system.img" "/home/anand/RealmePadPort/Xpad30 v16.3 Port/out/system.img")" || { echo "[ERROR] system.img not found!"; exit 1; }
PROD_IMG="$(resolve_img "product.img" "/home/anand/RealmePadPort/Xpad30 v16.3 Port/out/product.img")" || { echo "[ERROR] product.img not found!"; exit 1; }
VEND_LTE="$(resolve_img "vendor_RMP2102_LTE_ONLY.img" "/home/anand/RealmePadPort/backups/final_attempt59_working/vendor.img" 2>/dev/null || resolve_img "vendor.img" "/home/anand/RealmePadPort/backups/final_attempt59_working/vendor.img" 2>/dev/null || true)"
VEND_WIFI="$(resolve_img "vendor_RMP2103_WIFI_ONLY.img" "" 2>/dev/null || true)"

echo "Using images:"
echo "  system : $SYS_IMG"
echo "  product: $PROD_IMG"
echo "  vendor : ${VEND_LTE:-<none>}"
echo

read -r -p "Select variant [1] RMP2102 (LTE) / [2] RMP2103 (Wi-Fi): " VARIANT
if [[ "$VARIANT" == "1" ]]; then
    MODEL="RMP2102_LTE"
elif [[ "$VARIANT" == "2" ]]; then
    MODEL="RMP2103_WIFI"
else
    echo "[ERROR] Invalid variant."; exit 1
fi

read -r -p "Select mode [1] FULL All-in-One (Base+TWRP+XOS 16.3) / [2] Port Only: " MODE
if [[ "$MODE" != "1" && "$MODE" != "2" ]]; then
    echo "[ERROR] Invalid mode."; exit 1
fi

if [[ "$MODE" == "1" ]]; then
    echo
    echo "===================================================================="
    echo " 1. Checking Required Stock Base + TWRP Firmware Files..."
    echo "===================================================================="
    for f in lk-verified.img tee-verified.img sspm-verified.img gz-verified.img \
             scp-verified.img spmfw-verified.img boot.img dtbo-verified.img \
             vbmeta.img vbmeta_system.img vbmeta_vendor.img twrp_fastbootd.img \
             cache.img userdata.img; do
        find_fw "$f" >/dev/null || { echo "[ERROR] Missing firmware file: $f"; exit 1; }
    done
    if [[ "$VARIANT" == "1" ]]; then
        find_fw "md1img-verified.img" >/dev/null || { echo "[ERROR] Missing md1img-verified.img"; exit 1; }
    fi
    echo "[OK] All firmware files found."
fi

echo
echo "===================================================================="
echo " 2. Checking Device Connection..."
echo "===================================================================="
if command -v adb >/dev/null 2>&1; then
    if adb devices | grep -qE "[[:space:]](device|recovery)$"; then
        if [[ "$MODE" == "1" ]]; then
            echo "[*] ADB device detected. Rebooting to bootloader..."
            adb reboot bootloader
        else
            echo "[*] ADB device detected. Rebooting to fastbootd..."
            adb reboot fastboot
        fi
        sleep 10
    fi
fi

fastboot devices | grep -qi "fastboot" || {
    echo "[ERROR] No device detected in fastboot/fastbootd!"
    exit 1
}
fastboot devices

check_us() {
    local out
    out="$(fastboot getvar is-userspace 2>&1 || true)"
    if grep -qi "is-userspace: yes" <<<"$out"; then
        IS_US="yes"
    elif grep -qi "is-userspace: no" <<<"$out"; then
        IS_US="no"
    else
        IS_US="unknown"
    fi
}

check_us
echo "[*] Current mode: is-userspace = $IS_US"

if [[ "$MODE" == "1" ]]; then
    if [[ "$IS_US" == "yes" ]]; then
        echo "[*] Currently in fastbootd. Rebooting to bootloader..."
        fastboot reboot bootloader
        sleep 10
        check_us
    fi
    [[ "$IS_US" == "no" ]] || { echo "[ERROR] Device is NOT in bootloader mode!"; exit 1; }

    PROD_OUT="$(fastboot getvar product 2>&1 || true)"
    echo "$PROD_OUT"
    if ! grep -qiE "oppo8786|RMP2102|RMP2103" <<<"$PROD_OUT"; then
        echo "[WARNING] Unexpected product name above! Confirm this is a Realme Pad."
    fi

    UNL_OUT="$(fastboot getvar unlocked 2>&1 || true)"
    grep -qi "unlocked: yes" <<<"$UNL_OUT" || { echo "$UNL_OUT"; echo "[ERROR] Bootloader is NOT unlocked!"; exit 1; }
    fastboot getvar battery-voltage 2>&1 || true
    echo
    read -r -p "Continue and ERASE ALL DATA to flash Stock A11 + TWRP + XOS 16.3? [y/N]: " GO
    [[ "$GO" == "y" || "$GO" == "Y" ]] || exit 0

    echo
    echo "===================================================================="
    echo " 3. Flashing Clean Stock A11 Bootloader / Firmware (NO preloader!)"
    echo "===================================================================="
    fastboot flash lk     "$(find_fw lk-verified.img)"
    fastboot flash lk2    "$(find_fw lk-verified.img)"
    fastboot flash tee1   "$(find_fw tee-verified.img)"
    fastboot flash tee2   "$(find_fw tee-verified.img)"
    fastboot flash sspm_1 "$(find_fw sspm-verified.img)"
    fastboot flash sspm_2 "$(find_fw sspm-verified.img)"
    fastboot flash gz1    "$(find_fw gz-verified.img)"
    fastboot flash gz2    "$(find_fw gz-verified.img)"
    fastboot flash scp1   "$(find_fw scp-verified.img)"
    fastboot flash scp2   "$(find_fw scp-verified.img)"
    fastboot flash spmfw  "$(find_fw spmfw-verified.img)"
    if [[ "$VARIANT" == "1" ]]; then
        fastboot flash md1img "$(find_fw md1img-verified.img)"
    else
        echo "[*] Skipping md1img (Wi-Fi only model RMP2103)."
    fi

    echo
    echo "===================================================================="
    echo " 4. Flashing Stock Boot, DTBO, VBMeta (AVB off) & Permanent TWRP"
    echo "===================================================================="
    fastboot flash boot     "$(find_fw boot.img)"
    fastboot flash dtbo     "$(find_fw dtbo-verified.img)"
    fastboot flash recovery "$(find_fw twrp_fastbootd.img)"
    fastboot --disable-verity --disable-verification flash vbmeta        "$(find_fw vbmeta.img)"
    fastboot --disable-verity --disable-verification flash vbmeta_system "$(find_fw vbmeta_system.img)"
    fastboot --disable-verity --disable-verification flash vbmeta_vendor "$(find_fw vbmeta_vendor.img)"

    echo
    echo "===================================================================="
    echo " 5. Rebooting Directly into TWRP fastbootd (NO stock boot needed!)"
    echo "===================================================================="
    fastboot reboot fastboot
    for i in $(seq 1 12); do
        sleep 3
        check_us
        [[ "$IS_US" == "yes" ]] && break
    done
    if [[ "$IS_US" != "yes" ]]; then
        echo "[!] Auto-detect timed out waiting for fastbootd."
        read -r -p "If in TWRP, tap Reboot -> Fastboot, then press Enter..."
        check_us
        [[ "$IS_US" == "yes" ]] || { echo "[ERROR] Still not in fastbootd!"; exit 1; }
    fi
    echo "[OK] Connected to TWRP fastbootd (is-userspace: yes)!"
else
    if [[ "$IS_US" == "no" ]]; then
        find_fw vbmeta.img >/dev/null && fastboot --disable-verity --disable-verification flash vbmeta "$(find_fw vbmeta.img)"
        find_fw twrp_fastbootd.img >/dev/null && fastboot flash recovery "$(find_fw twrp_fastbootd.img)"
        fastboot reboot fastboot
        sleep 12
        check_us
    fi
    [[ "$IS_US" == "yes" ]] || { echo "[ERROR] Device is NOT in fastbootd!"; exit 1; }
    read -r -p "Continue and flash XOS 16.3 (Port Only)? [y/N]: " GO
    [[ "$GO" == "y" || "$GO" == "Y" ]] || exit 0
fi

echo
echo "===================================================================="
echo " 6. Flashing XOS 16.3 Partitions ($MODEL)"
echo "===================================================================="
if [[ "$VARIANT" == "1" && -n "$VEND_LTE" ]]; then
    echo "[*] Flashing vendor ($VEND_LTE)..."
    fastboot flash vendor "$VEND_LTE"
elif [[ "$VARIANT" == "2" && -n "$VEND_WIFI" ]]; then
    echo "[*] Flashing Wi-Fi vendor ($VEND_WIFI)..."
    fastboot flash vendor "$VEND_WIFI"
else
    echo "[*] Skipping LTE vendor for RMP2103 Wi-Fi."
fi

echo "[*] Recreating dynamic product & system partitions..."
fastboot delete-logical-partition product
fastboot delete-logical-partition system
fastboot create-logical-partition product 1
fastboot create-logical-partition system 1

echo "[*] Flashing product.img..."
fastboot flash product "$PROD_IMG"
echo "[*] Flashing system.img (4-5 min, do NOT unplug USB)..."
fastboot flash system "$SYS_IMG"

echo
echo "===================================================================="
echo " 7. Clean Wipe (md_udc / metadata / cache / userdata)"
echo "===================================================================="
fastboot erase md_udc
fastboot erase metadata
fastboot flash cache "$(find_fw cache.img)"
fastboot flash userdata "$(find_fw userdata.img)"

echo
echo "===================================================================="
echo " 8. Done! Rebooting into XOS 16.3 (Android 16)..."
echo "===================================================================="
fastboot reboot
echo
echo "[SUCCESS] Flash complete! First boot takes 3-6 minutes."

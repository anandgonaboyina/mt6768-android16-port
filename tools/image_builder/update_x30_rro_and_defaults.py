#!/usr/bin/env python3
"""Update XOS 16.3 RMP2102X30Overlay.apk (adds config_dozeAlwaysOnEnabled=true and
config_unplugTurnsOnScreen=true so AOD is truly enabled and plug-in wakes screen)
and write rmp2102_defaults.sh v3 (adds aod_is_show=1, doze_enabled=1, tran_aod_*).
"""
import datetime
import hashlib
import io
import os
import struct
import zipfile
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from PIL import Image

WP = "/home/anand/RealmePadPort/Xpad30 v16.3 Port"


def build_x30_rro(out_apk, wp_png):
    pkg = "com.rmp2102.x30.defaults"
    target_pkg = "android"
    cs_pkg = "com.google.android.googlequicksearchbox"
    doze_comp = "com.transsion.aod/.dreams.AlwaysOnDisplay"
    wp_res_path = "res/drawable-nodpi-v4/default_wallpaper.jpg"

    im = Image.open(wp_png).convert("RGB")
    jp = io.BytesIO()
    im.save(jp, format="JPEG", quality=88, optimize=True)
    wp_bytes = jp.getvalue()

    def uleb_str(s):
        b = s.encode("utf-8")
        enc = lambda n: bytes([n]) if n < 0x80 else bytes([0x80 | (n >> 8), n & 0xff])
        return enc(len(s)) + enc(len(b)) + b + b"\x00"

    def utf16_str(s):
        return struct.pack("<H", len(s)) + s.encode("utf-16le") + b"\x00\x00"

    def str_pool(strings, utf8=True):
        offs, data = [], bytearray()
        for s in strings:
            offs.append(len(data))
            data += uleb_str(s) if utf8 else utf16_str(s)
        while len(data) % 4:
            data.append(0)
        hdr = 28
        ot = b"".join(struct.pack("<I", o) for o in offs)
        ss = hdr + len(ot)
        return struct.pack("<HHIIIIII", 0x0001, hdr, ss + len(data), len(strings), 0, (1 << 8) if utf8 else 0, ss, 0) + ot + bytes(data)

    def tspec(tid, cnt):
        return struct.pack("<HHI Bxxx I", 0x0202, 16, 16 + 4 * cnt, tid, cnt) + (b"\x00\x00\x00\x00" * cnt)

    def tchunk(tid, entries, density=0, sw_dp=0, sdk=0):
        cfg = bytearray(64)
        struct.pack_into("<I", cfg, 0, 64)
        struct.pack_into("<H", cfg, 14, density)
        struct.pack_into("<H", cfg, 24, sdk)
        struct.pack_into("<H", cfg, 30, sw_dp)
        ot, blob = bytearray(), bytearray()
        for ki, dt, dv in entries:
            ot += struct.pack("<I", len(blob))
            blob += struct.pack("<HHI", 8, 0, ki) + struct.pack("<HBBI", 8, 0, dt, dv)
        hdr = 20 + len(cfg)
        es = hdr + len(ot)
        return struct.pack("<HHI B B H I I", 0x0201, hdr, es + len(blob), tid, 0, 0, len(entries), es) + bytes(cfg) + bytes(ot) + bytes(blob)

    f32 = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]

    gp = str_pool([cs_pkg, doze_comp, wp_res_path], utf8=True)
    tp = str_pool(["bool", "string", "dimen", "drawable"], utf8=False)
    kp = str_pool([
        "config_dozeAlwaysOnDisplayAvailable",
        "config_dozeAlwaysOnEnabled",
        "config_unplugTurnsOnScreen",
        "config_defaultContextualSearchPackageName",
        "config_dozeComponent",
        "config_screenBrightnessDozeFloat",
        "default_wallpaper",
    ], utf8=True)
    body = bytearray() + tp + kp
    body += tspec(1, 3) + tchunk(1, [
        (0, 0x12, 0xffffffff),  # config_dozeAlwaysOnDisplayAvailable = true
        (1, 0x12, 0xffffffff),  # config_dozeAlwaysOnEnabled = true
        (2, 0x12, 0xffffffff),  # config_unplugTurnsOnScreen = true (wakes screen on plug-in & unplug!)
    ])
    body += tspec(2, 2) + tchunk(2, [(3, 0x03, 0), (4, 0x03, 1)])
    body += tspec(3, 1) + tchunk(3, [(5, 0x04, f32(0.15))])
    body += tspec(4, 1)
    body += tchunk(4, [(6, 0x03, 2)], density=0, sw_dp=0, sdk=0)
    body += tchunk(4, [(6, 0x03, 2)], density=0xffff, sw_dp=0, sdk=4)
    body += tchunk(4, [(6, 0x03, 2)], density=0xffff, sw_dp=600, sdk=13)
    body += tchunk(4, [(6, 0x03, 2)], density=0xffff, sw_dp=720, sdk=13)
    ph = 288
    pc = struct.pack("<HHI I", 0x0200, ph, ph + len(body), 0x7f) + pkg.encode("utf-16le").ljust(256, b"\x00") + struct.pack("<IIIII", ph, 4, ph + len(tp), 7, 0) + bytes(body)
    arsc = struct.pack("<HHI I", 0x0002, 12, 12 + len(gp) + len(pc), 1) + gp + pc

    strings = [
        "hasCode", "priority", "targetPackage", "minSdkVersion", "versionCode",
        "versionName", "targetSdkVersion", "extractNativeLibs", "isStatic",
        "compileSdkVersion", "compileSdkVersionCodename",
        "1.2", "16", "android", "application", pkg,
        "http://schemas.android.com/apk/res/android",
        "manifest", "overlay", "package",
        "platformBuildVersionCode", "platformBuildVersionName", "uses-sdk",
    ]
    rids = [0x0101000c, 0x0101001c, 0x01010021, 0x0101020c, 0x0101021b, 0x0101021c, 0x01010270, 0x010104ea, 0x0101055a, 0x01010572, 0x01010573]
    S = {s: i for i, s in enumerate(strings)}
    NS = S["http://schemas.android.com/apk/res/android"]
    NONE = 0xffffffff
    sp = str_pool(strings, utf8=False)
    rm = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(rids)) + b"".join(struct.pack("<I", r) for r in rids)
    attr = lambda ns, n, rs, dt, v: struct.pack("<III HBBI", ns, S[n], rs, 8, 0, dt, v)
    sns = lambda p, u: struct.pack("<HHI II II", 0x0100, 16, 24, 1, NONE, S[p], u)
    ens = lambda p, u: struct.pack("<HHI II II", 0x0101, 16, 24, 1, NONE, S[p], u)
    sel = lambda n, attrs, ln=1: struct.pack("<HHI II II HHHHHH", 0x0102, 16, 36 + len(b"".join(attrs)), ln, NONE, NONE, S[n], 20, 20, len(attrs), 0, 0, 0) + b"".join(attrs)
    eel = lambda n, ln=1: struct.pack("<HHI II II", 0x0103, 16, 24, ln, NONE, NONE, S[n])
    xml = sp + rm + sns("android", NS)
    xml += sel("manifest", [attr(NS, "versionCode", NONE, 0x10, 3), attr(NS, "versionName", S["1.2"], 0x03, S["1.2"]), attr(NS, "compileSdkVersion", NONE, 0x10, 36), attr(NS, "compileSdkVersionCodename", S["16"], 0x03, S["16"]), attr(NONE, "package", S[pkg], 0x03, S[pkg]), attr(NONE, "platformBuildVersionCode", NONE, 0x10, 36), attr(NONE, "platformBuildVersionName", NONE, 0x10, 16)], 2)
    xml += sel("uses-sdk", [attr(NS, "minSdkVersion", NONE, 0x10, 29), attr(NS, "targetSdkVersion", NONE, 0x10, 36)], 3) + eel("uses-sdk", 3)
    xml += sel("overlay", [attr(NS, "priority", NONE, 0x10, 999), attr(NS, "targetPackage", S[target_pkg], 0x03, S[target_pkg]), attr(NS, "isStatic", NONE, 0x12, 0xffffffff)], 4) + eel("overlay", 4)
    xml += sel("application", [attr(NS, "hasCode", NONE, 0x12, 0), attr(NS, "extractNativeLibs", NONE, 0x12, 0)], 5) + eel("application", 5)
    xml += eel("manifest", 6) + ens("android", NS)
    axml = struct.pack("<HHI", 0x0003, 8, 8 + len(xml)) + xml

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        zi = zipfile.ZipInfo("resources.arsc", (2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_STORED
        z.writestr(zi, arsc)
        zi2 = zipfile.ZipInfo("AndroidManifest.xml", (2026, 1, 1, 0, 0, 0))
        zi2.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi2, axml)
        zi3 = zipfile.ZipInfo(wp_res_path, (2026, 1, 1, 0, 0, 0))
        zi3.compress_type = zipfile.ZIP_STORED
        z.writestr(zi3, wp_bytes)
    zb = buf.getvalue()
    eocd = zb.rfind(b"PK\x05\x06")
    _, cd_off = struct.unpack_from("<II", zb, eocd + 12)
    s1, s3, s4 = zb[:cd_off], zb[cd_off:eocd], zb[eocd:]
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.datetime.now(datetime.timezone.utc)
    subj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, pkg)])
    cert = x509.CertificateBuilder().subject_name(subj).issuer_name(subj).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3650)).sign(key, hashes.SHA256())
    cder = cert.public_bytes(serialization.Encoding.DER)
    pder = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    cdigs = []
    for sec in (s1, s3, s4):
        for pos in range(0, len(sec), 1024 * 1024):
            ch = sec[pos:pos + 1024 * 1024]
            cdigs.append(hashlib.sha256(b"\xa5" + struct.pack("<I", len(ch)) + ch).digest())
    digest = hashlib.sha256(b"\x5a" + struct.pack("<I", len(cdigs)) + b"".join(cdigs)).digest()
    lp = lambda b: struct.pack("<I", len(b)) + b
    sd = lp(lp(struct.pack("<I", 0x0103) + lp(digest))) + lp(lp(cder)) + lp(b"")
    sig = key.sign(sd, padding.PKCS1v15(), hashes.SHA256())
    signer = lp(lp(sd) + lp(lp(struct.pack("<I", 0x0103) + lp(sig))) + lp(pder))
    pairs = struct.pack("<Q", 4 + len(lp(signer))) + struct.pack("<I", 0x7109871a) + lp(signer)
    bsz = len(pairs) + 24
    sblk = struct.pack("<Q", bsz) + pairs + struct.pack("<Q", bsz) + b"APK Sig Block 42"
    ns4 = bytearray(s4)
    struct.pack_into("<I", ns4, 16, cd_off + len(sblk))
    open(out_apk, "wb").write(s1 + sblk + s3 + bytes(ns4))
    print(f"Built {out_apk}: {os.path.getsize(out_apk):,} B")


DEFAULTS_SH = """#!/system/bin/sh
# One-shot first-boot defaults for Realme Pad (RMP2102/RMP2103) — v3
# Runs in u:r:shell:s0; never overwrites user toggles on subsequent reboots!
[ "$(settings get global rmp2102_defaults_v3 2>/dev/null)" = "1" ] && exit 0

# Phase A: Wait until SettingsProvider is ready
i=0
while [ $i -lt 45 ]; do
    aid=$(settings get secure android_id 2>/dev/null)
    [ -n "$aid" ] && [ "$aid" != "null" ] && break
    sleep 2
    i=$((i + 1))
done
sleep 3

# Apply immediate defaults (incl. full Transsion AOD keys!)
settings put secure doze_always_on 1
settings put secure doze_enabled 1
settings put secure aod_is_show 1
settings put secure tran_aod_component com.transsion.aod/.dreams.AlwaysOnDisplay
settings put secure tran_aod_style 1
settings put secure tran_aod_type 1
settings put secure tran_aod_style_continuatuin 1
settings put secure lockscreen.disabled 0
settings put system time_12_24 12
settings put system os_action_smart_answer 1
settings put global tranthunderback_enable 1
settings put global thunderback_three_flinger_on 1
settings put global three_finger_mode 1
settings put global three_finger_long_press_mode 1
settings put global device_name "Realme Pad"
settings put secure bluetooth_name "Realme Pad"

# Default sounds safety net (SIM2 matches SIM1 if unset)
rt=$(settings get system ringtone 2>/dev/null)
if [ -n "$rt" ] && [ "$rt" != "null" ]; then
    rt2=$(settings get system ringtone_sim2 2>/dev/null)
    if [ -z "$rt2" ] || [ "$rt2" = "null" ]; then
        settings put system ringtone_sim2 "$rt"
    fi
fi

# Circle to Search (only when Google App is installed)
if pm path com.google.android.googlequicksearchbox >/dev/null 2>&1; then
    settings put secure assistant com.google.android.googlequicksearchbox/com.google.android.voiceinteraction.GsaVoiceInteractionService
    settings put secure voice_interaction_service com.google.android.googlequicksearchbox/com.google.android.voiceinteraction.GsaVoiceInteractionService
    settings put secure search_long_press_home_enabled 1
    settings put secure search_press_hold_nav_handle_enabled 1
    cmd role add-role-holder android.app.role.ASSISTANT com.google.android.googlequicksearchbox 0 >/dev/null 2>&1 || true
fi

# ScreenRecorder storage permissions (safe no-op if absent)
for op in READ_EXTERNAL_STORAGE WRITE_EXTERNAL_STORAGE READ_MEDIA_VIDEO WRITE_MEDIA_VIDEO MANAGE_EXTERNAL_STORAGE; do
    appops set com.transsion.screenrecorder "$op" allow >/dev/null 2>&1 || true
done

# Phase B: Wait until SetupWizard finishes (so SetupWizard cannot reset auto-rotate or AOD!)
j=0
while [ $j -lt 360 ]; do
    done_flag=$(settings get secure user_setup_complete 2>/dev/null)
    [ "$done_flag" = "1" ] && break
    sleep 5
    j=$((j + 1))
done
sleep 5

# Re-assert post-SetupWizard defaults once, then mark v3 done permanently
settings put system accelerometer_rotation 1
settings put secure doze_always_on 1
settings put secure doze_enabled 1
settings put secure aod_is_show 1
settings put secure tran_aod_component com.transsion.aod/.dreams.AlwaysOnDisplay
settings put secure tran_aod_style 1
settings put secure tran_aod_type 1
settings put secure tran_aod_style_continuatuin 1
settings put global tranthunderback_enable 1
settings put global thunderback_three_flinger_on 1
settings put global three_finger_mode 1
settings put global three_finger_long_press_mode 1
settings put global rmp2102_defaults_v3 1
"""

if __name__ == "__main__":
    os.makedirs("/tmp/xos_stage", exist_ok=True)
    build_x30_rro(
        "/tmp/xos_stage/RMP2102X30Overlay.apk",
        f"{WP}/work/open_s3/tr_product/etc/asset/wallpaper/04.png",
    )
    open("/tmp/xos_stage/rmp2102_defaults.sh", "w").write(DEFAULTS_SH)
    print("Wrote /tmp/xos_stage/rmp2102_defaults.sh")

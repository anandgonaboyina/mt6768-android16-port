#!/usr/bin/env python3
"""Build static RRO RMP2102AutoBrightnessOverlay.apk enabling Realme Pad's
real ltr578_l ambient light sensor with a smooth 0..255 stock-matched curve!
Overrides:
  - bool/config_automatic_brightness_available = true
  - integer/config_autoBrightnessBrighteningLightDebounce = 2000
  - integer/config_autoBrightnessDarkeningLightDebounce = 4000
  - array/config_autoBrightnessLevels (25 stock lux thresholds)
  - array/config_autoBrightnessLcdBacklightValues (26 values, 18..255)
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

OUT = "/home/anand/RealmePadPort/logs/xos_morning_crash/RMP2102AutoBrightnessOverlay.apk"
PKG = "com.rmp2102.autobrightness"

LUX = [1, 2, 4, 5, 8, 13, 17, 21, 26, 30, 34, 39, 60, 140, 310, 400, 500, 600, 1000, 1200, 1500, 2100, 3000, 3500, 4000]
LCD = [18, 18, 20, 22, 26, 30, 36, 42, 48, 54, 58, 62, 66, 72, 78, 86, 94, 102, 112, 126, 138, 168, 192, 218, 248, 255]
assert len(LCD) == len(LUX) + 1


def build_arsc():
    def uleb_str(s):
        b = s.encode("utf-8")
        enc = lambda n: bytes([n]) if n < 0x80 else bytes([0x80 | (n >> 8), n & 0xFF])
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
        ot = b"".join(struct.pack("<I", o) for o in offs)
        ss = 28 + len(ot)
        return struct.pack("<HHIIIIII", 0x0001, 28, ss + len(data), len(strings), 0, (1 << 8) if utf8 else 0, ss, 0) + ot + bytes(data)

    def tspec(tid, cnt):
        return struct.pack("<HHI Bxxx I", 0x0202, 16, 16 + 4 * cnt, tid, cnt) + (b"\x00\x00\x00\x00" * cnt)

    def simple_tchunk(tid, entries):
        cfg = bytearray(64)
        struct.pack_into("<I", cfg, 0, 64)
        ot, blob = bytearray(), bytearray()
        for ki, dt, dv in entries:
            ot += struct.pack("<I", len(blob))
            blob += struct.pack("<HHI", 8, 0, ki) + struct.pack("<HBBI", 8, 0, dt, dv)
        hdr = 20 + len(cfg)
        es = hdr + len(ot)
        return struct.pack("<HHI BBHII", 0x0201, hdr, es + len(blob), tid, 0, 0, len(entries), es) + bytes(cfg) + bytes(ot) + bytes(blob)

    def array_tchunk(tid, arrays):
        cfg = bytearray(64)
        struct.pack_into("<I", cfg, 0, 64)
        ot, blob = bytearray(), bytearray()
        for ki, vals in arrays:
            ot += struct.pack("<I", len(blob))
            # ResTable_map_entry (size=16, flags=0x0001 COMPLEX, key=ki, parent=0, count=len(vals))
            blob += struct.pack("<HHI II", 16, 0x0001, ki, 0, len(vals))
            for idx, v in enumerate(vals):
                # ResTable_map: name=0x01000000+idx (ResTable_map::ATTR_COUNT / array items use 0x01000001+idx)
                blob += struct.pack("<I HBBI", 0x01000001 + idx, 8, 0, 0x10, v)
        hdr = 20 + len(cfg)
        es = hdr + len(ot)
        return struct.pack("<HHI BBHII", 0x0201, hdr, es + len(blob), tid, 0, 0, len(arrays), es) + bytes(cfg) + bytes(ot) + bytes(blob)

    gp = str_pool([], utf8=True)
    # 1=bool, 2=integer, 3=array
    tp = str_pool(["bool", "integer", "array"], utf8=False)
    kp = str_pool([
        "config_automatic_brightness_available",
        "config_autoBrightnessBrighteningLightDebounce",
        "config_autoBrightnessDarkeningLightDebounce",
        "config_autoBrightnessLevels",
        "config_autoBrightnessLcdBacklightValues",
    ], utf8=True)

    body = bytearray() + tp + kp
    body += tspec(1, 1) + simple_tchunk(1, [(0, 0x12, 0xFFFFFFFF)])
    body += tspec(2, 2) + simple_tchunk(2, [(1, 0x10, 2000), (2, 0x10, 4000)])
    body += tspec(3, 2) + array_tchunk(3, [(3, LUX), (4, LCD)])
    ph = 288
    pc = struct.pack("<HHII", 0x0200, ph, ph + len(body), 0x7F) + PKG.encode("utf-16le").ljust(256, b"\x00") + struct.pack("<IIIII", ph, 3, ph + len(tp), 5, 0) + bytes(body)
    return struct.pack("<HHII", 0x0002, 12, 12 + len(gp) + len(pc), 1) + gp + pc


def build_manifest():
    def utf16_str(s):
        return struct.pack("<H", len(s)) + s.encode("utf-16le") + b"\x00\x00"

    def str_pool(strings):
        offs, data = [], bytearray()
        for s in strings:
            offs.append(len(data))
            data += utf16_str(s)
        while len(data) % 4:
            data.append(0)
        ot = b"".join(struct.pack("<I", o) for o in offs)
        ss = 28 + len(ot)
        return struct.pack("<HHIIIIII", 0x0001, 28, ss + len(data), len(strings), 0, 0, ss, 0) + ot + bytes(data)

    strings = [
        "hasCode", "priority", "targetPackage", "minSdkVersion", "versionCode",
        "versionName", "targetSdkVersion", "extractNativeLibs", "isStatic",
        "compileSdkVersion", "compileSdkVersionCodename",
        "1.0", "16", "android", "application", PKG,
        "http://schemas.android.com/apk/res/android",
        "manifest", "overlay", "package",
        "platformBuildVersionCode", "platformBuildVersionName", "uses-sdk",
    ]
    rids = [0x0101000C, 0x0101001C, 0x01010021, 0x0101020C, 0x0101021B, 0x0101021C, 0x01010270, 0x010104EA, 0x0101055A, 0x01010572, 0x01010573]
    S = {s: i for i, s in enumerate(strings)}
    NS = S["http://schemas.android.com/apk/res/android"]
    NONE = 0xFFFFFFFF
    sp = str_pool(strings)
    rm = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(rids)) + b"".join(struct.pack("<I", r) for r in rids)
    attr = lambda ns, n, rs, dt, v: struct.pack("<IIIHBBI", ns, S[n], rs, 8, 0, dt, v)
    sns = lambda p, u: struct.pack("<HHIIIII", 0x0100, 16, 24, 1, NONE, S[p], u)
    ens = lambda p, u: struct.pack("<HHIIIII", 0x0101, 16, 24, 1, NONE, S[p], u)
    sel = lambda n, attrs, ln=1: struct.pack("<HHIIIIIHHHHHH", 0x0102, 16, 36 + 20 * len(attrs), ln, NONE, NONE, S[n], 20, 20, len(attrs), 0, 0, 0) + b"".join(attrs)
    eel = lambda n, ln=1: struct.pack("<HHIIIII", 0x0103, 16, 24, ln, NONE, NONE, S[n])
    xml = sp + rm + sns("android", NS)
    xml += sel("manifest", [attr(NS, "versionCode", NONE, 0x10, 1), attr(NS, "versionName", S["1.0"], 0x03, S["1.0"]), attr(NS, "compileSdkVersion", NONE, 0x10, 36), attr(NS, "compileSdkVersionCodename", S["16"], 0x03, S["16"]), attr(NONE, "package", S[PKG], 0x03, S[PKG]), attr(NONE, "platformBuildVersionCode", NONE, 0x10, 36), attr(NONE, "platformBuildVersionName", NONE, 0x10, 16)], 2)
    xml += sel("uses-sdk", [attr(NS, "minSdkVersion", NONE, 0x10, 29), attr(NS, "targetSdkVersion", NONE, 0x10, 36)], 3) + eel("uses-sdk", 3)
    xml += sel("overlay", [attr(NS, "priority", NONE, 0x10, 1000), attr(NS, "targetPackage", S["android"], 0x03, S["android"]), attr(NS, "isStatic", NONE, 0x12, 0xFFFFFFFF)], 4) + eel("overlay", 4)
    xml += sel("application", [attr(NS, "hasCode", NONE, 0x12, 0), attr(NS, "extractNativeLibs", NONE, 0x12, 0)], 5) + eel("application", 5)
    xml += eel("manifest", 6) + ens("android", NS)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(xml)) + xml


def sign_v2(zb):
    eocd = zb.rfind(b"PK\x05\x06")
    _, cd_off = struct.unpack_from("<II", zb, eocd + 12)
    s1, s3, s4 = zb[:cd_off], zb[cd_off:eocd], zb[eocd:]
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.datetime.now(datetime.timezone.utc)
    subj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, PKG)])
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
    pairs = struct.pack("<Q", 4 + len(lp(signer))) + struct.pack("<I", 0x7109871A) + lp(signer)
    bsz = len(pairs) + 24
    sblk = struct.pack("<Q", bsz) + pairs + struct.pack("<Q", bsz) + b"APK Sig Block 42"
    ns4 = bytearray(s4)
    struct.pack_into("<I", ns4, 16, cd_off + len(sblk))
    return s1 + sblk + s3 + bytes(ns4)


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        zi = zipfile.ZipInfo("resources.arsc", (2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_STORED
        z.writestr(zi, build_arsc())
        zi2 = zipfile.ZipInfo("AndroidManifest.xml", (2026, 1, 1, 0, 0, 0))
        zi2.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi2, build_manifest())
    apk = sign_v2(buf.getvalue())
    open(OUT, "wb").write(apk)
    print(f"Built {OUT}: {len(apk):,} B")


if __name__ == "__main__":
    main()

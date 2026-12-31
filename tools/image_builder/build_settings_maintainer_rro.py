#!/usr/bin/env python3
"""Build RMP2102SettingsMaintainerOverlay.apk — static RRO targeting com.android.settings
to replace the top "Sign in to Infinix ID" card's title, subtitle, and default avatar icon
with Anand's XOS 16.3 Port branding & circular cropped Anand Builds Logo.png.
"""
import argparse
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
from PIL import Image, ImageDraw

LOGO = "/home/anand/RealmePadPort/Xpad30 v16.3 Port/anand_builds_logo.png"
OUT_APK = "/home/anand/RealmePadPort/Xpad30 v16.3 Port/scripts/RMP2102SettingsMaintainerOverlay.apk"
PKG = "com.rmp2102.settings.maintainer"
TARGET_PKG = "com.android.settings"


def make_circle_avatar(sz=192):
    im = Image.open(LOGO).convert("RGBA")
    w, h = im.size
    side = min(w, h)
    # Center-crop cleanly around Anand's face
    crop_side = int(side * 0.68)
    cx = int(w * 0.43)
    cy = int(h * 0.40)
    x0 = max(0, min(w - crop_side, cx - crop_side // 2))
    y0 = max(0, min(h - crop_side, cy - crop_side // 2))
    face = im.crop((x0, y0, x0 + crop_side, y0 + crop_side)).resize((sz, sz), Image.LANCZOS)

    ss = sz * 4
    mask = Image.new("L", (ss, ss), 0)
    md = ImageDraw.Draw(mask)
    pad = int(ss * 0.03)
    md.ellipse([pad, pad, ss - pad, ss - pad], fill=255)
    mask = mask.resize((sz, sz), Image.LANCZOS)

    ring = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.ellipse([0, 0, ss - 1, ss - 1], fill=(9, 126, 217, 255))
    out = ring.resize((sz, sz), Image.LANCZOS)
    out.paste(face, (0, 0), mask)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def main():
    global OUT_APK
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=("xos", "hios"), default="xos")
    ap.add_argument("--priority", type=int, default=999)
    ap.add_argument("--out", default=OUT_APK)
    args = ap.parse_args()
    OUT_APK = args.out

    avatar = make_circle_avatar(192)
    if args.variant == "hios":
        title_val = "Anand's HiOS 16 Port"
        sub_val = "HiOS 16 • Port Info & Links"
    else:
        title_val = "Anand's XOS 16.3 Port"
        sub_val = "XOS 16.3 • Port Info & Links"
    res_path = "res/drawable-nodpi-v4/anand_avatar.png"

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
        hdr = 28
        ot = b"".join(struct.pack("<I", o) for o in offs)
        ss = hdr + len(ot)
        return struct.pack("<HHIIIIII", 0x0001, hdr, ss + len(data), len(strings), 0, (1 << 8) if utf8 else 0, ss, 0) + ot + bytes(data)

    def tspec(tid, cnt):
        return struct.pack("<HHI Bxxx I", 0x0202, 16, 16 + 4 * cnt, tid, cnt) + (b"\x00\x00\x00\x00" * cnt)

    def tchunk(tid, entries, density=0):
        cfg = bytearray(64)
        struct.pack_into("<I", cfg, 0, 64)
        struct.pack_into("<H", cfg, 14, density)
        ot, blob = bytearray(), bytearray()
        for ki, dt, dv in entries:
            ot += struct.pack("<I", len(blob))
            blob += struct.pack("<HHI", 8, 0, ki) + struct.pack("<HBBI", 8, 0, dt, dv)
        hdr = 20 + len(cfg)
        es = hdr + len(ot)
        return struct.pack("<HHI BBHII", 0x0201, hdr, es + len(blob), tid, 0, 0, len(entries), es) + bytes(cfg) + bytes(ot) + bytes(blob)

    gp = str_pool([title_val, sub_val, res_path], utf8=True)
    # 1=string, 2=drawable
    tp = str_pool(["string", "drawable"], utf8=False)
    kp = str_pool([
        "tran_palm_id_title",
        "tran_xn_setting_no_cloud",
        "tran_xn_setting_no_cloud_login",
        "lib_ic_data_user_default_xos",
        "lib_ic_data_user_default_hios",
        "tran_icon_top_palm_id",
        "tran_os_ic_account_circle",
    ], utf8=True)
    body = bytearray() + tp + kp
    body += tspec(1, 3) + tchunk(1, [(0, 0x03, 0), (1, 0x03, 1), (2, 0x03, 1)])
    body += tspec(2, 4)
    for dens in (0, 240, 320, 480, 0xFFFF):
        body += tchunk(2, [(3, 0x03, 2), (4, 0x03, 2), (5, 0x03, 2), (6, 0x03, 2)], density=dens)
    ph = 288
    pc = struct.pack("<HHII", 0x0200, ph, ph + len(body), 0x7F) + PKG.encode("utf-16le").ljust(256, b"\x00") + struct.pack("<IIIII", ph, 2, ph + len(tp), 7, 0) + bytes(body)
    arsc = struct.pack("<HHII", 0x0002, 12, 12 + len(gp) + len(pc), 1) + gp + pc

    attr_map = [
        ("hasCode", 0x0101000c),
        ("priority", 0x0101001c),
        ("targetPackage", 0x01010021),
        ("minSdkVersion", 0x0101020c),
        ("versionCode", 0x0101021b),
        ("versionName", 0x0101021c),
        ("targetSdkVersion", 0x01010270),
        ("extractNativeLibs", 0x010104ea),
        ("isStatic", 0x0101055a),
    ]
    strings = [a[0] for a in attr_map] + [
        "1.0", "android", "application", PKG, TARGET_PKG,
        "http://schemas.android.com/apk/res/android",
        "manifest", "overlay", "package", "uses-sdk",
    ]
    rids = [a[1] for a in attr_map]
    S = {s: i for i, s in enumerate(strings)}
    NS = S["http://schemas.android.com/apk/res/android"]
    NONE = 0xFFFFFFFF
    sp = str_pool(strings, utf8=False)
    rm = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(rids)) + b"".join(struct.pack("<I", r) for r in rids)
    attr = lambda ns, n, rs, dt, v: struct.pack("<IIIHBBI", ns, S[n], rs, 8, 0, dt, v)
    sns = lambda p, u: struct.pack("<HHIIIII", 0x0100, 16, 24, 1, NONE, S[p], u)
    ens = lambda p, u: struct.pack("<HHIIIII", 0x0101, 16, 24, 1, NONE, S[p], u)
    sel = lambda n, attrs, ln=1: struct.pack("<HHIIIIIHHHHHH", 0x0102, 16, 36 + 20 * len(attrs), ln, NONE, NONE, S[n], 20, 20, len(attrs), 0, 0, 0) + b"".join(attrs)
    eel = lambda n, ln=1: struct.pack("<HHIIIII", 0x0103, 16, 24, ln, NONE, NONE, S[n])
    xml = sp + rm + sns("android", NS)
    xml += sel("manifest", [
        attr(NS, "versionCode", NONE, 0x10, 4),
        attr(NS, "versionName", S["1.0"], 0x03, S["1.0"]),
        attr(NONE, "package", S[PKG], 0x03, S[PKG]),
    ], 2)
    xml += sel("uses-sdk", [
        attr(NS, "minSdkVersion", NONE, 0x10, 29),
        attr(NS, "targetSdkVersion", NONE, 0x10, 36),
    ], 3) + eel("uses-sdk", 3)
    xml += sel("overlay", [
        attr(NS, "priority", NONE, 0x10, args.priority),
        attr(NS, "targetPackage", S[TARGET_PKG], 0x03, S[TARGET_PKG]),
        attr(NS, "isStatic", NONE, 0x12, 0xFFFFFFFF),
    ], 4) + eel("overlay", 4)
    xml += sel("application", [
        attr(NS, "hasCode", NONE, 0x12, 0),
        attr(NS, "extractNativeLibs", NONE, 0x12, 0),
    ], 5) + eel("application", 5)
    xml += eel("manifest", 6) + ens("android", NS)
    axml = struct.pack("<HHI", 0x0003, 8, 8 + len(xml)) + xml

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data, ctype in [
            ("resources.arsc", arsc, zipfile.ZIP_STORED),
            ("AndroidManifest.xml", axml, zipfile.ZIP_DEFLATED),
            (res_path, avatar, zipfile.ZIP_STORED),
        ]:
            zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            zi.compress_type = ctype
            z.writestr(zi, data)

    zb = buf.getvalue()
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
    open(OUT_APK, "wb").write(s1 + sblk + s3 + bytes(ns4))
    print(f"Built {OUT_APK}: {os.path.getsize(OUT_APK):,} B")


if __name__ == "__main__":
    main()

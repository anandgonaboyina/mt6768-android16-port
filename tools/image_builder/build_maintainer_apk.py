#!/usr/bin/env python3
"""Build RMP2102Maintainer.apk v2 — package='tech.palm.id' (HIDDEN from App Drawer!).
Opens directly from the top Settings card (com.palm.id.action.ACCOUNT / ACCOUNT.MAIN).
Features:
- Horizontal Hero Card: BIG 104dp circular Anand Builds Logo on LEFT, title/subtitle/donor on RIGHT
- Port & Maintainer Card: Anand (Gonaboyina Anand Kumar) — Student at NIT Goa, Donor XPad 30, Device, Story
- Short Port Highlights Card
- Links Card with crisp colored PNG badge icons on every row (Portfolio, YouTube, LinkedIn, Telegram, SourceForge)
- Highlighted Support / Donate (UPI) Card with scannable cv2-verified QR code + "Pay via UPI App" + "Copy UPI ID"
- Light/Dark adaptation + dark status-bar icons in Light Mode
"""
import argparse
import datetime
import hashlib
import io
import os
import struct
import zipfile
import zlib
import cv2
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from PIL import Image, ImageDraw, ImageFont

LOGO = "/home/anand/RealmePadPort/Xpad30 v16.3 Port/anand_builds_logo.png"
OUT_APK = "/home/anand/RealmePadPort/Xpad30 v16.3 Port/scripts/RMP2102Maintainer.apk"
PKG = "tech.palm.id"
CLS = "Ltech/palm/id/AboutPortActivity;"
CLS_NAME = "tech.palm.id.AboutPortActivity"
UPI_ID = "gonaboyinaanandkumar@ybl"
UPI_URI = f"upi://pay?pa={UPI_ID}&pn=Anand%20Kumar&cu=INR"


TG_CHANNEL_URL = "https://t.me/project_realme_pad"
TG_GROUP_URL = "https://t.me/+6xyc4nRRCI05MDc1"
SF_PUBLIC_URL = "https://sourceforge.net/projects/project-realmepad/files/"

VARIANTS = {
    "xos": {
        "title": "Anand's XOS 16.3 Port",
        "os_label": "XOS 16.3 (Android 16)",
        "ported_from": "Ported from Infinix XPad 30 (X1102D)",
        "donor": "Infinix XPad 30 (X1102D)  •  XOS 16.3.0.160SP02",
        "highlights_title": "WHY XOS 16.3  •  HIGHLIGHTS",
        "highlights_body": (
            "• AI Writing, AI Gallery, Smart Scan & Circle to Search\n"
            "• AI Call Assistant (Auto-Answer, Live Translation & Summary)\n"
            "• Social Assistant (WhatsApp/Telegram Tools & Peek Mode)\n"
            "• Native Dolby Atmos Audio (Stock RMP2102 DAP)\n"
            "• Battery Health, AI/Custom Charge Limit & Safety Protection\n"
            "• Game Space & Magic Voice Changer\n"
            "• Smart Panel, 3-Finger Float & Partial Screenshots\n"
            "• Native 2-Pane Tablet UI, IPS LCD Timed AOD, DT2W & OTG Always-On\n"
            "• Google Play Store & Permanent TWRP (Fastbootd)"
        ),
    },
    "hios": {
        "title": "Anand's HiOS 16 Port",
        "os_label": "HiOS 16.3 (Android 16)",
        "ported_from": "Ported from Tecno Camon 40 4G (CM5)",
        "donor": "Tecno Camon 40 4G (CM5)  •  HiOS 16.3.0.155SP15",
        "highlights_title": "WHY HiOS 16  •  HIGHLIGHTS",
        "highlights_body": (
            "• AI Writing, AI Gallery, Smart Scan & Circle to Search\n"
            "• AI Call Assistant, Smart Panel & 3-Finger Floating Windows\n"
            "• Native Dolby Atmos Audio (Stock RMP2102 DAP)\n"
            "• Battery Health, AI/Custom Charge Limit & Safety Protection\n"
            "• Game Space & HiOS 16 Control Center (Real-Time Blur)\n"
            "• IPS LCD Timed AOD, DT2W & USB OTG Always-On\n"
            "• Fixed Full-Range Backlight, Video/OMX & Audio\n"
            "• Google Play Store & Permanent TWRP (Fastbootd)"
        ),
    },
}
V = VARIANTS["xos"]


def uleb128(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def align4(buf):
    while len(buf) % 4:
        buf.append(0)


class DexBuilder:
    def __init__(self):
        self.strings = set()
        self.types = set()
        self.protos = set()
        self.fields = set()
        self.methods = set()

    def add_str(self, s):
        self.strings.add(s)
        return s

    def add_type(self, t):
        self.strings.add(t)
        self.types.add(t)
        return t

    def _shorty(self, t):
        return "L" if t[0] in ("L", "[") else t

    def add_proto(self, ret, params=()):
        self.add_type(ret)
        for p in params:
            self.add_type(p)
        self.add_str(self._shorty(ret) + "".join(self._shorty(p) for p in params))
        pt = (ret, tuple(params))
        self.protos.add(pt)
        return pt

    def add_field(self, cls, ftype, name):
        self.add_type(cls); self.add_type(ftype); self.add_str(name)
        ft = (cls, ftype, name)
        self.fields.add(ft)
        return ft

    def add_method(self, cls, name, ret, params=()):
        self.add_type(cls); self.add_str(name)
        pt = self.add_proto(ret, params)
        mt = (cls, pt, name)
        self.methods.add(mt)
        return mt

    def _finalize_ids(self):
        self.s_list = sorted(self.strings, key=lambda s: [ord(c) for c in s])
        self.s_idx = {s: i for i, s in enumerate(self.s_list)}
        self.t_list = sorted(self.types, key=lambda t: self.s_idx[t])
        self.t_idx = {t: i for i, t in enumerate(self.t_list)}
        self.p_list = sorted(self.protos, key=lambda p: (self.t_idx[p[0]], [self.t_idx[x] for x in p[1]]))
        self.p_idx = {p: i for i, p in enumerate(self.p_list)}
        self.f_list = sorted(self.fields, key=lambda f: (self.t_idx[f[0]], self.s_idx[f[2]], self.t_idx[f[1]]))
        self.f_idx = {f: i for i, f in enumerate(self.f_list)}
        self.m_list = sorted(self.methods, key=lambda m: (self.t_idx[m[0]], self.s_idx[m[2]], self.p_idx[m[1]]))
        self.m_idx = {m: i for i, m in enumerate(self.m_list)}

    def encode_code(self, regs, ins, outs, fn):
        ctx = CodeCtx(self)
        insns = fn(ctx)
        assert len(insns) % 2 == 0
        return struct.pack("<HHHHII", regs, ins, outs, 0, 0, len(insns) // 2) + insns

    def build(self, cls_name, super_name, interfaces, direct_methods, virtual_methods):
        self.add_type(cls_name); self.add_type(super_name)
        for iface in interfaces: self.add_type(iface)
        for name, ret, params, *_ in direct_methods: self.add_method(cls_name, name, ret, params)
        for name, ret, params, *_ in virtual_methods: self.add_method(cls_name, name, ret, params)
        self._finalize_ids()

        h = 112
        s_off = h
        t_off = s_off + 4 * len(self.s_list)
        p_off = t_off + 4 * len(self.t_list)
        f_off = p_off + 12 * len(self.p_list)
        m_off = f_off + 8 * len(self.f_list)
        c_off = m_off + 8 * len(self.m_list)
        d_start = c_off + 32

        data = bytearray()
        cur = lambda: d_start + len(data)
        tl_cache = {}
        def put_tl(tlist):
            if not tlist: return 0
            k = tuple(tlist)
            if k in tl_cache: return tl_cache[k]
            align4(data); o = cur()
            data.extend(struct.pack("<I", len(tlist)))
            for t in tlist: data.extend(struct.pack("<H", self.t_idx[t]))
            align4(data); tl_cache[k] = o
            return o
        pp_offs = [put_tl(p[1]) for p in self.p_list]
        if_off = put_tl(interfaces)
        s_offs = []
        for s in self.s_list:
            s_offs.append(cur())
            b = s.encode("utf-8")
            data.extend(uleb128(len(s))); data.extend(b); data.append(0)
        def put_c(r, i, o, fn):
            align4(data); off = cur(); data.extend(self.encode_code(r, i, o, fn)); return off
        dm = sorted((self.m_idx[(cls_name, (ret, tuple(params)), name)], acc, put_c(r, i, o, fn)) for name, ret, params, acc, r, i, o, fn in direct_methods)
        vm = sorted((self.m_idx[(cls_name, (ret, tuple(params)), name)], acc, put_c(r, i, o, fn)) for name, ret, params, acc, r, i, o, fn in virtual_methods)
        cd_off = cur()
        data.extend(uleb128(0)); data.extend(uleb128(0)); data.extend(uleb128(len(dm))); data.extend(uleb128(len(vm)))
        prev = 0
        for mid, acc, co in dm: data.extend(uleb128(mid-prev)); data.extend(uleb128(acc)); data.extend(uleb128(co)); prev = mid
        prev = 0
        for mid, acc, co in vm: data.extend(uleb128(mid-prev)); data.extend(uleb128(acc)); data.extend(uleb128(co)); prev = mid
        align4(data); map_off = cur()
        items = [x for x in [
            (0x0000, 1, 0),
            (0x0001, len(self.s_list), s_off),
            (0x0002, len(self.t_list), t_off),
            (0x0003, len(self.p_list), p_off),
            (0x0004, len(self.f_list), f_off),
            (0x0005, len(self.m_list), m_off),
            (0x0006, 1, c_off),
            (0x1001, len(tl_cache), min(tl_cache.values()) if tl_cache else 0),
            (0x2002, len(self.s_list), s_offs[0]),
            (0x2001, len(dm) + len(vm), dm[0][2]),
            (0x2000, 1, cd_off),
            (0x1000, 1, map_off),
        ] if x[1] > 0]
        items.sort(key=lambda x: x[2])
        data.extend(struct.pack("<I", len(items)))
        for tc, cnt, off in items: data.extend(struct.pack("<HHII", tc, 0, cnt, off))

        out = bytearray(h)
        for o in s_offs: out.extend(struct.pack("<I", o))
        for t in self.t_list: out.extend(struct.pack("<I", self.s_idx[t]))
        for (ret, params), po in zip(self.p_list, pp_offs):
            out.extend(struct.pack("<III", self.s_idx[self._shorty(ret) + "".join(self._shorty(x) for x in params)], self.t_idx[ret], po))
        for cls, ft, nm in self.f_list: out.extend(struct.pack("<HHI", self.t_idx[cls], self.t_idx[ft], self.s_idx[nm]))
        for cls, pr, nm in self.m_list: out.extend(struct.pack("<HHI", self.t_idx[cls], self.p_idx[pr], self.s_idx[nm]))
        out.extend(struct.pack("<IIIIIIII", self.t_idx[cls_name], 1, self.t_idx[super_name], if_off, 0xFFFFFFFF, 0, cd_off, 0))
        out.extend(data)
        fsz = len(out)
        struct.pack_into("<IIIIIIIIIIIIIIIIIIII", out, 32, fsz, 112, 0x12345678, 0, 0, map_off,
                         len(self.s_list), s_off, len(self.t_list), t_off, len(self.p_list), p_off,
                         len(self.f_list), f_off, len(self.m_list), m_off, 1, c_off, fsz - d_start, d_start)
        out[0:8] = b"dex\n035\x00"
        out[12:32] = hashlib.sha1(out[32:]).digest()
        struct.pack_into("<I", out, 8, zlib.adler32(out[12:]) & 0xFFFFFFFF)
        return bytes(out)


class CodeCtx:
    def __init__(self, db):
        self.db = db; self.buf = bytearray(); self.labels = {}; self.fixups = []
    def label(self, n): self.labels[n] = len(self.buf) // 2
    def _finish(self):
        for pos, lbl in self.fixups:
            struct.pack_into("<h", self.buf, pos + 2, self.labels[lbl] - (pos // 2))
        return bytes(self.buf)
    def ret_void(self): self.buf.extend(b"\x0e\x00")
    def ret_int(self, v): self.buf.extend(struct.pack("<BB", 0x0F, v))
    def ret_obj(self, v): self.buf.extend(struct.pack("<BB", 0x11, v))
    def const4(self, v, val): self.buf.extend(struct.pack("<BB", 0x12, ((val & 0xF) << 4) | (v & 0xF)))
    def const16(self, v, val): self.buf.extend(struct.pack("<BBh", 0x13, v, val))
    def const32(self, v, val): self.buf.extend(struct.pack("<BBi", 0x14, v, val))
    def float_const(self, v, f): self.const32(v, struct.unpack("<i", struct.pack("<f", f))[0])
    def const_str(self, v, s): self.buf.extend(struct.pack("<BBH", 0x1A, v, self.db.s_idx[s]))
    def move_obj_16(self, d, s): self.buf.extend(struct.pack("<BBHH", 0x09, 0, d, s))
    def move_int_16(self, d, s): self.buf.extend(struct.pack("<BBHH", 0x03, 0, d, s))
    def move_res(self, v): self.buf.extend(struct.pack("<BB", 0x0A, v))
    def move_res_obj(self, v): self.buf.extend(struct.pack("<BB", 0x0C, v))
    def new_inst(self, v, t): self.buf.extend(struct.pack("<BBH", 0x22, v, self.db.t_idx[t]))
    def check_cast(self, v, t): self.buf.extend(struct.pack("<BBH", 0x1F, v, self.db.t_idx[t]))
    def iget_int(self, d, o, c, ft, n): self.buf.extend(struct.pack("<BBH", 0x52, ((o & 0xF) << 4) | (d & 0xF), self.db.f_idx[(c, ft, n)]))
    def and_int_lit16(self, d, s, lit): self.buf.extend(struct.pack("<BBH", 0xD5, ((s & 0xF) << 4) | (d & 0xF), lit & 0xFFFF))
    def int_to_float(self, d, s): self.buf.extend(struct.pack("<BB", 0x82, ((s & 0xF) << 4) | (d & 0xF)))
    def mul_float_2addr(self, d, s): self.buf.extend(struct.pack("<BB", 0xC8, ((s & 0xF) << 4) | (d & 0xF)))
    def float_to_int(self, d, s): self.buf.extend(struct.pack("<BB", 0x87, ((s & 0xF) << 4) | (d & 0xF)))
    def if_eqz(self, v, lbl): self.fixups.append((len(self.buf), lbl)); self.buf.extend(struct.pack("<BBh", 0x38, v, 0))
    def if_ne(self, a, b, lbl): self.fixups.append((len(self.buf), lbl)); self.buf.extend(struct.pack("<BBh", 0x33, ((b & 0xF) << 4) | (a & 0xF), 0))
    def goto(self, lbl): self.fixups.append((len(self.buf), lbl)); self.buf.extend(struct.pack("<BBh", 0x29, 0, 0))
    def _inv(self, op, c, n, r, p, a):
        mi = self.db.m_idx[(c, (r, tuple(p)), n)]
        for x in a: assert 0 <= x < 16, f"reg {x} >= 16 in {c}->{n}"
        a5 = a + [0] * (5 - len(a))
        self.buf.extend(struct.pack("<BBHBB", op, (len(a) << 4) | a5[4], mi, (a5[1] << 4) | a5[0], (a5[3] << 4) | a5[2]))
    def invoke_virtual(self, c, n, r, p, a): self._inv(0x6E, c, n, r, p, a)
    def invoke_direct(self, c, n, r, p, a): self._inv(0x70, c, n, r, p, a)
    def invoke_static(self, c, n, r, p, a): self._inv(0x71, c, n, r, p, a)
    def _invr(self, op, c, n, r, p, f, cnt): self.buf.extend(struct.pack("<BBHH", op, cnt, self.db.m_idx[(c, (r, tuple(p)), n)], f))
    def invoke_super_range(self, c, n, r, p, f, cnt): self._invr(0x75, c, n, r, p, f, cnt)
    def invoke_direct_range(self, c, n, r, p, f, cnt): self._invr(0x76, c, n, r, p, f, cnt)


def build_dex():
    db = DexBuilder()
    ACT = "Landroid/app/Activity;"
    AB = "Landroid/app/ActionBar;"
    CTX = "Landroid/content/Context;"
    OBJ = "Ljava/lang/Object;"
    STR = "Ljava/lang/String;"
    CS = "Ljava/lang/CharSequence;"
    INT = "Landroid/content/Intent;"
    CN = "Landroid/content/ComponentName;"
    PM = "Landroid/content/pm/PackageManager;"
    URI = "Landroid/net/Uri;"
    BUNDLE = "Landroid/os/Bundle;"
    RES = "Landroid/content/res/Resources;"
    CFG = "Landroid/content/res/Configuration;"
    DM = "Landroid/util/DisplayMetrics;"
    VIEW = "Landroid/view/View;"
    OCL = "Landroid/view/View$OnClickListener;"
    WIN = "Landroid/view/Window;"
    SV = "Landroid/widget/ScrollView;"
    LL = "Landroid/widget/LinearLayout;"
    LLP = "Landroid/widget/LinearLayout$LayoutParams;"
    VGP = "Landroid/view/ViewGroup$LayoutParams;"
    TV = "Landroid/widget/TextView;"
    IV = "Landroid/widget/ImageView;"
    AM = "Landroid/content/res/AssetManager;"
    IS = "Ljava/io/InputStream;"
    BF = "Landroid/graphics/BitmapFactory;"
    BMP = "Landroid/graphics/Bitmap;"
    GD = "Landroid/graphics/drawable/GradientDrawable;"
    DR = "Landroid/graphics/drawable/Drawable;"
    TF = "Landroid/graphics/Typeface;"
    CM = "Landroid/content/ClipboardManager;"
    CD = "Landroid/content/ClipData;"
    TOAST = "Landroid/widget/Toast;"

    for m in [
        (ACT, "<init>", "V", ()), (ACT, "onCreate", "V", (BUNDLE,)), (ACT, "setContentView", "V", (VIEW,)),
        (ACT, "getResources", RES, ()), (ACT, "getWindow", WIN, ()), (ACT, "getActionBar", AB, ()),
        (AB, "hide", "V", ()), (ACT, "getAssets", AM, ()), (ACT, "getPackageManager", PM, ()),
        (ACT, "getSystemService", OBJ, (STR,)), (ACT, "startActivity", "V", (INT,)),
        (AM, "open", IS, (STR,)), (BF, "decodeStream", BMP, (IS,)), (IS, "close", "V", ()),
        (IV, "<init>", "V", (CTX,)), (IV, "setImageBitmap", "V", (BMP,)), (IV, "setLayoutParams", "V", (VGP,)),
        (WIN, "setStatusBarColor", "V", ("I",)), (WIN, "setNavigationBarColor", "V", ("I",)), (WIN, "getDecorView", VIEW, ()),
        (VIEW, "setSystemUiVisibility", "V", ("I",)), (VIEW, "getId", "I", ()), (VIEW, "<init>", "V", (CTX,)),
        (VIEW, "setBackgroundColor", "V", ("I",)), (VIEW, "setLayoutParams", "V", (VGP,)),
        (RES, "getConfiguration", CFG, ()), (RES, "getDisplayMetrics", DM, ()),
        (SV, "<init>", "V", (CTX,)), (SV, "setBackgroundColor", "V", ("I",)),
        (SV, "setFitsSystemWindows", "V", ("Z",)), (SV, "addView", "V", (VIEW,)),
        (LL, "<init>", "V", (CTX,)), (LL, "setOrientation", "V", ("I",)), (LL, "setGravity", "V", ("I",)),
        (LL, "setPadding", "V", ("I", "I", "I", "I")), (LL, "setBackground", "V", (DR,)),
        (LL, "setLayoutParams", "V", (VGP,)), (LL, "addView", "V", (VIEW,)),
        (LL, "setOnClickListener", "V", (OCL,)), (LL, "setId", "V", ("I",)),
        (LL, "setClickable", "V", ("Z",)), (LL, "setFocusable", "V", ("Z",)),
        (LLP, "<init>", "V", ("I", "I")), (LLP, "<init>", "V", ("I", "I", "F")),
        (LLP, "setMargins", "V", ("I", "I", "I", "I")),
        (TV, "<init>", "V", (CTX,)), (TV, "setText", "V", (CS,)), (TV, "setTextSize", "V", ("F",)),
        (TV, "setTextColor", "V", ("I",)), (TV, "setTypeface", "V", (TF, "I")),
        (TV, "setPadding", "V", ("I", "I", "I", "I")), (TV, "setLineSpacing", "V", ("F", "F")),
        (TV, "setGravity", "V", ("I",)), (TV, "setBackground", "V", (DR,)),
        (TV, "setLayoutParams", "V", (VGP,)), (TV, "setOnClickListener", "V", (OCL,)),
        (TV, "setId", "V", ("I",)), (TV, "setClickable", "V", ("Z",)), (TV, "setFocusable", "V", ("Z",)),
        (GD, "<init>", "V", ()), (GD, "setColor", "V", ("I",)), (GD, "setCornerRadius", "V", ("F",)),
        (GD, "setStroke", "V", ("I", "I")),
        (INT, "<init>", "V", (STR, URI)), (INT, "resolveActivity", CN, (PM,)),
        (URI, "parse", URI, (STR,)), (CD, "newPlainText", CD, (CS, CS)), (CM, "setPrimaryClip", "V", (CD,)),
        (TOAST, "makeText", TOAST, (CTX, CS, "I")), (TOAST, "show", "V", ()),
    ]:
        db.add_method(*m)
    db.add_field(CFG, "I", "uiMode")
    db.add_field(DM, "F", "density")

    LINKS = [
        (1, "Portfolio", "anandgonaboyina.vercel.app", "https://anandgonaboyina.vercel.app/", "ic_web.png"),
        (2, "YouTube (Anand Builds)", "youtube.com/@anandbuildstech", "https://youtube.com/@anandbuildstech?si=A1tHfOQRHA1nyAAs", "ic_yt.png"),
        (3, "LinkedIn", "linkedin.com/in/anand-kumar-gonaboyina", "https://www.linkedin.com/in/anand-kumar-gonaboyina-b63946378/", "ic_li.png"),
        (4, "Telegram (Support & Updates)", "t.me/gAnandKumar", "https://t.me/gAnandKumar", "ic_tg.png"),
        (5, "ROM Downloads (SourceForge)", "sourceforge.net/projects/project-realmepad", SF_PUBLIC_URL, "ic_sf.png"),
    ]
    for s in [
        "clipboard", "android.intent.action.VIEW", "UPI", UPI_ID, UPI_URI,
        f"UPI ID copied: {UPI_ID}", "No UPI app found — UPI ID copied!",
        "avatar.png", "upi_qr.png",
        "About Port & Maintainer", V["title"],
        V["os_label"], V["ported_from"],
        "Channel", "Support Group", TG_CHANNEL_URL, TG_GROUP_URL,
        "PORT & MAINTAINER", "Maintainer", "Anand (Gonaboyina Anand Kumar) — Student at NIT Goa",
        "Donor ROM", V["donor"],
        "Device", "Realme Pad (RMP2102 LTE / RMP2103 Wi-Fi)  |  Stock A11 Vendor",
        "About", "Started as a personal project to breathe new life into my older study tablet stuck on limited Android 11 features. Built by a full-stack developer and tech hobbyist who loves pushing hardware further.",
        V["highlights_title"],
        V["highlights_body"],
        "LINKS & COMMUNITY",
        "SUPPORT & DONATE",
        "Like this port? Buy me a coffee ♥",
        "Scan the QR code with any UPI app, or tap below to pay directly.",
        f"UPI: {UPI_ID}",
        "Pay via UPI App", "Copy UPI ID",
        "Link", "No app to open link — URL copied!",
    ] + [x for l in LINKS for x in (l[1], l[2], l[3], l[4])]:
        db.add_str(s)

    def emit_init(c):
        c.invoke_direct(ACT, "<init>", "V", (), [0]); c.ret_void(); return c._finish()

    def emit_dp(c):
        c.invoke_virtual(ACT, "getResources", RES, (), [1]); c.move_res_obj(0)
        c.invoke_virtual(RES, "getDisplayMetrics", DM, (), [0]); c.move_res_obj(0)
        c.iget_int(0, 0, DM, "F", "density")
        c.int_to_float(2, 2); c.mul_float_2addr(0, 2); c.float_to_int(0, 0); c.ret_int(0)
        return c._finish()

    def emit_cb(c):
        c.new_inst(0, GD); c.invoke_direct(GD, "<init>", "V", (), [0])
        c.invoke_virtual(GD, "setColor", "V", ("I",), [0, 3])
        c.invoke_direct(CLS, "dp", "I", ("I",), [2, 5]); c.move_res(1)
        c.int_to_float(1, 1); c.invoke_virtual(GD, "setCornerRadius", "V", ("F",), [0, 1])
        c.if_eqz(6, "ns")
        c.invoke_direct(CLS, "dp", "I", ("I",), [2, 6]); c.move_res(1)
        c.invoke_virtual(GD, "setStroke", "V", ("I", "I"), [0, 1, 4])
        c.label("ns"); c.ret_obj(0); return c._finish()

    def emit_mt(c):
        c.new_inst(0, TV); c.invoke_direct(TV, "<init>", "V", (CTX,), [0, 2])
        c.invoke_virtual(TV, "setText", "V", (CS,), [0, 3])
        c.invoke_virtual(TV, "setTextSize", "V", ("F",), [0, 4])
        c.invoke_virtual(TV, "setTextColor", "V", ("I",), [0, 5])
        c.if_eqz(6, "nb"); c.const4(1, 0); c.invoke_virtual(TV, "setTypeface", "V", (TF, "I"), [0, 1, 6])
        c.label("nb"); c.ret_obj(0); return c._finish()

    def emit_load_asset_iv(c):
        # regs: v0..v3, ins: v4=this, v5=assetName, v6=sizeDp
        c.invoke_virtual(ACT, "getAssets", AM, (), [4]); c.move_res_obj(0)
        c.invoke_virtual(AM, "open", IS, (STR,), [0, 5]); c.move_res_obj(0)
        c.invoke_static(BF, "decodeStream", BMP, (IS,), [0]); c.move_res_obj(1)
        c.invoke_virtual(IS, "close", "V", (), [0])
        c.new_inst(0, IV); c.invoke_direct(IV, "<init>", "V", (CTX,), [0, 4])
        c.invoke_virtual(IV, "setImageBitmap", "V", (BMP,), [0, 1])
        c.invoke_direct(CLS, "dp", "I", ("I",), [4, 6]); c.move_res(2)
        c.new_inst(3, LLP); c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [3, 2, 2])
        c.invoke_virtual(IV, "setLayoutParams", "V", (VGP,), [0, 3])
        c.ret_obj(0); return c._finish()

    def emit_ai(c):
        # regs: v0..v7, ins: v8=this, v9=parent, v10=label, v11=value, v12=lCol, v13=vCol, v14=dCol, v15=addDiv
        c.const4(0, 0)
        c.move_obj_16(1, 8); c.move_obj_16(2, 10); c.float_const(3, 11.5); c.move_int_16(4, 12); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [9, 6])
        c.move_obj_16(1, 8); c.move_obj_16(2, 11); c.float_const(3, 14.0); c.move_int_16(4, 13); c.const4(5, 0)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.const4(1, 3); c.invoke_direct(CLS, "dp", "I", ("I",), [8, 1]); c.move_res(1)
        c.const16(2, 10); c.invoke_direct(CLS, "dp", "I", ("I",), [8, 2]); c.move_res(2)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [6, 0, 1, 0, 2])
        c.float_const(1, 2.0); c.float_const(2, 1.18); c.invoke_virtual(TV, "setLineSpacing", "V", ("F", "F"), [6, 1, 2])
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [9, 6])
        c.if_eqz(15, "ei")
        c.new_inst(6, VIEW); c.invoke_direct(VIEW, "<init>", "V", (CTX,), [6, 8])
        c.invoke_virtual(VIEW, "setBackgroundColor", "V", ("I",), [6, 14])
        c.new_inst(7, LLP); c.const4(1, -1); c.const4(2, 1); c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [7, 1, 2])
        c.const16(1, 10); c.invoke_direct(CLS, "dp", "I", ("I",), [8, 1]); c.move_res(1)
        c.invoke_virtual(LLP, "setMargins", "V", ("I", "I", "I", "I"), [7, 0, 0, 0, 1])
        c.invoke_virtual(VIEW, "setLayoutParams", "V", (VGP,), [6, 7])
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [9, 6])
        c.label("ei"); c.ret_void(); return c._finish()

    def emit_al(c):
        # Link row with horizontal icon badge on LEFT!
        # regs: v0..v7, ins: v8=this, v9=parent, v10=id, v11=title, v12=sub, v13=iconAsset, v14=tCol, v15=accCol, v16=dCol, v17=addDiv
        c.new_inst(6, LL); c.invoke_direct(LL, "<init>", "V", (CTX,), [6, 8])
        c.const4(0, 0); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [6, 0])
        c.const16(0, 16); c.invoke_virtual(LL, "setGravity", "V", ("I",), [6, 0])  # CENTER_VERTICAL
        c.invoke_virtual(LL, "setId", "V", ("I",), [6, 10])
        c.const4(0, 1); c.invoke_virtual(LL, "setClickable", "V", ("Z",), [6, 0]); c.invoke_virtual(LL, "setFocusable", "V", ("Z",), [6, 0])
        c.invoke_virtual(LL, "setOnClickListener", "V", (OCL,), [6, 8])
        c.const16(1, 11); c.invoke_direct(CLS, "dp", "I", ("I",), [8, 1]); c.move_res(1)
        c.const4(0, 0); c.invoke_virtual(LL, "setPadding", "V", ("I", "I", "I", "I"), [6, 0, 1, 0, 1])
        # icon ImageView (36dp)
        c.move_obj_16(1, 8); c.move_obj_16(2, 13); c.const16(3, 36)
        c.invoke_direct_range(CLS, "li", IV, (STR, "I"), 1, 3); c.move_res_obj(7)
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [6, 7])
        # right column
        c.new_inst(7, LL); c.invoke_direct(LL, "<init>", "V", (CTX,), [7, 8])
        c.const4(0, 1); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [7, 0])
        c.const16(1, 14); c.invoke_direct(CLS, "dp", "I", ("I",), [8, 1]); c.move_res(1)
        c.const4(0, 0); c.invoke_virtual(LL, "setPadding", "V", ("I", "I", "I", "I"), [7, 1, 0, 0, 0])
        # title
        c.move_obj_16(1, 8); c.move_obj_16(2, 11); c.float_const(3, 14.5); c.move_int_16(4, 14); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(0)
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 0])
        # sub
        c.move_obj_16(1, 8); c.move_obj_16(2, 12); c.float_const(3, 12.0); c.move_int_16(4, 15); c.const4(5, 0)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(0)
        c.const4(1, 2); c.invoke_direct(CLS, "dp", "I", ("I",), [8, 1]); c.move_res(1)
        c.const4(2, 0); c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 1, 2, 2])
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 0])
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [6, 7])
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [9, 6])
        c.if_eqz(17, "el")
        c.new_inst(6, VIEW); c.invoke_direct(VIEW, "<init>", "V", (CTX,), [6, 8])
        c.move_int_16(1, 16); c.invoke_virtual(VIEW, "setBackgroundColor", "V", ("I",), [6, 1])
        c.new_inst(7, LLP); c.const4(1, -1); c.const4(2, 1); c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [7, 1, 2])
        c.invoke_virtual(VIEW, "setLayoutParams", "V", (VGP,), [6, 7])
        c.invoke_virtual(LL, "addView", "V", (VIEW,), [9, 6])
        c.label("el"); c.ret_void(); return c._finish()

    def emit_ou(c):
        # regs: v0..v3, ins: v4=this, v5=url (safe resolveActivity check + clipboard fallback!)
        c.invoke_static(URI, "parse", URI, (STR,), [5]); c.move_res_obj(0)
        c.const_str(2, "android.intent.action.VIEW")
        c.new_inst(1, INT); c.invoke_direct(INT, "<init>", "V", (STR, URI), [1, 2, 0])
        c.invoke_virtual(ACT, "getPackageManager", PM, (), [4]); c.move_res_obj(2)
        c.invoke_virtual(INT, "resolveActivity", CN, (PM,), [1, 2]); c.move_res_obj(2)
        c.if_eqz(2, "no_app")
        c.invoke_virtual(ACT, "startActivity", "V", (INT,), [4, 1]); c.ret_void()
        c.label("no_app")
        c.const_str(1, "clipboard")
        c.invoke_virtual(ACT, "getSystemService", OBJ, (STR,), [4, 1]); c.move_res_obj(1)
        c.check_cast(1, CM)
        c.const_str(2, "Link")
        c.invoke_static(CD, "newPlainText", CD, (CS, CS), [2, 5]); c.move_res_obj(2)
        c.invoke_virtual(CM, "setPrimaryClip", "V", (CD,), [1, 2])
        c.const_str(2, "No app to open link — URL copied!")
        c.const4(3, 0); c.invoke_static(TOAST, "makeText", TOAST, (CTX, CS, "I"), [4, 2, 3]); c.move_res_obj(1)
        c.invoke_virtual(TOAST, "show", "V", (), [1]); c.ret_void()
        return c._finish()

    def emit_copy_upi(c):
        # ins: v4=this, v5=toastMsg
        c.const_str(1, "clipboard")
        c.invoke_virtual(ACT, "getSystemService", OBJ, (STR,), [4, 1]); c.move_res_obj(1)
        c.check_cast(1, CM)
        c.const_str(2, "UPI"); c.const_str(3, UPI_ID)
        c.invoke_static(CD, "newPlainText", CD, (CS, CS), [2, 3]); c.move_res_obj(2)
        c.invoke_virtual(CM, "setPrimaryClip", "V", (CD,), [1, 2])
        c.const4(3, 0); c.invoke_static(TOAST, "makeText", TOAST, (CTX, CS, "I"), [4, 5, 3]); c.move_res_obj(1)
        c.invoke_virtual(TOAST, "show", "V", (), [1]); c.ret_void()
        return c._finish()

    def emit_onclick(c):
        # regs: v0..v3, ins: v4=this, v5=view
        c.invoke_virtual(VIEW, "getId", "I", (), [5]); c.move_res(0)
        for lid, _, _, url, _ in LINKS:
            c.const4(1, lid); c.if_ne(0, 1, f"n{lid}")
            c.const_str(1, url); c.invoke_direct(CLS, "ou", "V", (STR,), [4, 1]); c.ret_void()
            c.label(f"n{lid}")
        # id=6: Pay via UPI App (safe resolveActivity check + fallback copy!)
        c.const4(1, 6); c.if_ne(0, 1, "n6")
        c.const_str(1, UPI_URI); c.invoke_static(URI, "parse", URI, (STR,), [1]); c.move_res_obj(1)
        c.const_str(2, "android.intent.action.VIEW")
        c.new_inst(3, INT); c.invoke_direct(INT, "<init>", "V", (STR, URI), [3, 2, 1])
        c.invoke_virtual(ACT, "getPackageManager", PM, (), [4]); c.move_res_obj(1)
        c.invoke_virtual(INT, "resolveActivity", CN, (PM,), [3, 1]); c.move_res_obj(1)
        c.if_eqz(1, "no_upi")
        c.invoke_virtual(ACT, "startActivity", "V", (INT,), [4, 3]); c.ret_void()
        c.label("no_upi")
        c.const_str(1, "No UPI app found — UPI ID copied!")
        c.invoke_direct(CLS, "cu", "V", (STR,), [4, 1]); c.ret_void()
        c.label("n6")
        # id=7: Copy UPI ID
        c.const4(1, 7); c.if_ne(0, 1, "n7")
        c.const_str(1, f"UPI ID copied: {UPI_ID}")
        c.invoke_direct(CLS, "cu", "V", (STR,), [4, 1]); c.ret_void()
        c.label("n7")
        # id=8: Telegram Channel (Project Realme Pad)
        c.const16(1, 8); c.if_ne(0, 1, "n8")
        c.const_str(1, TG_CHANNEL_URL); c.invoke_direct(CLS, "ou", "V", (STR,), [4, 1]); c.ret_void()
        c.label("n8")
        # id=9: Telegram Support Group
        c.const16(1, 9); c.if_ne(0, 1, "end")
        c.const_str(1, TG_GROUP_URL); c.invoke_direct(CLS, "ou", "V", (STR,), [4, 1])
        c.label("end"); c.ret_void(); return c._finish()

    def emit_oncreate(c):
        # v10=bg, v11=cardBg, v12=titleCol, v13=subCol, v14=accent, v15=divCol, v16=upiBg, v17=upiStroke
        # v18=sv, v19=root, v20=card, v21=tmp, v22=lp, ins: v23=this, v24=bundle
        def dp_to(dst, px):
            c.const16(0, px); c.move_obj_16(1, 23)
            c.invoke_direct(CLS, "dp", "I", ("I",), [1, 0]); c.move_res(dst)
        def addv(p, ch):
            c.move_obj_16(1, p); c.move_obj_16(2, ch); c.invoke_virtual(LL, "addView", "V", (VIEW,), [1, 2])
        def mktv(txt, sp, colr, bold, dst):
            c.move_obj_16(1, 23); c.const_str(2, txt); c.float_const(3, sp); c.move_int_16(4, colr); c.const4(5, bold)
            c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(dst)
        def new_card(ph, pv, bg_r, st_r, rad=18, st_dp=1, orient=1):
            c.new_inst(20, LL); c.move_obj_16(0, 20); c.move_obj_16(1, 23)
            c.invoke_direct(LL, "<init>", "V", (CTX,), [0, 1])
            c.const4(2, orient); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [0, 2])
            dp_to(2, ph); dp_to(3, pv); c.move_obj_16(0, 20)
            c.invoke_virtual(LL, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 3, 2, 3])
            c.move_obj_16(1, 23); c.move_int_16(2, bg_r); c.move_int_16(3, st_r); c.const16(4, rad); c.const4(5, st_dp)
            c.invoke_direct_range(CLS, "cb", GD, ("I", "I", "I", "I"), 1, 5); c.move_res_obj(0)
            c.move_obj_16(1, 20); c.invoke_virtual(LL, "setBackground", "V", (DR,), [1, 0])
        def attach_card(mb):
            c.new_inst(22, LLP); c.move_obj_16(0, 22); c.const4(2, -1); c.const4(3, -2)
            c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [0, 2, 3])
            if mb:
                dp_to(4, mb); c.const4(0, 0); c.move_obj_16(1, 22)
                c.invoke_virtual(LLP, "setMargins", "V", ("I", "I", "I", "I"), [1, 0, 0, 0, 4])
            c.move_obj_16(1, 20); c.move_obj_16(2, 22); c.invoke_virtual(LL, "setLayoutParams", "V", (VGP,), [1, 2])
            addv(19, 20)

        c.invoke_super_range(ACT, "onCreate", "V", (BUNDLE,), 23, 2)
        c.move_obj_16(1, 23); c.invoke_virtual(ACT, "getResources", RES, (), [1]); c.move_res_obj(0)
        c.invoke_virtual(RES, "getConfiguration", CFG, (), [0]); c.move_res_obj(0)
        c.iget_int(0, 0, CFG, "I", "uiMode"); c.and_int_lit16(0, 0, 0x30); c.const16(1, 0x20)
        c.if_ne(0, 1, "lm")
        # Dark palette
        c.const32(10, -15724523)  # #FF101215 bg
        c.const32(11, -14868957)  # #FF1D1F23 card
        c.const32(12, -526345)    # #FFF7F7F7 title
        c.const32(13, -5592406)   # #FFAAAAAA sub
        c.const32(14, -10112257)  # #FF65B2FF accent
        c.const32(15, -13882324)  # #FF2C2E32 div/stroke
        c.const32(16, -14734540)  # #FF1F2B34 warm-blue highlighted donate card
        c.const32(17, -10112257)  # accent border
        c.goto("pok")
        c.label("lm")
        # Light palette
        c.const32(10, -657415)    # #FFF5F7F9 bg
        c.const32(11, -1)         # #FFFFFFFF card
        c.const32(12, -15395563)  # #FF151515 title
        c.const32(13, -10724260)  # #FF5C5C5C sub
        c.const32(14, -16154663)  # #FF097ED9 accent
        c.const32(15, -1644826)   # #FFE6E6E6 div/stroke
        c.const32(16, -985601)    # #FFF0F6FF highlighted donate card
        c.const32(17, -16154663)  # accent border
        c.label("pok")

        c.move_obj_16(1, 23); c.invoke_virtual(ACT, "getWindow", WIN, (), [1]); c.move_res_obj(0)
        c.move_int_16(1, 10); c.invoke_virtual(WIN, "setStatusBarColor", "V", ("I",), [0, 1])
        c.invoke_virtual(WIN, "setNavigationBarColor", "V", ("I",), [0, 1])
        c.const32(2, -657415); c.if_ne(10, 2, "no_lsb")
        c.invoke_virtual(WIN, "getDecorView", VIEW, (), [0]); c.move_res_obj(0)
        c.const16(1, 0x2000); c.invoke_virtual(VIEW, "setSystemUiVisibility", "V", ("I",), [0, 1])
        c.label("no_lsb")

        c.move_obj_16(1, 23); c.invoke_virtual(ACT, "getActionBar", AB, (), [1]); c.move_res_obj(0)
        c.if_eqz(0, "noab"); c.invoke_virtual(AB, "hide", "V", (), [0]); c.label("noab")

        c.new_inst(18, SV); c.move_obj_16(0, 18); c.move_obj_16(1, 23)
        c.invoke_direct(SV, "<init>", "V", (CTX,), [0, 1])
        c.move_int_16(1, 10); c.invoke_virtual(SV, "setBackgroundColor", "V", ("I",), [0, 1])
        c.const4(1, 1); c.invoke_virtual(SV, "setFitsSystemWindows", "V", ("Z",), [0, 1])

        c.new_inst(19, LL); c.move_obj_16(0, 19); c.move_obj_16(1, 23)
        c.invoke_direct(LL, "<init>", "V", (CTX,), [0, 1])
        c.const4(2, 1); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [0, 2])
        dp_to(2, 18); dp_to(3, 46); dp_to(4, 36); c.move_obj_16(0, 19)
        c.invoke_virtual(LL, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 3, 2, 4])
        c.move_obj_16(0, 18); c.move_obj_16(1, 19); c.invoke_virtual(SV, "addView", "V", (VIEW,), [0, 1])

        # Page header
        mktv("About Port & Maintainer", 24.0, 12, 1, 21)
        dp_to(2, 4); dp_to(3, 14); c.const4(4, 0); c.move_obj_16(0, 21)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 4, 4, 3])
        addv(19, 21)

        # === HORIZONTAL HERO CARD (BIG 104dp avatar on LEFT, text on RIGHT!) ===
        new_card(18, 18, 11, 15, rad=20, st_dp=1, orient=0)
        c.move_obj_16(0, 20); c.const16(1, 16); c.invoke_virtual(LL, "setGravity", "V", ("I",), [0, 1])
        # Avatar LEFT (104dp)
        c.move_obj_16(1, 23); c.const_str(2, "avatar.png"); c.const16(3, 104)
        c.invoke_direct_range(CLS, "li", IV, (STR, "I"), 1, 3); c.move_res_obj(21)
        addv(20, 21)
        # Right text column
        c.new_inst(21, LL); c.move_obj_16(0, 21); c.move_obj_16(1, 23)
        c.invoke_direct(LL, "<init>", "V", (CTX,), [0, 1])
        c.const4(2, 1); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [0, 2])
        dp_to(2, 16); c.const4(3, 0); c.move_obj_16(0, 21)
        c.invoke_virtual(LL, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 3, 3, 3])
        mktv(V["title"], 20.0, 12, 1, 22); addv(21, 22)
        mktv(V["os_label"], 13.5, 14, 1, 22)
        dp_to(2, 4); c.const4(3, 0); c.move_obj_16(0, 22)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 3, 2, 3, 3]); addv(21, 22)
        mktv(V["ported_from"], 12.5, 13, 0, 22)
        dp_to(2, 2); c.const4(3, 0); c.move_obj_16(0, 22)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 3, 2, 3, 3]); addv(21, 22)

        # Two Telegram pill buttons inside Hero/Profile card right below "Ported from ..."
        c.new_inst(22, LL); c.move_obj_16(0, 22); c.move_obj_16(1, 23)
        c.invoke_direct(LL, "<init>", "V", (CTX,), [0, 1])
        c.const4(2, 0); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [0, 2])
        c.new_inst(7, LLP); c.const4(2, -1); c.const4(3, -2)
        c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [7, 2, 3])
        dp_to(2, 10); c.const4(3, 0)
        c.invoke_virtual(LLP, "setMargins", "V", ("I", "I", "I", "I"), [7, 3, 2, 3, 3])
        c.move_obj_16(0, 22); c.invoke_virtual(LL, "setLayoutParams", "V", (VGP,), [0, 7])

        # Button: Channel (id=8, filled Telegram blue #FF229ED9)
        c.move_obj_16(1, 23); c.const_str(2, "Channel"); c.float_const(3, 12.5); c.const32(4, -1); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.const16(0, 17); c.invoke_virtual(TV, "setGravity", "V", ("I",), [6, 0])
        c.const16(0, 8); c.invoke_virtual(TV, "setId", "V", ("I",), [6, 0])
        c.const4(0, 1); c.invoke_virtual(TV, "setClickable", "V", ("Z",), [6, 0]); c.invoke_virtual(TV, "setFocusable", "V", ("Z",), [6, 0])
        c.move_obj_16(0, 23); c.invoke_virtual(TV, "setOnClickListener", "V", (OCL,), [6, 0])
        dp_to(2, 12); dp_to(3, 7)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [6, 2, 3, 2, 3])
        c.move_obj_16(1, 23); c.const32(2, -14508327); c.const4(3, 0); c.const16(4, 18); c.const4(5, 0)  # #FF229ED9
        c.invoke_direct_range(CLS, "cb", GD, ("I", "I", "I", "I"), 1, 5); c.move_res_obj(0)
        c.invoke_virtual(TV, "setBackground", "V", (DR,), [6, 0])
        c.new_inst(7, LLP); c.const4(0, -2); c.const4(1, -2)
        c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [7, 0, 1])
        dp_to(2, 8); c.const4(3, 0); c.invoke_virtual(LLP, "setMargins", "V", ("I", "I", "I", "I"), [7, 3, 3, 2, 3])
        c.invoke_virtual(TV, "setLayoutParams", "V", (VGP,), [6, 7])
        c.move_obj_16(7, 22); c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 6])

        # Button: Support Group (id=9, outlined #FF229ED9)
        c.move_obj_16(1, 23); c.const_str(2, "Support Group"); c.float_const(3, 12.5); c.const32(4, -14508327); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.const16(0, 17); c.invoke_virtual(TV, "setGravity", "V", ("I",), [6, 0])
        c.const16(0, 9); c.invoke_virtual(TV, "setId", "V", ("I",), [6, 0])
        c.const4(0, 1); c.invoke_virtual(TV, "setClickable", "V", ("Z",), [6, 0]); c.invoke_virtual(TV, "setFocusable", "V", ("Z",), [6, 0])
        c.move_obj_16(0, 23); c.invoke_virtual(TV, "setOnClickListener", "V", (OCL,), [6, 0])
        dp_to(2, 12); dp_to(3, 7)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [6, 2, 3, 2, 3])
        c.move_obj_16(1, 23); c.move_int_16(2, 11); c.const32(3, -14508327); c.const16(4, 18); c.const4(5, 1)
        c.invoke_direct_range(CLS, "cb", GD, ("I", "I", "I", "I"), 1, 5); c.move_res_obj(0)
        c.invoke_virtual(TV, "setBackground", "V", (DR,), [6, 0])
        c.new_inst(7, LLP); c.const4(0, -2); c.const4(1, -2)
        c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [7, 0, 1])
        c.invoke_virtual(TV, "setLayoutParams", "V", (VGP,), [6, 7])
        c.move_obj_16(7, 22); c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 6])

        addv(21, 22)
        addv(20, 21)
        attach_card(18)

        # === PORT & MAINTAINER CARD (MOVED ABOVE SUPPORT & DONATE!) ===
        mktv("PORT & MAINTAINER", 11.5, 14, 1, 21)
        dp_to(2, 6); dp_to(3, 6); c.const4(4, 0); c.move_obj_16(0, 21)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 4, 4, 3]); addv(19, 21)

        new_card(18, 16, 11, 15, rad=18, st_dp=1, orient=1)
        for lbl, val, ad in [
            ("Maintainer", "Anand (Gonaboyina Anand Kumar) — Student at NIT Goa", 1),
            ("Donor ROM", V["donor"], 1),
            ("Device", "Realme Pad (RMP2102 LTE / RMP2103 Wi-Fi)  |  Stock A11 Vendor", 1),
            ("About", "Started as a personal project to breathe new life into my older study tablet stuck on limited Android 11 features. Built by a full-stack developer and tech hobbyist who loves pushing hardware further.", 0),
        ]:
            c.move_obj_16(1, 23); c.move_obj_16(2, 20); c.const_str(3, lbl); c.const_str(4, val)
            c.move_int_16(5, 13); c.move_int_16(6, 12); c.move_int_16(7, 15); c.const4(8, ad)
            c.invoke_direct_range(CLS, "ai", "V", (LL, STR, STR, "I", "I", "I", "I"), 1, 8)
        attach_card(18)

        # === HIGHLIGHTED SUPPORT / DONATE (UPI) CARD (SWAPPED BELOW PORT & MAINTAINER!) ===
        mktv("SUPPORT & DONATE", 11.5, 14, 1, 21)
        dp_to(2, 6); dp_to(3, 6); c.const4(4, 0); c.move_obj_16(0, 21)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 4, 4, 3]); addv(19, 21)

        new_card(18, 18, 16, 17, rad=20, st_dp=2, orient=1)
        # Top row: QR on left + title/desc/UPI on right!
        c.new_inst(21, LL); c.move_obj_16(0, 21); c.move_obj_16(1, 23)
        c.invoke_direct(LL, "<init>", "V", (CTX,), [0, 1])
        c.const4(2, 0); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [0, 2])
        c.const16(2, 16); c.invoke_virtual(LL, "setGravity", "V", ("I",), [0, 2])
        c.move_obj_16(1, 23); c.const_str(2, "upi_qr.png"); c.const16(3, 108)
        c.invoke_direct_range(CLS, "li", IV, (STR, "I"), 1, 3); c.move_res_obj(22)
        addv(21, 22)
        c.new_inst(22, LL); c.move_obj_16(0, 22); c.move_obj_16(1, 23)
        c.invoke_direct(LL, "<init>", "V", (CTX,), [0, 1])
        c.const4(2, 1); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [0, 2])
        dp_to(2, 14); c.const4(3, 0); c.move_obj_16(0, 22)
        c.invoke_virtual(LL, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 3, 3, 3])
        # temp save inner col in v22? We need one temp reg for mktv -> use v6!
        c.move_obj_16(1, 23); c.const_str(2, "Like this port? Buy me a coffee ♥"); c.float_const(3, 15.0); c.move_int_16(4, 12); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.move_obj_16(7, 22); c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 6])
        c.move_obj_16(1, 23); c.const_str(2, "Scan the QR code with any UPI app, or tap below to pay directly."); c.float_const(3, 12.0); c.move_int_16(4, 13); c.const4(5, 0)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        dp_to(2, 4); c.const4(3, 0); c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [6, 3, 2, 3, 2])
        c.move_obj_16(7, 22); c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 6])
        c.move_obj_16(1, 23); c.const_str(2, f"UPI: {UPI_ID}"); c.float_const(3, 12.0); c.move_int_16(4, 14); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.move_obj_16(7, 22); c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 6])
        addv(21, 22)
        addv(20, 21)

        # Button row: "Pay via UPI App" (primary filled accent) + "Copy UPI ID" (outlined)
        c.new_inst(21, LL); c.move_obj_16(0, 21); c.move_obj_16(1, 23)
        c.invoke_direct(LL, "<init>", "V", (CTX,), [0, 1])
        c.const4(2, 0); c.invoke_virtual(LL, "setOrientation", "V", ("I",), [0, 2])
        c.new_inst(22, LLP); c.move_obj_16(0, 22); c.const4(2, -1); c.const4(3, -2)
        c.invoke_direct(LLP, "<init>", "V", ("I", "I"), [0, 2, 3])
        dp_to(2, 14); c.const4(3, 0); c.move_obj_16(0, 22)
        c.invoke_virtual(LLP, "setMargins", "V", ("I", "I", "I", "I"), [0, 3, 2, 3, 3])
        c.move_obj_16(0, 21); c.move_obj_16(1, 22); c.invoke_virtual(LL, "setLayoutParams", "V", (VGP,), [0, 1])

        # Primary Button: Pay via UPI App (id=6)
        c.move_obj_16(1, 23); c.const_str(2, "Pay via UPI App"); c.float_const(3, 13.5); c.const32(4, -1); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.const16(0, 17); c.invoke_virtual(TV, "setGravity", "V", ("I",), [6, 0])
        c.const4(0, 6); c.invoke_virtual(TV, "setId", "V", ("I",), [6, 0])
        c.const4(0, 1); c.invoke_virtual(TV, "setClickable", "V", ("Z",), [6, 0]); c.invoke_virtual(TV, "setFocusable", "V", ("Z",), [6, 0])
        c.move_obj_16(0, 23); c.invoke_virtual(TV, "setOnClickListener", "V", (OCL,), [6, 0])
        dp_to(2, 12); c.const4(3, 0); c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [6, 2, 2, 2, 2])
        c.move_obj_16(1, 23); c.move_int_16(2, 14); c.const4(3, 0); c.const16(4, 12); c.const4(5, 0)
        c.invoke_direct_range(CLS, "cb", GD, ("I", "I", "I", "I"), 1, 5); c.move_res_obj(0)
        c.invoke_virtual(TV, "setBackground", "V", (DR,), [6, 0])
        c.new_inst(7, LLP); c.const4(0, 0); c.const4(1, -2); c.float_const(2, 1.0)
        c.invoke_direct(LLP, "<init>", "V", ("I", "I", "F"), [7, 0, 1, 2])
        dp_to(2, 8); c.const4(3, 0); c.invoke_virtual(LLP, "setMargins", "V", ("I", "I", "I", "I"), [7, 3, 3, 2, 3])
        c.invoke_virtual(TV, "setLayoutParams", "V", (VGP,), [6, 7])
        c.move_obj_16(7, 21); c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 6])

        # Secondary Button: Copy UPI ID (id=7)
        c.move_obj_16(1, 23); c.const_str(2, "Copy UPI ID"); c.float_const(3, 13.5); c.move_int_16(4, 14); c.const4(5, 1)
        c.invoke_direct_range(CLS, "mt", TV, (STR, "F", "I", "I"), 1, 5); c.move_res_obj(6)
        c.const16(0, 17); c.invoke_virtual(TV, "setGravity", "V", ("I",), [6, 0])
        c.const4(0, 7); c.invoke_virtual(TV, "setId", "V", ("I",), [6, 0])
        c.const4(0, 1); c.invoke_virtual(TV, "setClickable", "V", ("Z",), [6, 0]); c.invoke_virtual(TV, "setFocusable", "V", ("Z",), [6, 0])
        c.move_obj_16(0, 23); c.invoke_virtual(TV, "setOnClickListener", "V", (OCL,), [6, 0])
        dp_to(2, 12); c.const4(3, 0); c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [6, 2, 2, 2, 2])
        c.move_obj_16(1, 23); c.move_int_16(2, 11); c.move_int_16(3, 14); c.const16(4, 12); c.const4(5, 1)
        c.invoke_direct_range(CLS, "cb", GD, ("I", "I", "I", "I"), 1, 5); c.move_res_obj(0)
        c.invoke_virtual(TV, "setBackground", "V", (DR,), [6, 0])
        c.new_inst(7, LLP); c.const4(0, 0); c.const4(1, -2); c.float_const(2, 1.0)
        c.invoke_direct(LLP, "<init>", "V", ("I", "I", "F"), [7, 0, 1, 2])
        c.invoke_virtual(TV, "setLayoutParams", "V", (VGP,), [6, 7])
        c.move_obj_16(7, 21); c.invoke_virtual(LL, "addView", "V", (VIEW,), [7, 6])

        addv(20, 21)
        attach_card(18)

        # === PORT HIGHLIGHTS CARD ===
        mktv(V["highlights_title"], 11.5, 14, 1, 21)
        dp_to(2, 6); dp_to(3, 6); c.const4(4, 0); c.move_obj_16(0, 21)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 4, 4, 3]); addv(19, 21)
        new_card(18, 14, 11, 15, rad=18, st_dp=1, orient=1)
        mktv(V["highlights_body"], 13.0, 12, 0, 21)
        c.move_obj_16(0, 21); c.float_const(1, 4.0); c.float_const(2, 1.25)
        c.invoke_virtual(TV, "setLineSpacing", "V", ("F", "F"), [0, 1, 2])
        addv(20, 21)
        attach_card(18)

        # === LINKS CARD (WITH ICONS!) ===
        mktv("LINKS & COMMUNITY", 11.5, 14, 1, 21)
        dp_to(2, 6); dp_to(3, 6); c.const4(4, 0); c.move_obj_16(0, 21)
        c.invoke_virtual(TV, "setPadding", "V", ("I", "I", "I", "I"), [0, 2, 4, 4, 3]); addv(19, 21)
        new_card(16, 4, 11, 15, rad=18, st_dp=1, orient=1)
        for i, (lid, lt, ls, _, ic) in enumerate(LINKS):
            ad = 1 if i < len(LINKS) - 1 else 0
            c.move_obj_16(0, 23); c.move_obj_16(1, 20); c.const4(2, lid); c.const_str(3, lt); c.const_str(4, ls)
            c.const_str(5, ic); c.move_int_16(6, 12); c.move_int_16(7, 14); c.move_int_16(8, 15); c.const4(9, ad)
            c.invoke_direct_range(CLS, "al", "V", (LL, "I", STR, STR, STR, "I", "I", "I", "I"), 0, 10)
        attach_card(0)

        c.move_obj_16(1, 23); c.move_obj_16(2, 18); c.invoke_virtual(ACT, "setContentView", "V", (VIEW,), [1, 2])
        c.ret_void(); return c._finish()

    direct = [
        ("<init>", "V", (), 0x10001, 1, 1, 1, emit_init),
        ("dp", "I", ("I",), 0x0002, 3, 2, 2, emit_dp),
        ("cb", GD, ("I", "I", "I", "I"), 0x0002, 7, 5, 3, emit_cb),
        ("mt", TV, (STR, "F", "I", "I"), 0x0002, 7, 5, 3, emit_mt),
        ("li", IV, (STR, "I"), 0x0002, 7, 3, 3, emit_load_asset_iv),
        ("ai", "V", (LL, STR, STR, "I", "I", "I", "I"), 0x0002, 16, 8, 5, emit_ai),
        ("al", "V", (LL, "I", STR, STR, STR, "I", "I", "I", "I"), 0x0002, 18, 10, 5, emit_al),
        ("ou", "V", (STR,), 0x0002, 6, 2, 3, emit_ou),
        ("cu", "V", (STR,), 0x0002, 6, 2, 3, emit_copy_upi),
    ]
    virtual = [
        ("onCreate", "V", (BUNDLE,), 0x0004, 25, 2, 10, emit_oncreate),
        ("onClick", "V", (VIEW,), 0x0001, 6, 2, 3, emit_onclick),
    ]
    return db.build(CLS, ACT, [OCL], direct, virtual)


def make_avatar_png(sz=320):
    im = Image.open(LOGO).convert("RGBA")
    w, h = im.size
    side = min(w, h)
    crop_side = int(side * 0.68)
    cx = int(w * 0.43)
    cy = int(h * 0.40)
    x0 = max(0, min(w - crop_side, cx - crop_side // 2))
    y0 = max(0, min(h - crop_side, cy - crop_side // 2))
    face = im.crop((x0, y0, x0 + crop_side, y0 + crop_side)).resize((sz, sz), Image.LANCZOS)
    ss = sz * 4
    mask = Image.new("L", (ss, ss), 0)
    ImageDraw.Draw(mask).ellipse([int(ss * 0.03), int(ss * 0.03), ss - int(ss * 0.03), ss - int(ss * 0.03)], fill=255)
    mask = mask.resize((sz, sz), Image.LANCZOS)
    ring = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([0, 0, ss - 1, ss - 1], fill=(9, 126, 217, 255))
    out = ring.resize((sz, sz), Image.LANCZOS)
    out.paste(face, (0, 0), mask)
    buf = io.BytesIO(); out.save(buf, format="PNG", optimize=True); return buf.getvalue()


def make_qr_png():
    enc = cv2.QRCodeEncoder_create()
    qr = enc.encode(UPI_URI)
    big = cv2.resize(qr, (qr.shape[1] * 8, qr.shape[0] * 8), interpolation=cv2.INTER_NEAREST)
    padded = cv2.copyMakeBorder(big, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    # Round corners softly on crisp white background
    im = Image.fromarray(padded).convert("RGBA")
    buf = io.BytesIO(); im.save(buf, format="PNG", optimize=True); return buf.getvalue()


def make_badge_icon(color_rgb, label):
    sz = 128
    ss = sz * 2
    im = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle([0, 0, ss - 1, ss - 1], radius=56, fill=(*color_rgb, 255))
    if label == "YT":
        dr.polygon([(ss * 0.39, ss * 0.30), (ss * 0.39, ss * 0.70), (ss * 0.72, ss * 0.50)], fill=(255, 255, 255, 255))
    elif label == "TG":
        dr.polygon([(ss * 0.22, ss * 0.50), (ss * 0.76, ss * 0.26), (ss * 0.65, ss * 0.76), (ss * 0.45, ss * 0.58)], fill=(255, 255, 255, 255))
    elif label == "SF":
        # Down arrow download icon
        dr.rectangle([ss * 0.43, ss * 0.24, ss * 0.57, ss * 0.54], fill=(255, 255, 255, 255))
        dr.polygon([(ss * 0.27, ss * 0.50), (ss * 0.73, ss * 0.50), (ss * 0.50, ss * 0.74)], fill=(255, 255, 255, 255))
        dr.rectangle([ss * 0.26, ss * 0.76, ss * 0.74, ss * 0.83], fill=(255, 255, 255, 255))
    elif label == "WEB":
        dr.ellipse([ss * 0.23, ss * 0.23, ss * 0.77, ss * 0.77], outline=(255, 255, 255, 255), width=14)
        dr.ellipse([ss * 0.37, ss * 0.23, ss * 0.63, ss * 0.77], outline=(255, 255, 255, 255), width=10)
        dr.line([ss * 0.23, ss * 0.50, ss * 0.77, ss * 0.50], fill=(255, 255, 255, 255), width=10)
    else:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 118)
        except Exception:
            font = ImageFont.load_default()
        bb = dr.textbbox((0, 0), label, font=font)
        dr.text(((ss - (bb[2] - bb[0])) / 2 - bb[0], (ss - (bb[3] - bb[1])) / 2 - bb[1]), label, fill=(255, 255, 255, 255), font=font)
    out = im.resize((sz, sz), Image.LANCZOS)
    buf = io.BytesIO(); out.save(buf, format="PNG", optimize=True); return buf.getvalue()


def build_arsc():
    def uleb_str(s):
        b = s.encode("utf-8")
        enc = lambda n: bytes([n]) if n < 0x80 else bytes([0x80 | (n >> 8), n & 0xFF])
        return enc(len(s)) + enc(len(b)) + b + b"\x00"
    def utf16_str(s): return struct.pack("<H", len(s)) + s.encode("utf-16le") + b"\x00\x00"
    def str_pool(strings, utf8=True):
        offs, data = [], bytearray()
        for s in strings: offs.append(len(data)); data += uleb_str(s) if utf8 else utf16_str(s)
        while len(data) % 4: data.append(0)
        ot = b"".join(struct.pack("<I", o) for o in offs)
        ss = 28 + len(ot)
        return struct.pack("<HHIIIIII", 0x0001, 28, ss + len(data), len(strings), 0, (1 << 8) if utf8 else 0, ss, 0) + ot + bytes(data)
    gp = str_pool(["res/drawable/icon.png"], utf8=True)
    tp = str_pool(["drawable"], utf8=False)
    kp = str_pool(["icon"], utf8=True)
    cfg = bytearray(64); struct.pack_into("<I", cfg, 0, 64)
    tc = struct.pack("<HHI BBHII", 0x0201, 84, 84 + 4 + 16, 1, 0, 0, 1, 88) + bytes(cfg) + struct.pack("<I", 0) + struct.pack("<HHIHBBI", 8, 0, 0, 8, 0, 0x03, 0)
    ts = struct.pack("<HHI Bxxx I", 0x0202, 16, 20, 1, 1) + b"\x00\x00\x00\x00"
    body = tp + kp + ts + tc
    pc = struct.pack("<HHII", 0x0200, 288, 288 + len(body), 0x7F) + PKG.encode("utf-16le").ljust(256, b"\x00") + struct.pack("<IIIII", 288, 1, 288 + len(tp), 1, 0) + body
    return struct.pack("<HHII", 0x0002, 12, 12 + len(gp) + len(pc), 1) + gp + pc


def build_manifest():
    def utf16_str(s): return struct.pack("<H", len(s)) + s.encode("utf-16le") + b"\x00\x00"
    def str_pool(strings):
        offs, data = [], bytearray()
        for s in strings: offs.append(len(data)); data += utf16_str(s)
        while len(data) % 4: data.append(0)
        ot = b"".join(struct.pack("<I", o) for o in offs)
        ss = 28 + len(ot)
        return struct.pack("<HHIIIIII", 0x0001, 28, ss + len(data), len(strings), 0, 0, ss, 0) + ot + bytes(data)

    attr_map = [
        ("theme", 0x01010000), ("label", 0x01010001), ("icon", 0x01010002),
        ("name", 0x01010003), ("exported", 0x01010010), ("minSdkVersion", 0x0101020c),
        ("versionCode", 0x0101021b), ("versionName", 0x0101021c),
        ("targetSdkVersion", 0x01010270), ("extractNativeLibs", 0x010104ea),
    ]
    strings = [a[0] for a in attr_map] + [
        "2.0", "android", "application", "activity", "intent-filter", "action", "category",
        "manifest", "package", "uses-sdk", "http://schemas.android.com/apk/res/android",
        PKG, CLS_NAME, "About Port & Maintainer",
        "com.palm.id.action.ACCOUNT", "com.palm.id.action.ACCOUNT.MAIN",
        "android.intent.category.DEFAULT",
    ]
    rids = [a[1] for a in attr_map]
    S = {s: i for i, s in enumerate(strings)}
    NS = S["http://schemas.android.com/apk/res/android"]; NONE = 0xFFFFFFFF
    sp = str_pool(strings)
    rm = struct.pack("<HHI", 0x0180, 8, 8 + 4 * len(rids)) + b"".join(struct.pack("<I", r) for r in rids)
    attr = lambda ns, n, rs, dt, v: struct.pack("<IIIHBBI", ns, S[n], rs, 8, 0, dt, v)
    sns = lambda p, u: struct.pack("<HHIIIII", 0x0100, 16, 24, 1, NONE, S[p], u)
    ens = lambda p, u: struct.pack("<HHIIIII", 0x0101, 16, 24, 1, NONE, S[p], u)
    sel = lambda n, attrs, ln=1: struct.pack("<HHIIIIIHHHHHH", 0x0102, 16, 36 + 20 * len(attrs), ln, NONE, NONE, S[n], 20, 20, len(attrs), 0, 0, 0) + b"".join(attrs)
    eel = lambda n, ln=1: struct.pack("<HHIIIII", 0x0103, 16, 24, ln, NONE, NONE, S[n])

    xml = sp + rm + sns("android", NS)
    xml += sel("manifest", [
        attr(NS, "versionCode", NONE, 0x10, 5),
        attr(NS, "versionName", S["2.0"], 0x03, S["2.0"]),
        attr(NONE, "package", S[PKG], 0x03, S[PKG]),
    ], 2)
    xml += sel("uses-sdk", [attr(NS, "minSdkVersion", NONE, 0x10, 29), attr(NS, "targetSdkVersion", NONE, 0x10, 36)], 3) + eel("uses-sdk", 3)
    xml += sel("application", [
        attr(NS, "label", S["About Port & Maintainer"], 0x03, S["About Port & Maintainer"]),
        attr(NS, "icon", NONE, 0x01, 0x7F010000),
        attr(NS, "theme", NONE, 0x01, 0x0103012E),
        attr(NS, "extractNativeLibs", NONE, 0x12, 0),
    ], 4)
    # NO LAUNCHER intent-filter -> 100% hidden from App Drawer! Opens ONLY from Settings top card!
    xml += sel("activity", [
        attr(NS, "name", S[CLS_NAME], 0x03, S[CLS_NAME]),
        attr(NS, "label", S["About Port & Maintainer"], 0x03, S["About Port & Maintainer"]),
        attr(NS, "theme", NONE, 0x01, 0x0103012E),
        attr(NS, "exported", NONE, 0x12, 0xFFFFFFFF),
    ], 5)
    xml += sel("intent-filter", [], 6)
    xml += sel("action", [attr(NS, "name", S["com.palm.id.action.ACCOUNT"], 0x03, S["com.palm.id.action.ACCOUNT"])], 7) + eel("action", 7)
    xml += sel("action", [attr(NS, "name", S["com.palm.id.action.ACCOUNT.MAIN"], 0x03, S["com.palm.id.action.ACCOUNT.MAIN"])], 8) + eel("action", 8)
    xml += sel("category", [attr(NS, "name", S["android.intent.category.DEFAULT"], 0x03, S["android.intent.category.DEFAULT"])], 9) + eel("category", 9)
    xml += eel("intent-filter", 10)
    xml += eel("activity", 11) + eel("application", 12) + eel("manifest", 13) + ens("android", NS)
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
    ns4 = bytearray(s4); struct.pack_into("<I", ns4, 16, cd_off + len(sblk))
    return s1 + sblk + s3 + bytes(ns4)


def main():
    global V, OUT_APK
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=("xos", "hios"), default="xos")
    ap.add_argument("--out", default=OUT_APK)
    args = ap.parse_args()
    V = VARIANTS[args.variant]
    OUT_APK = args.out
    dex = build_dex()
    arsc = build_arsc()
    manifest = build_manifest()
    avatar = make_avatar_png(320)
    icon = make_avatar_png(192)
    qr = make_qr_png()
    assets = [
        ("assets/avatar.png", avatar),
        ("assets/upi_qr.png", qr),
        ("assets/ic_web.png", make_badge_icon((9, 126, 217), "WEB")),
        ("assets/ic_yt.png", make_badge_icon((255, 0, 0), "YT")),
        ("assets/ic_li.png", make_badge_icon((10, 102, 194), "in")),
        ("assets/ic_tg.png", make_badge_icon((38, 165, 228), "TG")),
        ("assets/ic_sf.png", make_badge_icon((255, 102, 0), "SF")),
    ]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data, ctype in [
            ("resources.arsc", arsc, zipfile.ZIP_STORED),
            ("AndroidManifest.xml", manifest, zipfile.ZIP_DEFLATED),
            ("classes.dex", dex, zipfile.ZIP_DEFLATED),
            ("res/drawable/icon.png", icon, zipfile.ZIP_STORED),
        ] + [(n, d, zipfile.ZIP_STORED) for n, d in assets]:
            zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)); zi.compress_type = ctype
            z.writestr(zi, data)
    apk = sign_v2(buf.getvalue())
    open(OUT_APK, "wb").write(apk)
    print(f"Built {OUT_APK}: {len(apk):,} B (dex={len(dex):,} B)")


if __name__ == "__main__":
    main()

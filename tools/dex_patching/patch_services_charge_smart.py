#!/usr/bin/env python3
"""Patch ITranChargeService->sendBatteryChangedIntentLocked(Intent) in services.jar:classes3.dex
to trigger 18W FAST CHARGE animation on AC wall chargers (plugged == 1 / BATTERY_PLUGGED_AC),
while keeping laptop/PC USB ports (plugged == 2 / BATTERY_PLUGGED_USB) as normal charging (no FAST CHARGE text!).

Why: Stock Realme Pad Android 11 healthd/MT6768 does not report real negotiated PD/QC wattage
(>5W) in max_charging_current/max_charging_voltage, so wattage thresholds never fire even on
18W/68W wall chargers. Checking plugged == 1 matches OEM wall-adapter handshake behavior cleanly.

Fits inside the existing 239-unit code_item slot (coff=0x302c50) with zero table changes!
"""
import hashlib
import struct
import sys
import zipfile
import zlib


def uleb_dec(b, o):
    v = 0
    s = 0
    while True:
        c = b[o]
        o += 1
        v |= (c & 0x7F) << s
        if not (c & 0x80):
            return v, o
        s += 7


def find_method_code_off(d, target_cls, target_name):
    str_ids_off = struct.unpack_from("<I", d, 0x3C)[0]
    type_ids_off = struct.unpack_from("<I", d, 0x44)[0]
    method_ids_off = struct.unpack_from("<I", d, 0x5C)[0]
    class_defs_size, class_defs_off = struct.unpack_from("<II", d, 0x60)

    def gs(i):
        o = struct.unpack_from("<I", d, str_ids_off + i * 4)[0]
        _, o = uleb_dec(d, o)
        return d[o:d.index(b"\x00", o)].decode("utf-8", "replace")

    def gt(i):
        return gs(struct.unpack_from("<I", d, type_ids_off + i * 4)[0])

    def gmn(i):
        _, _, nm = struct.unpack_from("<HHI", d, method_ids_off + i * 8)
        return gs(nm)

    for i in range(class_defs_size):
        cidx, _, _, _, _, _, cdata, _ = struct.unpack_from("<IIIIIIII", d, class_defs_off + i * 32)
        if gt(cidx) != target_cls:
            continue
        o = cdata
        sf, o = uleb_dec(d, o)
        inf, o = uleb_dec(d, o)
        dm, o = uleb_dec(d, o)
        vm, o = uleb_dec(d, o)
        for _ in range(sf + inf):
            _, o = uleb_dec(d, o)
            _, o = uleb_dec(d, o)
        for _kind, cnt in (("direct", dm), ("virtual", vm)):
            mid = 0
            for _ in range(cnt):
                md, o = uleb_dec(d, o)
                mid += md
                _, o = uleb_dec(d, o)
                coff, o = uleb_dec(d, o)
                if gmn(mid) == target_name:
                    return coff
    raise RuntimeError(f"Method not found: {target_cls}->{target_name}")


def build_char_payload(s):
    bs = s.encode("utf-16le")
    if len(bs) % 4:
        bs += b"\x00\x00"
    return struct.pack("<HHI", 0x0300, 2, len(s)) + bs


def build_insns(str_plugged, typ_char_arr, typ_str, m_get_int, m_put_int, m_put_long, m_nanos, m_str_init, m_substring):
    # regs: v12=this, v13=intent, v0..v11=temps
    code = bytearray()
    fill_fixups = []
    def emit(b):
        code.extend(b)
    def u16_pos():
        return len(code) // 2
    def emit_const_str_from_payload(dst_reg, s_len, tag):
        emit(struct.pack("<BBh", 0x13, 0, s_len))
        emit(struct.pack("<BBH", 0x23, (0 << 4) | 1, typ_char_arr))
        fp = u16_pos()
        emit(struct.pack("<BBi", 0x26, 1, 0))
        fill_fixups.append((fp, tag))
        emit(struct.pack("<BBH", 0x22, dst_reg, typ_str))
        emit(struct.pack("<BBHH", 0x70, (2 << 4) | 0, m_str_init, dst_reg | (1 << 4)))
    def emit_put_int(key_reg, val_reg):
        emit(struct.pack("<BBHH", 0x6E, (3 << 4) | 0, m_put_int, 13 | (key_reg << 4) | (val_reg << 8)))

    # 0) if (intent == null) return;
    p_null = u16_pos()
    emit(struct.pack("<BBh", 0x38, 13, 0))

    # 1) plugged = intent.getIntExtra("plugged", 0); if (plugged == 0) return;
    if str_plugged < 65536:
        emit(struct.pack("<BBH", 0x1A, 2, str_plugged))
    else:
        emit(struct.pack("<BBI", 0x1B, 2, str_plugged))
    emit(struct.pack("<BB", 0x12, 1))
    emit(struct.pack("<BBHH", 0x6E, (3 << 4) | 0, m_get_int, 13 | (2 << 4) | (1 << 8)))
    emit(struct.pack("<BB", 0x0A, 0))  # v0 = plugged
    p_unplug = u16_pos()
    emit(struct.pack("<BBh", 0x38, 0, 0))

    # 2) Default = normal charge (USB/PC port): v10 = 0, v11 = 0
    emit(struct.pack("<BB", 0x12, 10))
    emit(struct.pack("<BB", 0x12, 11))
    #    If plugged == 1 (BATTERY_PLUGGED_AC): v10 = 1, v11 = 18
    emit(struct.pack("<BB", 0x12, (1 << 4) | 1))  # const/4 v1, #1
    p_not_ac = u16_pos()
    emit(struct.pack("<BB", 0x33, (1 << 4) | 0) + struct.pack("<h", 0))  # if-ne v0, v1, p_normal
    emit(struct.pack("<BB", 0x12, (1 << 4) | 10))   # v10 = 1 (fast charge)
    emit(struct.pack("<BBh", 0x13, 11, 18))         # v11 = 18 (18W)

    p_normal = u16_pos()
    # 3) transsion_charge_type_time (v2) + substring(0, 21) = transsion_charge_type (v3)
    emit_const_str_from_payload(2, len("transsion_charge_type_time"), "ttime")
    emit(struct.pack("<BB", 0x12, 0))
    emit(struct.pack("<BBh", 0x13, 1, 21))
    emit(struct.pack("<BBHH", 0x6E, (3 << 4) | 0, m_substring, 2 | (0 << 4) | (1 << 8)))
    emit(struct.pack("<BB", 0x0C, 3))

    # put transsion_charge_type = v10
    emit_put_int(3, 10)
    # put transsion_charge_type_time = elapsedRealtimeNanos()
    emit(struct.pack("<BBHH", 0x71, 0, m_nanos, 0))
    emit(struct.pack("<BB", 0x0B, 4))
    emit(struct.pack("<BBHH", 0x6E, (4 << 4) | 0, m_put_long, 13 | (2 << 4) | (4 << 8) | (5 << 12)))

    # put transsion_charge_power = v11
    emit_const_str_from_payload(2, len("transsion_charge_power"), "tpow")
    emit_put_int(2, 11)

    p_ret = u16_pos()
    emit(struct.pack("<BB", 0x0E, 0))

    if len(code) % 4:
        emit(b"\x00\x00")

    payloads = {
        "ttime": build_char_payload("transsion_charge_type_time"),
        "tpow": build_char_payload("transsion_charge_power"),
    }
    tag_pos = {}
    for tag in ("ttime", "tpow"):
        tag_pos[tag] = u16_pos()
        emit(payloads[tag])

    struct.pack_into("<h", code, p_null * 2 + 2, p_ret - p_null)
    struct.pack_into("<h", code, p_unplug * 2 + 2, p_ret - p_unplug)
    struct.pack_into("<h", code, p_not_ac * 2 + 2, p_normal - p_not_ac)
    for fp, tag in fill_fixups:
        struct.pack_into("<i", code, fp * 2 + 2, tag_pos[tag] - fp)
    return bytes(code)


def patch_jar(src_jar, dst_jar):
    with zipfile.ZipFile(src_jar, "r") as zin:
        items = [(zi, zin.read(zi.filename)) for zi in zin.infolist()]

    for idx, (zi, data) in enumerate(items):
        if zi.filename != "classes3.dex":
            continue
        d = bytearray(data)
        coff = find_method_code_off(d, "Lcom/transsion/hubcore/server/trancharge/ITranChargeService;", "sendBatteryChangedIntentLocked")
        regs, ins_c, outs_c, tr = struct.unpack_from("<HHHH", d, coff)
        sz = struct.unpack_from("<I", d, coff + 12)[0]
        assert regs >= 14 and ins_c == 2 and tr == 0 and sz >= 160, f"unexpected slot: {coff} {regs} {ins_c} {tr} {sz}"

        str_ids_size, str_ids_off = struct.unpack_from("<II", d, 0x38)
        type_ids_size, type_ids_off = struct.unpack_from("<II", d, 0x40)
        proto_ids_off = struct.unpack_from("<I", d, 0x4C)[0]
        method_ids_size, method_ids_off = struct.unpack_from("<II", d, 0x58)

        def gs(i):
            o = struct.unpack_from("<I", d, str_ids_off + i * 4)[0]
            _, o = uleb_dec(d, o)
            return d[o:d.index(b"\x00", o)].decode("utf-8", "replace")
        def gt(i):
            return gs(struct.unpack_from("<I", d, type_ids_off + i * 4)[0])
        def gp_shorty(i):
            return gs(struct.unpack_from("<I", d, proto_ids_off + i * 12)[0])

        str_plugged = next(i for i in range(str_ids_size) if gs(i) == "plugged")
        typ_char_arr = next(i for i in range(type_ids_size) if gt(i) == "[C")
        typ_str = next(i for i in range(type_ids_size) if gt(i) == "Ljava/lang/String;")
        m_get_int = m_put_int = m_put_long = m_nanos = m_str_init = m_substring = None
        for i in range(method_ids_size):
            ci, pi, ni = struct.unpack_from("<HHI", d, method_ids_off + i * 8)
            cn, mn, sh = gt(ci), gs(ni), gp_shorty(pi)
            if cn == "Landroid/content/Intent;" and mn == "getIntExtra" and sh == "ILI":
                m_get_int = i
            elif cn == "Landroid/content/Intent;" and mn == "putExtra" and sh == "LLI":
                m_put_int = i
            elif cn == "Landroid/content/Intent;" and mn == "putExtra" and sh == "LLJ":
                m_put_long = i
            elif cn == "Landroid/os/SystemClock;" and mn == "elapsedRealtimeNanos" and sh == "J":
                m_nanos = i
            elif cn == "Ljava/lang/String;" and mn == "<init>" and sh == "VL":
                _, _, par_off = struct.unpack_from("<III", d, proto_ids_off + pi * 12)
                if par_off and gt(struct.unpack_from("<H", d, par_off + 4)[0]) == "[C":
                    m_str_init = i
            elif cn == "Ljava/lang/String;" and mn == "substring" and sh == "LII":
                m_substring = i
        assert all(x is not None for x in (m_get_int, m_put_int, m_put_long, m_nanos, m_str_init, m_substring))

        insns = build_insns(str_plugged, typ_char_arr, typ_str, m_get_int, m_put_int, m_put_long, m_nanos, m_str_init, m_substring)
        new_units = len(insns) // 2
        assert new_units <= sz, f"too big: {new_units} > {sz}"

        padded = insns + b"\x00" * (sz * 2 - len(insns))
        struct.pack_into("<HHHHII", d, coff, 14, 2, 4, 0, 0, sz)
        d[coff + 16:coff + 16 + sz * 2] = padded

        d[12:32] = hashlib.sha1(d[32:]).digest()
        struct.pack_into("<I", d, 8, zlib.adler32(d[12:]) & 0xFFFFFFFF)
        items[idx] = (zi, bytes(d))
        print(f"Patched {src_jar} -> {dst_jar}: {new_units}/{sz} code units (AC plugged==1 -> 18W FAST CHARGE; USB plugged==2 -> normal)")

    with zipfile.ZipFile(dst_jar, "w") as zout:
        for zi, data in items:
            nzi = zipfile.ZipInfo(zi.filename, zi.date_time)
            nzi.compress_type = zipfile.ZIP_STORED if zi.filename.endswith(".dex") else zi.compress_type
            nzi.external_attr = zi.external_attr
            if nzi.compress_type == zipfile.ZIP_STORED and zi.filename.endswith(".dex"):
                cur = zout.fp.tell()
                pad = (4 - ((cur + 30 + len(zi.filename.encode("utf-8"))) % 4)) % 4
                if pad:
                    nzi.extra = b"\x00" * pad
            zout.writestr(nzi, data)


if __name__ == "__main__":
    patch_jar(sys.argv[1], sys.argv[2])

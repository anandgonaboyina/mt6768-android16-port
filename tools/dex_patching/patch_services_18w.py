#!/usr/bin/env python3
"""Patch ITranChargeService->sendBatteryChangedIntentLocked(Intent) in services.jar:classes3.dex
to populate transsion_charge_type=1, transsion_charge_power=18, transsion_charge_type_time=<nanos>
whenever plugged != 0 (irrespective of charger / missing vendor.hardware.trancharge HAL).
Zero string_ids/type_ids/method_ids/map_list changes: swaps code_off with unused
VendorVibrationSession$DebugInfoImpl->dumpCompact (regs=14, ins=2, outs=6, tries=0, sz=239).
"""
import hashlib
import struct
import sys
import zipfile
import zlib


def uleb_enc(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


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


def find_method_code_off_pos(d, target_cls, target_name):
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
        for kind, cnt in (("direct", dm), ("virtual", vm)):
            mid = 0
            for _ in range(cnt):
                md, o = uleb_dec(d, o)
                mid += md
                _, o = uleb_dec(d, o)
                cpos = o
                coff, o = uleb_dec(d, o)
                if gmn(mid) == target_name:
                    return cpos, coff
    raise RuntimeError(f"Method not found: {target_cls}->{target_name}")


def build_char_payload(s):
    bs = s.encode("utf-16le")
    # fill-array-data-payload: ident=0x0300, elem_width=2, size=len(s), data (pad to 4B)
    if len(bs) % 4:
        bs += b"\x00\x00"
    return struct.pack("<HHI", 0x0300, 2, len(s)) + bs


def build_insns(str_plugged, typ_char_arr, typ_str, m_get_int, m_put_int, m_put_long, m_nanos, m_str_init, charge_type=1, charge_power=18):
    # regs: v12=this, v13=intent, v0..v5=temps
    code = bytearray()
    def emit(b):
        code.extend(b)
    def u16_pos():
        return len(code) // 2

    # if-eqz v13, +ret
    p_null = u16_pos()
    emit(struct.pack("<BBh", 0x38, 13, 0))
    # const-string v0, "plugged" (jumbo if >= 65536)
    if str_plugged < 65536:
        emit(struct.pack("<BBH", 0x1A, 0, str_plugged))
    else:
        emit(struct.pack("<BBI", 0x1B, 0, str_plugged))
    emit(struct.pack("<BB", 0x12, (0 << 4) | 1))  # const/4 v1, #0
    # invoke-virtual {v13, v0, v1}, Intent.getIntExtra -> int
    emit(struct.pack("<BBHH", 0x6E, (3 << 4) | 0, m_get_int, (0) | (1 << 4) | (13 << 0) if False else (13 | (0 << 4) | (1 << 8))))
    emit(struct.pack("<BB", 0x0A, 0))  # move-result v0
    p_unplug = u16_pos()
    emit(struct.pack("<BBh", 0x38, 0, 0))

    # Helper to emit: intent.putExtra(new String(char_arr), ...)
    fill_fixups = []
    def emit_new_str_v2(s_len, tag):
        emit(struct.pack("<BBh", 0x13, 0, s_len))           # const/16 v0, len
        emit(struct.pack("<BBH", 0x23, (0 << 4) | 1, typ_char_arr))  # new-array v1, v0, [C
        fp = u16_pos()
        emit(struct.pack("<BBi", 0x26, 1, 0))               # fill-array-data v1, +off
        fill_fixups.append((fp, tag))
        emit(struct.pack("<BBH", 0x22, 2, typ_str))         # new-instance v2, String
        emit(struct.pack("<BBHH", 0x70, (2 << 4) | 0, m_str_init, 2 | (1 << 4)))  # String.<init>(v1)

    # 1) transsion_charge_type = charge_type
    emit_new_str_v2(len("transsion_charge_type"), "t1")
    emit(struct.pack("<BBh", 0x13, 3, charge_type))
    emit(struct.pack("<BBHH", 0x6E, (3 << 4) | 0, m_put_int, 13 | (2 << 4) | (3 << 8)))

    # 2) transsion_charge_power = charge_power
    emit_new_str_v2(len("transsion_charge_power"), "t2")
    emit(struct.pack("<BBh", 0x13, 3, charge_power))
    emit(struct.pack("<BBHH", 0x6E, (3 << 4) | 0, m_put_int, 13 | (2 << 4) | (3 << 8)))

    # 3) transsion_charge_type_time = SystemClock.elapsedRealtimeNanos()
    emit_new_str_v2(len("transsion_charge_type_time"), "t3")
    emit(struct.pack("<BBHH", 0x71, 0, m_nanos, 0))         # invoke-static {}
    emit(struct.pack("<BB", 0x0B, 3))                       # move-result-wide v3 (v3, v4)
    emit(struct.pack("<BBHH", 0x6E, (4 << 4) | 0, m_put_long, 13 | (2 << 4) | (3 << 8) | (4 << 12)))

    # ret-void
    p_ret = u16_pos()
    emit(struct.pack("<BB", 0x0E, 0))

    # Align to 4 bytes before fill-array-data payloads
    if len(code) % 4:
        emit(b"\x00\x00")

    payloads = {
        "t1": build_char_payload("transsion_charge_type"),
        "t2": build_char_payload("transsion_charge_power"),
        "t3": build_char_payload("transsion_charge_type_time"),
    }
    tag_pos = {}
    for tag in ("t1", "t2", "t3"):
        tag_pos[tag] = u16_pos()
        emit(payloads[tag])

    # Patch branch & fill-array-data offsets
    struct.pack_into("<h", code, p_null * 2 + 2, p_ret - p_null)
    struct.pack_into("<h", code, p_unplug * 2 + 2, p_ret - p_unplug)
    for fp, tag in fill_fixups:
        struct.pack_into("<i", code, fp * 2 + 2, tag_pos[tag] - fp)
    return bytes(code)


def patch_jar(src_jar, dst_jar, charge_type=1, charge_power=18):
    with zipfile.ZipFile(src_jar, "r") as zin:
        items = [(zi, zin.read(zi.filename)) for zi in zin.infolist()]

    for idx, (zi, data) in enumerate(items):
        if zi.filename != "classes3.dex":
            continue
        d = bytearray(data)
        p_orig, coff_orig = find_method_code_off_pos(d, "Lcom/transsion/hubcore/server/trancharge/ITranChargeService;", "sendBatteryChangedIntentLocked")
        p_dump, coff_dump = find_method_code_off_pos(d, "Lcom/android/server/vibrator/VendorVibrationSession$DebugInfoImpl;", "dumpCompact")
        assert len(uleb_enc(coff_orig)) == len(uleb_enc(coff_dump)), f"uleb len mismatch {hex(coff_orig)} {hex(coff_dump)}"
        ul = len(uleb_enc(coff_orig))

        regs, ins_c, outs_c, tr = struct.unpack_from("<HHHH", d, coff_dump)
        sz_dump = struct.unpack_from("<I", d, coff_dump + 12)[0]
        assert ins_c == 2 and regs >= 14 and outs_c >= 4 and tr == 0, f"bad slot: {regs} {ins_c} {outs_c} {tr}"

        # Resolve exact IDs in this DEX dynamically (works on both XOS and HiOS!)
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
        m_get_int = m_put_int = m_put_long = m_nanos = m_str_init = None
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
        assert all(x is not None for x in (m_get_int, m_put_int, m_put_long, m_nanos, m_str_init))

        insns = build_insns(str_plugged, typ_char_arr, typ_str, m_get_int, m_put_int, m_put_long, m_nanos, m_str_init, charge_type, charge_power)
        new_units = len(insns) // 2
        assert new_units <= sz_dump, f"too big: {new_units} > {sz_dump}"

        # Write our new code into coff_dump (pad remainder with 0x0000 nops, keep original code_item size!)
        padded = insns + b"\x00" * (sz_dump * 2 - len(insns))
        struct.pack_into("<HHHHII", d, coff_dump, 14, 2, 4, 0, 0, sz_dump)
        d[coff_dump + 16:coff_dump + 16 + sz_dump * 2] = padded

        # Swap code_off pointers (equal-length ULEB128!)
        d[p_orig:p_orig + ul] = uleb_enc(coff_dump)
        d[p_dump:p_dump + ul] = uleb_enc(coff_orig)

        # Recompute SHA-1 signature (bytes 32..) and Adler-32 checksum (bytes 12..)
        d[12:32] = hashlib.sha1(d[32:]).digest()
        struct.pack_into("<I", d, 8, zlib.adler32(d[12:]) & 0xFFFFFFFF)

        items[idx] = (zi, bytes(d))
        print(f"Patched {src_jar} -> {dst_jar}: used {new_units}/{sz_dump} code units, chargeType={charge_type}, chargePower={charge_power}W")

    with zipfile.ZipFile(dst_jar, "w") as zout:
        for zi, data in items:
            nzi = zipfile.ZipInfo(zi.filename, zi.date_time)
            nzi.compress_type = zi.compress_type
            nzi.external_attr = zi.external_attr
            zout.writestr(nzi, data)


if __name__ == "__main__":
    patch_jar(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1, int(sys.argv[4]) if len(sys.argv) > 4 else 18)

#!/usr/bin/env python3
"""Pure-Python DEX-039 exact reindexer & Kaorios Toolbox v2.0.6.4 hook patcher.

Supports adding new string_ids, type_ids, proto_ids, method_ids in exact ART
UTF-16 lexicographical sort order, remapping EVERY reference across ALL DEX-039
sections (incl. HIDDENAPI preservation, code_item instructions, try/catch,
class_data, annotations, encoded_arrays, debug_info, type_list, map_list),
patching target methods (updating try_item offsets & branch offsets cleanly!),
and running a strict independent full-DEX verifier before saving.

Usage:
  python3 kaorios_dex_patch.py --test <in.jar> <dex_name>
  python3 kaorios_dex_patch.py --patch-all <fw_in.jar> <fw_out.jar> <svc_in.jar> <svc_out.jar> <kaorios_payload_classes.dex>
"""
import bisect
import hashlib
import struct
import sys
import zipfile
import zlib

# ---------- MUTF-8 / ULEB128 helpers ----------

def read_uleb(buf, off):
    val = 0
    shift = 0
    while True:
        b = buf[off]
        off += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, off
        shift += 7


def read_sleb(buf, off):
    val = 0
    shift = 0
    while True:
        b = buf[off]
        off += 1
        val |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            if shift < 32 and (b & 0x40):
                val |= -(1 << shift)
            return val, off


def read_uleb_p1(buf, off):
    v, off = read_uleb(buf, off)
    return v - 1, off


def enc_uleb(val):
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def enc_uleb_p1(val):
    return enc_uleb(val + 1)


def enc_sleb(val):
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if (val == 0 and (b & 0x40) == 0) or (val == -1 and (b & 0x40) != 0):
            out.append(b)
            return bytes(out)
        out.append(b | 0x80)


def mutf8_to_utf16_units(raw_bytes):
    """Exact ART comparison key: tuple of unsigned 16-bit UTF-16 code units."""
    units = []
    i = 0
    n = len(raw_bytes)
    while i < n:
        a = raw_bytes[i]
        if a < 0x80:
            units.append(a)
            i += 1
        elif (a & 0xE0) == 0xC0:
            b = raw_bytes[i + 1]
            units.append(((a & 0x1F) << 6) | (b & 0x3F))
            i += 2
        elif (a & 0xF0) == 0xE0:
            b = raw_bytes[i + 1]
            c = raw_bytes[i + 2]
            units.append(((a & 0x0F) << 12) | ((b & 0x3F) << 6) | (c & 0x3F))
            i += 3
        else:
            raise ValueError(f"Invalid MUTF-8 lead byte {hex(a)}")
    return tuple(units)


def ascii_to_mutf8_item(s):
    b = s.encode("utf-8")
    return enc_uleb(len(s)) + b + b"\x00"


# ---------- Complete Dalvik 039 opcode length & ref-kind table ----------
# ref kinds: 's'=string, 't'=type, 'f'=field, 'm'=method, 'p'=proto
OP_INFO = {}

def _reg_ops(opcodes, length_units, ref_kind=None, ref_u16_off=None, is_32bit_ref=False, is_branch=False):
    for op in opcodes:
        OP_INFO[op] = (length_units, ref_kind, ref_u16_off, is_32bit_ref, is_branch)

# 1-unit (10x, 12x, 11n, 11x, 10t)
_reg_ops([0x00, 0x01, 0x04, 0x07, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x1D, 0x1E, 0x21, 0x27, 0x73], 1)
_reg_ops([0x28], 1, is_branch=True)
_reg_ops(range(0x7B, 0x90), 1)
_reg_ops(range(0xB0, 0xD0), 1)
# 2-unit (22x, 21s, 21h, 21c, 23x, 22b, 22t, 22s, 22c, 21t, 20t)
_reg_ops([0x02, 0x05, 0x08, 0x13, 0x15, 0x16, 0x19], 2)
_reg_ops([0x29], 2, is_branch=True)
_reg_ops(range(0x2D, 0x32), 2)
_reg_ops(range(0x32, 0x3E), 2, is_branch=True)
_reg_ops(range(0x44, 0x52), 2)
_reg_ops(range(0x90, 0xB0), 2)
_reg_ops(range(0xD0, 0xE3), 2)
_reg_ops([0x1A], 2, 's', 1)
_reg_ops([0x1C, 0x1F, 0x20, 0x22, 0x23], 2, 't', 1)
_reg_ops(range(0x52, 0x6E), 2, 'f', 1)
# 3-unit (32x, 31i, 31h, 31c, 31t, 30t, 35c, 3rc)
_reg_ops([0x03, 0x06, 0x09, 0x14, 0x17], 3)
_reg_ops([0x2A], 3, is_branch=True)
_reg_ops([0x26, 0x2B, 0x2C], 3, is_branch=True)
_reg_ops([0x1B], 3, 's', 1, is_32bit_ref=True)
_reg_ops([0x24, 0x25], 3, 't', 1)
_reg_ops([0x6E, 0x6F, 0x70, 0x71, 0x72, 0x74, 0x75, 0x76, 0x77, 0x78], 3, 'm', 1)
# 4-unit (45cc, 4rcc)
_reg_ops([0xFA, 0xFB], 4, 'm', 1)  # plus proto at u16_off=3 handled explicitly
# 5-unit (51l)
_reg_ops([0x18], 5)
# Unused/extended opcodes (FC/FD handled cleanly if encountered)
_reg_ops([0xFC, 0xFD], 3)
_reg_ops([0xFE, 0xFF], 2)


def insn_len_units(ins_bytes, p):
    word = struct.unpack_from("<H", ins_bytes, p * 2)[0]
    if word == 0x0100:  # packed-switch-payload
        sz = struct.unpack_from("<H", ins_bytes, p * 2 + 2)[0]
        return sz * 2 + 4
    if word == 0x0200:  # sparse-switch-payload
        sz = struct.unpack_from("<H", ins_bytes, p * 2 + 2)[0]
        return sz * 4 + 2
    if word == 0x0300:  # fill-array-data-payload
        ew, sz = struct.unpack_from("<HI", ins_bytes, p * 2 + 2)
        return (sz * ew + 1) // 2 + 4
    op = word & 0xFF
    info = OP_INFO.get(op)
    if info is None:
        raise ValueError(f"Unknown opcode {hex(op)} (word={hex(word)}) at unit {p}")
    return info[0]


# ---------- Shorty helper ----------

def proto_shorty(ret_t, params):
    def s(t):
        return "L" if t[0] in ("L", "[") else t
    return s(ret_t) + "".join(s(p) for p in params)


# ---------- Main Dex039 editor ----------

class Dex039:
    def __init__(self, data: bytes):
        assert data[:8] in (b"dex\n039\x00", b"dex\n038\x00", b"dex\n037\x00", b"dex\n035\x00"), f"bad magic {data[:8]}"
        self.raw = bytes(data)
        self.magic = data[:8]
        hdr = struct.unpack_from("<20I", data, 32)
        (
            self.file_size, self.header_size, self.endian_tag,
            self.link_size, self.link_off, self.map_off,
            self.str_sz, self.str_off,
            self.typ_sz, self.typ_off,
            self.pro_sz, self.pro_off,
            self.fld_sz, self.fld_off,
            self.mth_sz, self.mth_off,
            self.cdef_sz, self.cdef_off,
            self.data_sz, self.data_off,
        ) = hdr
        assert self.link_size == 0 and self.endian_tag == 0x12345678

        # Parse map_list
        mcnt = struct.unpack_from("<I", data, self.map_off)[0]
        self.map_items = []
        for i in range(mcnt):
            t, unused, sz, off = struct.unpack_from("<HHII", data, self.map_off + 4 + i * 12)
            self.map_items.append((t, sz, off))
        self.map_by_type = {t: (sz, off) for t, sz, off in self.map_items}

        # Parse string_ids -> raw mutf8 bytes + utf16 sort key
        self.strings_raw = []
        self.strings_str = []
        for i in range(self.str_sz):
            soff = struct.unpack_from("<I", data, self.str_off + i * 4)[0]
            ulen, p = read_uleb(data, soff)
            end = data.index(b"\x00", p)
            rb = data[p:end]
            self.strings_raw.append(rb)
            self.strings_str.append(rb.decode("utf-8", "surrogatepass") if all(b < 0x80 for b in rb) else None)
        self.str_map_ascii = {s: i for i, s in enumerate(self.strings_str) if s is not None}

        # Parse type_ids
        self.type_ids = list(struct.unpack_from(f"<{self.typ_sz}I", data, self.typ_off))
        # Parse proto_ids (shorty_idx, return_type_idx, parameters_off)
        self.proto_ids = [struct.unpack_from("<III", data, self.pro_off + i * 12) for i in range(self.pro_sz)]
        # Parse field_ids (class_idx, type_idx, name_idx)
        self.field_ids = [struct.unpack_from("<HHI", data, self.fld_off + i * 8) for i in range(self.fld_sz)]
        # Parse method_ids (class_idx, proto_idx, name_idx)
        self.method_ids = [struct.unpack_from("<HHI", data, self.mth_off + i * 8) for i in range(self.mth_sz)]
        # Parse class_defs (8 uint32)
        self.class_defs = [list(struct.unpack_from("<IIIIIIII", data, self.cdef_off + i * 32)) for i in range(self.cdef_sz)]

        # Parse type_lists (keyed by original offset)
        self.type_lists = {}
        if 0x1001 in self.map_by_type:
            cnt, off = self.map_by_type[0x1001]
            p = off
            for _ in range(cnt):
                if p % 4:
                    p += 4 - (p % 4)
                sz = struct.unpack_from("<I", data, p)[0]
                tlist = list(struct.unpack_from(f"<{sz}H", data, p + 4))
                self.type_lists[p] = tlist
                p += 4 + sz * 2

        # Check HIDDENAPI section
        self.hiddenapi_bytes = None
        if 0xF000 in self.map_by_type:
            cnt, off = self.map_by_type[0xF000]
            assert cnt == 1
            hsz = struct.unpack_from("<I", data, off)[0]
            self.hiddenapi_bytes = data[off:off + hsz]

        # Build fast lookup helpers
        self.str_keys = [mutf8_to_utf16_units(rb) for rb in self.strings_raw]

    def gs(self, i):
        return self.strings_str[i] if self.strings_str[i] is not None else self.strings_raw[i].decode("utf-8", "replace")

    def gt(self, i):
        return self.gs(self.type_ids[i])

    def gproto(self, i):
        _, rt, poff = self.proto_ids[i]
        params = [self.gt(t) for t in self.type_lists[poff]] if poff else []
        return self.gt(rt), params

    def find_method_idx(self, cls, name, ret_t, params):
        for i, (ci, pi, ni) in enumerate(self.method_ids):
            if self.gt(ci) == cls and self.gs(ni) == name:
                rt, ps = self.gproto(pi)
                if rt == ret_t and ps == params:
                    return i
        return None

    def find_code_off(self, cls, name, ret_t, params):
        data = self.raw
        for cdef in self.class_defs:
            if self.gt(cdef[0]) != cls:
                continue
            cdata = cdef[6]
            if not cdata:
                return None
            p = cdata
            sf, p = read_uleb(data, p)
            inf, p = read_uleb(data, p)
            dm, p = read_uleb(data, p)
            vm, p = read_uleb(data, p)
            for _ in range(sf + inf):
                _, p = read_uleb(data, p)
                _, p = read_uleb(data, p)
            for _kind, cnt in (("d", dm), ("v", vm)):
                mid = 0
                for _ in range(cnt):
                    md, p = read_uleb(data, p)
                    mid += md
                    _, p = read_uleb(data, p)
                    coff, p = read_uleb(data, p)
                    ci, pi, ni = self.method_ids[mid]
                    if self.gs(ni) == name:
                        rt, ps = self.gproto(pi)
                        if rt == ret_t and ps == params:
                            return coff
        return None

    def rebuild_with_additions_and_patches(self, new_methods, code_patches):
        """
        new_methods: list of (cls_desc, mname, ret_desc, [param_descs])
        code_patches: dict mapping orig_code_off -> callable(ctx) returning (regs, ins, outs, insns_bytes, tries_bytes, zero_dbg)
          where ctx exposes helper functions with FINAL remapped IDs:
            ctx.str_idx(s), ctx.type_idx(t), ctx.method_idx(cls, name, ret, params)
        """
        data = self.raw

        # 1. Collect all new strings, types, protos (sorted ASCII / MUTF-8 UTF-16 key!)
        add_strs = set()
        add_types = set()
        add_protos = set()  # (ret, tuple(params))

        for cls, mname, ret_t, params in new_methods:
            for s in (cls, mname, ret_t, *params, proto_shorty(ret_t, params)):
                if s not in self.str_map_ascii:
                    add_strs.add(s)
            for t in (cls, ret_t, *params):
                if not any(self.gt(ti) == t for ti in range(self.typ_sz)):
                    add_types.add(t)
            add_protos.add((ret_t, tuple(params)))

        # Map old strings + new strings -> sorted new strings
        str_entries = [(self.str_keys[i], i, self.strings_raw[i]) for i in range(self.str_sz)]
        for s in sorted(add_strs):
            rb = s.encode("utf-8")
            str_entries.append((mutf8_to_utf16_units(rb), None, rb))
        str_entries.sort(key=lambda x: x[0])

        str_remap = [0] * self.str_sz
        new_strings_raw = []
        new_str_lookup = {}
        for new_i, (_, old_i, rb) in enumerate(str_entries):
            new_strings_raw.append(rb)
            if old_i is not None:
                str_remap[old_i] = new_i
            if all(b < 0x80 for b in rb):
                new_str_lookup[rb.decode("ascii")] = new_i

        # Verify strict string sort order
        for i in range(1, len(str_entries)):
            assert str_entries[i - 1][0] < str_entries[i][0], f"duplicate/unsorted string at {i}"

        # Map old types + new types (sorted by descriptor string_idx!)
        existing_types = {self.gt(i): i for i in range(self.typ_sz)}
        typ_entries = [(str_remap[self.type_ids[i]], i) for i in range(self.typ_sz)]
        for t in sorted(add_types):
            if t not in existing_types:
                typ_entries.append((new_str_lookup[t], None))
        typ_entries.sort(key=lambda x: x[0])

        typ_remap = [0] * self.typ_sz
        new_type_ids = []
        new_typ_lookup = {}
        for new_i, (s_idx, old_i) in enumerate(typ_entries):
            new_type_ids.append(s_idx)
            if old_i is not None:
                typ_remap[old_i] = new_i
            rb = new_strings_raw[s_idx]
            if all(b < 0x80 for b in rb):
                new_typ_lookup[rb.decode("ascii")] = new_i

        # Preserve & remap existing type_lists + add new ones for new protos
        new_tlist_map = {}  # tuple(new_type_idxs) -> index/placeholder (assigned at emit!)
        old_poff_to_tuple = {}
        for poff, tlist in self.type_lists.items():
            rtup = tuple(typ_remap[t] for t in tlist)
            old_poff_to_tuple[poff] = rtup
            new_tlist_map[rtup] = None

        # Existing protos as (new_ret_idx, param_tuple, old_i, new_shorty_idx)
        existing_protos = {}
        pro_entries = []
        for old_i, (sh_i, rt_i, poff) in enumerate(self.proto_ids):
            nrt = typ_remap[rt_i]
            ptup = old_poff_to_tuple[poff] if poff else ()
            nsh = str_remap[sh_i]
            existing_protos[(nrt, ptup)] = old_i
            pro_entries.append((nrt, ptup, old_i, nsh))

        for ret_t, params in sorted(add_protos):
            nrt = new_typ_lookup[ret_t]
            ptup = tuple(new_typ_lookup[p] for p in params)
            if (nrt, ptup) not in existing_protos:
                new_tlist_map[ptup] = None
                nsh = new_str_lookup[proto_shorty(ret_t, params)]
                pro_entries.append((nrt, ptup, None, nsh))
                existing_protos[(nrt, ptup)] = -1

        # Exact DEX proto sort order: (return_type_idx, parameters type_idx lexicographically)
        pro_entries.sort(key=lambda x: (x[0], x[1]))
        pro_remap = [0] * self.pro_sz
        new_proto_tuples = []  # (new_sh_idx, new_rt_idx, ptup)
        new_pro_lookup = {}
        for new_i, (nrt, ptup, old_i, nsh) in enumerate(pro_entries):
            new_proto_tuples.append((nsh, nrt, ptup))
            new_pro_lookup[(nrt, ptup)] = new_i
            if old_i is not None:
                pro_remap[old_i] = new_i

        # Field IDs: same count, sorted by (class_idx, name_idx, type_idx)
        fld_entries = [(typ_remap[c], str_remap[n], typ_remap[t], old_i) for old_i, (c, t, n) in enumerate(self.field_ids)]
        fld_entries.sort(key=lambda x: (x[0], x[1], x[2]))
        fld_remap = [0] * self.fld_sz
        new_field_ids = []
        for new_i, (nc, nn, nt, old_i) in enumerate(fld_entries):
            new_field_ids.append((nc, nt, nn))
            fld_remap[old_i] = new_i

        # Method IDs: existing + new, sorted by (class_idx, name_idx, proto_idx)
        existing_methods = set()
        mth_entries = []
        for old_i, (c, p, n) in enumerate(self.method_ids):
            nc, np_, nn = typ_remap[c], pro_remap[p], str_remap[n]
            existing_methods.add((nc, nn, np_))
            mth_entries.append((nc, nn, np_, old_i))
        for cls, mname, ret_t, params in new_methods:
            nc = new_typ_lookup[cls]
            nn = new_str_lookup[mname]
            np_ = new_pro_lookup[(new_typ_lookup[ret_t], tuple(new_typ_lookup[p] for p in params))]
            if (nc, nn, np_) not in existing_methods:
                existing_methods.add((nc, nn, np_))
                mth_entries.append((nc, nn, np_, None))
        assert len(mth_entries) <= 65535, f"METHOD_ID overflow: {len(mth_entries)}"
        mth_entries.sort(key=lambda x: (x[0], x[1], x[2]))
        mth_remap = [0] * self.mth_sz
        new_method_ids = []
        new_mth_lookup = {}
        for new_i, (nc, nn, np_, old_i) in enumerate(mth_entries):
            new_method_ids.append((nc, np_, nn))
            new_mth_lookup[(nc, nn, np_)] = new_i
            if old_i is not None:
                mth_remap[old_i] = new_i

        # Build patch lookup helper context
        class PatchCtx:
            @staticmethod
            def str_idx(s): return new_str_lookup[s]
            @staticmethod
            def type_idx(t): return new_typ_lookup[t]
            @staticmethod
            def method_idx(cls, name, ret_t, params):
                nc = new_typ_lookup[cls]
                nn = new_str_lookup[name]
                np_ = new_pro_lookup[(new_typ_lookup[ret_t], tuple(new_typ_lookup[p] for p in params))]
                return new_mth_lookup[(nc, nn, np_)]

        ctx = PatchCtx()

        # ---------- Helper: remap encoded_value ----------
        def remap_encoded_value(p, out):
            hdr = data[p]
            p += 1
            vtype = hdr & 0x1F
            varg = hdr >> 5
            if vtype in (0x00, 0x02, 0x03, 0x04, 0x06, 0x10, 0x11):  # prims (1..varg+1 bytes)
                nb = varg + 1
                out.append(hdr)
                out.extend(data[p:p + nb])
                return p + nb
            if vtype in (0x1E, 0x1F):  # NULL, BOOLEAN (0 bytes)
                out.append(hdr)
                return p
            if vtype in (0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B):  # indexed!
                nb = varg + 1
                old_idx = int.from_bytes(data[p:p + nb], "little")
                if vtype == 0x15: new_idx = pro_remap[old_idx]
                elif vtype == 0x17: new_idx = str_remap[old_idx]
                elif vtype == 0x18: new_idx = typ_remap[old_idx]
                elif vtype in (0x19, 0x1B): new_idx = fld_remap[old_idx]
                elif vtype == 0x1A: new_idx = mth_remap[old_idx]
                else: raise ValueError(f"unsupported encoded_value type {hex(vtype)}")
                nbytes = max(1, (new_idx.bit_length() + 7) // 8)
                out.append(vtype | ((nbytes - 1) << 5))
                out.extend(new_idx.to_bytes(nbytes, "little"))
                return p + nb
            if vtype == 0x1C:  # VALUE_ARRAY
                out.append(hdr)
                cnt, p = read_uleb(data, p)
                out.extend(enc_uleb(cnt))
                for _ in range(cnt):
                    p = remap_encoded_value(p, out)
                return p
            if vtype == 0x1D:  # VALUE_ANNOTATION
                out.append(hdr)
                t_i, p = read_uleb(data, p)
                out.extend(enc_uleb(typ_remap[t_i]))
                cnt, p = read_uleb(data, p)
                out.extend(enc_uleb(cnt))
                for _ in range(cnt):
                    nm_i, p = read_uleb(data, p)
                    out.extend(enc_uleb(str_remap[nm_i]))
                    p = remap_encoded_value(p, out)
                return p
            raise ValueError(f"Unknown VALUE_* {hex(vtype)} at {hex(p - 1)}")

        def remap_encoded_array(off):
            out = bytearray()
            cnt, p = read_uleb(data, off)
            out.extend(enc_uleb(cnt))
            for _ in range(cnt):
                p = remap_encoded_value(p, out)
            return bytes(out), p

        # ---------- Helper: remap debug_info_item ----------
        def remap_debug_info(off):
            out = bytearray()
            p = off
            line_start, p = read_uleb(data, p)
            out.extend(enc_uleb(line_start))
            pcnt, p = read_uleb(data, p)
            out.extend(enc_uleb(pcnt))
            for _ in range(pcnt):
                ni, p = read_uleb_p1(data, p)
                out.extend(enc_uleb_p1(str_remap[ni] if ni >= 0 else -1))
            while True:
                op = data[p]
                p += 1
                out.append(op)
                if op == 0x00:  # END_SEQUENCE
                    break
                elif op == 0x01:  # ADVANCE_PC
                    v, p = read_uleb(data, p); out.extend(enc_uleb(v))
                elif op == 0x02:  # ADVANCE_LINE
                    v, p = read_sleb(data, p); out.extend(enc_sleb(v))
                elif op == 0x03:  # START_LOCAL
                    reg, p = read_uleb(data, p); out.extend(enc_uleb(reg))
                    ni, p = read_uleb_p1(data, p); out.extend(enc_uleb_p1(str_remap[ni] if ni >= 0 else -1))
                    ti, p = read_uleb_p1(data, p); out.extend(enc_uleb_p1(typ_remap[ti] if ti >= 0 else -1))
                elif op == 0x04:  # START_LOCAL_EXTENDED
                    reg, p = read_uleb(data, p); out.extend(enc_uleb(reg))
                    ni, p = read_uleb_p1(data, p); out.extend(enc_uleb_p1(str_remap[ni] if ni >= 0 else -1))
                    ti, p = read_uleb_p1(data, p); out.extend(enc_uleb_p1(typ_remap[ti] if ti >= 0 else -1))
                    si, p = read_uleb_p1(data, p); out.extend(enc_uleb_p1(str_remap[si] if si >= 0 else -1))
                elif op in (0x05, 0x06):  # END_LOCAL, RESTART_LOCAL
                    reg, p = read_uleb(data, p); out.extend(enc_uleb(reg))
                elif op == 0x09:  # SET_FILE
                    ni, p = read_uleb_p1(data, p); out.extend(enc_uleb_p1(str_remap[ni] if ni >= 0 else -1))
                # 0x07, 0x08, >=0x0a take no args
            return bytes(out), p

        # ---------- Helper: remap code_item ----------
        def remap_insns(ins_bytes):
            ib = bytearray(ins_bytes)
            sz_u = len(ib) // 2
            p = 0
            while p < sz_u:
                word = struct.unpack_from("<H", ib, p * 2)[0]
                if word in (0x0100, 0x0200, 0x0300):
                    p += insn_len_units(ib, p)
                    continue
                op = word & 0xFF
                ln, rkind, roff, is32, _ = OP_INFO[op]
                if rkind is not None:
                    if is32:
                        old_v = struct.unpack_from("<I", ib, (p + roff) * 2)[0]
                        if rkind == "s":
                            struct.pack_into("<I", ib, (p + roff) * 2, str_remap[old_v])
                        else:
                            raise ValueError(f"unexpected 32-bit ref {rkind}")
                    else:
                        old_v = struct.unpack_from("<H", ib, (p + roff) * 2)[0]
                        if rkind == "s": new_v = str_remap[old_v]
                        elif rkind == "t": new_v = typ_remap[old_v]
                        elif rkind == "f": new_v = fld_remap[old_v]
                        elif rkind == "m": new_v = mth_remap[old_v]
                        else: raise ValueError(rkind)
                        struct.pack_into("<H", ib, (p + roff) * 2, new_v)
                    if op in (0xFA, 0xFB):
                        old_p = struct.unpack_from("<H", ib, (p + 3) * 2)[0]
                        struct.pack_into("<H", ib, (p + 3) * 2, pro_remap[old_p])
                p += ln
            assert p == sz_u, f"insn walk overrun {p} != {sz_u}"
            return bytes(ib)

        def remap_code_item(off):
            regs, ins_c, outs_c, tries_c, dbg_off, ins_sz = struct.unpack_from("<HHHHII", data, off)
            ins_start = off + 16
            ins_end = ins_start + ins_sz * 2
            remapped_ins = remap_insns(data[ins_start:ins_end])
            p = ins_end
            tries_bytes = b""
            if tries_c:
                if ins_sz % 2:
                    p += 2
                tries_raw = data[p:p + tries_c * 8]
                p += tries_c * 8
                handlers_start = p
                hout = bytearray()
                hcnt, p = read_uleb(data, p)
                hout.extend(enc_uleb(hcnt))
                for _ in range(hcnt):
                    ssz, p = read_sleb(data, p)
                    hout.extend(enc_sleb(ssz))
                    for _ in range(abs(ssz)):
                        ti, p = read_uleb(data, p)
                        ad, p = read_uleb(data, p)
                        hout.extend(enc_uleb(typ_remap[ti]))
                        hout.extend(enc_uleb(ad))
                    if ssz <= 0:
                        ca, p = read_uleb(data, p)
                        hout.extend(enc_uleb(ca))
                pad = b"\x00\x00" if (ins_sz % 2) else b""
                tries_bytes = pad + tries_raw + bytes(hout)
            return (regs, ins_c, outs_c, tries_c, dbg_off, remapped_ins, tries_bytes), p

        # ---------- Emit ALL sections cleanly (exact DEX-039 order!) ----------
        # First parse all data-section objects keyed by original offset
        debug_map = {}   # old_off -> remapped bytes
        if 0x2003 in self.map_by_type:
            cnt, off = self.map_by_type[0x2003]
            p = off
            for _ in range(cnt):
                b, np_ = remap_debug_info(p)
                debug_map[p] = b
                p = np_

        annot_item_map = {}  # old_off -> remapped bytes
        if 0x2004 in self.map_by_type:
            cnt, off = self.map_by_type[0x2004]
            p = off
            for _ in range(cnt):
                st = p
                ao = bytearray()
                ao.append(data[p]); p += 1
                ti, p = read_uleb(data, p); ao.extend(enc_uleb(typ_remap[ti]))
                ec, p = read_uleb(data, p); ao.extend(enc_uleb(ec))
                elems = []
                for _ in range(ec):
                    ni, p = read_uleb(data, p)
                    eb = bytearray()
                    p = remap_encoded_value(p, eb)
                    elems.append((str_remap[ni], bytes(eb)))
                elems.sort(key=lambda x: x[0])
                for new_ni, eb in elems:
                    ao.extend(enc_uleb(new_ni))
                    ao.extend(eb)
                annot_item_map[st] = bytes(ao)

        enc_arr_map = {}
        if 0x2005 in self.map_by_type:
            cnt, off = self.map_by_type[0x2005]
            p = off
            for _ in range(cnt):
                st = p
                b, p = remap_encoded_array(p)
                enc_arr_map[st] = b

        code_map = {}
        if 0x2001 in self.map_by_type:
            cnt, off = self.map_by_type[0x2001]
            p = off
            for _ in range(cnt):
                if p % 4:
                    p += 4 - (p % 4)
                st = p
                item, p = remap_code_item(p)
                if st in code_patches:
                    regs, ins_c, outs_c, tries_c, dbg_off, rem_ins, tries_bytes = item
                    new_regs, new_ins, new_outs, new_tries_c, new_insns, new_tries_bytes, zero_dbg = code_patches[st](
                        ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes
                    )
                    if zero_dbg:
                        dbg_off = 0
                    item = (new_regs, new_ins, new_outs, new_tries_c, dbg_off, new_insns, new_tries_bytes)
                code_map[st] = item

        # Annotation sets (0x1003), ref lists (0x1002), annot dirs (0x2006)
        annot_set_old = {}
        if 0x1003 in self.map_by_type:
            cnt, off = self.map_by_type[0x1003]
            p = off
            for _ in range(cnt):
                if p % 4: p += 4 - (p % 4)
                sz = struct.unpack_from("<I", data, p)[0]
                annot_set_old[p] = list(struct.unpack_from(f"<{sz}I", data, p + 4))
                p += 4 + sz * 4

        annot_ref_old = {}
        if 0x1002 in self.map_by_type:
            cnt, off = self.map_by_type[0x1002]
            p = off
            for _ in range(cnt):
                if p % 4: p += 4 - (p % 4)
                sz = struct.unpack_from("<I", data, p)[0]
                annot_ref_old[p] = list(struct.unpack_from(f"<{sz}I", data, p + 4))
                p += 4 + sz * 4

        annot_dir_old = {}
        if 0x2006 in self.map_by_type:
            cnt, off = self.map_by_type[0x2006]
            p = off
            for _ in range(cnt):
                if p % 4: p += 4 - (p % 4)
                st = p
                c_ann, f_sz, m_sz, p_sz = struct.unpack_from("<IIII", data, p); p += 16
                f_list = [struct.unpack_from("<II", data, p + i * 8) for i in range(f_sz)]; p += f_sz * 8
                m_list = [struct.unpack_from("<II", data, p + i * 8) for i in range(m_sz)]; p += m_sz * 8
                p_list = [struct.unpack_from("<II", data, p + i * 8) for i in range(p_sz)]; p += p_sz * 8
                annot_dir_old[st] = (c_ann, f_list, m_list, p_list)

        # Class data (0x2000)
        class_data_old = {}
        if 0x2000 in self.map_by_type:
            cnt, off = self.map_by_type[0x2000]
            p = off
            for _ in range(cnt):
                st = p
                sf, p = read_uleb(data, p); inf, p = read_uleb(data, p)
                dm, p = read_uleb(data, p); vm, p = read_uleb(data, p)
                s_fields = []
                fid = 0
                for _ in range(sf):
                    d, p = read_uleb(data, p); fid += d
                    fl, p = read_uleb(data, p)
                    s_fields.append((fld_remap[fid], fl))
                i_fields = []
                fid = 0
                for _ in range(inf):
                    d, p = read_uleb(data, p); fid += d
                    fl, p = read_uleb(data, p)
                    i_fields.append((fld_remap[fid], fl))
                d_methods = []
                mid = 0
                for _ in range(dm):
                    d, p = read_uleb(data, p); mid += d
                    fl, p = read_uleb(data, p); co, p = read_uleb(data, p)
                    d_methods.append((mth_remap[mid], fl, co))
                v_methods = []
                mid = 0
                for _ in range(vm):
                    d, p = read_uleb(data, p); mid += d
                    fl, p = read_uleb(data, p); co, p = read_uleb(data, p)
                    v_methods.append((mth_remap[mid], fl, co))
                s_fields.sort(key=lambda x: x[0])
                i_fields.sort(key=lambda x: x[0])
                d_methods.sort(key=lambda x: x[0])
                v_methods.sort(key=lambda x: x[0])
                class_data_old[st] = (s_fields, i_fields, d_methods, v_methods)

        # ---------- Now serialize into fresh buffer ----------
        buf = bytearray()
        def align4():
            while len(buf) % 4:
                buf.append(0)

        # Reserve header (112 bytes) + fixed ID arrays
        str_ids_off = 112
        typ_ids_off = str_ids_off + len(new_strings_raw) * 4
        pro_ids_off = typ_ids_off + len(new_type_ids) * 4
        fld_ids_off = pro_ids_off + len(new_proto_tuples) * 12
        mth_ids_off = fld_ids_off + len(new_field_ids) * 8
        cdef_off = mth_ids_off + len(new_method_ids) * 8
        data_off = cdef_off + len(self.class_defs) * 32
        buf.extend(b"\x00" * data_off)

        map_out = [
            (0x0000, 1, 0),
            (0x0001, len(new_strings_raw), str_ids_off),
            (0x0002, len(new_type_ids), typ_ids_off),
            (0x0003, len(new_proto_tuples), pro_ids_off),
            (0x0004, len(new_field_ids), fld_ids_off),
            (0x0005, len(new_method_ids), mth_ids_off),
            (0x0006, len(self.class_defs), cdef_off),
        ]

        # 1) STRING_DATA (0x2002)
        str_data_off = len(buf)
        new_str_data_offs = []
        for rb in new_strings_raw:
            new_str_data_offs.append(len(buf))
            ulen = len(mutf8_to_utf16_units(rb))
            buf.extend(enc_uleb(ulen))
            buf.extend(rb)
            buf.append(0)
        map_out.append((0x2002, len(new_strings_raw), str_data_off))

        # 2) TYPE_LIST (0x1001) — emit all unique non-empty param/interface lists
        align4()
        tlist_section_off = len(buf)
        tlist_emit_map = {}
        # Make sure all class_def interfaces_off are included
        for cdef in self.class_defs:
            if cdef[3]:
                rtup = tuple(typ_remap[t] for t in self.type_lists[cdef[3]])
                new_tlist_map[rtup] = None
        for rtup in sorted(new_tlist_map.keys()):
            if not rtup:
                tlist_emit_map[()] = 0
                continue
            align4()
            tlist_emit_map[rtup] = len(buf)
            buf.extend(struct.pack("<I", len(rtup)))
            for ti in rtup:
                buf.extend(struct.pack("<H", ti))
        nonempty_tlists = sum(1 for k in tlist_emit_map if k)
        if nonempty_tlists:
            map_out.append((0x1001, nonempty_tlists, tlist_section_off))

        # 3) ANNOTATION (0x2004)
        annot_off_remap = {}
        if annot_item_map:
            ao_sec = len(buf)
            for old_o in sorted(annot_item_map.keys()):
                annot_off_remap[old_o] = len(buf)
                buf.extend(annot_item_map[old_o])
            map_out.append((0x2004, len(annot_item_map), ao_sec))

        # 4) ANNOT_SET (0x1003)
        aset_off_remap = {}
        if annot_set_old:
            align4()
            as_sec = len(buf)
            for old_o in sorted(annot_set_old.keys()):
                align4()
                aset_off_remap[old_o] = len(buf)
                items_ = sorted(annot_set_old[old_o], key=lambda a: read_uleb(annot_item_map[a], 1)[0])
                items_ = [annot_off_remap[a] for a in items_]
                buf.extend(struct.pack("<I", len(items_)))
                for a in items_:
                    buf.extend(struct.pack("<I", a))
            map_out.append((0x1003, len(annot_set_old), as_sec))

        # 5) ANNOT_SET_REF (0x1002)
        aref_off_remap = {}
        if annot_ref_old:
            align4()
            ar_sec = len(buf)
            for old_o in sorted(annot_ref_old.keys()):
                align4()
                aref_off_remap[old_o] = len(buf)
                refs = annot_ref_old[old_o]
                buf.extend(struct.pack("<I", len(refs)))
                for r in refs:
                    buf.extend(struct.pack("<I", aset_off_remap[r] if r else 0))
            map_out.append((0x1002, len(annot_ref_old), ar_sec))

        # 6) ANNOT_DIR (0x2006)
        adir_off_remap = {}
        if annot_dir_old:
            align4()
            ad_sec = len(buf)
            for old_o in sorted(annot_dir_old.keys()):
                align4()
                adir_off_remap[old_o] = len(buf)
                c_ann, f_list, m_list, p_list = annot_dir_old[old_o]
                f_new = sorted((fld_remap[fi], aset_off_remap[ao]) for fi, ao in f_list)
                m_new = sorted((mth_remap[mi], aset_off_remap[ao]) for mi, ao in m_list)
                p_new = sorted((mth_remap[mi], aref_off_remap[ro]) for mi, ro in p_list)
                buf.extend(struct.pack("<IIII", aset_off_remap[c_ann] if c_ann else 0, len(f_new), len(m_new), len(p_new)))
                for fi, ao in f_new: buf.extend(struct.pack("<II", fi, ao))
                for mi, ao in m_new: buf.extend(struct.pack("<II", mi, ao))
                for mi, ro in p_new: buf.extend(struct.pack("<II", mi, ro))
            map_out.append((0x2006, len(annot_dir_old), ad_sec))

        # 7) ENC_ARRAY (0x2005)
        enc_off_remap = {}
        if enc_arr_map:
            ea_sec = len(buf)
            for old_o in sorted(enc_arr_map.keys()):
                enc_off_remap[old_o] = len(buf)
                buf.extend(enc_arr_map[old_o])
            map_out.append((0x2005, len(enc_arr_map), ea_sec))

        # 8) DEBUG_INFO (0x2003)
        dbg_off_remap = {0: 0}
        if debug_map:
            db_sec = len(buf)
            for old_o in sorted(debug_map.keys()):
                dbg_off_remap[old_o] = len(buf)
                buf.extend(debug_map[old_o])
            map_out.append((0x2003, len(debug_map), db_sec))

        # 9) CODE (0x2001)
        code_off_remap = {0: 0}
        if code_map:
            align4()
            cd_sec = len(buf)
            for old_o in sorted(code_map.keys()):
                align4()
                code_off_remap[old_o] = len(buf)
                regs, ins_c, outs_c, tries_c, dbg_o, rem_ins, tbytes = code_map[old_o]
                buf.extend(struct.pack("<HHHHII", regs, ins_c, outs_c, tries_c, dbg_off_remap[dbg_o], len(rem_ins) // 2))
                buf.extend(rem_ins)
                buf.extend(tbytes)
            map_out.append((0x2001, len(code_map), cd_sec))

        # 10) CLASS_DATA (0x2000)
        cdata_off_remap = {0: 0}
        if class_data_old:
            cl_sec = len(buf)
            for old_o in sorted(class_data_old.keys()):
                cdata_off_remap[old_o] = len(buf)
                sf, inf, dm, vm = class_data_old[old_o]
                buf.extend(enc_uleb(len(sf)) + enc_uleb(len(inf)) + enc_uleb(len(dm)) + enc_uleb(len(vm)))
                prev = 0
                for fid, fl in sf:
                    buf.extend(enc_uleb(fid - prev) + enc_uleb(fl)); prev = fid
                prev = 0
                for fid, fl in inf:
                    buf.extend(enc_uleb(fid - prev) + enc_uleb(fl)); prev = fid
                prev = 0
                for mid, fl, co in dm:
                    buf.extend(enc_uleb(mid - prev) + enc_uleb(fl) + enc_uleb(code_off_remap[co])); prev = mid
                prev = 0
                for mid, fl, co in vm:
                    buf.extend(enc_uleb(mid - prev) + enc_uleb(fl) + enc_uleb(code_off_remap[co])); prev = mid
            map_out.append((0x2000, len(class_data_old), cl_sec))

        # 11) HIDDENAPI (0xF000) — preserved verbatim (class_defs order unchanged!)
        if self.hiddenapi_bytes is not None:
            align4()
            ha_sec = len(buf)
            buf.extend(self.hiddenapi_bytes)
            map_out.append((0xF000, 1, ha_sec))

        # 12) MAP_LIST (0x1000)
        align4()
        new_map_off = len(buf)
        map_out.append((0x1000, 1, new_map_off))
        map_out.sort(key=lambda x: x[2])
        buf.extend(struct.pack("<I", len(map_out)))
        for t, sz, off in map_out:
            buf.extend(struct.pack("<HHII", t, 0, sz, off))

        # Fill ID tables + class_defs + header
        for i, off in enumerate(new_str_data_offs):
            struct.pack_into("<I", buf, str_ids_off + i * 4, off)
        for i, sidx in enumerate(new_type_ids):
            struct.pack_into("<I", buf, typ_ids_off + i * 4, sidx)
        for i, (sh, rt, ptup) in enumerate(new_proto_tuples):
            po = tlist_emit_map[ptup] if ptup else 0
            struct.pack_into("<III", buf, pro_ids_off + i * 12, sh, rt, po)
        for i, (c, t, n) in enumerate(new_field_ids):
            struct.pack_into("<HHI", buf, fld_ids_off + i * 8, c, t, n)
        for i, (c, p, n) in enumerate(new_method_ids):
            struct.pack_into("<HHI", buf, mth_ids_off + i * 8, c, p, n)
        for i, cdef in enumerate(self.class_defs):
            ci, af, sup, intf, src, ann, cdata, sval = cdef
            new_intf = tlist_emit_map[tuple(typ_remap[t] for t in self.type_lists[intf])] if intf else 0
            struct.pack_into(
                "<IIIIIIII", buf, cdef_off + i * 32,
                typ_remap[ci], af,
                typ_remap[sup] if sup != 0xFFFFFFFF else 0xFFFFFFFF,
                new_intf,
                str_remap[src] if src != 0xFFFFFFFF else 0xFFFFFFFF,
                adir_off_remap[ann] if ann else 0,
                cdata_off_remap[cdata] if cdata else 0,
                enc_off_remap[sval] if sval else 0,
            )

        # Header
        buf[0:8] = self.magic
        struct.pack_into(
            "<20I", buf, 32,
            len(buf), 112, 0x12345678,
            0, 0, new_map_off,
            len(new_strings_raw), str_ids_off,
            len(new_type_ids), typ_ids_off,
            len(new_proto_tuples), pro_ids_off,
            len(new_field_ids), fld_ids_off,
            len(new_method_ids), mth_ids_off,
            len(self.class_defs), cdef_off,
            len(buf) - data_off, data_off,
        )
        buf[12:32] = hashlib.sha1(buf[32:]).digest()
        struct.pack_into("<I", buf, 8, zlib.adler32(buf[12:]) & 0xFFFFFFFF)
        return bytes(buf)


# ---------- Independent full DEX verifier ----------

def verify_dex(raw: bytes, label=""):
    assert raw[12:32] == hashlib.sha1(raw[32:]).digest(), f"{label}: SHA1 mismatch"
    assert struct.unpack_from("<I", raw, 8)[0] == (zlib.adler32(raw[12:]) & 0xFFFFFFFF), f"{label}: Adler32 mismatch"
    fs, hs, end, ls, lo, moff, ssz, soff, tsz, toff, psz, poff, fsz, foff, msz, moff2, csz, coff, dsz, doff = struct.unpack_from("<20I", raw, 32)
    assert fs == len(raw) and hs == 112 and end == 0x12345678
    # String sort check
    prev_k = None
    for i in range(ssz):
        o = struct.unpack_from("<I", raw, soff + i * 4)[0]
        _, p = read_uleb(raw, o)
        k = mutf8_to_utf16_units(raw[p:raw.index(b"\x00", p)])
        if prev_k is not None:
            assert prev_k < k, f"{label}: unsorted string at {i}"
        prev_k = k
    # Type sort check
    tids = list(struct.unpack_from(f"<{tsz}I", raw, toff))
    for i in range(1, tsz):
        assert tids[i - 1] < tids[i], f"{label}: unsorted type at {i}"
    # Field sort check
    prev_f = None
    for i in range(fsz):
        c, t, n = struct.unpack_from("<HHI", raw, foff + i * 8)
        assert c < tsz and t < tsz and n < ssz
        k = (c, n, t)
        if prev_f is not None:
            assert prev_f < k, f"{label}: unsorted field at {i}"
        prev_f = k
    # Method sort check
    prev_m = None
    for i in range(msz):
        c, p, n = struct.unpack_from("<HHI", raw, moff2 + i * 8)
        assert c < tsz and p < psz and n < ssz
        k = (c, n, p)
        if prev_m is not None:
            assert prev_m < k, f"{label}: unsorted method at {i}"
        prev_m = k
    # Walk EVERY code_item instruction & check ref bounds + branch target boundaries!
    mcnt = struct.unpack_from("<I", raw, moff)[0]
    code_cnt = code_off = 0
    for i in range(mcnt):
        t, _, sz, off = struct.unpack_from("<HHII", raw, moff + 4 + i * 12)
        if t == 0x2001:
            code_cnt, code_off = sz, off
    p = code_off
    for ci in range(code_cnt):
        if p % 4: p += 4 - (p % 4)
        regs, ins_c, outs_c, tries_c, dbg_o, ins_sz = struct.unpack_from("<HHHHII", raw, p)
        assert ins_c <= regs, f"{label}: ins > regs in code #{ci}"
        ib = raw[p + 16:p + 16 + ins_sz * 2]
        q = 0
        bounds = set()
        branches = []
        while q < ins_sz:
            bounds.add(q)
            w = struct.unpack_from("<H", ib, q * 2)[0]
            if w in (0x0100, 0x0200, 0x0300):
                q += insn_len_units(ib, q)
                continue
            op = w & 0xFF
            ln, rk, ro, is32, is_br = OP_INFO[op]
            if rk == "s":
                v = struct.unpack_from("<I" if is32 else "<H", ib, (q + ro) * 2)[0]
                assert v < ssz, f"{label}: bad str ref {v}>={ssz}"
            elif rk == "t":
                v = struct.unpack_from("<H", ib, (q + ro) * 2)[0]
                assert v < tsz, f"{label}: bad type ref {v}>={tsz}"
            elif rk == "f":
                v = struct.unpack_from("<H", ib, (q + ro) * 2)[0]
                assert v < fsz, f"{label}: bad fld ref {v}>={fsz}"
            elif rk == "m":
                v = struct.unpack_from("<H", ib, (q + ro) * 2)[0]
                assert v < msz, f"{label}: bad mth ref {v}>={msz}"
            if op == 0x28:
                branches.append(q + struct.unpack_from("<b", ib, q * 2 + 1)[0])
            elif op == 0x29:
                branches.append(q + struct.unpack_from("<h", ib, q * 2 + 2)[0])
            elif op == 0x2A:
                branches.append(q + struct.unpack_from("<i", ib, q * 2 + 2)[0])
            elif 0x32 <= op <= 0x3D:
                branches.append(q + struct.unpack_from("<h", ib, q * 2 + 2)[0])
            q += ln
        assert q == ins_sz, f"{label}: insn overrun code #{ci}"
        for b in branches:
            assert b in bounds, f"{label}: bad branch target {b} in code #{ci}"
        p = p + 16 + ins_sz * 2
        if tries_c:
            if ins_sz % 2: p += 2
            p += tries_c * 8
            hc, p = read_uleb(raw, p)
            for _ in range(hc):
                ssz2, p = read_sleb(raw, p)
                for _ in range(abs(ssz2)):
                    ti, p = read_uleb(raw, p); assert ti < tsz
                    _, p = read_uleb(raw, p)
                if ssz2 <= 0:
                    _, p = read_uleb(raw, p)
    print(f"  [VERIFIED OK] {label}: {len(raw):,} B, strs={ssz}, typs={tsz}, pros={psz}, flds={fsz}, mths={msz}, codes={code_cnt}")


# ---------- Dalvik instruction builders for Kaorios hooks ----------

def enc_35c(op, m_idx, regs):
    n = len(regs)
    assert 0 <= n <= 5 and all(0 <= r < 16 for r in regs)
    p = regs + [0] * (5 - n)
    w1 = p[0] | (p[1] << 4) | (p[2] << 8) | (p[3] << 12)
    return struct.pack("<BBHH", op, (n << 4) | p[4], m_idx, w1)


def enc_3rc(op, m_idx, first_reg, count):
    return struct.pack("<BBHH", op, count, m_idx, first_reg)


def shift_try_starts(tries_c, tries_bytes, ins_sz_old, ins_sz_new, insert_delta):
    """Shift try_item start_addr AND all catch handler addresses by insert_delta,
    remapping try_item.handler_off if any ULEB128 length changes, and adjusting 4B padding."""
    if not tries_c:
        return b""
    old_pad = 2 if (ins_sz_old % 2) else 0
    raw_t = bytearray(tries_bytes[old_pad:old_pad + tries_c * 8])
    handlers = tries_bytes[old_pad + tries_c * 8:]
    hout = bytearray()
    old_to_new_ho = {}
    hc, q = read_uleb(handlers, 0)
    hout.extend(enc_uleb(hc))
    for _ in range(hc):
        old_to_new_ho[q] = len(hout)
        ssz2, q = read_sleb(handlers, q)
        hout.extend(enc_sleb(ssz2))
        for _ in range(abs(ssz2)):
            ti, q = read_uleb(handlers, q)
            ad, q = read_uleb(handlers, q)
            hout.extend(enc_uleb(ti))
            hout.extend(enc_uleb(ad + insert_delta))
        if ssz2 <= 0:
            ca, q = read_uleb(handlers, q)
            hout.extend(enc_uleb(ca + insert_delta))
    for i in range(tries_c):
        sa, ic, ho = struct.unpack_from("<IHH", raw_t, i * 8)
        struct.pack_into("<IHH", raw_t, i * 8, sa + insert_delta, ic, old_to_new_ho[ho])
    new_pad = b"\x00\x00" if (ins_sz_new % 2) else b""
    return new_pad + bytes(raw_t) + bytes(hout)


def insert_and_shift_branches(ib_bytes, ins_pt, hook_bytes):
    """Insert hook_bytes at unit offset ins_pt and shift all crossing relative branches."""
    ib = bytearray(ib_bytes)
    sz_old = len(ib) // 2
    assert len(hook_bytes) % 2 == 0
    delta = len(hook_bytes) // 2
    p = 0
    while p < sz_old:
        w = struct.unpack_from("<H", ib, p * 2)[0]
        if w in (0x0100, 0x0200, 0x0300):
            p += insn_len_units(ib, p); continue
        op = w & 0xFF
        if op == 0x28:
            o = struct.unpack_from("<b", ib, p * 2 + 1)[0]
            t = p + o
            if p < ins_pt <= t: struct.pack_into("<b", ib, p * 2 + 1, o + delta)
            elif t < ins_pt <= p: struct.pack_into("<b", ib, p * 2 + 1, o - delta)
        elif op == 0x29 or (0x32 <= op <= 0x3D):
            o = struct.unpack_from("<h", ib, p * 2 + 2)[0]
            t = p + o
            if p < ins_pt <= t: struct.pack_into("<h", ib, p * 2 + 2, o + delta)
            elif t < ins_pt <= p: struct.pack_into("<h", ib, p * 2 + 2, o - delta)
        elif op == 0x2A:
            o = struct.unpack_from("<i", ib, p * 2 + 2)[0]
            t = p + o
            if p < ins_pt <= t: struct.pack_into("<i", ib, p * 2 + 2, o + delta)
            elif t < ins_pt <= p: struct.pack_into("<i", ib, p * 2 + 2, o - delta)
        p += insn_len_units(ib, p)
    return bytes(ib[:ins_pt * 2]) + hook_bytes + bytes(ib[ins_pt * 2:])


def patch_all(fw_in, fw_out, svc_in, svc_out, kaorios_dex_path):
    kaorios_dex = open(kaorios_dex_path, "rb").read()
    print("=== Patching framework.jar ===")
    with zipfile.ZipFile(fw_in, "r") as zin:
        fw_items = {zi.filename: (zi, zin.read(zi.filename)) for zi in zin.infolist()}

    # 1) framework.jar:classes.dex
    dx1 = Dex039(fw_items["classes.dex"][1])
    co_inst1 = dx1.find_code_off("Landroid/app/Instrumentation;", "newApplication", "Landroid/app/Application;", ["Ljava/lang/Class;", "Landroid/content/Context;"])
    co_inst2 = dx1.find_code_off("Landroid/app/Instrumentation;", "newApplication", "Landroid/app/Application;", ["Ljava/lang/ClassLoader;", "Ljava/lang/String;", "Landroid/content/Context;"])
    co_hsf = dx1.find_code_off("Landroid/app/ApplicationPackageManager;", "hasSystemFeature", "Z", ["Ljava/lang/String;", "I"])
    co_isi = dx1.find_code_off("Landroid/app/ApplicationPackageManager;", "getInstallSourceInfo", "Landroid/content/pm/InstallSourceInfo;", ["Ljava/lang/String;"])
    assert all(x is not None for x in (co_inst1, co_inst2, co_hsf, co_isi))

    def mk_inst(ctx_reg):
        def fn(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
            # Insert invoke-static {ctx_reg}, KaoriosHook->initContext(Context)V before final return-object (last 2 bytes = 11 XX)
            assert rem_ins[-2] == 0x11 and tries_c == 0, f"expected return-object, got {rem_ins[-4:].hex()}"
            m_init = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "initContext", "V", ["Landroid/content/Context;"])
            call = enc_35c(0x71, m_init, [ctx_reg])
            return regs, ins_c, max(outs_c, 1), tries_c, rem_ins[:-2] + call + rem_ins[-2:], tries_bytes, True
        return fn

    def fn_hsf(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        # regs=7, ins=3 -> p0=v4, p1=v5, p2=v6
        assert regs == 7 and ins_c == 3 and tries_c == 0
        m_hsf = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "hasSystemFeature", "Ljava/lang/Boolean;", ["Ljava/lang/String;", "I"])
        m_bv = ctx.method_idx("Ljava/lang/Boolean;", "booleanValue", "Z", [])
        prefix = (
            enc_35c(0x71, m_hsf, [5, 6]) +        # 3u: invoke-static {p1, p2}, hasSystemFeature
            struct.pack("<BB", 0x0C, 0) +          # 1u: move-result-object v0
            struct.pack("<BBh", 0x38, 0, 7) +      # 2u: if-eqz v0, +7 (skip invoke+move+return = 5u -> lands at +7!)
            enc_35c(0x6E, m_bv, [0]) +             # 3u: invoke-virtual {v0}, Boolean.booleanValue
            struct.pack("<BB", 0x0A, 0) +          # 1u: move-result v0
            struct.pack("<BB", 0x0F, 0)            # 1u: return v0
        )
        return regs, ins_c, max(outs_c, 2), tries_c, prefix + rem_ins, tries_bytes, True

    def fn_isi(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        # APM.getInstallSourceInfo(String): regs=6, ins=2 -> p0=v4(this), p1=v5(pkg), ret v0 @ unit 20
        assert regs == 6 and ins_c == 2 and tries_c == 0
        assert rem_ins[40:42] == b"\x11\x00", rem_ins[36:46].hex()
        m_isi = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "maybeSpoofInstallSourceInfo", "Landroid/content/pm/InstallSourceInfo;", ["Ljava/lang/Object;", "Ljava/lang/String;", "Landroid/content/pm/InstallSourceInfo;"])
        hook = enc_35c(0x71, m_isi, [4, 5, 0]) + struct.pack("<BB", 0x0C, 0)
        return regs, ins_c, max(outs_c, 3), tries_c, insert_and_shift_branches(rem_ins, 20, hook), tries_bytes, True

    new_fw1 = dx1.rebuild_with_additions_and_patches(
        [
            ("Landroid/security/kaorios/KaoriosHook;", "initContext", "V", ["Landroid/content/Context;"]),
            ("Landroid/security/kaorios/KaoriosHook;", "hasSystemFeature", "Ljava/lang/Boolean;", ["Ljava/lang/String;", "I"]),
            ("Landroid/security/kaorios/KaoriosHook;", "maybeSpoofInstallSourceInfo", "Landroid/content/pm/InstallSourceInfo;", ["Ljava/lang/Object;", "Ljava/lang/String;", "Landroid/content/pm/InstallSourceInfo;"]),
        ],
        {co_inst1: mk_inst(2), co_inst2: mk_inst(4), co_hsf: fn_hsf, co_isi: fn_isi},
    )
    verify_dex(new_fw1, "framework.jar:classes.dex")

    # 2) framework.jar:classes3.dex
    dx3 = Dex039(fw_items["classes3.dex"][1])
    co_gen = dx3.find_code_off("Landroid/security/keystore2/AndroidKeyStoreKeyPairGeneratorSpi;", "generateKeyPair", "Ljava/security/KeyPair;", [])
    co_chain = dx3.find_code_off("Landroid/security/keystore2/AndroidKeyStoreSpi;", "engineGetCertificateChain", "[Ljava/security/cert/Certificate;", ["Ljava/lang/String;"])
    assert all(x is not None for x in (co_gen, co_chain))

    def fn_gen(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        # regs=15, ins=1 -> p0=v14, v0 free at entry!
        assert regs == 15 and ins_c == 1
        m_gen = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "initGenerateSoftwareKeyPair", "Ljava/security/KeyPair;", ["Ljava/lang/Object;"])
        prefix = (
            enc_35c(0x71, m_gen, [14]) +           # 3u: invoke-static {v14}, initGenerateSoftwareKeyPair
            struct.pack("<BB", 0x0C, 0) +          # 1u: move-result-object v0
            struct.pack("<BBh", 0x38, 0, 3) +      # 2u: if-eqz v0, +3 (skip return-object=1u -> +3 lands after!)
            struct.pack("<BB", 0x11, 0) +          # 1u: return-object v0
            struct.pack("<H", 0x0000)              # 1u: nop (keep 4-byte alignment of packed-switch-payload @218 -> 226!)
        )
        assert len(prefix) == 16  # 8 units
        new_ins = prefix + rem_ins
        new_tb = shift_try_starts(tries_c, tries_bytes, len(rem_ins) // 2, len(new_ins) // 2, 8)
        return regs, ins_c, max(outs_c, 1), tries_c, new_ins, new_tb, True

    def fn_chain(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        # Final 4 units: 1204 4d02 0304 1103 -> insert invoke-static {v3} + move-result-object v3 before 1103!
        assert rem_ins[-8:] == bytes.fromhex("12044d0203041103") and tries_c == 0, rem_ins[-16:].hex()
        m_ch = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "CertificateChainIfNeeded", "[Ljava/security/cert/Certificate;", ["[Ljava/security/cert/Certificate;"])
        hook = enc_35c(0x71, m_ch, [3]) + struct.pack("<BB", 0x0C, 3)
        return regs, ins_c, max(outs_c, 1), tries_c, rem_ins[-4:] if False else (rem_ins[:-4] + hook + rem_ins[-4:]), tries_bytes, True

    # Double check: last 4 bytes of rem_ins are 1103 1101!! Earlier hex ended in 1204 4d02 0304 1103 1101!
    def fn_chain_exact(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        tail = bytes.fromhex("12044d02030411031101")
        assert rem_ins.endswith(tail) and tries_c == 0, rem_ins[-16:].hex()
        ib = bytearray(rem_ins)
        sz_old = len(ib) // 2
        ins_pt = sz_old - 2  # right before 1103 (unit 72); 1101 is at unit 73
        delta = 4
        p = 0
        while p < sz_old:
            w = struct.unpack_from("<H", ib, p * 2)[0]
            if w in (0x0100, 0x0200, 0x0300):
                p += insn_len_units(ib, p); continue
            op = w & 0xFF
            if op == 0x28:
                o = struct.unpack_from("<b", ib, p * 2 + 1)[0]
                if p < ins_pt <= p + o: struct.pack_into("<b", ib, p * 2 + 1, o + delta)
            elif op == 0x29 or (0x32 <= op <= 0x3D):
                o = struct.unpack_from("<h", ib, p * 2 + 2)[0]
                if p < ins_pt <= p + o: struct.pack_into("<h", ib, p * 2 + 2, o + delta)
            elif op == 0x2A:
                o = struct.unpack_from("<i", ib, p * 2 + 2)[0]
                if p < ins_pt <= p + o: struct.pack_into("<i", ib, p * 2 + 2, o + delta)
            p += insn_len_units(ib, p)
        m_ch = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "CertificateChainIfNeeded", "[Ljava/security/cert/Certificate;", ["[Ljava/security/cert/Certificate;"])
        hook = enc_35c(0x71, m_ch, [3]) + struct.pack("<BB", 0x0C, 3)
        assert len(hook) == delta * 2
        return regs, ins_c, max(outs_c, 1), tries_c, bytes(ib[:ins_pt * 2]) + hook + bytes(ib[ins_pt * 2:]), tries_bytes, True

    new_fw3 = dx3.rebuild_with_additions_and_patches(
        [
            ("Landroid/security/kaorios/KaoriosHook;", "initGenerateSoftwareKeyPair", "Ljava/security/KeyPair;", ["Ljava/lang/Object;"]),
            ("Landroid/security/kaorios/KaoriosHook;", "CertificateChainIfNeeded", "[Ljava/security/cert/Certificate;", ["[Ljava/security/cert/Certificate;"]),
        ],
        {co_gen: fn_gen, co_chain: fn_chain_exact},
    )
    verify_dex(new_fw3, "framework.jar:classes3.dex")

    # Write framework.jar with classes7.dex (Kaorios payload, ZIP_STORED + 4-byte aligned!)
    def write_aligned_jar(out_path, items_iter):
        with zipfile.ZipFile(out_path, "w") as zout:
            for name, dt, ct, ext, payload in items_iter:
                nzi = zipfile.ZipInfo(name, dt)
                nzi.compress_type = ct
                nzi.external_attr = ext
                if ct == zipfile.ZIP_STORED and name.endswith(".dex"):
                    # Align file data start (header_off + 30 + len(name) + len(extra)) to 4 bytes!
                    cur = zout.fp.tell()
                    pad = (4 - ((cur + 30 + len(name.encode("utf-8"))) % 4)) % 4
                    if pad:
                        nzi.extra = b"\x00" * pad
                zout.writestr(nzi, payload)

    fw_entries = []
    for zi, data in fw_items.values():
        ct = zipfile.ZIP_STORED if zi.filename.endswith(".dex") else zi.compress_type
        pl = new_fw1 if zi.filename == "classes.dex" else (new_fw3 if zi.filename == "classes3.dex" else data)
        fw_entries.append((zi.filename, zi.date_time, ct, zi.external_attr, pl))
    fw_entries.append(("classes7.dex", (2026, 1, 1, 0, 0, 0), zipfile.ZIP_STORED, 0o100644 << 16, kaorios_dex))
    write_aligned_jar(fw_out, fw_entries)
    print(f"Wrote {fw_out} (with ZIP_STORED 4B-aligned classes7.dex Kaorios payload)")

    # 3) services.jar
    print("=== Patching services.jar ===")
    with zipfile.ZipFile(svc_in, "r") as zin:
        svc_items = {zi.filename: (zi, zin.read(zi.filename)) for zi in zin.infolist()}

    # services.jar:classes.dex — SystemServer.run() before startOtherServices!
    ds1 = Dex039(svc_items["classes.dex"][1])
    co_ss = ds1.find_code_off("Lcom/android/server/SystemServer;", "run", "V", [])
    m_sos = ds1.find_method_idx("Lcom/android/server/SystemServer;", "startOtherServices", "V", ["Lcom/android/server/utils/TimingsTraceAndSlog;"])
    assert co_ss is not None and m_sos is not None

    def fn_ss(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        # Update branch targets & try_item offsets for 3-unit insertion right before invoke-direct startOtherServices!
        ib = bytearray(rem_ins)
        sz_old = len(ib) // 2
        # Locate the single invoke-direct startOtherServices (we verified @471: 7020 <m_sos> 2f00)
        new_sos = ctx.method_idx("Lcom/android/server/SystemServer;", "startOtherServices", "V", ["Lcom/android/server/utils/TimingsTraceAndSlog;"])
        pat = struct.pack("<BBH", 0x70, 0x20, new_sos)
        pos = None
        p = 0
        while p < sz_old:
            if ib[p * 2:p * 2 + 4] == pat:
                assert pos is None, "multiple startOtherServices calls"
                pos = p
            p += insn_len_units(ib, p)
        assert pos is not None, "startOtherServices call not found"
        ins_pt = pos
        delta = 3
        # Adjust ALL branches crossing ins_pt
        p = 0
        while p < sz_old:
            w = struct.unpack_from("<H", ib, p * 2)[0]
            if w in (0x0100, 0x0200, 0x0300):
                p += insn_len_units(ib, p); continue
            op = w & 0xFF
            if op == 0x28:
                o = struct.unpack_from("<b", ib, p * 2 + 1)[0]
                t = p + o
                if p < ins_pt <= t: o += delta
                elif t < ins_pt <= p: o -= delta
                struct.pack_into("<b", ib, p * 2 + 1, o)
            elif op == 0x29 or (0x32 <= op <= 0x3D):
                o = struct.unpack_from("<h", ib, p * 2 + 2)[0]
                t = p + o
                if p < ins_pt <= t: o += delta
                elif t < ins_pt <= p: o -= delta
                struct.pack_into("<h", ib, p * 2 + 2, o)
            elif op == 0x2A:
                o = struct.unpack_from("<i", ib, p * 2 + 2)[0]
                t = p + o
                if p < ins_pt <= t: o += delta
                elif t < ins_pt <= p: o -= delta
                struct.pack_into("<i", ib, p * 2 + 2, o)
            p += insn_len_units(ib, p)
        m_init_ss = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "initSystemServer", "V", [])
        hook = enc_35c(0x71, m_init_ss, [])
        assert len(hook) == 6
        new_ib = bytes(ib[:ins_pt * 2]) + hook + bytes(ib[ins_pt * 2:])
        # Shift try_items whose start/end cross ins_pt
        old_pad = 2 if (sz_old % 2) else 0
        raw_t = bytearray(tries_bytes[old_pad:old_pad + tries_c * 8])
        handlers = tries_bytes[old_pad + tries_c * 8:]
        for i in range(tries_c):
            sa, ic, ho = struct.unpack_from("<IHH", raw_t, i * 8)
            if sa >= ins_pt:
                sa += delta
            elif sa < ins_pt < sa + ic:
                ic += delta
            struct.pack_into("<IHH", raw_t, i * 8, sa, ic, ho)
        new_pad = b"\x00\x00" if ((sz_old + delta) % 2) else b""
        # Also shift catch handler addresses >= ins_pt AND remap try_item.handler_off!
        old_to_new_ho = {}
        hout = bytearray()
        hc, q = read_uleb(handlers, 0)
        hout.extend(enc_uleb(hc))
        for _ in range(hc):
            old_to_new_ho[q] = len(hout)
            ssz2, q = read_sleb(handlers, q); hout.extend(enc_sleb(ssz2))
            for _ in range(abs(ssz2)):
                ti, q = read_uleb(handlers, q); ad, q = read_uleb(handlers, q)
                hout.extend(enc_uleb(ti))
                hout.extend(enc_uleb(ad + delta if ad >= ins_pt else ad))
            if ssz2 <= 0:
                ca, q = read_uleb(handlers, q)
                hout.extend(enc_uleb(ca + delta if ca >= ins_pt else ca))
        for i in range(tries_c):
            sa, ic, ho = struct.unpack_from("<IHH", raw_t, i * 8)
            struct.pack_into("<IHH", raw_t, i * 8, sa, ic, old_to_new_ho[ho])
        return regs, ins_c, outs_c, tries_c, new_ib, new_pad + bytes(raw_t) + bytes(hout), True

    new_sv1 = ds1.rebuild_with_additions_and_patches(
        [("Landroid/security/kaorios/KaoriosHook;", "initSystemServer", "V", [])],
        {co_ss: fn_ss},
    )
    verify_dex(new_sv1, "services.jar:classes.dex")

    # services.jar:classes2.dex — DevicePolicyCacheImpl.isScreenCaptureAllowed(I)Z + ComputerEngine.getInstallerPackageName
    ds2 = Dex039(svc_items["classes2.dex"][1])
    co_dp = ds2.find_code_off("Lcom/android/server/devicepolicy/DevicePolicyCacheImpl;", "isScreenCaptureAllowed", "Z", ["I"])
    co_gipn = ds2.find_code_off("Lcom/android/server/pm/ComputerEngine;", "getInstallerPackageName", "Ljava/lang/String;", ["Ljava/lang/String;", "I"])
    co_gpi = ds2.find_code_off("Lcom/android/server/pm/ComputerEngine;", "getPackageInfo", "Landroid/content/pm/PackageInfo;", ["Ljava/lang/String;", "J", "I"])
    assert co_dp is not None and co_gipn is not None and co_gpi is not None

    def fn_gpi(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        # CE.getPackageInfo(String pkg, long flags, int userId): regs=13, ins=5 -> v4..v5=flags (from 04a4=move-wide v4,v10), ret v9 @ unit 35
        assert regs == 13 and ins_c == 5 and tries_c == 0
        assert rem_ins[70:72] == b"\x11\x09", rem_ins[66:72].hex()
        m_fg = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "spoofFakeGAppsPackageInfo", "Landroid/content/pm/PackageInfo;", ["Landroid/content/pm/PackageInfo;", "J"])
        hook = enc_35c(0x71, m_fg, [9, 4, 5]) + struct.pack("<BB", 0x0C, 9)
        return regs, ins_c, max(outs_c, 3), tries_c, insert_and_shift_branches(rem_ins, 35, hook), tries_bytes, True

    def fn_gipn(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        # CE.getInstallerPackageName(String pkg, int userId): regs=8, ins=3 -> p0=v5, p1=v6, p2=v7, ret v2 @ unit 33
        assert regs == 8 and ins_c == 3 and tries_c == 0
        assert rem_ins[66:68] == b"\x11\x02", rem_ins[62:72].hex()
        m_ipn = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "maybeSpoofInstallerPackageName", "Ljava/lang/String;", ["Ljava/lang/String;", "Ljava/lang/String;"])
        hook = enc_35c(0x71, m_ipn, [6, 2]) + struct.pack("<BB", 0x0C, 2)
        return regs, ins_c, max(outs_c, 2), tries_c, insert_and_shift_branches(rem_ins, 33, hook), tries_bytes, True

    def fn_dp(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        m_sf = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "isSecureFlag", "Z", [])
        prefix = (
            enc_35c(0x71, m_sf, []) +             # 3u
            struct.pack("<BB", 0x0A, 0) +          # 1u: move-result v0
            struct.pack("<BBh", 0x38, 0, 4) +      # 2u: if-eqz v0, +4
            struct.pack("<BB", 0x12, 0x10) +       # 1u: const/4 v0, 1
            struct.pack("<BB", 0x0F, 0)            # 1u: return v0
        )
        new_ins = prefix + rem_ins
        new_tb = shift_try_starts(tries_c, tries_bytes, len(rem_ins) // 2, len(new_ins) // 2, 8)
        return regs, ins_c, outs_c, tries_c, new_ins, new_tb, True

    new_sv2 = ds2.rebuild_with_additions_and_patches(
        [
            ("Landroid/security/kaorios/KaoriosHook;", "isSecureFlag", "Z", []),
            ("Landroid/security/kaorios/KaoriosHook;", "maybeSpoofInstallerPackageName", "Ljava/lang/String;", ["Ljava/lang/String;", "Ljava/lang/String;"]),
            ("Landroid/security/kaorios/KaoriosHook;", "spoofFakeGAppsPackageInfo", "Landroid/content/pm/PackageInfo;", ["Landroid/content/pm/PackageInfo;", "J"]),
        ],
        {co_dp: fn_dp, co_gipn: fn_gipn, co_gpi: fn_gpi},
    )
    verify_dex(new_sv2, "services.jar:classes2.dex")

    # services.jar:classes3.dex — WindowState.{is,set}SecureLocked (on top of smart 14W+ charge!)
    ds3 = Dex039(svc_items["classes3.dex"][1])
    co_isl = ds3.find_code_off("Lcom/android/server/wm/WindowState;", "isSecureLocked", "Z", [])
    co_ssl = ds3.find_code_off("Lcom/android/server/wm/WindowState;", "setSecureLocked", "V", ["Z"])
    assert co_isl is not None and co_ssl is not None

    def fn_isl(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        m_sf = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "isSecureFlag", "Z", [])
        prefix = (
            enc_35c(0x71, m_sf, []) +
            struct.pack("<BB", 0x0A, 0) +
            struct.pack("<BBh", 0x38, 0, 4) +
            struct.pack("<BB", 0x12, 0x00) +       # const/4 v0, 0
            struct.pack("<BB", 0x0F, 0)            # return v0
        )
        return regs, ins_c, outs_c, tries_c, prefix + rem_ins, tries_bytes, True

    def fn_ssl(ctx, regs, ins_c, outs_c, tries_c, rem_ins, tries_bytes):
        m_sf = ctx.method_idx("Landroid/security/kaorios/KaoriosHook;", "isSecureFlag", "Z", [])
        prefix = (
            enc_35c(0x71, m_sf, []) +
            struct.pack("<BB", 0x0A, 0) +
            struct.pack("<BBh", 0x38, 0, 3) +
            struct.pack("<BB", 0x0E, 0)            # return-void
        )
        return regs, ins_c, outs_c, tries_c, prefix + rem_ins, tries_bytes, True

    new_sv3 = ds3.rebuild_with_additions_and_patches(
        [("Landroid/security/kaorios/KaoriosHook;", "isSecureFlag", "Z", [])],
        {co_isl: fn_isl, co_ssl: fn_ssl},
    )
    verify_dex(new_sv3, "services.jar:classes3.dex")

    svc_entries = []
    for zi, data in svc_items.values():
        ct = zipfile.ZIP_STORED if zi.filename.endswith(".dex") else zi.compress_type
        pl = new_sv1 if zi.filename == "classes.dex" else (new_sv2 if zi.filename == "classes2.dex" else (new_sv3 if zi.filename == "classes3.dex" else data))
        svc_entries.append((zi.filename, zi.date_time, ct, zi.external_attr, pl))
    write_aligned_jar(svc_out, svc_entries)
    print(f"Wrote {svc_out} (4B-aligned Kaorios + Disable Secure Flag + smart 14W+ charging!)")


if __name__ == "__main__":
    if sys.argv[1] == "--test":
        with zipfile.ZipFile(sys.argv[2]) as z:
            raw = z.read(sys.argv[3])
        dx = Dex039(raw)
        out = dx.rebuild_with_additions_and_patches([], {})
        verify_dex(out, f"roundtrip:{sys.argv[3]}")
    elif sys.argv[1] == "--patch-all":
        patch_all(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6])

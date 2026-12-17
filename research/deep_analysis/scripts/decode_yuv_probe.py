#!/usr/bin/env python3
"""Decode the lean RouteFYuvProbe v2 OFF log using only the Python stdlib."""

import argparse
import json
import re
import struct
import sys


FW_VA = (0x64000000, 0x64800000)
FW_PA = (0x04000000, 0x04800000)
DMM_VA = (0x71000000, 0x72000000)
DMM_PA = (0x11000000, 0x12000000)
WORD_LINE = re.compile(
    r"^(.*?) index=([0-9a-fA-F]{8}) off=([0-9a-fA-F]{8})"
    r"(?: ((?:[0-9a-fA-F]{8})(?: [0-9a-fA-F]{8})*))?$"
)
RECORD_LINE = re.compile(
    r"^record index=([0-9a-fA-F]{8}) va=([0-9a-fA-F]{8}) "
    r"flag438=([0-9a-fA-F]{8}) slot533=([0-9a-fA-F]{8})$"
)
LOOP_LINE = re.compile(
    r"^record loop_fields index=([0-9a-fA-F]{8}) "
    r"\+174=([0-9a-fA-F]{8}) \+178=([0-9a-fA-F]{8})$"
)
APL_HEADER = re.compile(
    r"^(apl_active_bank|apl_bank_ext|apl_sel_bases|apl_rt_flags|apl_dma_ports|apl_desc_ring|apl_desc_cnt|apl_gate_60d8|apl_gate_6098|apl_desc_ring2) va=(0x[0-9a-fA-F]+) "
    r"pa=(0x[0-9a-fA-F]+) bytes=(0x[0-9a-fA-F]+)$"
)
COMPACT_BSS_LINE = re.compile(
    r"^(apl_sel_bases|apl_bank_ext|apl_rt_flags|apl_desc_ring|apl_desc_cnt|apl_gate_60d8|apl_gate_6098|apl_desc_ring2|cached_mode_row_profile0|cached_mode_row_profile1|route_p1_counter|route_global_table|manager_row_14|manager_row_15|manager_row_1a) off=([0-9a-fA-F]{8})\s*([0-9a-fA-F]+)$"
)
KV_LINE = re.compile(r"^([A-Za-z0-9_]+)=(.*)$")
MIDREC_NAMES = (
    "apl_rt_flags_word0", "profile0_state_word", "descriptor_counts_word",
    "selector0", "selector1", "profile0_ring_cursor",
    "profile0_ring_buffer_address", "profile1_ring_cursor",
    "port0_addr28", "port0_addr30", "port1_addr28", "port1_addr30",
    "invalidation_byte_64653a24_word", "gate_60d8_profile0_word",
    "gate_6098_profile0_word", "profile1_ring_cursor_halfword_word",
    "cached_profile0_word_6c", "cached_profile1_word_6c",
    "gate_60d8_profile1_word", "global_table_entry0", "global_table_entry1",
    "manager_p0_handle", "manager_p1_handle",
    "manager_p0_selector_status", "manager_p1_selector_status",
    "manager_row_1a_selector_status",
    "enqueue_row9_table_15_a", "enqueue_row9_table_15_b",
    "enqueue_row9_table_14",
)
CACHED_MODE_ROWS = {
    "cached_mode_row_profile0": 0x641F06CC,
    "cached_mode_row_profile1": 0x641F0778,
}
CACHED_MODE_ROW_BYTES = 0xAC
ROUTE_P1_COUNTER_VA = 0x641EF500
ROUTE_GLOBAL_TABLE_VA = 0x64355958
MANAGER_ROWS = {
    "manager_row_14": 0x64347564,
    "manager_row_15": 0x64347598,
    "manager_row_1a": 0x6434769C,
}
MANAGER_ROW_BYTES = 0x34


def hx(value):
    return "0x%08x" % value


def add_words(target, byte_offset, words):
    for index, value in enumerate(words):
        target[byte_offset + index * 4] = value


def word_map_bytes(word_map, length):
    result = bytearray(length)
    for offset, value in word_map.items():
        if 0 <= offset <= length - 4:
            result[offset:offset + 4] = struct.pack("<I", value)
    return bytes(result)


def u16(data, offset):
    return struct.unpack_from("<H", data, offset)[0]


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def pair(data, offset):
    return {"x": u16(data, offset), "y": u16(data, offset + 2),
            "packed": hx(u32(data, offset))}


def decode_picrec(index, words, header, loop_fields):
    data = word_map_bytes({i * 4: value for i, value in enumerate(words)}, 0x40)
    fields = {
        "record_valid": u32(data, 0x00),
        "image_attach": data[0x04],
        "reserved_05_07_hex": data[0x05:0x08].hex(),
        "unit_type": u32(data, 0x08),
        "unit_handle": u16(data, 0x0c),
        "reserved_0e_0f_hex": data[0x0e:0x10].hex(),
        "unit_data_offset": u32(data, 0x10),
        "exposure_time": data[0x14],
        "expose_pic_delay": data[0x15],
        "scenario_end": data[0x16],
        "mirror": data[0x17],
        "record_size": pair(data, 0x18),
        "canvas_size": pair(data, 0x1c),
        "valid_offset": pair(data, 0x20),
        "valid_size": pair(data, 0x24),
        "target_offset": pair(data, 0x28),
        "target_size": pair(data, 0x2c),
        "data_site": data[0x30],
        "iib_number": data[0x31],
        "aspect": data[0x32],
        "yc_compress": data[0x33],
        "data_transfer": data[0x34],
        "data_placement": data[0x35],
        "data_content": data[0x36],
        "data_scan": data[0x37],
        "strip_width": u16(data, 0x38),
        "yc_bit_depth": data[0x3a],
        "reserved_3b": data[0x3b],
        "cam_freq_char_h": u16(data, 0x3c),
        "reserved_3e": u16(data, 0x3e),
    }
    active = header is None or header["flag438"] == 1
    result = {"index": index, "active": active, "raw_words": [hx(x) for x in words],
              "mc_avc_yc_data": fields}
    if header is not None:
        result["record"] = header
    if loop_fields is not None:
        result["loop_fields"] = loop_fields
    return result


def decode_yc_row(index, words):
    data = word_map_bytes({i * 4: value for i, value in enumerate(words)}, 0x24)
    return {
        "index": index,
        "raw_words": [hx(x) for x in words],
        "w1": u16(data, 0x00), "h1": u16(data, 0x02),
        "unit_id0": hx(u32(data, 0x04)),
        "flag": u16(data, 0x08),
        "w2": u16(data, 0x0a), "h2": u16(data, 0x0c),
        "unit_id1": hx(u32(data, 0x10)),
        "yc_compress": data[0x14], "scan": data[0x15],
        "tail_16_23_hex": data[0x16:0x24].hex(),
    }


def pointer_kind(value):
    for name, bounds in (("fw_va_candidate", FW_VA), ("fw_pa_candidate", FW_PA),
                         ("dmm_va_candidate", DMM_VA), ("dmm_pa_candidate", DMM_PA)):
        if bounds[0] <= value < bounds[1]:
            return name
    return None


def decode_log(text):
    values = {}
    packet_chunks_by_label = {
        "apicture_packet": {},
        "apicture_packet_off_live": {},
    }
    picrec_words = {}
    record_headers = {}
    loop_fields = {}
    yc_words = {}
    apl_headers = {}
    apl_words = {
        "apl_active_bank": {}, "apl_sel_bases": {}, "apl_bank_ext": {},
        "apl_rt_flags": {}, "apl_dma_ports": {}, "apl_desc_ring": {},
        "apl_desc_cnt": {}, "apl_gate_60d8": {}, "apl_gate_6098": {},
        "apl_desc_ring2": {}, "route_p1_counter": {},
        "route_global_table": {}, "manager_row_14": {},
        "manager_row_15": {}, "manager_row_1a": {},
    }
    telemetry_words = {}
    midrec_words = {}
    cached_row_words = {label: {} for label in CACHED_MODE_ROWS}
    diagnostics = []

    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line:
            continue
        match = WORD_LINE.match(line)
        if match:
            label, index_hex, offset_hex, words_text = match.groups()
            index, offset = int(index_hex, 16), int(offset_hex, 16)
            words = [int(word, 16) for word in words_text.split()] if words_text else []
            if label in packet_chunks_by_label:
                add_words(packet_chunks_by_label[label], offset, words)
            elif label == "picrec_head":
                add_words(picrec_words.setdefault(index, {}), offset, words)
            elif label == "yc_table_row":
                yc_words[index] = words
            elif label == "route_f_yuv_probe_off telemetry":
                add_words(telemetry_words, offset, words)
            elif label == "midrec_active_bss":
                add_words(midrec_words, offset, words)
            elif label in apl_words:
                add_words(apl_words[label], offset, words)
            else:
                diagnostics.append("line %d: unrecognized word block %s" %
                                   (line_number, label))
            continue

        match = COMPACT_BSS_LINE.match(line)
        if match:
            label, offset_hex, data_hex = match.groups()
            offset = int(offset_hex, 16)
            if len(data_hex) % 8:
                diagnostics.append("line %d: compact BSS data is not u32-aligned" %
                                   line_number)
                continue
            for index in range(0, len(data_hex), 8):
                value = int(data_hex[index:index + 8], 16)
                byte_offset = offset + index // 2
                if label in cached_row_words:
                    cached_row_words[label][byte_offset] = value
                else:
                    apl_words[label][byte_offset] = value
            continue

        match = RECORD_LINE.match(line)
        if match:
            index, va, flag, slot = (int(x, 16) for x in match.groups())
            record_headers[index] = {"va": hx(va), "flag438": flag, "slot533": slot}
            continue
        match = LOOP_LINE.match(line)
        if match:
            index, field174, field178 = (int(x, 16) for x in match.groups())
            loop_fields[index] = {"+0x174": hx(field174), "+0x178": hx(field178)}
            continue
        match = APL_HEADER.match(line)
        if match:
            label, va, pa, size = match.groups()
            apl_headers[label] = {"va": int(va, 16), "pa": int(pa, 16),
                                  "bytes": int(size, 16)}
            continue
        match = KV_LINE.match(line)
        if match:
            key, value = match.groups()
            try:
                values[key] = int(value, 0)
            except ValueError:
                values[key] = value

    handles = []
    decoded_records = []
    for index in sorted(picrec_words):
        word_map = picrec_words[index]
        if len(word_map) != 16:
            diagnostics.append("picrec_head index %d has %d words, expected 16" %
                               (index, len(word_map)))
        words = [word_map.get(offset, 0) for offset in range(0, 0x40, 4)]
        decoded = decode_picrec(index, words, record_headers.get(index),
                                loop_fields.get(index))
        if decoded["active"]:
            handles.append({"record_index": index,
                            "unit_handle": decoded["mc_avc_yc_data"]["unit_handle"]})
        decoded_records.append(decoded)

    packet_label = "apicture_packet"
    packet_chunks = packet_chunks_by_label[packet_label]
    packet_source = "latched_scratch"
    if not packet_chunks:
        packet_label = "apicture_packet_off_live"
        packet_chunks = packet_chunks_by_label[packet_label]
        packet_source = "off_live" if packet_chunks else "unavailable"
    source_va = (values.get("apicture_packet_off_live_source_va")
                 if packet_source == "off_live"
                 else values.get("apicture_snapshot_source_va"))
    packet = {"source": packet_source,
              "packet_captured": values.get(
                  "packet_captured", 1 if packet_source == "latched_scratch" else 0),
              "bytes_expected": values.get(
                  "apicture_packet_off_live_bytes" if packet_source == "off_live"
                  else "apicture_snapshot_bytes", 0x60),
              "source_va": hx(source_va) if isinstance(source_va, int) else source_va,
              "words": [], "sentinel_dword0_is_0xff": False,
              "pointer_candidates": [], "unit_handle_matches": []}
    for byte_offset in range(0, 0x60, 4):
        if byte_offset in packet_chunks:
            packet["words"].append({"offset": hx(byte_offset),
                                    "value": hx(packet_chunks[byte_offset])})
    if 0 in packet_chunks:
        packet["sentinel_dword0_is_0xff"] = packet_chunks[0] == 0xff
    for offset, value in sorted(packet_chunks.items()):
        kind = pointer_kind(value)
        if kind:
            packet["pointer_candidates"].append({"offset": hx(offset),
                                                  "value": hx(value),
                                                  "classification": kind,
                                                  "meaning": "unconfirmed candidate"})
        full_matches = [h["record_index"] for h in handles if value == h["unit_handle"]]
        low_matches = [h["record_index"] for h in handles
                       if (value & 0xffff) == h["unit_handle"]]
        if full_matches or low_matches:
            packet["unit_handle_matches"].append({
                "offset": hx(offset), "value": hx(value),
                "full_dword_record_indices": full_matches,
                "low_16_record_indices": low_matches})

    yc_rows = []
    for index in sorted(yc_words):
        words = yc_words[index]
        if len(words) != 9:
            diagnostics.append("yc_table_row index %d has %d words, expected 9" %
                               (index, len(words)))
            words = (words + [0] * 9)[:9]
        yc_rows.append(decode_yc_row(index, words))

    bank_ext = apl_words["apl_bank_ext"]
    bank_ext_words = [value for _, value in sorted(bank_ext.items())]
    bank_words = [value for _, value in sorted(apl_words["apl_active_bank"].items())]
    if not bank_words and all(offset in bank_ext for offset in range(0x14, 0x34, 4)):
        bank_words = [bank_ext[offset] for offset in range(0x14, 0x34, 4)]
    bank_header = apl_headers.get("apl_active_bank") or {
        "va": 0x641F0974, "pa": 0x041F0974, "bytes": 0x20,
        "source": "slice of apl_bank_ext",
    }
    bank = {"header": bank_header,
            "raw_words": [hx(x) for x in bank_words]}
    if len(bank_words) >= 2:
        bank["kind"] = bank_words[0]
        bank["step_or_value"] = hx(bank_words[1])
    ports_words = {offset: value for offset, value in apl_words["apl_dma_ports"].items()}
    port_rows = []
    for row_index in range(8):
        row_words = [ports_words.get(row_index * 0x38 + word_index * 4)
                     for word_index in range(0x38 // 4)]
        if any(value is None for value in row_words):
            continue
        port_rows.append({"index": row_index, "raw_words": [hx(x) for x in row_words]})

    for label, words in cached_row_words.items():
        if words and len(words) != CACHED_MODE_ROW_BYTES // 4:
            diagnostics.append("%s has %d/43 words" % (label, len(words)))

    if len(packet_chunks) != 24:
        diagnostics.append("packet snapshot has %d/24 words" % len(packet_chunks))
    if len(yc_rows) != 7:
        diagnostics.append("YC table has %d/7 rows" % len(yc_rows))
    if len(bank_words) not in (0, 8):
        diagnostics.append("APL bank snapshot has %d/8 words" % len(bank_words))
    if len(port_rows) != 8:
        diagnostics.append("APL DMA port snapshot has %d/8 rows" % len(port_rows))

    midrec_captured = values.get("midrec_captured")
    midrec_call = values.get("midrec_call")
    if midrec_captured not in (None, 0) and len(midrec_words) != len(MIDREC_NAMES):
        diagnostics.append("midrec snapshot has %d/29 words" % len(midrec_words))
    midrec_snapshot = {
        "captured": midrec_captured,
        "call": hx(midrec_call) if isinstance(midrec_call, int) else midrec_call,
        "words": [hx(midrec_words[offset]) for offset in sorted(midrec_words)],
        "fields": {
            MIDREC_NAMES[index]: hx(midrec_words[index * 4])
            for index in range(len(MIDREC_NAMES))
            if index * 4 in midrec_words
        },
    }
    manager_rows = {}
    for label, base_va in MANAGER_ROWS.items():
        words = apl_words[label]
        if words and len(words) != MANAGER_ROW_BYTES // 4:
            diagnostics.append("%s has %d/13 words" % (label, len(words)))
        raw = word_map_bytes(words, MANAGER_ROW_BYTES)
        manager_rows[label] = {
            "va": hx(base_va),
            "bytes": MANAGER_ROW_BYTES,
            "raw_words": [hx(words[offset]) for offset in sorted(words)],
            "byte_04": raw[4],
            "byte_05": raw[5],
            "word_0c": hx(u32(raw, 0x0C)),
        }

    return {
        "format": "RouteFYuvProbe Wave 121 OFF log",
        "telemetry": {"values": values,
                      "raw_words": [hx(telemetry_words[k])
                                    for k in sorted(telemetry_words)]},
        "midrec_snapshot": midrec_snapshot,
        "route_handle_state": {
            "p1_counter": {
                "va": hx(ROUTE_P1_COUNTER_VA),
                "value": hx(apl_words["route_p1_counter"][0])
                if 0 in apl_words["route_p1_counter"] else None,
            },
            "global_table": {
                "va": hx(ROUTE_GLOBAL_TABLE_VA),
                "raw_words": [hx(apl_words["route_global_table"][offset])
                              for offset in sorted(apl_words["route_global_table"])],
            },
        },
        "manager_rows": manager_rows,
        "cached_mode_rows": {
            label: {
                "va": hx(base_va),
                "bytes": CACHED_MODE_ROW_BYTES,
                "raw_words": [hx(words[offset]) for offset in sorted(words)],
                "canary_word_at_0x6c": hx(words[0x6C])
                if 0x6C in words else None,
            }
            for label, base_va in CACHED_MODE_ROWS.items()
            for words in (cached_row_words[label],)
        },
        "apicture_packet": packet,
        "active_picrec_records": [r for r in decoded_records if r["active"]],
        "yc_table": {"base_va": hx(values["yc_table_base_va"])
                     if isinstance(values.get("yc_table_base_va"), int)
                     else values.get("yc_table_base_va"), "rows": yc_rows},
        "apl_bss": {
            "selectors": {
                "header": apl_headers.get("apl_sel_bases") or {
                    "va": 0x641F0828, "pa": 0x041F0828, "bytes": 0x20,
                },
                "raw_words": [hx(x) for _, x in sorted(
                    apl_words["apl_sel_bases"].items())],
            },
            "bank_ext": {
                "header": apl_headers.get("apl_bank_ext") or {
                    "va": 0x641F0960, "pa": 0x041F0960, "bytes": 0x40,
                },
                "raw_words": [hx(x) for x in bank_ext_words],
            },
            "runtime_flags": {
                "header": apl_headers.get("apl_rt_flags") or {
                    "va": 0x64653A20, "pa": 0x04653A20, "bytes": 0xE0,
                },
                "raw_words": [hx(x) for _, x in sorted(
                    apl_words["apl_rt_flags"].items())],
            },
            "descriptor_ring": {
                "header": apl_headers.get("apl_desc_ring") or {
                    "va": 0x641F0844, "pa": 0x041F0844, "bytes": 0x80,
                },
                "raw_words": [hx(x) for _, x in sorted(
                    apl_words["apl_desc_ring"].items())],
            },
            "descriptor_counts": {
                "header": apl_headers.get("apl_desc_cnt") or {
                    "va": 0x64653B18, "pa": 0x04653B18, "bytes": 0x08,
                },
                "raw_words": [hx(x) for _, x in sorted(
                    apl_words["apl_desc_cnt"].items())],
            },
            "gate_table_60d8": {
                "header": apl_headers.get("apl_gate_60d8") or {
                    "va": 0x641EF4F4, "pa": 0x041EF4F4, "bytes": 0x30,
                },
                "raw_words": [hx(x) for _, x in sorted(
                    apl_words["apl_gate_60d8"].items())],
            },
            "gate_table_6098": {
                "header": apl_headers.get("apl_gate_6098") or {
                    "va": 0x641EF50C, "pa": 0x041EF50C, "bytes": 0x30,
                },
                "raw_words": [hx(x) for _, x in sorted(
                    apl_words["apl_gate_6098"].items())],
            },
            "descriptor_ring2": {
                "header": apl_headers.get("apl_desc_ring2") or {
                    "va": 0x641F0998, "pa": 0x041F0998, "bytes": 0xC0,
                    "cursor_halfword_va": 0x641F099E,
                },
                "raw_words": [hx(x) for _, x in sorted(
                    apl_words["apl_desc_ring2"].items())],
            },
            "active_bank": bank,
            "dma_ports": {"header": apl_headers.get("apl_dma_ports"),
                          "row_stride": "0x38", "rows": port_rows},
        },
        "diagnostics": diagnostics,
    }


def make_word_line(label, index, offset, words):
    return "%s index=%08x off=%08x%s" % (
        label, index, offset,
        " " + " ".join("%08x" % word for word in words) if words else "")


def make_compact_bss_line(label, offset, words):
    return "%s off=%08x %s" % (
        label, offset, "".join("%08x" % word for word in words))


def make_picrec_words(handle=0x1c8f):
    data = bytearray(0x40)
    struct.pack_into("<I", data, 0x00, 1)
    struct.pack_into("<I", data, 0x08, 0x2d9)
    struct.pack_into("<H", data, 0x0c, handle)
    struct.pack_into("<I", data, 0x10, 0)
    data[0x14:0x18] = bytes((1, 2, 3, 4))
    for offset in (0x18, 0x1c, 0x24, 0x2c):
        struct.pack_into("<HH", data, offset, 3840, 2160)
    struct.pack_into("<HH", data, 0x20, 0, 0)
    struct.pack_into("<HH", data, 0x28, 0, 0)
    data[0x30:0x38] = bytes((1, 2, 3, 1, 4, 5, 6, 7))
    struct.pack_into("<H", data, 0x38, 64)
    data[0x3a] = 0
    struct.pack_into("<H", data, 0x3c, 101)
    return list(struct.unpack("<16I", data))


def synthetic_log():
    lines = [
        "slot136_calls=0x00000003",
        "apicture_first_nonzero_call=0x00000002",
        "packet_captured=0x00000001",
        "apicture_snapshot_bytes=0x00000060",
        "apicture_snapshot_source_va=0x71770000",
        "midrec_captured=0x00000020",
        "midrec_call=0x00000020",
        make_word_line("midrec_active_bss", 0, 0,
                       [0x100, 2, 0x303, 0, 0xffffffff, 1,
                        0x1f7c1180, 1, 0, 0xfe0a4000]),
        make_word_line("midrec_active_bss", 0, 0x28,
                       [0, 0xfe0cc000, 0x64653a24, 0x11111111,
                        0x22222222, 0x641f0a00, 0x641f0738, 0x641f07e4,
                        0x80000003, 0x12345678]),
        make_word_line("midrec_active_bss", 0, 0x50,
                       [0x9abcdef0, 0x1001, 0x1002, 0x00000101,
                        0x00000000, 0x00000101, 0x15, 0x15, 0x14]),
        "route_f_yuv_probe_off telemetry index=00000000 off=00000000 " +
        " ".join("%08x" % x for x in range(16)),
        "apicture_packet index=00000000 off=00000000 " +
        " ".join("%08x" % x for x in
                  [0xff, 0, 0, 0x71123400, 0x04123400, 0x1c8f] + [0] * 10),
        "apicture_packet index=00000000 off=00000040 " +
        " ".join("%08x" % x for x in [0x11000100] + [0] * 7),
        "record index=00000000 va=71772ed8 flag438=00000001 slot533=00000000",
        "record loop_fields index=00000000 +174=00000002 +178=00000003",
        make_word_line("picrec_head", 0, 0, make_picrec_words()[:10]),
        make_word_line("picrec_head", 0, 0x28, make_picrec_words()[10:]),
        "yc_table_base_va=0x6433a354", "yc_table_bytes=0x000000fc",
        "yc_table_rows=0x00000007",
    ]
    for row_index in range(7):
        row = bytearray(0x24)
        struct.pack_into("<HHIHHHHI", row, 0, 3840, 2160, 0x2d7,
                         1, 3840, 2160, 0, 0x2d9)
        row[0x14] = 1
        row[0x15] = 0
        lines.append(make_word_line("yc_table_row", row_index, 0,
                                    list(struct.unpack("<9I", row))))
    lines.append("apl_bss_layout=sel=641f0828/20 bank=641f0960/40 flags=64653a20/e0 desc=641f0844/80 desc_cnt=64653b18/08 gate60d8=641ef4f4/30 gate6098=641ef50c/30 desc2=641f0998/c0")
    lines.append("apl_desc_ring2_cursor=641f099e dump_base=641f0998 halfword_aligned=yes")
    for label, words in (
            ("apl_sel_bases", list(range(8))),
            ("apl_bank_ext", [2, 0x1fe00, 3, 4, 5, 2, 0x1fe00, 0] + list(range(8))),
            ("apl_rt_flags", [0] * 56),
            ("apl_desc_ring", list(range(32))),
            ("apl_desc_cnt", [3, 2]),
            ("apl_gate_60d8", list(range(12))),
            ("route_p1_counter", [0x80000003]),
            ("route_global_table", [0x12345678, 0x9abcdef0]),
            ("apl_gate_6098", list(range(12, 24))),
            ("apl_desc_ring2", list(range(48)))):
        for start in range(0, len(words), 16):
            lines.append(make_compact_bss_line(label, start * 4,
                                               words[start:start + 16]))
    for label, base in CACHED_MODE_ROWS.items():
        words = list(range(0x1000, 0x1000 + CACHED_MODE_ROW_BYTES // 4))
        words[0x6C // 4] = 0x641F0738 if base == 0x641F06CC else 0x641F07E4
        for start in range(0, len(words), 16):
            lines.append(make_compact_bss_line(label, start * 4,
                                               words[start:start + 16]))
    for label in MANAGER_ROWS:
        words = [0] * (MANAGER_ROW_BYTES // 4)
        if label == "manager_row_14":
            words[1] = 0x00000101
            words[3] = 0x12345678
        elif label == "manager_row_15":
            words[1] = 0x00000001
            words[3] = 0x87654321
        for start in range(0, len(words), 16):
            lines.append(make_compact_bss_line(label, start * 4,
                                               words[start:start + 16]))
    lines.append("apl_dma_ports va=0x641ef754 pa=0x041ef754 bytes=0x000001c0")
    port_words = list(range(8 * 14))
    for offset in range(0, len(port_words), 16):
        lines.append(make_word_line("apl_dma_ports", 0, offset * 4,
                                    port_words[offset:offset + 16]))
    return "\n".join(lines) + "\n"


def selftest():
    sample = synthetic_log()
    midrec_lines = [line for line in sample.splitlines()
                    if line.startswith("midrec_active_bss index=")]
    assert [line.split(" off=", 1)[1][:8] for line in midrec_lines] == [
        "00000000", "00000028", "00000050"]
    assert [len(line.split()[3:]) for line in midrec_lines] == [10, 10, 9]
    result = decode_log(sample)
    packet = result["apicture_packet"]
    assert packet["packet_captured"] == 1
    assert packet["sentinel_dword0_is_0xff"]
    assert {item["classification"] for item in packet["pointer_candidates"]} >= {
        "dmm_va_candidate", "fw_pa_candidate", "dmm_pa_candidate"}
    assert any(0 in match["low_16_record_indices"]
               for match in packet["unit_handle_matches"])
    record = result["active_picrec_records"][0]["mc_avc_yc_data"]
    assert record["unit_type"] == 0x2d9 and record["unit_handle"] == 0x1c8f
    assert record["image_attach"] == 0 and record["expose_pic_delay"] == 2
    assert record["record_size"]["x"] == 3840 and record["record_size"]["y"] == 2160
    assert record["canvas_size"]["packed"] == "0x08700f00"
    assert record["valid_size"]["packed"] == "0x08700f00"
    assert record["target_size"]["packed"] == "0x08700f00"
    assert record["yc_compress"] == 1 and record["strip_width"] == 64
    assert record["cam_freq_char_h"] == 101
    assert len(result["yc_table"]["rows"]) == 7
    assert result["yc_table"]["rows"][0]["unit_id1"] == "0x000002d9"
    assert result["apl_bss"]["active_bank"]["kind"] == 2
    assert result["apl_bss"]["active_bank"]["step_or_value"] == "0x0001fe00"
    assert len(result["apl_bss"]["selectors"]["raw_words"]) == 8
    assert len(result["apl_bss"]["bank_ext"]["raw_words"]) == 16
    assert len(result["apl_bss"]["runtime_flags"]["raw_words"]) == 56
    assert result["telemetry"]["values"]["apl_bss_layout"].startswith("sel=")
    assert result["midrec_snapshot"]["captured"] == 0x20
    assert result["midrec_snapshot"]["call"] == "0x00000020"
    assert len(result["midrec_snapshot"]["words"]) == 29
    assert result["midrec_snapshot"]["fields"]["profile0_ring_buffer_address"] == "0x1f7c1180"
    assert result["midrec_snapshot"]["fields"]["invalidation_byte_64653a24_word"] == "0x64653a24"
    assert result["midrec_snapshot"]["fields"]["profile1_ring_cursor_halfword_word"] == "0x641f0a00"
    assert result["midrec_snapshot"]["fields"]["cached_profile0_word_6c"] == "0x641f0738"
    assert result["midrec_snapshot"]["fields"]["cached_profile1_word_6c"] == "0x641f07e4"
    assert result["midrec_snapshot"]["fields"]["gate_60d8_profile1_word"] == "0x80000003"
    assert result["midrec_snapshot"]["fields"]["global_table_entry0"] == "0x12345678"
    assert result["midrec_snapshot"]["fields"]["global_table_entry1"] == "0x9abcdef0"
    assert result["midrec_snapshot"]["fields"]["manager_p0_handle"] == "0x00001001"
    assert result["midrec_snapshot"]["fields"]["manager_p1_handle"] == "0x00001002"
    assert result["midrec_snapshot"]["fields"]["enqueue_row9_table_14"] == "0x00000014"
    assert result["route_handle_state"]["p1_counter"]["value"] == "0x80000003"
    assert result["route_handle_state"]["global_table"]["raw_words"] == [
        "0x12345678", "0x9abcdef0"]
    assert result["manager_rows"]["manager_row_14"]["va"] == "0x64347564"
    assert result["manager_rows"]["manager_row_14"]["bytes"] == 0x34
    assert result["manager_rows"]["manager_row_14"]["byte_04"] == 1
    assert result["manager_rows"]["manager_row_14"]["byte_05"] == 1
    assert result["manager_rows"]["manager_row_14"]["word_0c"] == "0x12345678"
    assert result["manager_rows"]["manager_row_1a"]["byte_04"] == 0
    assert result["cached_mode_rows"]["cached_mode_row_profile0"]["va"] == "0x641f06cc"
    assert result["cached_mode_rows"]["cached_mode_row_profile0"]["bytes"] == 0xac
    assert len(result["cached_mode_rows"]["cached_mode_row_profile0"]["raw_words"]) == 43
    assert result["cached_mode_rows"]["cached_mode_row_profile0"]["canary_word_at_0x6c"] == "0x641f0738"
    assert result["cached_mode_rows"]["cached_mode_row_profile1"]["canary_word_at_0x6c"] == "0x641f07e4"
    assert len(result["apl_bss"]["dma_ports"]["rows"]) == 8
    assert len(result["apl_bss"]["dma_ports"]["rows"][0]["raw_words"]) == 14
    assert len(result["apl_bss"]["descriptor_ring"]["raw_words"]) == 32
    assert len(result["apl_bss"]["descriptor_counts"]["raw_words"]) == 2
    assert len(result["apl_bss"]["gate_table_60d8"]["raw_words"]) == 12
    assert len(result["apl_bss"]["gate_table_6098"]["raw_words"]) == 12
    assert len(result["apl_bss"]["descriptor_ring2"]["raw_words"]) == 48
    assert not result["diagnostics"], result["diagnostics"]

    fallback_text = synthetic_log().replace(
        "apicture_packet index=", "apicture_packet_off_live index=")
    fallback_text = fallback_text.replace(
        "packet_captured=0x00000001", "packet_captured=0x00000000")
    fallback_text = fallback_text.replace(
        "midrec_captured=0x00000020", "midrec_captured=0x00000000")
    fallback_text = "\n".join(
        line for line in fallback_text.splitlines()
        if not line.startswith("midrec_active_bss index=")
    ) + "\n"
    fallback_text = fallback_text.replace(
        "apicture_snapshot_bytes=0x00000060\n",
        "apicture_packet_off_live_bytes=0x00000060\n"
        "apicture_packet_off_live_source_va=0x64123400\n")
    fallback = decode_log(fallback_text)
    assert fallback["apicture_packet"]["source"] == "off_live"
    assert fallback["apicture_packet"]["packet_captured"] == 0
    assert fallback["apicture_packet"]["source_va"] == "0x64123400"
    assert fallback["apicture_packet"]["sentinel_dword0_is_0xff"]
    assert not fallback["diagnostics"], fallback["diagnostics"]

    no_space_text = re.sub(
        r"(?m)^((?:apl_sel_bases|apl_bank_ext|apl_rt_flags|apl_desc_ring|apl_desc_cnt|apl_gate_60d8|apl_gate_6098|apl_desc_ring2|cached_mode_row_profile0|cached_mode_row_profile1|route_p1_counter|route_global_table|manager_row_14|manager_row_15|manager_row_1a) off=[0-9a-fA-F]{8}) ",
        r"\1",
        sample,
    )
    no_space = decode_log(no_space_text)
    assert not no_space["diagnostics"], no_space["diagnostics"]
    assert no_space["manager_rows"] == result["manager_rows"]
    assert no_space["apl_bss"] == result["apl_bss"]
    assert no_space["cached_mode_rows"] == result["cached_mode_rows"]
    assert no_space["route_handle_state"] == result["route_handle_state"]
    print("decode_yuv_probe selftest: PASS")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logfile", nargs="?", help="probe log path (default: stdin)")
    parser.add_argument("--selftest", action="store_true", help="run synthetic parser checks")
    args = parser.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    if args.logfile:
        with open(args.logfile, "r", encoding="utf-8", errors="replace") as source:
            text = source.read()
    else:
        text = sys.stdin.read()
    json.dump(decode_log(text), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

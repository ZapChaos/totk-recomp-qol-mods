"""Stage the three native quick-select durability panes for TotK 1.4.3."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

import zstandard

MAP_APP = Path(__file__).resolve().parents[2] / 'app'
sys.path.insert(0, str(MAP_APP))
from gamefiles import Romfs, sarc

ARCHIVE = 'UI/LayoutArchive/Common.Product.140.Nin_NX_NVN.blarc.zs'
CARD = 'blyt/PaIconBtnLight_01.bflyt'
CARD_SHA256 = '1382fbee011e2e6bca9f8d1f1b521f15356422ff793455a06fc168b08117014c'
SCROLLBAR = 'blyt/PaShortCutScrollBar_00.bflyt'
SCROLLBAR_SHA256 = '1d6e5458c075305e05c81398581547228494561fce93a05ad0fc9bdac4d41553'
PARENT = 'N_Born_00'
X, Y, WIDTH, HEIGHT = -8.0, 68.0, 74.0, 4.0
PANES = {
    'P_DuraTrack': (23, 23, 18, 255),
    'P_DuraFill': (192, 220, 202, 255),
    'P_DuraLow': (244, 174, 68, 255),
}
PANE_TAGS = {b'pan1', b'pic1', b'txt1', b'prt1', b'bnd1', b'wnd1', b'scr1', b'ali1', b'cpt1'}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def section_name(section):
    return section[12:36].split(b'\0', 1)[0].decode('ascii')


def sections_of(layout):
    check(layout[:8] == b'FLYT\xff\xfe\x14\0', 'unsupported BFLYT header')
    length, count = struct.unpack_from('<IH', layout, 12)
    check(length == len(layout), 'BFLYT size mismatch')
    sections = []
    offset = 20
    for _ in range(count):
        size = struct.unpack_from('<I', layout, offset + 4)[0]
        check(8 <= size <= len(layout) - offset, 'invalid BFLYT section size')
        sections.append(layout[offset:offset + size])
        offset += size
    check(offset == len(layout), 'BFLYT section count mismatch')
    return sections


def material_section(sections):
    return next(index for index, section in enumerate(sections) if section[:4] == b'mat1')


def materials_of(section):
    count = struct.unpack_from('<H', section, 8)[0]
    offsets = struct.unpack_from(f'<{count}I', section, 12) + (len(section),)
    check(offsets[0] == 12 + 4 * count, 'unexpected material header')
    check(all(left < right for left, right in zip(offsets, offsets[1:])), 'invalid material offsets')
    return [section[left:right] for left, right in zip(offsets, offsets[1:])]


def encode_materials(materials, flags):
    offset = 12 + 4 * len(materials)
    offsets = []
    for material in materials:
        offsets.append(offset)
        offset += len(material)
    header = struct.pack('<4sIHH', b'mat1', offset, len(materials), flags)
    return header + struct.pack(f'<{len(materials)}I', *offsets) + b''.join(materials)


def panes_of(sections):
    parents = []
    last_pane = None
    panes = {}
    closing = {}
    for index, section in enumerate(sections):
        kind = section[:4]
        if kind in PANE_TAGS:
            name = section_name(section)
            check(name not in panes, f'duplicate pane in card: {name}')
            panes[name] = (parents[-1] if parents else None, section)
            last_pane = name
        elif kind == b'pas1':
            check(last_pane in panes, 'missing parent pane')
            parents.append(last_pane)
        elif kind == b'pae1':
            check(parents, 'pane stack underflow')
            closing[parents.pop()] = index
    check(not parents, 'unclosed pane group')
    return panes, closing


def make_card(card, donor):
    check(sha256(card).hexdigest() == CARD_SHA256, 'unexpected card layout revision')
    check(sha256(donor).hexdigest() == SCROLLBAR_SHA256, 'unexpected scrollbar layout revision')
    card_sections = sections_of(card)
    donor_sections = sections_of(donor)
    donor_pane = panes_of(donor_sections)[0]['P_Base_00'][1]
    donor_material_index = struct.unpack_from('<H', donor_pane, 0x64)[0]
    donor_material = materials_of(donor_sections[material_section(donor_sections)])[donor_material_index]
    check(len(donor_material) == 44 and donor_material[28:32] == bytes(4), 'donor is not a solid-color material')
    check(donor_pane[:4] == b'pic1' and len(donor_pane) == 136, 'unexpected donor picture format')

    mat_index = material_section(card_sections)
    old_mat_chunk = card_sections[mat_index]
    old_materials = materials_of(old_mat_chunk)
    new_materials = []
    new_panes = []
    for index, (name, color) in enumerate(PANES.items(), len(old_materials)):
        name_bytes = name.encode('ascii')
        material = bytearray(donor_material)
        material[:28] = name_bytes.ljust(28, b'\0')
        material[-4:] = bytes(color)
        new_materials.append(bytes(material))

        pane = bytearray(donor_pane)
        pane[8] &= ~1  # Hidden until the equipment-card update makes it visible.
        pane[9] = 1  # Left origin with centered parent origin.
        pane[10] = 255
        pane[12:36] = name_bytes.ljust(24, b'\0')
        struct.pack_into('<2f', pane, 0x2C, X, Y)
        struct.pack_into('<2f', pane, 0x4C, WIDTH, HEIGHT)
        struct.pack_into('<H', pane, 0x64, index)
        new_panes.append(bytes(pane))

    mat_flags = struct.unpack_from('<H', old_mat_chunk, 10)[0]
    updated_mat_chunk = encode_materials(old_materials + new_materials, mat_flags)
    insert_at = panes_of(card_sections)[1][PARENT]
    patched_sections = card_sections.copy()
    patched_sections[mat_index] = updated_mat_chunk
    patched_sections[insert_at:insert_at] = new_panes
    header = bytearray(card[:20])
    body = b''.join(patched_sections)
    struct.pack_into('<IH', header, 12, len(header) + len(body), len(patched_sections))
    patched = bytes(header) + body

    actual = sections_of(patched)
    check(materials_of(actual[mat_index]) == old_materials + new_materials, 'material readback mismatch')
    check(actual[insert_at:insert_at + len(PANES)] == new_panes, 'durability panes missing on readback')
    del actual[insert_at:insert_at + len(PANES)]
    actual[mat_index] = old_mat_chunk
    check(actual == card_sections, 'unrelated BFLYT sections changed')
    patched_panes = panes_of(sections_of(patched))[0]
    check(all(patched_panes[name][0] == PARENT for name in PANES), 'durability pane parent mismatch')
    return patched

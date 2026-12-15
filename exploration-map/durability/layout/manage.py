"""Stage, install and restore the TotK 1.4.3 durability layout for each prompt style."""

import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import zlib

import zstandard

import build as layout

VARIANTS = ('native', 'pc', 'playstation', 'playstation-xbox', 'xbox', 'xbox-label')
RESTBL = 'System/Resource/ResourceSizeTable.Product.143.Nin_NX_NVN.rsizetable.zs'
MANIFEST = 'manifest.tsv'
FILES = (layout.ARCHIVE, RESTBL, MANIFEST)






def overlay_dir(variant):
    return 'romfs-patches' if variant == 'native' else f'romfs-patches-{variant}'


def approved_path(root, variant, name):
    path = root / overlay_dir(variant) / name
    if path.resolve() != path:
        raise ValueError(f'overlay file is redirected: {path}')
    return path










def decode_restbl(romfs, compressed):
    dictionary_id = zstandard.get_frame_parameters(compressed).dict_id
    dictionaries = {data.dict_id(): data for data in romfs.dicts().values()}
    dictionary = dictionaries[dictionary_id] if dictionary_id else None
    return zstandard.ZstdDecompressor(dict_data=dictionary).decompress(compressed, max_output_size=1 << 26), dictionary

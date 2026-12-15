"""Minimal readers for TotK game files: TotK Recomp romfs.bin, .zs (zstd + dictionaries), SARC, MSBT, BYML."""
import json
import struct
from pathlib import Path

import zstandard


class Romfs:
    """TotK Recomp keeps the romfs as one romfs.bin plus index.json (path, offset, size)."""

    def __init__(self, folder):
        self.folder = Path(folder)
        index = json.loads((self.folder / 'index.json').read_text(encoding='utf-8'))
        self.files = {f['path']: (f['offset'], f['size']) for f in index['files']}
        self._dicts = None

    def raw(self, path):
        off, size = self.files[path]
        with open(self.folder / 'romfs.bin', 'rb') as f:
            f.seek(off)
            return f.read(size)

    def find(self, prefix, suffix=''):
        return sorted(p for p in self.files if p.startswith(prefix) and p.endswith(suffix))

    def dicts(self):
        if self._dicts is None:
            pack = sarc(zstandard.ZstdDecompressor().decompress(self.raw('Pack/ZsDic.pack.zs'), max_output_size=1 << 26))
            self._dicts = {n: zstandard.ZstdCompressionDict(d) for n, d in pack.items()}
        return self._dicts

    def read(self, path):
        data = self.raw(path)
        if not path.endswith('.zs'):
            return data
        if path.endswith('.pack.zs'):
            d = self.dicts().get('pack.zsdic')
        elif path.endswith('.bcett.byml.zs'):
            d = self.dicts().get('bcett.byml.zsdic')
        else:
            d = self.dicts().get('zs.zsdic')
        for dic in (d, None):
            try:
                dz = zstandard.ZstdDecompressor(dict_data=dic) if dic else zstandard.ZstdDecompressor()
                return dz.decompress(data, max_output_size=1 << 28)
            except zstandard.ZstdError:
                continue
        raise ValueError(f'cannot decompress {path}')


def sarc(data):
    """{name: bytes} of a SARC archive (little endian)."""
    assert data[:4] == b'SARC', 'not a SARC'
    bom = data[6:8]
    e = '<' if bom == b'\xff\xfe' else '>'
    data_start = struct.unpack_from(e + 'I', data, 0x0C)[0]
    sfat = 0x14
    count = struct.unpack_from(e + 'H', data, sfat + 6)[0]
    nodes = [struct.unpack_from(e + 'IIII', data, sfat + 12 + i * 16) for i in range(count)]
    sfnt = sfat + 12 + count * 16
    names_start = sfnt + 8
    out = {}
    for _hash, attr, start, end in nodes:
        if attr & 0x01000000:
            name_off = (attr & 0xFFFF) * 4
            name = data[names_start + name_off:data.index(b'\0', names_start + name_off)].decode('utf-8')
        else:
            name = f'{_hash:08x}'
        out[name] = data[data_start + start:data_start + end]
    return out

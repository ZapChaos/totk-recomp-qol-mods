"""Run both guest callbacks on local Common layouts without starting the game."""

import argparse
import ctypes
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'exploration-map/durability/layout'))
import manage
import build as layout


SHIM = """
#include "qol.h"
void install_layout(void);
static void (*hooks[2])(QolContext *);
void qol_inline(uint32_t address, void (*fn)(QolContext *)) {
    if (address == 0x10c58e0) hooks[0] = fn;
    if (address == 0x0032850) hooks[1] = fn;
}
__declspec(dllexport) const void *invoke(unsigned which, const void *data) {
    QolContext ctx = {0};
    if (!hooks[which]) install_layout();
    if (!hooks[which]) return (void *)1;
    ctx.x[3] = (uintptr_t)data;
    hooks[which](&ctx);
    return (const void *)(uintptr_t)ctx.x[3];
}
"""


def compile_hooks(game):
    llvm = game / 'build-kit/llvm'
    work = ROOT / '.work/qol-layout'
    work.mkdir(parents=True, exist_ok=True)
    dll = work / 'layout-test.dll'
    obj = work / 'layout.o'
    clang = [llvm / 'bin/clang.exe', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
             '-I', ROOT / 'mods', HERE / 'layout.c']
    subprocess.run([*clang, '--target=aarch64-none-elf', '-ffreestanding', '-fPIC',
                    '-c', '-o', obj], check=True)
    imports = subprocess.check_output([llvm / 'bin/llvm-nm.exe', '-u', obj], text=True)
    layout.check(imports.split() == ['U', 'qol_inline'], f'unexpected imports: {imports}')
    subprocess.run([*clang, f'--sysroot={llvm}', '-resource-dir', llvm / 'lib/clang/23',
                    '-shared', '-o', dll, '-x', 'c', '-'], input=SHIM.encode(), check=True)
    invoke = ctypes.CDLL(str(dll)).invoke
    invoke.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    invoke.restype = ctypes.c_void_p
    return invoke


def verify(invoke, members, original, patched):
    layout.check(members[layout.CARD] in (original, patched), 'unrecognized input card')
    count = 0
    for name, data in members.items():
        if not name.endswith('.bflyt'):
            continue
        count += 1
        buffer = ctypes.create_string_buffer(data, len(data))
        for which in (0, 1):
            result = invoke(which, buffer)
            layout.check(result not in (1, None), 'missing hook')
            if name == layout.CARD and data == original:
                layout.check(result != ctypes.addressof(buffer), 'original card was not replaced')
                layout.check(ctypes.string_at(result, len(patched)) == patched,
                             'card differs from layout/build.py')
                layout.check(invoke(which, result) == result, 'patched card was patched twice')
            else:
                layout.check(result == ctypes.addressof(buffer), f'unexpected replacement: {name}')
            layout.check(buffer.raw == data, f'input changed: {name}')
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-root', type=Path, required=True)
    parser.add_argument('--overlay-root', type=Path, action='append', required=True,
                        help='root containing all six romfs-patches* folders, repeatable')
    args = parser.parse_args()
    game = args.game_root.resolve(strict=True)
    invoke = compile_hooks(game)
    romfs = layout.Romfs(game / 'romfs')
    members = layout.sarc(romfs.read(layout.ARCHIVE))
    original = members[layout.CARD]
    patched = layout.make_card(original, members[layout.SCROLLBAR])
    for which in (0, 1):
        layout.check(invoke(which, None) is None, 'null pointer changed')
        edited = ctypes.create_string_buffer(original, len(original))
        edited[-1] = bytes([original[-1] ^ 1])
        layout.check(invoke(which, edited) == ctypes.addressof(edited), 'modified card replaced')
    count = verify(invoke, members, original, patched)
    print(f'ROMFS: {count} BFLYT, expected card SHA256 {sha256(patched).hexdigest()}')
    for root in args.overlay_root:
        root = root.resolve(strict=True)
        for variant in manage.VARIANTS:
            path = manage.approved_path(root, variant, layout.ARCHIVE)
            archive, _ = manage.decode_restbl(romfs, path.read_bytes())
            members = layout.sarc(archive)
            count = verify(invoke, members, original, patched)
            action = 'substituted' if members[layout.CARD] == original else 'already patched'
            print(f'{root.name}/{variant}: {count} BFLYT, {action}, both hooks passed')


if __name__ == '__main__':
    main()

"""Builds the byte patches for Blood II: The Chosen (Steam/GOG 2.1, LithTech 1.x) -> patches/blood2_patches.json.

Same engine family as Shogo, same bugs, same fixes (see build_patches.py for the long explanations);
only the addresses differ. The installer verifies the original bytes before writing.
Run it against the ORIGINAL files: python build_blood2.py <folder with Client.exe and Server.dll>
"""
import json, os, struct, sys
import pefile
from keystone import Ks, KS_ARCH_X86, KS_MODE_32

ks = Ks(KS_ARCH_X86, KS_MODE_32)
GAME = sys.argv[1]  # folder with the ORIGINAL game files (as installed by Steam/GOG)
OUT = os.path.join(os.path.dirname(__file__), "..", "files", "patches.json")


def asm(src, addr):
    enc, _ = ks.asm(src, addr)
    return bytes(enc)


def va2off(pe, va):
    return pe.get_offset_from_rva(va - pe.OPTIONAL_HEADER.ImageBase)


patches = []


def add(file, pe, raw, va, new, desc):
    off = va2off(pe, va)
    patches.append(dict(file=file, offset=off, va=hex(va), orig=raw[off:off + len(new)].hex(), new=new.hex(), desc=desc))


def expect(pe, raw, va, hexbytes, what):
    b = bytes.fromhex(hexbytes.replace(" ", ""))
    off = va2off(pe, va)
    assert raw[off:off + len(b)] == b, f"unexpected bytes at {what} (different build?)"


# ---------------------------------------------------------------------------------------------
# Server.dll: ServerMgr::Update. The frame step is clamped to [0.01, 0.2] s, so above 100 fps the
# game runs faster than real time. Skip the server tick until >= 0.01 s of real time has passed.
# ---------------------------------------------------------------------------------------------
fn = "Server.dll"
pe = pefile.PE(os.path.join(GAME, fn))
raw = open(os.path.join(GAME, fn), "rb").read()
base = pe.OPTIONAL_HEADER.ImageBase
text = [s for s in pe.sections if s.Name.startswith(b".text")][0]
HOOK, RESUME, RET_OK = base + 0x26CB6, base + 0x26CD8, base + 0x26F94
expect(pe, raw, HOOK, "d986f8010000 d8450c 8bce d9550c d9c0 d8a618020000 d99e14020000 d99e18020000", "ServerMgr::Update")
expect(pe, raw, RET_OK, "6a01 58 5f 5e 5b c9 c20800", "ServerMgr::Update return")
expect(pe, raw, base + 0x26DE9, "d98614020000 d815", "frame step clamp")
CAVE = base + text.VirtualAddress + ((text.Misc_VirtualSize + 0xF) & ~0xF)
cave_src = f"""
    fld dword ptr [ebp+0xc]
    fadd dword ptr [esi+0x1f8]
    fld st(0)
    fsub dword ptr [esi+0x218]
    push 0x3C23D70A
    fcom dword ptr [esp]
    add esp, 4
    fnstsw ax
    sahf
    jae plain
    push 0xBD4CCCCD
    fcom dword ptr [esp]
    add esp, 4
    fnstsw ax
    sahf
    jb plain
    ftst
    fnstsw ax
    sahf
    jb skip
    fstp st(0)
    fst dword ptr [ebp+0xc]
    fstp st(0)
    mov dword ptr [esi+0x214], 0x3C23D70A
    fld dword ptr [esi+0x218]
    push 0x3C23D70A
    fadd dword ptr [esp]
    add esp, 4
    fstp dword ptr [esi+0x218]
    mov ecx, esi
    jmp {RESUME:#x}
plain:
    fstp dword ptr [esi+0x214]
    fst dword ptr [ebp+0xc]
    fstp dword ptr [esi+0x218]
    mov ecx, esi
    jmp {RESUME:#x}
skip:
    fstp st(0)
    fstp st(0)
    jmp {RET_OK:#x}
"""
cave = asm(cave_src, CAVE)
assert CAVE - base + len(cave) <= text.VirtualAddress + text.SizeOfRawData, "no room for the server cave"
assert all(b == 0 for b in raw[va2off(pe, CAVE):va2off(pe, CAVE) + len(cave)])
hook = asm(f"jmp {CAVE:#x}", HOOK)
add(fn, pe, raw, HOOK, hook + b"\x90" * (RESUME - HOOK - len(hook)), "ServerMgr::Update: jump to real-time step accumulator")
add(fn, pe, raw, CAVE, cave, "real-time step accumulator (code cave at end of .text)")
vs_off = text.get_file_offset() + 8
patches.append(dict(file=fn, offset=vs_off, va=None, orig=raw[vs_off:vs_off + 4].hex(),
                    new=struct.pack("<I", max(text.Misc_VirtualSize, CAVE - base - text.VirtualAddress + len(cave))).hex(),
                    desc=".text VirtualSize covers the cave"))

# ---------------------------------------------------------------------------------------------
# Client.exe
# ---------------------------------------------------------------------------------------------
fn = "Client.exe"
pe = pefile.PE(os.path.join(GAME, fn))
raw = open(os.path.join(GAME, fn), "rb").read()
base = pe.OPTIONAL_HEADER.ImageBase
assert pe.OPTIONAL_HEADER.DllCharacteristics & 0x0040 == 0 and pe.FILE_HEADER.Characteristics & 1, "Client.exe relocatable"

# new section for the rest
last = pe.sections[-1]
sec_va = (last.VirtualAddress + last.Misc_VirtualSize + 0xFFF) & ~0xFFF
sec_raw = (last.PointerToRawData + last.SizeOfRawData + 0x1FF) & ~0x1FF
assert sec_raw == len(raw) and sec_va == pe.OPTIONAL_HEADER.SizeOfImage
X = base + sec_va
sec = bytearray(0x400)

# widescreen (Hor+). Blood 2 designs every view for 4:3 (normal 90 x 72, zoom, seeing eye, the
# letterbox cutscenes at 90 x 49.5 in a reduced rect, the drunk FOV wobble). The horizontal tangent is
# widened by (screen aspect) / (4/3), so wider screens just see more at the sides. The game makes the
# vertical FOV linear (fovY = 0.8 * fovX), which stretches the image (3% at 90, the other way when
# zoomed); for the full-screen views (fovY > 0.7 fovX) it becomes the exact 4:3 value
# 2*atan(0.75*tan(fovX/2)). The letterbox (fovY = 0.55 fovX, reduced rect) keeps the game's value.
F_HOOK, F_RESUME = 0x40FBFD, 0x40FC17
SCR_W, SCR_H = 0x49118C, 0x491190
expect(pe, raw, F_HOOK, "8bb038010000 89b424d0000000 8bb03c010000 89b424d4000000", "scene setup")
expect(pe, raw, 0x445371, "a38c114900", "screen width store")
fov = asm(f"""
    mov esi, dword ptr [eax+0x138]
    cmp esi, 0x40400000
    jae orig
    cmp dword ptr [{SCR_H:#x}], 0
    jle orig
    fild dword ptr [{SCR_W:#x}]
    fild dword ptr [{SCR_H:#x}]
    fdivp st(1), st(0)
    fld dword ptr [eax+0x138]
    fmul dword ptr [{X + 0x100:#x}]
    fptan
    fstp st(0)
    fld st(0)
    fmul dword ptr [{X + 0x104:#x}]
    fld dword ptr [eax+0x13c]
    fld dword ptr [eax+0x138]
    fmul dword ptr [{X + 0x108:#x}]
    fcomip st(0), st(1)
    fstp st(0)
    jae keep_y
    fld1
    fpatan
    fadd st(0), st(0)
    fstp dword ptr [esp+0xd4]
    jmp do_x
keep_y:
    fstp st(0)
    mov esi, dword ptr [eax+0x13c]
    mov dword ptr [esp+0xd4], esi
do_x:
    fmulp st(1), st(0)
    fmul dword ptr [{X + 0x104:#x}]
    fld1
    fpatan
    fadd st(0), st(0)
    fstp dword ptr [esp+0xd0]
    jmp {F_RESUME:#x}
orig:
    mov dword ptr [esp+0xd0], esi
    mov esi, dword ptr [eax+0x13c]
    mov dword ptr [esp+0xd4], esi
    jmp {F_RESUME:#x}
""", X)
assert len(fov) <= 0x100
sec[:len(fov)] = fov
sec[0x100:0x10C] = struct.pack("<fff", 0.5, 0.75, 0.7)
hook = asm(f"jmp {X:#x}", F_HOOK)
add(fn, pe, raw, F_HOOK, hook + b"\x90" * (F_RESUME - F_HOOK - len(hook)), "scene setup: camera FOV goes through the widescreen fix")

# input drain: after a full batch of 64 events read the device again; buffer 64 -> 1024 events
D_HOOK, D_RESUME, D_READ = 0x42D268, 0x42D26E, 0x42D004
expect(pe, raw, D_HOOK, "8b9b88000000 85db", "end of the input loop")
expect(pe, raw, D_READ, "b900010000 33c0", "input read")
expect(pe, raw, 0x42D08F, "8b44241c", "event count")
# Mouse. The engine rebuilt the mouse speed from DirectInput timestamps (~16 ms resolution), which
# made aim jagged at high FPS: relative axes (type 3) now feed their raw counts. X and Y (objects
# 0 and 1, offsets 0 and 4) go to a pending total that is handed out with a short time smoothing
# (tau 12 ms) at the start of each frame. A 125 Hz mouse at 100 FPS delivers 1 or 2 reports per
# frame (and 0 then 2 when the two clocks line up), which shows as a "slow-slow-jump" turn; the
# smoothing spreads the same counts evenly. Nothing is lost: what isn't handed out stays pending.
M_HOOK, M_SKIP, M_RATE, M_INIT = 0x42D13E, 0x42D24C, 0x42D16E, 0x42D146
expect(pe, raw, M_HOOK, "3986f4000000 7528 8b542410", "input event code")
QPC, QPF = 0x47F130, 0x47F12C
expect(pe, raw, 0x417D0B, "ff1530f14700", "QueryPerformanceCounter call")
expect(pe, raw, 0x417D16, "ff152cf14700", "QueryPerformanceFrequency call")
PX, PY, LAST, FREQ, TAU, K1E4 = (X + o for o in (0x1C0, 0x1C4, 0x1C8, 0x1D0, 0x1D8, 0x1DC))
sec[0x1D8:0x1E0] = struct.pack("<ff", 0.012, 10000.0)
mcave = asm(f"""
    cmp ebx, 3
    jne other
    mov eax, dword ptr [edi-4]
    test eax, eax
    je addx
    cmp eax, 4
    je addy
    mov eax, dword ptr [edi]
    imul eax, eax, 10000
    add dword ptr [esi+0xec], eax
    jmp {M_SKIP:#x}
addx:
    fild dword ptr [edi]
    fadd dword ptr [{PX:#x}]
    fstp dword ptr [{PX:#x}]
    jmp {M_SKIP:#x}
addy:
    fild dword ptr [edi]
    fadd dword ptr [{PY:#x}]
    fstp dword ptr [{PY:#x}]
    jmp {M_SKIP:#x}
other:
    cmp dword ptr [esi+0xf4], eax
    jne {M_RATE:#x}
    jmp {M_INIT:#x}
""", X + 0x340)
assert len(mcave) <= 0xC0
sec[0x340:0x340 + len(mcave)] = mcave
hook = asm(f"jmp {X + 0x340:#x}", M_HOOK)
add(fn, pe, raw, M_HOOK, hook + b"\x90" * (M_INIT - M_HOOK - len(hook)), "input: relative axes (mouse) go to the raw-count cave")
drain = asm(f"""
    cmp dword ptr [esp+0x1c], 0x40
    je {D_READ:#x}
    cmp dword ptr [ebx+0x84], 2
    jb done
    mov eax, dword ptr [ebx+0x8c]
    test eax, eax
    je done
    cmp dword ptr [eax+0xe4], 3
    jne done
    mov eax, dword ptr [ebx+0x90]
    test eax, eax
    je done
    cmp dword ptr [eax+0xe4], 3
    jne done
    cmp dword ptr [{FREQ:#x}], 0
    jne have_freq
    push {FREQ:#x}
    call dword ptr [{QPF:#x}]
have_freq:
    sub esp, 8
    push esp
    call dword ptr [{QPC:#x}]
    mov eax, dword ptr [esp]
    mov edx, dword ptr [esp+4]
    mov ecx, eax
    sub ecx, dword ptr [{LAST:#x}]
    mov dword ptr [esp], ecx
    mov ecx, edx
    sbb ecx, dword ptr [{LAST + 4:#x}]
    mov dword ptr [esp+4], ecx
    mov dword ptr [{LAST:#x}], eax
    mov dword ptr [{LAST + 4:#x}], edx
    fild qword ptr [esp]
    add esp, 8
    fild qword ptr [{FREQ:#x}]
    fdivp st(1), st(0)
    fld st(0)
    fadd dword ptr [{TAU:#x}]
    fdivp st(1), st(0)
    mov eax, dword ptr [ebx+0x8c]
    fld dword ptr [{PX:#x}]
    fld st(0)
    fmul st(0), st(2)
    fsub st(1), st(0)
    fxch st(1)
    fstp dword ptr [{PX:#x}]
    fmul dword ptr [{K1E4:#x}]
    fistp dword ptr [eax+0xec]
    mov eax, dword ptr [ebx+0x90]
    fld dword ptr [{PY:#x}]
    fld st(0)
    fmul st(0), st(2)
    fsub st(1), st(0)
    fxch st(1)
    fstp dword ptr [{PY:#x}]
    fmul dword ptr [{K1E4:#x}]
    fistp dword ptr [eax+0xec]
    fstp st(0)
done:
    mov ebx, dword ptr [ebx+0x88]
    jmp {D_RESUME:#x}
""", X + 0x200)
assert len(drain) <= 0x140
sec[0x200:0x200 + len(drain)] = drain
hook = asm(f"jmp {X + 0x200:#x}", D_HOOK)
add(fn, pe, raw, D_HOOK, hook + b"\x90" * (D_RESUME - D_HOOK - len(hook)), "input: after a full batch of 64 events, read the device again")
expect(pe, raw, 0x42DB67, "c744243c40000000", "DirectInput buffer size")
add(fn, pe, raw, 0x42DB67 + 4, struct.pack("<I", 1024), "input: DirectInput buffer 64 -> 1024 events")

patches.append(dict(file=fn, offset=sec_raw, va=hex(X), orig="00" * len(sec), new=bytes(sec).hex(),
                    grow=sec_raw + len(sec), desc="widescreen FOV + mouse/input code and data (new section .b2fx)"))
shdr = last.get_file_offset() + 40
assert all(b == 0 for b in raw[shdr:shdr + 40]) and shdr + 40 <= pe.OPTIONAL_HEADER.SizeOfHeaders
patches.append(dict(file=fn, offset=shdr, va=None, orig=raw[shdr:shdr + 40].hex(),
                    new=struct.pack("<8sIIIIIIHHI", b".b2fx", len(sec), sec_va, len(sec), sec_raw, 0, 0, 0, 0, 0xE0000020).hex(),
                    desc="section header for .b2fx"))
nsec_off = pe.FILE_HEADER.get_file_offset() + 2
patches.append(dict(file=fn, offset=nsec_off, va=None, orig=raw[nsec_off:nsec_off + 2].hex(),
                    new=struct.pack("<H", pe.FILE_HEADER.NumberOfSections + 1).hex(), desc="section count +1"))
soi_off = pe.OPTIONAL_HEADER.get_file_offset() + 56
assert struct.unpack_from("<I", raw, soi_off)[0] == pe.OPTIONAL_HEADER.SizeOfImage
patches.append(dict(file=fn, offset=soi_off, va=None, orig=raw[soi_off:soi_off + 4].hex(),
                    new=struct.pack("<I", sec_va + 0x1000).hex(), desc="SizeOfImage covers .b2fx"))

os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(patches, open(OUT, "w"), indent=1)
for x in patches:
    print(x["file"], hex(x["offset"]), x["desc"], len(x["new"]) // 2, "bytes")

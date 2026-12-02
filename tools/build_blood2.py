"""Builds the byte patches for Blood II: The Chosen (Steam/GOG 2.1, LithTech 1.x) -> patches/blood2_patches.json.

Same engine family as Shogo, same bugs, same fixes (see build_patches.py for the long explanations);
only the addresses differ. The installer verifies the original bytes before writing.
Run it against the ORIGINAL files: python build_blood2.py <folder with Client.exe and Server.dll>
"""
import json, os, struct, sys
import pefile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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

# ---------------------------------------------------------------------------------------------
# OBJECT.LTO: enemy aim. Two copies are patched: BLOOD2P2.REZ (the last patch archive of the main
# game) and BLOOD2NM.REZ (The Nightmare Levels, "Launch Nightmares" in the launcher).
# 1. Lag. AI_Mgr::Fire aims exactly at m_vTargetPos, which is refreshed with the target's exact
#    position (GetObjectPos(m_hTarget, &m_vTargetPos), and the "head" node when the body is
#    blocked); the difficulty only changes damage and hit points. So on every difficulty enemies
#    track you perfectly while you strafe ("aimbot"). Fix: at every place that refreshes
#    m_vTargetPos, subtract target velocity * tau, with tau from GAME_DIFFICULTY (Easy 0.3 s,
#    Medium 0.2 s, Hard 0.1 s, Insane 0 = original). Stand still and they still hit you.
# 2. Reaction time. Every MC_Fire_* metacommand starts with  m_fTimeStart = m_fLoadTimeStart = 0
#    and fires as soon as  now > m_fLoadTimeStart + m_fAttackLoadTime: the first shot leaves on the
#    very first update, so peeking round a corner gets you shot instantly. react() sets
#    m_fLoadTimeStart so that the first shot comes react[difficulty] seconds from now (Easy 0.5,
#    Medium 0.4, Hard 0.25, Insane 0 = original). An enemy that shot less than WINDOW seconds ago
#    keeps its normal reload pacing, so sustained fights are not slowed down.
# The code is position independent (the DLL can be relocated) and goes into section slack.
# ---------------------------------------------------------------------------------------------
import aimcave

B2_OBJPOS = aimcave.PIC_PROLOGUE + """
    mov eax, dword ptr [ebx+{g_server}]
    push dword ptr [esp+0x10]
    push dword ptr [esp+0x10]
    call dword ptr [eax+0x1d0]
    add esp, 8
    mov eax, dword ptr [esp+0x0c]
    mov edi, dword ptr [esp+0x10]
    call {abs_lag}
    pop edi
    pop ebx
    ret
"""
B2_NODE = aimcave.PIC_PROLOGUE + """
    mov eax, dword ptr [ebx+{g_server}]
    push dword ptr [esp+0x18]
    push dword ptr [esp+0x18]
    push dword ptr [esp+0x18]
    push dword ptr [esp+0x18]
    call dword ptr [eax+0x238]
    add esp, 16
    push eax
    mov edi, dword ptr [esp+0x18]
    mov eax, dword ptr [esp+0x10]
    call {abs_lag}
    pop eax
    pop edi
    pop ebx
    ret
"""
# lag(eax = hObj, edi = &pos): pos -= GetVelocity(hObj) * tau[GAME_DIFFICULTY]
B2_LAG = aimcave.PIC_PROLOGUE + """
    sub esp, 12
    mov ecx, dword ptr [ebx+{g_server}]
    push esp
    push eax
    mov edx, dword ptr [ecx]
    call dword ptr [edx+0x100]
    call {abs_diff}
    cmp eax, 3
    ja done
    fld dword ptr [ebx+eax*4+{tau}]
    mov ecx, 3
lp:
    fld dword ptr [esp+ecx*4-4]
    fmul st(0), st(1)
    fsubr dword ptr [edi+ecx*4-4]
    fstp dword ptr [edi+ecx*4-4]
    loop lp
    fstp st(0)
done:
    add esp, 12
    pop edi
    pop ebx
    ret
"""
# diff() -> eax = GAME_DIFFICULTY (0 Easy .. 3 Insane), 4 if it cannot be read
B2_DIFF = aimcave.PIC_PROLOGUE + """
    lea eax, [ebx+{s_diff}]
    push eax
    mov eax, dword ptr [ebx+{g_server}]
    call dword ptr [eax+0x104]
    pop ecx
    test eax, eax
    je unk
    push eax
    mov ecx, dword ptr [ebx+{g_server}]
    call dword ptr [ecx+0x108]
    fistp dword ptr [esp]
    pop eax
    cmp eax, 3
    jbe out
unk:
    mov eax, 4
out:
    pop edi
    pop ebx
    ret
"""
# react(): esi = this, eax = current weapon; keeps every register, and leaves the flags of
# test eax,eax as the replaced code did (the next instruction is je on the weapon pointer).
B2_REACT = aimcave.PIC_PROLOGUE + """
    push eax
    push ecx
    push edx
    mov dword ptr [esi+0xa2c], 0
    mov eax, dword ptr [esi+0xa54]
    call dword ptr [eax+0x24]
    fld st(0)
    fsub dword ptr [esi+0xa30]
    ftst
    fnstsw ax
    test ah, 1
    jne fresh_pop
    fcomp dword ptr [ebx+{window}]
    fnstsw ax
    test ah, 1
    jne keep
    jmp fresh
fresh_pop:
    fstp st(0)
fresh:
    call {abs_diff}
    cmp eax, 3
    ja orig
    fsub dword ptr [esi+0xa38]
    fadd dword ptr [ebx+eax*4+{react_t}]
    fstp dword ptr [esi+0xa30]
    jmp out
orig:
    mov dword ptr [esi+0xa30], 0
keep:
    fstp st(0)
out:
    pop edx
    pop ecx
    pop eax
    pop edi
    pop ebx
    test eax, eax
    ret
"""
TAU = struct.pack("<4f", 0.15, 0.1, 0.05, 0.0)
REACT_DATA = struct.pack("<4f", 0.5, 0.4, 0.25, 0.0) + struct.pack("<f", 1.5)   # react_t[4], WINDOW


def aim_patch(REZ, data_in_rdata, optional=False):
    rez_pos, lto_size = aimcave.rez_find(os.path.join(GAME, REZ), "OBJECT.LTO")
    with open(os.path.join(GAME, REZ), "rb") as f:
        f.seek(rez_pos); lto = f.read(lto_size)
    lpe = pefile.PE(data=lto)
    text, rdata = lpe.sections[0], lpe.sections[1]
    assert text.Name.startswith(b".text") and rdata.Name.startswith(b".rdata")
    tbase = 0x10000000 + text.VirtualAddress
    code = lto[text.PointerToRawData:text.PointerToRawData + text.Misc_VirtualSize]

    def lto_patch(va_or_off, new, desc, is_va=True, tune=None):
        off = va2off(lpe, va_or_off) if is_va else va_or_off
        patches.append(dict(file=REZ, offset=rez_pos + off, va=hex(va_or_off) if is_va else None,
                            orig=lto[off:off + len(new)].hex(), new=new.hex(), inplace=True, desc=desc,
                            **({"optional": True} if optional else {}), **({"tune": tune} if tune else {})))

    def lto_bytes(va, n):
        o = va2off(lpe, va)
        return lto[o:o + n]

    def find_all(pat):
        r, i = [], code.find(pat)
        while i >= 0:
            r.append(tbase + i); i = code.find(pat, i + 1)
        return r

    # "GAME_DIFFICULTY" and g_pServerDE (the code that reads it: mov eax,[g_pServerDE] / push "GAME_DIFFICULTY")
    S_DIFF = 0x10000000 + lpe.get_rva_from_offset(lto.index(b"GAME_DIFFICULTY\0"))
    users = find_all(b"\x68" + struct.pack("<I", S_DIFF))
    gs = {struct.unpack_from("<I", lto_bytes(u - 9, 5), 1)[0] for u in users if lto_bytes(u - 9, 1) == b"\xa1"}
    assert len(gs) == 1, gs
    G_SERVER = gs.pop()
    # GetObjectPos(<target>, &m_vTargetPos) calls (m_vTargetPos = this+0x994)
    OBJPOS_SITES = [a for a in find_all(b"\xd0\x01\x00\x00") if lto_bytes(a - 2, 1) == b"\xff"
                    and lto_bytes(a - 1, 1)[0] in (0x90, 0x91, 0x92) and b"\x94\x09\x00\x00" in lto_bytes(a - 26, 24)]
    OBJPOS_SITES = [a - 2 for a in OBJPOS_SITES]
    assert len(OBJPOS_SITES) == 9, [hex(a) for a in OBJPOS_SITES]
    # CheckClearShot: GetModelNodeTransform(m_hTarget, "head", &m_vTargetPos, ...)
    NODE_SITES = [a for a in find_all(bytes.fromhex("ff9238020000")) if lto_bytes(a - 0xE, 6) == bytes.fromhex("8dbe94090000")]
    assert len(NODE_SITES) == 1, [hex(a) for a in NODE_SITES]
    # The 9 MC_Fire_* starts: [cmp eax,ebx | test eax,eax] + m_fTimeStart = 0 + m_fLoadTimeStart = 0 (ebx = 0)
    REACT_SITES = sorted([(a, 14) for a in find_all(bytes.fromhex("3bc3" "899e2c0a0000" "899e300a0000"))] +
                         [(a, 22) for a in find_all(bytes.fromhex("85c0" "c7862c0a000000000000" "c786300a000000000000"))])
    assert len(REACT_SITES) == 9, REACT_SITES
    for s, n in REACT_SITES:
        assert lto_bytes(s + n, 1) == b"\x74", hex(s)                                # je (no weapon)
        assert lto_bytes(s - 6, 6) == bytes.fromhex("d99e380a0000"), hex(s)          # fstp m_fAttackLoadTime

    glob = {"g_server": G_SERVER, "s_diff": S_DIFF}
    routines = [("objpos", B2_OBJPOS), ("node", B2_NODE), ("lag", B2_LAG), ("diff", B2_DIFF), ("react", B2_REACT)]
    if data_in_rdata:
        # Nightmares: .rdata has only a few spare bytes, enough for react_t and WINDOW; the code and
        # tau go into the tail of .text (already executable).
        DATA = 0x10000000 + rdata.VirtualAddress + ((rdata.Misc_VirtualSize + 3) & ~3)
        assert DATA + len(REACT_DATA) <= 0x10000000 + rdata.VirtualAddress + rdata.SizeOfRawData
        glob.update(react_t=DATA, window=DATA + 16)
        CAVE = tbase + ((text.Misc_VirtualSize + 0xF) & ~0xF)
        LIMIT = tbase + text.SizeOfRawData
        cave, at = aimcave.layout(CAVE, routines, [("tau", TAU)], LIMIT, glob)
        where = "tail of .text"
    else:
        # Main game: everything in the tail of .rdata, made executable.
        CAVE = 0x10000000 + rdata.VirtualAddress + ((rdata.Misc_VirtualSize + 0xF) & ~0xF)
        LIMIT = 0x10000000 + rdata.VirtualAddress + rdata.SizeOfRawData
        cave, at = aimcave.layout(CAVE, routines, [("tau", TAU), ("react_t", REACT_DATA[:16]),
                                                   ("window", REACT_DATA[16:])], LIMIT, glob)
        where = "tail of .rdata"
        assert cave[at["react_t"] - CAVE:] == REACT_DATA

    for s, n in REACT_SITES:
        lto_patch(s, asm(f"call {at['react']:#x}", s) + bytes([0x90]) * (n - 5), "enemy aim: reaction time before the first shot")
    for s in OBJPOS_SITES:
        lto_patch(s, asm(f"call {at['objpos']:#x}", s) + bytes([0x90]), "enemy aim: GetObjectPos(target) goes through the aim fix")
    for s in NODE_SITES:
        lto_patch(s, asm(f"call {at['node']:#x}", s) + bytes([0x90]), "enemy aim: head target goes through the aim fix")
    # The tables are separate entries marked "tune": the installer fills them from Blood2Fix_Aim.ini.
    ncode = at["tau"] - CAVE
    lto_patch(CAVE, cave[:ncode], f"enemy aim: aim behind a moving target, reaction time (code in the {where})")
    lto_patch(at["tau"], cave[ncode:ncode + 16], "enemy aim settings: Lag per difficulty", tune="lag")
    if data_in_rdata:
        lto_patch(DATA, REACT_DATA[:16], "enemy aim settings: Reaction per difficulty", tune="react")
        lto_patch(DATA + 16, REACT_DATA[16:], "enemy aim: keep-rhythm window")
        lto_patch(rdata.get_file_offset() + 8, struct.pack("<I", rdata.SizeOfRawData), ".rdata VirtualSize covers the reaction times", is_va=False)
        lto_patch(text.get_file_offset() + 8, struct.pack("<I", text.SizeOfRawData), ".text VirtualSize covers the aim code", is_va=False)
    else:
        lto_patch(at["react_t"], REACT_DATA[:16], "enemy aim settings: Reaction per difficulty", tune="react")
        lto_patch(at["window"], REACT_DATA[16:], "enemy aim: keep-rhythm window")
        hdr = rdata.get_file_offset()
        lto_patch(hdr + 8, struct.pack("<I", rdata.SizeOfRawData), ".rdata VirtualSize covers the aim code", is_va=False)
        lto_patch(hdr + 36, struct.pack("<I", rdata.Characteristics | 0x20000020), ".rdata executable (aim code)", is_va=False)


aim_patch("BLOOD2P2.REZ", data_in_rdata=False)
aim_patch("BLOOD2NM.REZ", data_in_rdata=True, optional=True)   # not every edition ships it

os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(patches, open(OUT, "w"), indent=1)
for x in patches:
    print(x["file"], hex(x["offset"]), x["desc"], len(x["new"]) // 2, "bytes")

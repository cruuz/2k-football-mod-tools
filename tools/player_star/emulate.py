"""Bounded CPU execution of the actual XBE paths, with GPU/service boundaries stubbed.

The gate, entity-to-controller queue, queue decoder, model-selection routine,
new tag walk, material copy, vertex arithmetic and NV2A inline vertex writer
all execute actual machine code. Stubs supply models/graphics context, coach
visibility, off-screen projection, animation angle/status and replay recording.
This proves submissions, not rasterization or an emulator play session.
"""
from __future__ import annotations

import struct
from mod_editor.core import nfl2k5_player_star as ps
from mod_editor.core.nfl2k5_bump_strength import _sections
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_PROT_READ, UC_PROT_EXEC
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
                              UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
                              UC_X86_REG_EIP, UC_X86_REG_FPCW)

STOP = 0x03000000
STACK = 0x02F00004  # deliberately unaligned entry; runtime must align its material
STACK_BASE, STACK_SIZE = 0x02EF0000, 0x11000
HEAP = 0x02000000
ENTITIES = 0x00B3EF60
MODEL = HEAP + 0x1000
POWER_MODEL = HEAP + 0x2000
MATERIAL = HEAP + 0x3000
POWER_MATERIAL = HEAP + 0x4000
INSTANCE = HEAP + 0x5000
CONTEXT = HEAP + 0x6000
CAMERA = HEAP + 0x8000
PUSH_BUFFER = HEAP + 0x10000


class Machine:
    def __init__(self, payload: bytes, *, coach=False, coach_visible=True, offscreen=False, replay_camera=False):
        self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        self.uc.mem_map(0x10000, 0x1000000)
        for s in _sections(payload):
            self.uc.mem_write(s.virtual_address, payload[s.raw_offset:s.raw_offset+s.raw_size])
        self.uc.mem_map(HEAP, 0xE00000)
        # the thread's stack with nothing mapped behind it, as on the console: a store past the frame stops the run
        self.uc.mem_map(STACK_BASE, STACK_SIZE)
        self.uc.mem_protect(0x11000, 0x40F000, UC_PROT_READ | UC_PROT_EXEC)
        self.uc.reg_write(UC_X86_REG_FPCW, 0x37F)
        self.uc.reg_write(UC_X86_REG_ESP, STACK)
        self.coach = coach
        self.coach_visible = coach_visible
        self.offscreen = offscreen
        self.replay_camera = replay_camera
        self.models = []
        self.strips = []
        self.trace = []
        self._pending = None
        self._draws = []
        self.instructions = 0
        self.set32(0xE5FC50, 1)
        self.set32(0xE5FF80, 4)
        self.set32(0xE602B8, 0xC)
        self.set32(ps.DRAW_READY_VA, 1)
        self.set32(ps.DRAW_VISIBLE_VA, 1)
        self.set32(0xBA28A4, MODEL)
        self.set32(0xBA28A8, POWER_MODEL)
        self.set32(ps.MATERIAL_VA, MATERIAL)
        self.set32(0xBA28B0, POWER_MATERIAL)
        # Same registered material group/defaults as the real controller scene.
        self.uc.mem_write(MATERIAL, bytes(self.uc.mem_read(0x4E60C0, 128)))
        self.set32(MATERIAL + 0x18, 0xFF0B6AAB)
        self.set32(MATERIAL + 0x30, HEAP + 0x7000)
        self.set32(MATERIAL + 0x60, 0x245F0008)
        self.set32(MATERIAL + 0x70, 0x02060203)
        self.camera()
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def camera(self, area=900.0, matrix=None):
        """The scene camera's world-to-screen matrix (row vectors): by default straight down, with a square metre of
        turf covering ``area`` pixels."""
        scale = area ** .5 / 100
        self.set32(0xA6AFB4, CAMERA)
        self.uc.mem_write(CAMERA + 0xF0, struct.pack('<16f', *(matrix or (
            scale, 0, 0, 0,  0, 0, 0, 0,  0, scale, 0, 0,  320, 240, 0, 1))))

    def set32(self, address, value):
        self.uc.mem_write(address, struct.pack('<I', value & 0xFFFFFFFF))

    def u32(self, address):
        return struct.unpack('<I', self.uc.mem_read(address, 4))[0]

    def f32(self, address):
        return struct.unpack('<f', self.uc.mem_read(address, 4))[0]

    def ret(self, value=0, cleanup=0):
        sp = self.uc.reg_read(UC_X86_REG_ESP)
        self.uc.reg_write(UC_X86_REG_EAX, value)
        self.uc.reg_write(UC_X86_REG_ESP, sp + 4 + cleanup)
        self.uc.reg_write(UC_X86_REG_EIP, self.u32(sp))

    def _hook(self, uc, address, size, _):
        self.instructions += 1
        if address in (ps.GATE_VA, 0xF9030, 0xF9320, 0xF8880, *ps.SYMBOLS.values()):
            self.trace.append(address)
        if address == ps.SYMBOLS['star_draw']:
            # (entity, pass, first vertex): one batch holds every star, so each player's run is found by its start
            self._draws.append((uc.reg_read(UC_X86_REG_ESI), uc.reg_read(UC_X86_REG_EBX),
                                self.u32(0xA6B284) if self._pending is not None else 0))
        if address == 0x83940:
            self.ret(int(self.replay_camera))  # replay predicate; real caller branch executes
        elif address == ps.DRAW_CALL_VA + 5:
            self.ret()  # bounded end of the enclosing frame's indicator call site
        elif address == 0x627C0:
            self.ret(int(self.coach))
        elif address == 0x7D930:
            self.ret(int(self.coach_visible))
        elif address == 0xF82C0:
            self.ret(int(self.offscreen), 16)
        elif address in (0x1A8890, 0x283FB0):
            self.ret()
        elif address == 0x84AB0:
            self.ret(0, 8)  # recorder consumes the packet, no persistent file/device
        elif address == 0x21970:
            self.ret(INSTANCE)
        elif address == 0x37EB0:
            self.uc.mem_write(INSTANCE, struct.pack('<16f', *[1.0 if i % 5 == 0 else 0.0 for i in range(16)]))
            self.ret()
        elif address == 0x21860:
            self.models.append({'model': uc.reg_read(UC_X86_REG_ECX),
                                'x': self.f32(INSTANCE + 0x30), 'z': self.f32(INSTANCE + 0x38),
                                'color': self.u32(MATERIAL + 0x18)})
            self.ret()
        elif address == 0x2D2A0:
            sp = uc.reg_read(UC_X86_REG_ESP)
            material = self.u32(sp + 8)
            self._pending = {'primitive': self.u32(sp + 4), 'transform': self.u32(sp + 12),
                             'vertex_mode': uc.reg_read(UC_X86_REG_ECX),
                             'world_mode': uc.reg_read(UC_X86_REG_EDX),
                             'material_address': material,
                             'material': bytes(uc.mem_read(material, 128)), 'vertices': []}
            self.set32(CONTEXT + 0x318, 4)
            self.set32(0xA6B274, CONTEXT)
            for va, value in ((0xA6B27C, PUSH_BUFFER), (0xA6B280, PUSH_BUFFER),
                              (0xA6B284, 0), (0xA6B288, 0), (0xA6B28C, 1),
                              (0xA6B290, 0), (0xA6B2AC, 0xFFFFFFFF), (0xA6B2A0, 0), (0xA6B2A4, 0)):
                self.set32(va, value)
            self.ret(0, 12)
        elif address == 0x2CA00 and self._pending is not None:
            count = self.u32(0xA6B284)
            # The writer closes a packet of 0x1818 method data past 0x7F1 dwords and starts the next one after its header.
            stop, at, raw = self.u32(0xA6B27C), PUSH_BUFFER, b''
            open_packet = self.u32(0xA6B280)
            while at < stop:
                words = (stop - at) // 4 if at == open_packet else self.u32(at - 4) >> 18 & 0x7FF
                raw += bytes(uc.mem_read(at, words * 4))
                at += words * 4 + 4
            assert len(raw) == count * 28, 'push-buffer packets do not add up'
            for i in range(count):
                x, y, z, marker, color, u, v = struct.unpack_from('<3f4I', raw, i * 28)
                self._pending['vertices'].append((x, y, z, color))
            ends = [d[2] for d in self._draws[1:]] + [count]
            self._pending['stars'] = [{'entity': e, 'pass': p, 'vertices': self._pending['vertices'][a:b]}
                                      for (e, p, a), b in zip(self._draws, ends)]
            self._pending['push_bytes'] = stop - PUSH_BUFFER
            self._draws = []
            self.strips.append(self._pending)
            self._pending = None
            # Execute the actual end/flush too; its RDTSC timing helper is pure.

    def entities(self, tags, *, controlled=(), mode=4, inactive=(), missing_record=(), missing_body=(), cycle=False,
                 away=(), clubs=(('00', 0), ('30', 0))):
        """``away``: indices on side 1; ``clubs``: the (art code or None, team kind) of the home and away records."""
        tags = list(tags)
        for side, (code, kind) in enumerate(clubs):
            team, text = 0xB30864 + 500 * side, HEAP + 0x90000 + 0x20 * side
            self.uc.mem_write(text, (code or '').encode('utf-16le') + b'\0\0')
            self.set32(team+0x10C, text if code is not None else 0)
            self.set32(team+0x128, kind)
        if len(tags) > ps.ENTITY_LIMIT:
            raise ValueError('the retail entity array has 22 slots')
        self.set32(0xE5FF80, mode)
        self.set32(ps.ENTITY_LIST_VA, ENTITIES if tags else 0)
        self.centers = []
        for i, tag in enumerate(tags):
            e = ENTITIES + 0x50 * i
            body = HEAP + 0x30000 + 0x1000 * i
            record = 0xB30C4C + 0x54 * i
            controller = HEAP + 0x60000 + 0x100 * i
            stats = controller + 0x40
            self.set32(e, 0)
            self.set32(e+4, body if i not in missing_body else 0)
            self.set32(e+0xC, controller)
            self.set32(controller, 0 if i in controlled else -1)
            self.set32(e+0x10, stats)
            self.uc.mem_write(e+0x2C, b'\x06')
            self.set32(e+0x30, e+0x50 if i+1 < len(tags) else (ENTITIES if cycle else 0))
            self.set32(e+0x38, 0xE5FC60 if i in away else 0xE5FC20)  # the match side; its user field is zero
            self.set32(e+0x3C, record if i not in missing_record else 0)
            self.set32(e+0x48, int(i in inactive))
            self.uc.mem_write(record+0x53, bytes([int(tag)]))
            self.set32(record+0x20, (10+i) << 3)
            x, z = -250.25 + i * 160, -1500.5 + i * 170
            self.centers.append((x+2, z+3))
            self.uc.mem_write(body+0x130, struct.pack('<3f', x, 0, z))
            self.uc.mem_write(body+0x230, struct.pack('<3f', x+4, 0, z+6))
        return [ENTITIES+0x50*i for i in range(len(tags))]

    def run(self, entry, *, ecx=0, edx=0, eax=0, args=(), budget=2_000_000):
        self.uc.reg_write(UC_X86_REG_ECX, ecx)
        self.uc.reg_write(UC_X86_REG_EDX, edx)
        self.uc.reg_write(UC_X86_REG_EAX, eax)
        self.uc.reg_write(UC_X86_REG_ESP, STACK)
        self.uc.mem_write(STACK, struct.pack('<'+'I'*(1+len(args)), STOP, *args))
        nonvolatile = (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP)
        saved = [self.uc.reg_read(reg) for reg in nonvolatile]
        self.uc.emu_start(entry, STOP, count=budget)
        if self.uc.reg_read(UC_X86_REG_EIP) != STOP:
            raise AssertionError(f'execution budget exhausted at {self.uc.reg_read(UC_X86_REG_EIP):#x}')
        if saved != [self.uc.reg_read(reg) for reg in nonvolatile]:
            raise AssertionError('callee-saved registers changed')
        if self.uc.reg_read(UC_X86_REG_ESP) != STACK+4+len(args)*4:
            raise AssertionError('unbalanced call stack')
        return self.uc.reg_read(UC_X86_REG_EAX)

    def frame(self, *, build=True):
        if build:
            self.run(0xF9030, args=(0x3C888889,))  # 1/60 s
        self.run(0x64F18)  # real replay-camera branch and patched/retail frame call
        return self.strips

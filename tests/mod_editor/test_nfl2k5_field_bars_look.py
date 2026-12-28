"""USA CPU replay. Only resource handles, camera input and GPU boundaries are fixtures."""
from __future__ import annotations

from functools import lru_cache
import struct
import unittest
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))

from tests.mod_editor.test_nfl2k5_caption_look import (Replay, BUFFER, bits,
                                                     resource, retail, AWAY)
from mod_editor.core import nfl2k5_field_bars_look as look

BASE = {76: 0x1000000, 77: 0x1010000}


@lru_cache(None)
def parts(patched=True):
    if patched:
        payload, hud = look.apply(retail(), resource(346))
    else:
        payload, hud = look.layout.apply(retail())[0], resource(346)
    return payload, look._extract(hud)


@lru_cache(None)
def with_the_older_meter():
    """A build that already has the 2026 meter: the disc this one goes on in the SOFTDRINK build."""
    hud = bytearray(resource(346))
    for row in look.km._pins()["resources"]:
        at, size = row["chunk_offset"], row["span_size"]
        hud[at:at+size] = look.km.compile_span(bytes(hud[at:at+size]), row)[0]
    return look.km.apply_xbe(retail())[0], bytes(hud)


class Machine(Replay):
    def __init__(self, patched=True):
        data, spans = parts(patched)
        super().__init__(True, data)
        import unicorn as uc
        self.patched = patched
        self.times = []
        for va in (0x2de60, 0xba8f0, 0x2f010, 0x43e30):
            self.cpu.hook_add(uc.UC_HOOK_CODE, self.hook, begin=va, end=va)
        self.decoded = {k: look.km._decode(span)[1] for k, span in spans.items()}
        for k, a in BASE.items():
            self.cpu.mem_write(a, self.decoded[k])
            self.put(0xb7274c+(k-76)*4, a+256)
            self.call(0x2f140, a+256)
            self.call(0x43e30, a, 0)
        self.init_meter()

    def init_meter(self):
        r, u = self.reg, self.cpu
        sp = 0x12ff000
        self.put(0xa6a9d0,720)
        self.put(0xa6a9d4,480)
        u.reg_write(r.UC_X86_REG_ESP, sp)
        u.reg_write(r.UC_X86_REG_EBP, sp+0x400)
        u.reg_write(r.UC_X86_REG_EBX, 0)
        self.put(sp+0x404, 0x10100)
        u.emu_start(0xbaac9, 0x10100 if self.patched else 0xbabe2, count=200000)
        self.rect = struct.unpack('<8f',u.mem_read(sp+0x60,32))
        self.origin = struct.unpack('<3f',u.mem_read(sp+0x40,12))
        assert u.reg_read(r.UC_X86_REG_EIP) == (0x10100 if self.patched else 0xbabe2)

    def hook(self, u, va, size, ctx):
        r = self.reg
        sp = u.reg_read(r.UC_X86_REG_ESP)
        if va == 0x43e30:
            u.reg_write(r.UC_X86_REG_EDX, 0)
            return
        if va == 0x2f010:
            self.times.append(self.get(sp+4))
            return
        if va == 0x2de60:
            self.scenes.append(u.reg_read(r.UC_X86_REG_ECX))
        elif va == 0xba8f0:
            u.reg_write(r.UC_X86_REG_EAX,1)
        elif va == 0x47420 and self.patched:
            dx = u.reg_read(r.UC_X86_REG_EDX)
            self.labels.append(u.mem_read(dx,32).decode("utf-16-le", "replace").split("\0")[0])
            return
        elif va == 0x47420 and not self.patched:
            pass
        elif va == 0x2ca00 and self.texture != 'font':
            n = (self.get(0xa6b27c)-BUFFER)//28
            m = self.matrix
            points = []
            for i in range(n):
                x,y,z,_,c,s,t = struct.unpack("<3fII2f",u.mem_read(BUFFER+28*i,28))
                x = 853+(x*m[0]+m[12]-320)*2
                y = 2*(16+y*m[5]+m[13])
                points.append((x,y,c,s,t))
            self.strips.append((self.texture,points))
        else:
            return super().hook(u,va,size,ctx)
        u.reg_write(r.UC_X86_REG_EIP,self.get(sp))
        u.reg_write(r.UC_X86_REG_ESP,sp+4)

    def energy(self, rows):
        self.strips.clear()
        self.put(0xa94ea4,len(rows))
        for i,(x,y,bx,by,pct,flags,home) in enumerate(rows):
            rec = 0x1050000+i*128
            self.put(rec+52,home)
            self.cpu.mem_write(0xa94eac+16*i,struct.pack('<I4hI',rec,x,y,bx,by,(pct<<14)|flags))
        self.call(0xfa0b0)
        assert self.get(0xa94ea4)==0
        return self.strips

    def kick(self, value, mph=0, angle=0, phase=7, clip=4.2):
        self.times, self.scenes, self.strips, self.labels = [], [], [], []
        self.put(0xb726f4,bits(value))
        self.put(0xb726e8,phase)
        self.put(0xb726e4,bits(clip))
        self.put(0xe600c0,bits(mph/.0223693624))
        self.put(0xb7269c,angle)
        self.put(0xe60088,0)
        self.call(0xbb2c0)
        addr = BASE[76]
        data = self.decoded[76]
        scale = struct.unpack_from('<3f',data,2400)
        offset = struct.unpack_from('<3f',data,2416)
        points = list(struct.iter_unpack('<3h',data[8768:8792]))
        center = [sum(col)/4/32767*s+o for col,s,o in zip(zip(*points),scale,offset)]
        m = struct.unpack('<16f',self.cpu.mem_read(addr+0xde0,64))
        xy = tuple(sum(center[k]*m[k*4+j] for k in range(3))+m[12+j] for j in (0,1))
        return self.times, xy, self.get(addr+0x2f8)


def f32(n):
    return struct.unpack('<f',struct.pack('<I',n))[0]


def step(m, dt):
    """Execute the retail integrator with an idle input, no CPU target."""
    r, u = m.reg, m.cpu
    sp = 0x1300000
    u.reg_write(r.UC_X86_REG_ESP, sp)
    u.reg_write(r.UC_X86_REG_ESI, 0xb726e8)
    u.reg_write(r.UC_X86_REG_EDI, 0xffffffff)
    m.put(sp,0x10100)
    m.put(sp+4,bits(dt))
    u.emu_start(0xba5d0,0x10100,count=2000)
    assert u.reg_read(r.UC_X86_REG_EIP) == 0x10100
    assert u.reg_read(r.UC_X86_REG_ESP) == sp+8
    return (m.get(0xb726e8),m.get(0xb726f4),m.get(0xb72700))


def compare():
    old,new = Machine(False),Machine()
    assert old.rect==new.rect and old.origin==new.origin==(80,298,87)
    for scene,rate in enumerate((.83,1.1,1.37)):
        for m in (old,new):
            m.put(0xb726e8,4)
            m.put(0xb726f4,0)
            m.put(0xb726f8,0)
            m.put(0xb72700,bits(rate))
        for frame in range(300):
            state = step(old,1/60)
            assert state==step(new,1/60)
            phase,value,speed = state
            args = f32(value), (0,8,12)[scene], (frame*503)%65536, phase
            a,b = old.kick(*args),new.kick(*args)
            assert a[0]==b[0] and a[2]==b[2] and old.scenes==new.scenes
            yield scene,frame,phase,value,speed,a[0][-1],*a[1],*b[1]
    for i in range(121):
        v = (.9799,.98,1)[i%3]
        args = v,8,1000,8,3.5+i*.75/60
        a,b = old.kick(*args),new.kick(*args)
        assert a[0]==b[0] and a[2]==b[2]
        yield 3,i,8,bits(v),0,a[0][-1],*a[1],*b[1]


class FieldBars(unittest.TestCase):
    def test_timing(self):
        frames=list(compare())
        self.assertEqual(len(frames),1021)
        self.assertTrue({4,5,6,7,8} <= {row[2] for row in frames})
        for *_,x,y,u,v in frames:
            self.assertAlmostEqual(x,u,places=4)
            self.assertAlmostEqual(y,v,places=4)

    def test_states_and_guards(self):
        hud = resource(346)
        self.assertEqual(look.status(retail(), hud), 'retail')
        joined = look.apply(retail(),hud)
        self.assertEqual(look.status(*joined),'applied')
        self.assertEqual(look.apply(*joined),joined)
        self.assertEqual((len(joined[0]),len(joined[1])),(len(retail()),len(hud)))
        self.assertEqual(look.status(joined[0],hud),'mixed')
        at = look.rows()[76]['chunk_offset']+40
        broken = joined[1][:at]+bytes([joined[1][at]^1])+joined[1][at+1:]
        self.assertEqual(look.status(joined[0],broken),'foreign')
        with self.assertRaises(ValueError):
            look.apply(retail(),broken)

    def test_it_goes_on_over_the_older_2026_meter_with_the_same_result(self):
        payload, hud = with_the_older_meter()
        self.assertNotEqual((payload,hud[:len(resource(346))]),(retail(),resource(346)))
        self.assertEqual(look.status(payload,hud),'retail')
        over, scenes = look.apply(payload,hud)
        plain, original = look.apply(retail(),resource(346))
        self.assertEqual(look._extract(scenes),look._extract(original))
        image, other = look.XbeImage(over), look.XbeImage(plain)
        for va, code in look.program().items():
            self.assertEqual(image.read(va,len(code)),other.read(va,len(code)))
        aim = look.km._pins()["resources"][0]
        self.assertEqual(look.km.sha(scenes[aim["chunk_offset"]:][:aim["span_size"]]),aim["applied_sha256"])

    def test_energy(self):
        m = Machine()
        for n in (0,1,24,25,49,50,100,127):
            strips = m.energy([(200,260,200,246,n,64|(5<<21),1)])
            self.assertEqual(len(strips), 3 if n else 2)
            a=strips[0][1]
            self.assertAlmostEqual(a[-1][0]-a[0][0],52)
            self.assertEqual(max(v[1] for v in a)-min(v[1] for v in a),7)
            if n:
                b=strips[2][1]
                self.assertAlmostEqual(b[-1][0]-b[0][0],(min(n,100)*48+50)//100)
                self.assertEqual(b[0][2]&0xffffff,0xff3933 if n<25 else 0xffe51d if n<50 else 0x8997a0)
                if n>=100:
                    self.assertEqual(b[0][2]>>24,90)
        self.assertEqual(m.energy([(200,260,200,246,90,5<<21,0)]),[])
        # In either order, only the tired player gets the slot.
        rows=[(200,260,200,246,85,64|(5<<21),0),(202,260,202,247,9,64|(5<<21),0)]
        for order in (rows,rows[::-1],rows*12):
            strips=m.energy(order)
            self.assertEqual(len(strips),3)
            self.assertEqual(strips[2][1][0][2]&0xffffff,0xff3933)
            x,y,*_=strips[0][1][0]
            self.assertEqual(y+.875,514)
            self.assertAlmostEqual(x+26,853-118*2)
        m.put(0xa94ea0,1)
        for big in (0,128):
            row=(200,260,200,246,85,64|big,0)
            strips=m.energy([row])
            self.assertEqual(len(strips),4)
            self.assertEqual(strips[0][1][0][1]+.875,524-(38 if big else 28))
            self.assertEqual(len(m.energy([row,(200,230,200,218,0,0,0)])),2)

    def test_buttons(self):
        a,b = Machine(False),Machine()
        for m in a,b:
            m.put(0xa94ea0,1)
        rows=[(90+60*i,273,95+60*i,247,79,(i<<21)|((i%2)<<7),0) for i in range(6)]
        self.assertEqual(a.energy(rows),b.energy(rows))
        self.assertEqual(len(a.strips),5)

    def test_wind(self):
        m=Machine()
        m.kick(.4)
        self.assertEqual(m.labels,['NO WIND'])
        self.assertEqual(m.scenes,[BASE[76]+256])
        for angle in (0,16384,32768,49152):
            m.kick(.6,8,angle)
            self.assertEqual(m.labels,['8 MPH'])
            self.assertEqual(m.scenes,[BASE[77]+256,BASE[76]+256])
            self.assertTrue(all(y<815 and x<600 for _,p in m.strips for x,y,*_ in p))
        c=m.get(BASE[76]+0x4e8)
        m.put(0xe60280,AWAY)
        m.kick(.73,12)
        self.assertEqual(m.labels,['12 MPH'])
        self.assertNotEqual(c,m.get(BASE[76]+0x4e8))

    def test_sources(self):
        import shutil
        from tests.mod_editor._gnu_elf32_as import gnu_elf32_as
        if not gnu_elf32_as() or not all(shutil.which(t) for t in ('ld', 'objcopy')):
            self.skipTest("requires GNU ELF32 binutils")
        from tools.field_bars.build import assemble
        self.assertEqual(assemble(),look.program())

    def test_meter_resource_changes(self):
        for k,span in parts()[1].items():
            old=parts(patched=False)[1][k]
            self.assertEqual((old[:32],len(old)),(span[:32],len(span)))
            d=look.km._decode(old)[1]
            b=look.km._decode(span)[1]
            ranges=look.km.CHANGED['KickMeter']+((4416,4418),(4536,4546),(4664,4672)) if k==76 else ((2240,2456),(2720,3170))
            self.assertFalse(any(x!=y and not any(l<=i<r for l,r in ranges)
                                 for i,(x,y) in enumerate(zip(d,b))))

    def test_football_draw_order_and_wind_fit(self):
        from nfl_static_gltf import decode_batches
        m=Machine()
        body=m.decoded[76]
        def packet(at):
            material,=struct.unpack_from('<H',body,at)
            rel,words=struct.unpack_from('<iI',body,at+120)
            indices=list(decode_batches(body,at+119+rel,words))[0][1]
            return material,min(indices),max(indices)
        self.assertEqual(packet(4416),(2,84,187))
        self.assertEqual(packet(4544),(1,80,83))
        for speed in (0,8,19,28):
            m.kick(.65,speed)
            xs=[x for _,quad in m.strips for x,*_ in quad]
            ys=[y for _,quad in m.strips for _,y,*_ in quad]
            self.assertLess(abs((max(xs)+min(xs))/2-373),2)
            self.assertLess(abs((max(ys)+min(ys))/2-665),3)
            self.assertLess(max(xs)-min(xs),98)


if __name__ == "__main__":
    unittest.main()

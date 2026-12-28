"""Run the USA indicator dispatcher, FONT 7 and untextured vertex writer."""
import struct
import unittest
from functools import lru_cache

from tests.i386_toolchain import gnu_as_elf32
from tests.mod_editor.test_nfl2k5_field_bars_look import Machine, Replay, retail, resource, look
from mod_editor.core import nfl2k5_player_label_look as label, nfl2k5_player_marker_look as marker, nfl2k5_player_star as star


@lru_cache(None)
def parts(bars=True):
    xbe,hud=retail(),resource(346)
    if bars:
        xbe,hud=look.apply(xbe,hud)
    return label.apply(xbe,hud)


class Indicators(Machine):
    def __init__(self,bars=True):
        self.patched=True
        Replay.__init__(self,True,parts(bars)[0])
        self.put(0xa94ea0,0)
        self.put(0xe5ff90,0)
        self.put(0x1050014,0x1060000)
        self.put(0x1050020,26<<3)
        self.cpu.mem_write(0x1060000,'Milton\0'.encode('utf-16le'))

    def show(self,x=320,y=318,tag=False,flags=32):
        self.cpu.mem_write(0x1050053,bytes([int(tag)]))
        self.labels=[]
        return self.energy([(x,y,x,y-45,50,flags|(5<<21),0)])


class PlayerLabels(unittest.TestCase):
    def test_sources(self):
        import shutil
        from tools.player_label.build import assemble
        if gnu_as_elf32(link=True) or not shutil.which("objcopy"):
            self.skipTest("needs as, ld and objcopy for 32 bit ELF")
        self.assertEqual(assemble(),label.program())

    def test_states_and_sources(self):
        src,hud=retail(),resource(346)
        self.assertEqual(label.status(src,hud),'retail')
        xbe,updated=parts(False)
        self.assertEqual(label.status(xbe,updated),'applied')
        self.assertEqual(label.status(xbe,hud),'mixed')
        self.assertEqual(label.apply(xbe,updated),(xbe,updated))
        self.assertEqual((len(xbe),len(updated)),(len(src),len(hud)))
        end=label.OFFSET+label.SIZE
        self.assertEqual(hud[:label.OFFSET+32],updated[:label.OFFSET+32])
        self.assertEqual(hud[end:],updated[end:])
        bad=bytearray(updated)
        bad[end-1]^=1
        self.assertEqual(label.status(xbe,bad),'foreign')
        with self.assertRaises(ValueError):
            label.apply(xbe,bytes(bad))

    def test_the_one_switch_over_both(self):
        both=marker.apply(retail(),resource(346))
        self.assertEqual(marker.status(*both),'applied')
        self.assertEqual(both,label.apply(*look.apply(retail(),resource(346))))
        self.assertEqual(both,look.apply(*label.apply(retail(),resource(346))))
        self.assertEqual(marker.status(*parts(False)),'mixed')
        spots=sorted(marker.places())
        self.assertTrue(all(a+n<=b for (a,n),(b,_) in zip(spots,spots[1:])))
        old,new=(label.XbeImage(x) for x in (retail(),both[0]))
        changed=sum(n-sum(p==q for p,q in zip(old.read(a,n),new.read(a,n))) for a,n in spots)
        self.assertEqual(changed+sum(a!=b for a,b in zip(*(x[new.section(0xf9a45).header+36:][:20] for x in (retail(),both[0])))),
                         sum(a!=b for a,b in zip(retail(),both[0])))     # nothing else in the executable

    def test_menu_and_screen_coordinates(self):
        for bars in (True,False):
            m=Indicators(bars)
            self.assertEqual(m.show(flags=0),[])
            self.assertEqual(m.show(flags=16),[])
            m.put(0xe5ff90,2)
            self.assertEqual(m.show(),[])
            m.put(0xe5ff90,1)
            m.show()
            self.assertEqual(set(m.labels),{'26 QB'})
            m.put(0xe5ff90,0)
            for tag in (False,True):
                strips=m.show(tag=tag)
                self.assertEqual(m.labels,['MILTON']*5)
                self.assertEqual(len(strips),31)
                left=strips[-7][1][0]
                right=strips[-2][1][-1]
                self.assertEqual(left[2],0xffffffff)
                self.assertAlmostEqual(right[1]-left[1],15)
                self.assertLess(abs((left[0]+right[0])/2-853),2)
                self.assertGreater(left[1],668+(30 if tag else 18))
                self.assertGreater(strips[-1][1][0][1],right[1])
                self.assertLess(strips[-1][1][0][1]-right[1],6)
            away=m.show()[-1][1][0][2]
            home=m.show(flags=32|16)[-1][1][0][2]
            self.assertNotEqual(away,home)
            self.assertEqual(m.cpu.mem_read(0x1060000,14),'Milton\0'.encode('utf-16le'))

    def test_the_name_stays_above_the_scorebar_also_when_it_stands_higher(self):
        """The scorebar's top is at row 838 of 960 and rises by the byte at 0xBD7FF1, two rows a step."""
        m=Indicators()
        bottom=lambda: max(y for _,p in m.strips for _,y,*_ in p)     # noqa: E731
        m.show(y=300)
        free=bottom()
        old=bytes(m.cpu.mem_read(0x14f5d0,4))
        m.show(y=440)
        low=bottom()
        m.cpu.mem_write(0xbd7ff1,b'\xff')              # the game's own messages: a letter colour there, never a height
        m.show(y=440)
        self.assertEqual(bottom(),low)
        m.cpu.mem_write(0x14f5d0,(0xde8).to_bytes(4,'little'))  # the new messages (nfl2k5_caption_look)
        for lift in (0,10,23):
            m.cpu.mem_write(0xbd7ff1,bytes([lift]))
            m.show(y=300)
            self.assertEqual(bottom(),free)
            for y in (392,410,440,500):
                for tag in (False,True):
                    m.show(y=y,tag=tag)
                    self.assertLessEqual(bottom(),836-2*lift)
                    self.assertGreater(bottom(),826-2*lift)
        m.cpu.mem_write(0xbd7ff1,b'\0')
        m.cpu.mem_write(0x14f5d0,old)

    def test_the_name_waits_until_his_feet_are_above_the_scorebar(self):
        """Right after the call screen the camera is still coming in: no name across his body, and its time does not run."""
        m=Indicators()
        u,r=m.cpu,m.reg
        row,man,pad,record=0xa94eac,0x1070000,0x1071000,0x1050000
        old=bytes(u.mem_read(0x14f5d0,4))
        secs=lambda: struct.unpack('<f',u.mem_read(man+68,4))[0]     # noqa: E731

        def flags(y,left,asked):
            m.put(man+12,pad)
            m.put(pad,1)
            m.put(man+56,0xe5fc20)
            u.mem_write(man+68,struct.pack('<f',left))
            u.mem_write(row+4,struct.pack('<hh',320,y))
            for reg,val in [(r.UC_X86_REG_ESI,row),(r.UC_X86_REG_EDI,man),(r.UC_X86_REG_EBX,record),
                            (r.UC_X86_REG_EDX,0x5a80|asked<<5),(r.UC_X86_REG_ESP,0x1300000)]:
                u.reg_write(reg,val)
            u.emu_start(0xfa39a,0xfa39f,count=100)
            self.assertEqual(m.get(row+12)&~32,0x5a80|16|1)
            return m.get(row+12)>>5&1
        for message,lifted,lowest in ((old,0,393),(old,255,393),(b'\xe8\x0d\0\0',0,393),(b'\xe8\x0d\0\0',23,370)):
            u.mem_write(0x14f5d0,message)
            u.mem_write(0xbd7ff1,bytes([lifted]))
            for y in (-40,200,lowest-1,lowest):
                self.assertEqual([flags(y,1.5,1),secs()],[1,1.5])
                self.assertEqual([flags(y,0.,0),secs()],[0,0.])
            for y in (lowest+1,440,900):
                self.assertEqual([flags(y,1.5,1),secs()],[0,2.])     # as long as the game shows it from the start
                self.assertEqual([flags(y,-.01,1),secs()<0],[0,True])
                self.assertEqual([flags(y,0.,0),secs()],[0,0.])
        u.mem_write(0xbd7ff1,b'\0')
        u.mem_write(0x14f5d0,old)
        # On defense he stands behind the call screen, his feet well in the picture: the name waits until neither of the
        # two records (their first word, cleared when the panel has slid out) is open any more.
        for panel in (0xb70b2c,0xb71840):
            m.put(panel,1)
            self.assertEqual([flags(200,1.5,1),secs()],[0,2.])
            self.assertEqual([flags(200,0.,0),secs()],[0,0.])
            m.put(panel,0)
            self.assertEqual([flags(200,1.5,1),secs()],[1,1.5])
        # At the lowest row the name still begins under his feet.
        for tag in (False,True):
            m.show(y=393,tag=tag)
            self.assertGreater(min(y for _,p in m.strips for _,y,*_ in p),2*393+8)

    def test_the_arrow_for_a_man_below_the_picture_waits_for_his_head(self):
        """0xF82C0 queues the arrow with the jersey number: his place on the field, a view of 640 x 480."""
        view=0x1072000

        def arrow(xbe,feet,head,x=321):
            m=Replay(True,xbe)
            m.put(0xe602b8,0xc)
            m.cpu.mem_write(0x627c0,b'\x31\xc0\xc3')
            m.cpu.mem_write(0x64be0,b'\x31\xc0\xc3')
            m.cpu.mem_write(0x2adb0,b'\xb8'+view.to_bytes(4,'little')+b'\xc3')
            m.cpu.mem_write(view+0x250,struct.pack('<8f',0,0,0,0,640,480,0,0))
            # to the picture: the width is X, the height above the grass lifts him from his feet's row
            m.cpu.mem_write(view+0xf0,struct.pack('<16f',1,0,0,0, 0,(head-feet)/180,0,0, 0,0,1,0, 0,feet,0,1))
            m.cpu.mem_write(0xba28c0,b'\0')
            m.call(0xf82c0,0,1,5,struct.unpack('<I',struct.pack('<f',x))[0],0)
            n=m.cpu.mem_read(0xba28c0,1)[0]
            return struct.unpack('<HHHBB',m.cpu.mem_read(0xba28c2,8)) if n else None
        xbe=parts()[0]
        self.assertEqual(arrow(retail(),560,360)[1],416)        # the game: on the back of a man who stands in the picture
        self.assertIsNone(arrow(xbe,560,360))
        for build in (retail(),xbe):
            self.assertIsNone(arrow(build,300,200))
        x,y,_,number,pad=arrow(xbe,900,700)
        self.assertEqual((x,number,pad),(320,5,1))
        self.assertLessEqual(y+37,838/2)                        # half its height: whole above the scorebar
        self.assertGreater(y+37,838/2-10)
        for x in (-300,900):                                    # beside the picture as before
            self.assertEqual(arrow(xbe,300,200,x)[0],arrow(retail(),300,200,x)[0])

    def test_controller_queue_hook(self):
        m=Indicators()
        u,r=m.cpu,m.reg
        row,entity,pad,record=0xa94eac,0x1070000,0x1071000,0x1050000
        for side in [0,1]:
            for port in (0,1,2,3,-1):
                m.put(entity+12,pad)
                m.put(pad,port&0xffffffff)
                m.put(entity+56,0xe5fc20 if side else 0xe5fc60)
                m.put(0xba2904,3)
                m.put(0xba2908,2)
                for reg,val in [(r.UC_X86_REG_ESI,row),(r.UC_X86_REG_EDI,entity),
                                (r.UC_X86_REG_EBX,record),(r.UC_X86_REG_EDX,0x5abf),
                                (r.UC_X86_REG_ESP,0x1300000)]:
                    u.reg_write(reg,val)
                u.emu_start(0xfa39a,0xfa39f,count=100)
                self.assertEqual(u.reg_read(r.UC_X86_REG_EIP),0xfa39f)
                self.assertEqual(m.get(row),record)
                self.assertEqual(m.get(row+12),0x5aa0|(side<<4)|(port if port>=0 else side+2))

    def test_arrows(self):
        for bars in (False,True):
            m=Indicators(bars)
            for side,x in [(1,0),(2,640)]:
                for pad in (0,1):
                    strips=m.show(x,230,flags=(9<<27)|(side<<24)|pad)
                    self.assertEqual(set(m.labels),{'WR 26'})
                    front=strips[-1][1]
                    self.assertEqual(len(front),6)
                    self.assertEqual(front[2][2],0xffffffff)
                    self.assertEqual(front[-1][2],0xffa7b8cd)
                    self.assertEqual(strips[-2][1][0][2],m.get(0x4ed9a0+pad*4))
                    self.assertEqual(front[2][0]>front[0][0],side==2)
                    self.assertTrue(all(0<x<1706 for _,p in strips for x,*_ in p))

    def test_tag_and_ring_coexist(self):
        from tools.player_star.emulate import Machine as Ground
        patched=star.apply(parts()[0])[0]
        original=star.apply(retail())[0]
        def run(payload):
            m=Ground(payload)
            a,b=m.entities([1,0],controlled=[0,1])
            m.set32(m.u32(b+12),1)
            m.frame()
            self.assertEqual([p['color'] for p in m.models],[0xff0b6aab,0xff6ed069])
            self.assertTrue(m.strips[0]['vertices'])
            return m.models,m.strips[0]['vertices']
        self.assertEqual(run(original),run(patched))
        hud=parts()[1]
        span=hud[label.OFFSET:label.OFFSET+label.SIZE]
        raw=label.km._decode(span)[1]
        import nfl_txtr as tx
        from nfl_static_gltf import decode_batches
        for cmd,count in ((1904,23),(4720,95)):
            self.assertEqual(list(decode_batches(raw,cmd,count))[0][1],[0,1,2,3])
        idx=tx.unswizzle_2d(raw[10880:10880+16384],128,128,1)
        self.assertEqual(idx[64*128+64],0)
        self.assertGreater(idx[64*128+5],24)
        self.assertEqual(idx[64*128],0)
        self.assertEqual(idx,idx[::-1])


if __name__ == "__main__":
    unittest.main()

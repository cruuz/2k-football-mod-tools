"""Outside a season a club's three ratings count everybody healthy, as the game does at kickoff; in a season nothing changes.

The program's own functions run outside the console. What Choose Side shows in a running game is made here the way the game
makes it: its staging routine copies both clubs (0x61730), its own check heals each man (0x61540, mode 4 = Play Now), and
the ratings as they were before this change count the copy. B82_PROGRAM and B82_ROSTER run the same on a finished program
(either count) with the roster of the disc."""
import hashlib,os,struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from mod_editor.core import nfl2k5_team_ratings as tr
from mod_editor.core import nfl2k5_xbe_space as space
from mod_editor.core.nfl2k5_cave_oracle import XbeImage
from tests.nfl2k5_supersim_draft_fixture import retail_bytes,retail_roster,HAVE_UC

LEAGUE,MODE=0xE576A0,0xE5FF80
HOME,AWAY=0xB30864,0xB30A58
SEEN='b82_v8_128, by the routine whose numbers for b82_v7_128 were read in the running game on 12/27, Eagles at Bears'
SEEN_ROSTER='6f55fc8864c07b85872cb3e65b3f972e3cce31fbab5cd120e547a2c9b45cbaf4'
# the last ten bits of +0x28 (kind of injury), weeks, status: as the roster of the week carries them
HURTS=((0x191,2,4),(0x1d3,0,4),(0x088,1,2),(0x2d6,6,4))


def old_program(payload):
    """The same program with the count of the releases before this change."""
    rows=tr.allocations(payload);at=(rows['code']['va'],rows['read_only']['va'],rows['code']['size'],rows['read_only']['size'])
    if tr.status(payload)=='previous':return payload
    code,table=tr.contents(*at);old_code,old_table=tr.contents(*at,previous=True)
    payload,_=space.install_read_only(payload,tr.OWNER,old_table,previous=table)
    return space.install_code(payload,tr.OWNER,old_code,previous=code)[0]


@unittest.skipUnless(HAVE_UC,'Unicorn is an optional test dependency')
class HealthyRatings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.b77.tr1_probe import Ratings
        if os.environ.get('B82_PROGRAM'):
            given=Path(os.environ['B82_PROGRAM']).read_bytes();cls.old=old_program(given);cls.new=tr.apply(cls.old)[0]
        else:
            from mod_editor.core import nfl2k5_modern_positions as modern,nfl2k5_position_pools as pools
            base=pools.apply(modern.apply(retail_bytes())[0])[0]
            cls.new=tr.apply(space.apply(base,(),scaleout=True)[0])[0];cls.old=old_program(cls.new)
        cls.real=os.environ.get('B82_ROSTER')
        cls.body=Path(cls.real).read_bytes() if cls.real else retail_roster()
        cls.now,cls.then=Ratings(cls.new,cls.body),Ratings(cls.old,cls.body)
        cls.functions=tr.entrypoints(cls.new)
        cls.hurt=[0]*32
        for m in (cls.now,cls.then):cls.hurt_some(m)
        cls.hurt=[sum(cls.now.get(p+0x20)>>31 for p in cls.men(cls.now,i)) for i in range(32)]
        cls.roster=[cls.arena(m) for m in (cls.now,cls.then)]

    @staticmethod
    def men(m,i):
        t=m.team(i);return [m.get(t+4*k) for k in range(m.uc.mem_read(t+0x11c,1)[0])]
    @classmethod
    def hurt_some(cls,m):
        """The original's disc has nobody hurt: every fifth man gets an injury. A roster of today brings its own."""
        if cls.real:return
        for i in range(32):
            for k,p in enumerate(cls.men(m,i)):
                if (k+i)%5:continue
                kind,weeks,status=HURTS[(k+i)//5%4]
                m.put(p+0x20,m.get(p+0x20)&0x3fffff|0x80000000|weeks<<22)
                m.put(p+0x24,m.get(p+0x24)&0x8fffffff|status<<28)
                m.uc.mem_write(p+0x28,struct.pack('<H',struct.unpack('<H',m.uc.mem_read(p+0x28,2))[0]&0xfc00|kind))
    @classmethod
    def arena(cls,m): return bytes(m.uc.mem_read(m.ARENA+0x300,len(cls.body)))
    def setUp(self):
        for m,b in zip((self.now,self.then),self.roster):
            m.uc.mem_write(m.ARENA+0x300,b);m.put(LEAGUE,0);m.put(MODE,4)
    def three(self,m,team):return [m.rating(f,team) for f in self.functions]
    def kickoff(self,home,away):
        """both clubs as the running game counts them on Choose Side"""
        m=self.then;m.call(0x61730,ecx=m.team(home),edx=m.team(away),budget=3000000)
        for copy in (HOME,AWAY):
            for k in range(m.uc.mem_read(copy+0x11c,1)[0]):m.call(0x61540,esi=m.get(copy+4*k))
        return self.three(m,HOME),self.three(m,AWAY)

    def test_all_32_clubs_show_the_numbers_of_the_kickoff(self):
        changed=0
        for i in range(0,32,2):
            home,away=self.kickoff(i,i+1)
            for club,want in ((i,home),(i+1,away)):
                with self.subTest(club=club):
                    self.assertGreater(self.hurt[club],0)
                    self.assertEqual(self.three(self.now,self.now.team(club)),want)
                    changed+=self.three(self.then,self.then.team(club))!=want
        self.assertGreater(changed,24)       # the old count was wrong for nearly every club
    def test_the_two_clubs_read_in_the_running_game(self):
        if hashlib.sha256(self.body).hexdigest()!=SEEN_ROSTER:self.skipTest(SEEN)
        names=[t.abbreviation for t in self.now.doc.teams[:32]]
        for club,select,field in (('PHI',[63,76,71],[67,89,76]),('CHI',[75,68,75],[76,76,81])):
            i=names.index(club)
            self.assertEqual([int(v) for v in self.three(self.then,self.then.team(i))],select)
            self.assertEqual([int(v) for v in self.three(self.now,self.now.team(i))],field)
    def test_a_season_keeps_every_number(self):
        for league in (1,2,3):
            for m in (self.now,self.then):m.put(LEAGUE,league)
            for i in range(32):
                with self.subTest(league=league,club=i):
                    self.assertEqual(self.three(self.now,self.now.team(i)),self.three(self.then,self.then.team(i)))
    def test_no_record_is_written_and_registers_stay(self):
        for league in (0,2):
            self.now.put(LEAGUE,league);before=self.arena(self.now)
            for i in range(32):
                self.three(self.now,self.now.team(i))
                self.assertEqual([self.now.reg(r) for r in ('EBX','ESI','EDI','ESP')],[0x11111111,0x22222222,0x33333333,self.now.STACK+4])
            self.assertEqual(self.arena(self.now),before)
    def test_healthy_clubs_do_not_change(self):
        for m in (self.now,self.then):
            for i in range(32):
                for p in self.men(m,i):m.call(0xE6680,ecx=p)
        for i in range(32):self.assertEqual(self.three(self.now,self.now.team(i)),self.three(self.then,self.then.team(i)))
    def test_cost_of_one_club(self):
        """Flipping to a new club asks three times at once: less than half again as much work as before."""
        import unicorn
        from tools.b77.tr1_probe import Ratings
        def work(program):
            m=Ratings(program,self.body);self.hurt_some(m);count=[0]      # a fresh machine: translated code is not counted
            m.uc.hook_add(unicorn.UC_HOOK_CODE,lambda *_:count.__setitem__(0,count[0]+1))
            for i in range(32):self.three(m,m.team(i))
            return count[0]//32
        before,after=work(self.old),work(self.new)
        print(f'\ninstructions for a new club: {before} before, {after} now')
        self.assertGreater(before,1000);self.assertLess(after,before*1.5)
    def test_only_this_module_changes_and_an_older_install_is_upgraded(self):
        self.assertEqual((tr.status(self.old),tr.status(self.new)),('previous','applied'))
        upgraded,receipt=tr.apply(self.old)
        self.assertEqual(upgraded,self.new);self.assertEqual(receipt['upgraded_from'],'previous')
        self.assertEqual(tr.apply(self.new)[0],self.new)
        rows=list(tr.allocations(self.new).values());spans=[range(r['raw'],r['raw']+r['size']) for r in rows]
        loose=[i for i,(a,b) in enumerate(zip(self.old,self.new)) if a!=b and not any(i in s for s in spans)]
        runs=[[loose[0],loose[0]]]   # two sums can have a byte in common: up to three equal bytes don't end a run
        for i in loose[1:]:
            if i<=runs[-1][1]+4:runs[-1][1]=i
            else:runs.append([i,i])
        sizes=sorted(b-a+1 for a,b in runs);shown=[(hex(a),hex(b)) for a,b in runs]   # one section seal, the allocator's two sums
        self.assertEqual(len(sizes),3,shown)
        for size,whole in zip(sizes,(20,32,32)):self.assertTrue(whole-3<=size<=whole,shown)
        code=next(r for r in rows if r['kind']=='code')
        differ=[i for i in range(code['size']) if self.old[code['raw']+i]!=self.new[code['raw']+i]]
        self.assertTrue(tr.HEALTHY_OFFSET<=differ[0] and differ[-1]<tr.MAP_OFFSET)
        bad=bytearray(self.new);bad[code['raw']+tr.HEALTHY_OFFSET]^=1
        self.assertEqual(tr.status(bytes(bad)),'foreign')


if __name__=='__main__':unittest.main()

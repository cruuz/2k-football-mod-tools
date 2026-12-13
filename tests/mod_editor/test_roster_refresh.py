"""Identity-safe league refresh, using synthetic records and optional private data."""
from pathlib import Path
import copy
import datetime
import json
import os
import sys
import struct
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import tempfile
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'tests/mod_editor'), str(ROOT/'tools')]
from mod_editor.core import nfl2k5_roster_records as rr, nfl2k5_roster_refresh as refresh
import test_nfl2k5_roster_records as fixture
from test_b778_eq1_equipment_fit import GEAR, with_templates


def sample():
    players = []
    for i in range(1700):
        players.append(('First', 'Last', 3, 10, 3, 200, 72,
                        datetime.date(2000, 1, 1), 0, 80, i//42 if i < 1344 else None))
    with patch.object(fixture, 'TEAM_ABBRS', tuple(f'T{i}' for i in range(32))), \
         patch.object(fixture, 'FREE_AGENTS_OFF', 0x50000), \
         patch.object(fixture, 'COLLEGE_TABLE_OFF', 0x60000), \
         patch.object(fixture, 'COLLEGE_STRINGS_OFF', 0x61000), \
         patch.object(fixture, 'NAME_STRINGS_OFF', 0x70000):
        body = fixture.synthetic_body(players)
    body = bytearray(body)
    struct.pack_into('<I', body, rr.OBJ_OFF, 2619)
    struct.pack_into('<i', body, rr.OBJ_OFF + 12, fixture.PLAYERS_OFF + 2619*84 - (rr.OBJ_OFF+12) + 1)
    source = fixture.PLAYERS_OFF
    for i in range(1700,2619):
        target = source + i*84
        body[target:target+84] = body[source:source+84]
        for off in (0,0x10,0x14):
            v = struct.unpack_from('<i', body, source+off)[0]
            struct.pack_into('<i', body, target+off, v-i*84)
    body = bytes(body)
    doc = rr.RosterDocument(body, scheme='one_pool', reference_year=2026)
    for p in doc.players:
        p.record.set('depth_rank', 7)
        p.record.set('depth_side', 7)
        p.record.set('contract_length', 1)
        p.record.set('contract_remaining', 1)
    body = doc.to_body()
    doc = rr.RosterDocument(body, scheme='one_pool', reference_year=2026)
    rows = [dict(index=p.index, gsis_id=f'id{p.index}', first=p.first, last=p.last,
                 birth_date=str(p.record.birth_date), source='https://example.org/dated.csv',
                 fields={}) for p in doc.players]
    plan = dict(schema=refresh.SCHEMA, as_of='2026-10-14', players=rows,
                identity_guards=[[p.index,p.first,p.last,str(p.record.birth_date)] for p in doc.players],
                teams=[dict(index=t.index,team=t.abbreviation,
                            active=[doc.by_offset[o].index for o in t.slots],reserves=[],
                            specialists={k:None for k in rr.SPECIAL_TEAM_OFFSETS}) for t in doc.teams],
                free_agents=[doc.by_offset[o].index for o in doc.free_agents])
    return body, plan


class RefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body, cls.plan = sample()

    def test_swap_keeps_history_appearance_ratings_and_abilities(self):
        plan = copy.deepcopy(self.plan)
        plan['teams'][0]['active'][0], plan['teams'][1]['active'][0] = 42, 0
        plan['players'][0]['fields'] = {'jersey':18,'depth_rank':0,'depth_side':0}
        out, receipt = refresh.apply_body(self.body, plan)
        old, new = rr.RosterDocument(self.body), rr.RosterDocument(out)
        self.assertEqual(new.club_of(new.players[0]), 1)
        self.assertEqual(new.players[0].record.get('jersey'), 18)
        allowed = {'jersey','depth_rank','depth_side','unknown_52','pbp_id'}
        free = {new.by_offset[o].index for o in new.free_agents}
        for p,q in zip(old.players,new.players):
            for k,v in p.record.values.items():
                # b780 rst2 (Q44, the b778 fd1 fix): a free agent carries no contract (retail's free agents have a zero block)
                if p.index in free and k in refresh.CONTRACT_FIELDS:self.assertEqual(q.record.values[k],0,(p.index,k))
                elif k not in allowed:self.assertEqual(v,q.record.values[k],(p.index,k))
            self.assertEqual(p.record.get('unknown_52') & 0xe0,q.record.get('unknown_52') & 0xe0)
        self.assertEqual(refresh.apply_body(out,plan)[0],out)
        self.assertGreater(receipt['changed_bytes'],0)

    def test_no_mutation_on_bad_identity(self):
        plan = copy.deepcopy(self.plan);plan['players'][0]['birth_date']='1999-01-01'
        before = bytes(self.body)
        with self.assertRaisesRegex(ValueError,'identity mismatch'):refresh.apply_body(self.body,plan)
        self.assertEqual(self.body,before)

    def test_historic_namesake_guard(self):
        plan=copy.deepcopy(self.plan);plan['identity_guards'][100][3]='1970-01-01'
        with self.assertRaisesRegex(ValueError,'guard failed'):refresh.apply_body(self.body,plan)

    def test_a_generational_suffix_is_the_same_guarded_player(self):
        # b778 bd3: sx1 keeps "Jr." on real players' names (the free-agent data names Cedrick Wilson Jr.) while the
        # dated refresh guard written before that says "Wilson"; the release build refused at that guard. The
        # synthetic name pool has no room for a longer surname, so the suffix is on the guard side here; the
        # comparison is symmetric.
        for spelling in ('Last Jr.', 'Last Jr', 'Last III', 'Last Sr.', 'Last V'):
            plan = copy.deepcopy(self.plan)
            plan['identity_guards'][100][2] = spelling
            plan['players'][100]['last'] = spelling
            out, _receipt = refresh.apply_body(self.body, plan)
            self.assertEqual(rr.RosterDocument(out, scheme='one_pool', reference_year=2026).players[100].last, 'Last')
        for wrong in ('Lasts', 'last', 'Last Jr. Jr.', 'Las'):
            plan = copy.deepcopy(self.plan)
            plan['identity_guards'][100][2] = wrong
            with self.assertRaisesRegex(ValueError, 'guard failed', msg=wrong):
                refresh.apply_body(self.body, plan)

    def test_existing_appearance_and_history_edits_refused(self):
        for field in ['photo_id','speed','history_pointer','unknown_53_high']:
            plan=copy.deepcopy(self.plan);plan['players'][0]['fields'][field]=0
            with self.assertRaises(ValueError):refresh.apply_body(self.body,plan)

    def test_duplicate_source_and_membership_refused(self):
        for kind in ('source','member'):
            plan=copy.deepcopy(self.plan)
            if kind=='source':plan['players'][1]['gsis_id']=plan['players'][0]['gsis_id']
            else:plan['teams'][1]['active'][0]=0
            with self.assertRaises(ValueError):refresh.apply_body(self.body,plan)

    def test_overflow_refused(self):
        plan=copy.deepcopy(self.plan);plan['teams'][0]['active']+=list(range(1344,1356))
        with self.assertRaisesRegex(ValueError,'capacity'):refresh.apply_body(self.body,plan)

    def test_specialist_must_belong_to_team(self):
        plan=copy.deepcopy(self.plan);plan['teams'][0]['specialists']['pr']=42
        with self.assertRaisesRegex(ValueError,'Specialist'):refresh.apply_body(self.body,plan)

    def test_reserve_survives_round_trip(self):
        plan=copy.deepcopy(self.plan);i=plan['free_agents'].pop(0);plan['teams'][0]['reserves']=[i]
        out,_=refresh.apply_body(self.body,plan)
        doc=rr.RosterDocument(out)
        self.assertEqual(doc.reserves[0],(i,));self.assertEqual(doc.club_of(doc.by_pool('primary')[i]),0)
        self.assertEqual(refresh.apply_body(out,plan)[0],out)

    def test_studio_directive_uses_same_writer(self):
        direct,_=refresh.apply_body(self.body,self.plan)
        result,receipt=rr.apply_body(self.body,dict(schema=rr.EDITS_SCHEMA,edits=[],roster_refresh=self.plan))
        self.assertEqual(result,direct);self.assertEqual(receipt['roster_refresh']['teams'],32)

    def test_build_defers_refresh_until_final_roster_stage(self):
        from mod_editor.core import mod_build as build
        document = dict(schema=rr.EDITS_SCHEMA, edits=[], roster_refresh=self.plan)
        plan = build.BuildPlan('source', 'target', roster_edits='refresh.json',
                               season_2026=True, position_pools=True)
        calls = []
        module = SimpleNamespace(EDITS_SCHEMA=rr.EDITS_SCHEMA,
                                 read_edits=lambda p: document,
                                 apply=lambda target, data, **kw: calls.append(data) or {'log': []})
        with patch.object(build, '_core_module', return_value=module):
            build._apply_roster_history(plan, 'target', {'steps': []}, lambda *a: None)
            build._apply_roster_refresh(plan, 'target', {'steps': []}, lambda *a: None)
        self.assertNotIn('roster_refresh', calls[0])
        self.assertEqual(calls[-1], document)
        self.assertIn('roster_refresh', document)

    def test_virtual_spans_cover_block_boundary_and_replay(self):
        from tools.b77 import ro1_repair as repair
        old = bytes(range(30)); new = bytearray(old)
        new[7:11] = b'abcd'; new[-1] = 0
        spans = list(repair.runs(old, bytes(new)))
        with tempfile.TemporaryDirectory() as tmp, patch.object(repair, 'BLOCK', 8):
            path = Path(tmp)/'image.bin'; path.write_bytes(old)
            result = repair.project_hash(path, spans)
            self.assertEqual(result['input_sha256'], repair.sha(old))
            self.assertEqual(result['output_sha256'], repair.sha(new))
            self.assertEqual(result['changed_bytes'], 5)
            self.assertTrue(result['outside_spans_equal'])
            self.assertEqual(path.read_bytes(), old)
            self.assertEqual(list(repair.runs(new, new)), [])
        with self.assertRaisesRegex(ValueError, 'growth'):
            list(repair.runs(old, old+b'x'))

    def test_native_span_writer_without_positional_os_calls_preserves_binary_bytes(self):
        from tools.b77 import ro1_repair as repair
        old = bytes(range(32))
        spans = [(4,b'\r\n\x1a\0'),(20,b'abc')]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'image.bin';path.write_bytes(old)
            with patch.object(os,'pread',None,create=True), patch.object(os,'pwrite',None,create=True):
                self.assertEqual(repair.write_spans(path,spans),7)
            expected = bytearray(old)
            for at,data in spans:expected[at:at+len(data)] = data
            self.assertEqual(path.read_bytes(),expected)
            self.assertEqual(repair.write_spans(path,[]),0)
            with patch.object(repair.io,'pwrite',return_value=0), self.assertRaisesRegex(OSError,'Short repair write'):
                repair.write_spans(path,[(0,b'x')])
            self.assertEqual(path.read_bytes(),expected)

    def test_new_player_uses_vacancy_and_has_no_inherited_history(self):
        raw=bytearray(self.body);offset=fixture.PLAYERS_OFF+2464*84
        for field,target in [(0x10,0x68000),(0x14,0x68022)]:
            raw[target:target+34]='****************'.encode('utf-16le')+b'\0\0'
            struct.pack_into('<i',raw,offset+field,target-offset-field+1)
        raw[offset+8]=1
        plan=copy.deepcopy(self.plan)
        plan['identity_guards']=[g for g in plan['identity_guards'] if g[0]!=2464]
        row=plan['players'][2464]
        row.update(first='Anthony',last='Gould',birth_date='2001-04-06',new=True,gsis_id='00-0039816')
        row['fields']={k:50 for k in rr.RATING_BYTE_ORDER}
        row['fields'].update(position=3,jersey=18,height=72,weight=200,birth_year=2001,
                             birth_month=4,birth_day=6,years_pro=1,photo_id=7100,
                             contract_length=1,contract_remaining=1,contract_value=23,
                             depth_rank=7,depth_side=7)
        plan['teams'][0]['active'].append(2464)
        raw=with_templates(bytes(raw), rr.POSITIONS.index('WR'))
        out,receipt=refresh.apply_body(bytes(raw),plan)
        p=rr.RosterDocument(out,reference_year=2026).by_pool('primary')[2464]
        self.assertEqual(p.display,'Anthony Gould');self.assertEqual(p.record.get('history_pointer'),0)
        self.assertEqual(p.record.get('unknown_53_high'),0);self.assertEqual(receipt['added'],1)
        # b778-eq1: the created receiver takes the WR template's gear, not the zero (kicker) mask.
        gear=GEAR[2464 % len(GEAR)]
        for name,value in gear.items():
            self.assertEqual(p.record.get(name),value,name)
        # b778-ap1: the created player's skin/face/body/dreads come from the measured 2026 headshot
        # table; the no-photo portrait stays the row's own.
        self.assertEqual(p.record.get('skin'),3)
        self.assertEqual(p.record.get('face'),3)
        self.assertEqual(p.record.get('body'),1)
        self.assertEqual(p.record.get('dreads'),0)
        self.assertEqual(p.record.get('photo_id'),7100)
        self.assertEqual(receipt['appearance']['filled'],1)
        self.assertIn('Anthony Gould',receipt['appearance']['low_confidence'])
        self.assertEqual(refresh.apply_body(out,plan)[0],out)
        with self.assertRaisesRegex(ValueError,'identity mismatch'):
            refresh.apply_body(self.body,plan)

    def test_disjoint_vacant_cap_buffers_become_exclusive_adjacent_and_replay(self):
        raw=bytearray(self.body);offset=fixture.PLAYERS_OFF+2464*84
        for field,target in ((0x10,0x68000),(0x14,0x68080)):
            raw[target:target+34]='****************'.encode('utf-16le')+b'\0\0'
            struct.pack_into('<i',raw,offset+field,target-offset-field+1)
        raw[offset+8]=1
        doc=rr.RosterDocument(bytes(raw))
        self.assertEqual(refresh._repair_create_buffers(doc),1)
        out=doc.to_body(normalise_commentary=False)
        checked=rr.RosterDocument(out);player=checked.by_pool('primary')[2464]
        first=checked._pointer_target(player.offset,'first_name_pointer')
        last=checked._pointer_target(player.offset,'last_name_pointer')
        self.assertEqual(last,first+34)
        self.assertEqual((checked.name_refs[first],checked.name_refs[last]),(1,1))
        self.assertEqual((player.first,player.last),('****************',)*2)
        self.assertEqual(refresh._repair_create_buffers(checked),0)
        self.assertEqual(checked.to_body(normalise_commentary=False),out)
        for p in checked.by_pool('primary'):
            if p.index!=2464:self.assertEqual(p.record.encode(),bytes(raw[p.offset:p.offset+84]))

    def test_newly_owned_unsigned_record_needs_guarded_contract_and_replay_preserves_it(self):
        doc=rr.RosterDocument(self.body);p=doc.by_pool('primary')[0]
        for key in refresh.CONTRACT_FIELDS:p.record.set(key,0)
        raw=doc.to_body();plan=copy.deepcopy(self.plan)
        with self.assertRaisesRegex(ValueError,'contract initializer'):refresh.apply_body(raw,plan)
        fields=dict(contract_value=23,contract_length=1,contract_remaining=1,contract_type=2,contract_bonus=0)
        plan['contract_initializations']=[dict(index=0,fields=fields,source='https://example.org/minimum',rule='Synthetic one-year accounting fixture')]
        out,receipt=refresh.apply_body(raw,plan)
        self.assertEqual(receipt['initialized_contracts'],1)
        checked=rr.RosterDocument(out)
        self.assertEqual({k:checked.players[0].record.get(k) for k in fields},fields)
        self.assertEqual(refresh.apply_body(out,plan)[0],out)
        self.assertEqual(refresh.apply_body(out,plan)[1]['initialized_contracts'],0)
        checked.players[0].record.set('contract_value',99)
        changed=checked.to_body();replayed=refresh.apply_body(changed,plan)[0]
        self.assertEqual(rr.RosterDocument(replayed).players[0].record.get('contract_value'),99)
        for mutation in (lambda q:q['contract_initializations'].append(q['contract_initializations'][0]),
                         lambda q:q['contract_initializations'][0].update(index=1344),
                         lambda q:q['contract_initializations'][0]['fields'].update(contract_length=0),
                         lambda q:q['contract_initializations'][0].update(source='')):
            bad=copy.deepcopy(plan);mutation(bad)
            with self.assertRaises(ValueError):refresh.apply_body(raw,bad)

    def test_injured_club_joiner_accepts_contract_initializer_rejoins_ir_and_replays(self):
        raw=bytearray(self.body);offset=fixture.PLAYERS_OFF+2464*84
        for field,target in [(0x10,0x68000),(0x14,0x68022)]:
            raw[target:target+34]='****************'.encode('utf-16le')+b'\0\0'
            struct.pack_into('<i',raw,offset+field,target-offset-field+1)
        raw[offset+8]=1
        plan=copy.deepcopy(self.plan)
        plan['room_policy']='ir'
        plan['identity_guards']=[g for g in plan['identity_guards'] if g[0]!=2464]
        row=plan['players'][2464]
        row.update(first='Christian',last='Kirk',birth_date='1996-11-18',new=True,gsis_id='00-0034775',
                   status='RES',team=plan['teams'][0]['team'],ir_weeks=8,ir_injury='knee')
        row['fields']={k:50 for k in rr.RATING_BYTE_ORDER}
        row['fields'].update(position=3,jersey=1,height=71,weight=200,birth_year=1996,
                             birth_month=11,birth_day=18,years_pro=9,photo_id=7100,
                             contract_length=0,contract_remaining=0,contract_value=0,
                             contract_type=0,contract_bonus=0,depth_rank=7,depth_side=7)
        fields=dict(contract_value=60,contract_length=1,contract_remaining=1,contract_type=2,contract_bonus=0)
        plan['contract_initializations']=[dict(index=2464,fields=fields,
                                               source='https://example.org/minimum',
                                               rule='Synthetic injured-joiner initializer')]
        raw=with_templates(bytes(raw), rr.POSITIONS.index('WR'))
        out,receipt=refresh.apply_body(raw,plan)
        self.assertEqual(receipt['initialized_contracts'],1)
        self.assertEqual(receipt['injured_reserve']['rejoined'],1)
        self.assertEqual(receipt['injured_reserve']['to_free_agents'],0)
        doc=rr.RosterDocument(out,scheme='one_pool',reference_year=2026)
        p=doc.by_pool('primary')[2464]
        self.assertEqual({k:p.record.get(k) for k in fields},fields)
        self.assertIn(p.offset,doc.teams[0].slots)
        self.assertNotIn(p.offset,doc.free_agents)
        self.assertTrue(bool(p.record.values['unknown_20_high'] & 0x200))
        replayed,rep_receipt=refresh.apply_body(out,plan)
        self.assertEqual(replayed,out)
        self.assertEqual(rep_receipt['initialized_contracts'],0)
        # Clubless RES row or free-agent index in contract_initializations must still be refused
        bad_clubless=copy.deepcopy(plan);bad_clubless['players'][2464]['team']=''
        with self.assertRaises(ValueError):refresh.apply_body(raw,bad_clubless)
        bad_fa=copy.deepcopy(plan);bad_fa['free_agents'].append(2464)
        with self.assertRaises(ValueError):refresh.apply_body(raw,bad_fa)

    def test_new_player_stale_numeric_pbp_id_syncs_to_jersey_and_replays_identically(self):
        raw=bytearray(self.body)
        for slot,pbp_in,jersey,want_pbp,last in (
                (2464,9013,83,9083,'Valdes'),
                (2465,1234,25,1234,'Eskridge')):
            offset=fixture.PLAYERS_OFF+slot*84
            base=0x68000+(slot-2464)*0x80
            for field,target in [(0x10,base),(0x14,base+0x22)]:
                raw[target:target+34]='****************'.encode('utf-16le')+b'\0\0'
                struct.pack_into('<i',raw,offset+field,target-offset-field+1)
            raw[offset+8]=1
        plan=copy.deepcopy(self.plan)
        plan['identity_guards']=[g for g in plan['identity_guards'] if g[0] not in (2464,2465)]
        for slot,pbp_in,jersey,last in ((2464,9013,83,'Valdes'),(2465,1234,25,'Eskridge')):
            row=plan['players'][slot]
            row.update(first='Test',last=last,birth_date='1999-05-05',new=True,gsis_id=f'00-009{slot}')
            row['fields']={k:50 for k in rr.RATING_BYTE_ORDER}
            row['fields'].update(position=3,jersey=jersey,pbp_id=pbp_in,height=72,weight=200,
                                 birth_year=1999,birth_month=5,birth_day=5,years_pro=3,photo_id=7100,
                                 contract_length=1,contract_remaining=1,contract_value=23,
                                 depth_rank=7,depth_side=7)
            plan['teams'][0]['active'].append(slot)
        raw=with_templates(bytes(raw), rr.POSITIONS.index('WR'))
        out,receipt=refresh.apply_body(raw,plan)
        doc=rr.RosterDocument(out,scheme='one_pool',reference_year=2026)
        self.assertEqual(doc.by_pool('primary')[2464].record.get('pbp_id'),9083)
        self.assertEqual(doc.by_pool('primary')[2465].record.get('pbp_id'),1234)
        self.assertEqual(refresh.apply_body(out,plan)[0],out)

    def test_roster1_refresh_update_initializes_injured_joiner_and_syncs_numeric_pbp(self):
        from tools.b780 import roster1_refresh_update as rru
        raw=bytearray(self.body)
        for slot in (2464,2465):
            offset=fixture.PLAYERS_OFF+slot*84
            base=0x68000+(slot-2464)*0x80
            for field,target in [(0x10,base),(0x14,base+0x22)]:
                raw[target:target+34]='****************'.encode('utf-16le')+b'\0\0'
                struct.pack_into('<i',raw,offset+field,target-offset-field+1)
            raw[offset+8]=1
        plan=copy.deepcopy(self.plan)
        plan['contract_initializations']=[]
        for r in plan['players']:
            r.setdefault('team','')
            r.setdefault('status','UFA')
        for t in plan['teams']:
            for i in t['active']:
                plan['players'][i]['team']=t['team'];plan['players'][i]['status']='ACT'
        t0=plan['teams'][0]['team']
        plan['players'][2464].update(first='Injured',last='Joiner',new=True,team='',status='UFA',
                                     gsis_id='00-0092464',fields={'position':3,'jersey':13,'pbp_id':9013,'years_pro':4})
        plan['players'][2465].update(first='Jersey',last='Mover',new=True,team=t0,status='ACT',
                                     gsis_id='00-0092465',fields={'position':3,'jersey':13,'pbp_id':9013,'years_pro':2})
        with tempfile.TemporaryDirectory() as tmp:
            rcsv=Path(tmp)/'roster.csv'
            ccsv=Path(tmp)/'charts.csv'
            rcsv.write_text(
                'season,team,position,depth_chart_position,jersey_number,status,full_name,gsis_id,week\n'
                f'2026,{t0},WR,WR,87,RES,Injured Joiner,00-0092464,12\n'
                f'2026,{t0},WR,WR,83,ACT,Jersey Mover,00-0092465,12\n',
                encoding='utf-8')
            chart_lines=['dt,team,player_name,espn_id,gsis_id,pos_grp_id,pos_grp,pos_id,pos_name,pos_abb,pos_slot,pos_rank']
            for t in plan['teams']:
                chart_lines.append(f'2026-11-25,{t["team"]},Jersey Mover,1,00-0092465,1,Offense,1,Wide Receiver,WR,1,1')
            ccsv.write_text('\n'.join(chart_lines)+'\n',encoding='utf-8')
            updated,_=rru.update({'roster_refresh':plan},rcsv,ccsv,'2026-11-25',body=bytes(raw))
        uplan=updated['roster_refresh']
        by_idx={r['index']:r for r in uplan['players']}
        self.assertEqual(by_idx[2465]['fields']['jersey'],83)
        self.assertEqual(by_idx[2465]['fields']['pbp_id'],9083)
        self.assertEqual(by_idx[2464]['fields']['jersey'],87)
        self.assertEqual(by_idx[2464]['fields']['pbp_id'],9087)
        init_ids={c['index'] for c in uplan['contract_initializations']}
        self.assertIn(2464,init_ids)
        self.assertIn(2465,init_ids)


if __name__=='__main__':unittest.main()

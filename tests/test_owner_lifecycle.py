"""Owner API acceptance tests using custom models and independent TCP services."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import p3_runtime as rt
from p3_owner import OwnerModel
from tests.test_independent_nodes import Nodes, write_private

PROFILE = 'pallet-json-v1'
PROFILES = tuple(rt.PROFILE_KINDS)
HERE = Path(__file__).resolve().parents[1]


def config(role, profiles=(PROFILE,), capacity=2):
    elements = [{'member_id': f'owner_{role}_port_{j}_{i}', 'profile': p,
                 'capacity': capacity, 'enabled': True}
                for j, p in enumerate(profiles) for i in range(2)]
    anchors = [f'owner_{role}_junction_a', f'owner_{role}_junction_b']
    mids = [e['member_id'] for e in elements]
    return {'role': role, 'model': f'custom_{role}', 'elements': elements, 'items': [],
            'topology': {'anchors': anchors,
                         'nodes': {**{a: 'junction' for a in anchors}, **{m: 'port' for m in mids}},
                         'edges': [[a, m] for a in anchors for m in mids],
                         'channels': {m: ['standard'] for m in mids}}}


def item(cid, mid='owner_source_port_0_0', prof=PROFILE):
    payload = {'cargo_id': cid, 'kind': rt.PROFILE_KINDS[prof], 'units': 1}
    if prof == 'process-event-v1':
        payload.update(event='arrival', tick=123)
    if prof == 'technical-state-v1':
        payload.update(signal='speed', value=-21, tick=123)
    return {'member_id': mid, 'profile': prof, 'payload': payload}


def receipt_items(rows):
    return [{k: row[k] for k in ('cargo_id', 'payload_digest')} for row in rows]


class OwnerLifecycleTests(unittest.TestCase):
    def root(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def store(self, role='source', capacity=2):
        m = OwnerModel(self.root(), config(role, capacity=capacity))
        self.addCleanup(m.close)
        return m

    def nodes(self, profiles=(PROFILE,), capacity=2):
        n = self.enterContext(Nodes(self.root()))
        for role in ('source', 'target'):
            n.configs[role]['model'] = config(role, profiles, capacity)
        n.configs['coordinator']['peers'] = {r: n.endpoint(r) for r in ('source', 'target')}
        n.start_all()
        return n

    def refusal(self, code, fn, *args, **kwargs):
        with self.assertRaises(rt.Refusal) as ex:
            fn(*args, **kwargs)
        self.assertEqual(ex.exception.code, code)

    def op(self, m, name, args):
        return m.dispatch(name, args, True)

    def add(self, n, oid, items):
        return n.call('source', 'owner.add', {'op_id': oid, 'items': items}, admin=True)

    def items(self, n, role='target', **args):
        return n.call(role, 'owner.list', args, admin=True)['items']

    def transfer(self, n, tid, prof=PROFILE, q=1, stop=None):
        plan = n.call('coordinator', 'plan', {'profile': prof, 'demand': q})
        args = {'txn_id': tid, 'plan': plan}
        if stop:
            args['stop_after'] = stop
        result = n.call('coordinator', 'transfer', args, admin=bool(stop))
        return plan, result

    def consume(self, n, oid, rows):
        return n.call('target', 'owner.consume', {'op_id':oid,'items':receipt_items(rows)},admin=True)

    def test_owner_lifecycle_four_profiles_and_private_ids(self):
        n = self.nodes(PROFILES, 1)
        delivered = []
        for j, prof in enumerate(PROFILES):
            for i in range(3):
                ident = f'{j}_{i}'
                cid = 'input_' + ident
                entry = item(cid, f'owner_source_port_{j}_0', prof)
                self.assertEqual(self.add(n, 'ADD_' + ident, [entry])['status'],'COMMITTED')
                plan, done = self.transfer(n, 'T_' + ident, prof)
                self.assertEqual(plan['pair_count'], 4)
                self.assertEqual((done['status'], done['cargo_ids']), ('DONE', [cid]))
                rows = self.items(n)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['payload'], entry['payload'])
                self.assertEqual(self.consume(n,'TAKE_'+ident,rows)['cargo_ids'],[cid])
                self.assertEqual(self.items(n), [])
                self.assertEqual(n.call('coordinator','transfer',{'txn_id':'T_'+ident,'plan':plan}),done)
                delivered.append(cid)
        self.assertEqual(n.call('source','state')['counts'],{'EXPORTED':12})
        self.assertEqual(n.call('target','state')['counts'],{})
        self.assertEqual(len(set(delivered)),12)
        trace = (n.folders['coordinator']/'wire.jsonl').read_text()
        for role in ('source','target'):
            for mid in n.configs[role]['model']['topology']['nodes']:
                self.assertNotIn(json.dumps(mid),trace)
        with closing(sqlite3.connect(n.folders['target']/'model.sqlite3')) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM owner_consumed').fetchone()[0],12)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM owner_operations').fetchone()[0],12)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_ordinary_tokens_never_access_owner_interface(self):
        n=self.nodes()
        for role in ('source','target'):
            for name in ('owner.add','owner.consume','owner.list','owner.receipt'):
                self.refusal('ADMIN_REQUIRED',n.call,role,name,{})
        self.refusal('UNKNOWN_OPERATION',n.call,'coordinator','owner.list',{},admin=True)

    def test_add_and_consume_replay_after_restart(self):
        n=self.nodes()
        a={'op_id':'FEED','items':[item('one')]}
        first=n.call('source','owner.add',a,admin=True)
        n.stop('source'); n.start('source')
        self.assertEqual(n.call('source','owner.add',a,admin=True),first)
        self.assertEqual(n.call('source','owner.receipt',{'op_id':'FEED'},admin=True),first)
        plan,done=self.transfer(n,'T')
        c={'op_id':'TAKE','items':receipt_items(self.items(n))}
        consumed=n.call('target','owner.consume',c,admin=True)
        n.stop('target'); n.start('target')
        self.assertEqual(n.call('target','owner.consume',c,admin=True),consumed)
        self.assertEqual(n.call('target','owner.receipt',{'op_id':'TAKE'},admin=True),consumed)
        self.assertEqual(n.call('coordinator','transfer',{'txn_id':'T','plan':plan}),done)
        self.assertEqual(n.call('target','state')['counts'],{})
        self.refusal('OWNER_OP_ID_CONFLICT',n.call,'source','owner.add',{'op_id':'FEED','items':[item('two')]},admin=True)
        self.refusal('OWNER_ITEM_NOT_AVAILABLE',n.call,'target','owner.consume',dict(c,op_id='TAKE_AGAIN'),admin=True)

    def test_consume_before_finalize_and_recover(self):
        n=self.nodes(); self.add(n,'FEED',[item('one')])
        _,result=self.transfer(n,'T',stop='DELIVERED')
        self.assertEqual(result['stage'],'DELIVERED')
        self.assertEqual(self.consume(n,'TAKE',self.items(n))['count'],1)
        n.stop('coordinator'); n.start('coordinator')
        done=n.call('coordinator','recover',{'txn_id':'T'})
        self.assertEqual((done['status'],done['cargo_ids']),('DONE',['one']))
        self.assertEqual(self.items(n),[])
        self.assertEqual(n.call('source','state')['counts'],{'EXPORTED':1})

    def test_new_delivery_cannot_reuse_consumed_identity(self):
        n=self.nodes(); self.add(n,'FEED',[item('one')]); self.transfer(n,'T')
        rows=self.items(n); self.consume(n,'TAKE',rows)
        self.add(n,'FEED2',[item('two')])
        plan=n.call('coordinator','plan',{'profile':PROFILE,'demand':1}); g=plan['target']; tid='BAD'
        n.call('target','prepare',{'txn_id':tid,'relation_id':plan['relation_id'],'group_id':g['group_id'],
              'profile':PROFILE,'q':1,'generation':g['generation']})
        items=[rows[0]['payload']]
        bundle={'txn_id':tid,'relation_id':plan['relation_id'],'status':'OUTBOX','q':1,
                'profile':PROFILE,'items':items,'digest':rt.digest(items)}
        self.refusal('CARGO_ALREADY_CONSUMED',n.call,'target','deliver',{'txn_id':tid,'bundle':bundle})
        self.assertEqual(self.items(n),[])
        self.assertEqual(n.call('target','abort',{'txn_id':tid})['status'],'ABORTED')
        self.assertEqual(n.call('coordinator','transfer',{'txn_id':'FRESH','plan':plan})['cargo_ids'],['two'])

    def test_outbox_counts_towards_source_capacity(self):
        n=self.nodes(capacity=1); self.add(n,'FEED',[item('one')]); self.transfer(n,'T',stop='OUTBOX')
        self.refusal('OWNER_CAPACITY',self.add,n,'FEED2',[item('two')])
        self.assertEqual(n.call('source','owner.receipt',{'op_id':'FEED2'},admin=True)['status'],'NOT_FOUND')
        self.assertEqual(n.call('coordinator','resume',{'txn_id':'T'})['status'],'DONE')
        self.assertEqual(self.add(n,'FEED2',[item('two')])['count'],1)
        self.refusal('CARGO_ALREADY_PRESENT',self.add,n,'FEED3',[item('one')])

    def test_add_atomic_capacity_and_bad_member(self):
        m=self.store(capacity=1)
        for bad,code in ((item('b'),'OWNER_CAPACITY'),(item('b','unknown'),'OWNER_MEMBER_CONTRACT')):
            self.refusal(code,self.op,m,'owner.add',{'op_id':'A','items':[item('a'),bad]})
            self.assertEqual(self.op(m,'owner.list',{})['items'],[])
            self.assertEqual(self.op(m,'owner.receipt',{'op_id':'A'})['status'],'NOT_FOUND')
        self.assertEqual(self.op(m,'owner.add',{'op_id':'A','items':[item('a')]})['count'],1)

    def test_add_atomic_wrong_profile_and_duplicate(self):
        m=self.store()
        self.refusal('DUPLICATE_CARGO',self.op,m,'owner.add',{'op_id':'A','items':[item('a'),item('a')]})
        self.refusal('OWNER_MEMBER_CONTRACT',self.op,m,'owner.add',{'op_id':'A','items':[item('a'),item('b',prof='bin-json-v1')]})
        self.assertEqual(self.op(m,'owner.list',{})['items'],[])

    def test_role_guards(self):
        s,t=self.store(),self.store('target')
        self.refusal('TARGET_ONLY',self.op,s,'owner.consume',{'op_id':'X','items':[{'cargo_id':'a','payload_digest':'x'}]})
        self.refusal('SOURCE_ONLY',self.op,t,'owner.add',{'op_id':'X','items':[item('a')]})

    def test_pagination_and_bounds(self):
        m=self.store(capacity=64)
        self.refusal('OWNER_BATCH_SIZE',self.op,m,'owner.add',{'op_id':'A','items':[item(f'c{i:03}') for i in range(65)]})
        self.op(m,'owner.add',{'op_id':'A','items':[item(f'c{i:03}') for i in range(64)]})
        page=self.op(m,'owner.list',{'limit':63}); self.assertEqual(len(page['items']),63)
        second=self.op(m,'owner.list',{'after':page['next_after'],'limit':63})
        self.assertEqual([x['cargo_id'] for x in second['items']],['c063']); self.assertIsNone(second['next_after'])
        self.refusal('INVALID_INTEGER',self.op,m,'owner.list',{'limit':65})

    def test_consume_atomic_on_wrong_hash(self):
        n=self.nodes(); self.add(n,'FEED',[item('a'),item('b')]); self.transfer(n,'T',q=2)
        entries=receipt_items(self.items(n)); wrong=[entries[0],dict(entries[1],payload_digest='0'*64)]
        self.refusal('OWNER_PAYLOAD_MISMATCH',n.call,'target','owner.consume',{'op_id':'TAKE','items':wrong},admin=True)
        self.assertEqual(len(self.items(n)),2)
        self.assertEqual(n.call('target','owner.receipt',{'op_id':'TAKE'},admin=True)['status'],'NOT_FOUND')
        self.assertEqual(n.call('target','owner.consume',{'op_id':'TAKE','items':entries},admin=True)['count'],2)

    def test_standalone_command_adapter(self):
        n=self.nodes()
        ep=write_private(n.root/'owner-endpoint.json',n.endpoint('source',True))
        params=write_private(n.root/'add.json',{'op_id':'CLIENT_ADD','items':[item('a')]})
        target_ep=write_private(n.root/'target-endpoint.json',n.endpoint('target',True))
        coord_ep=write_private(n.root/'coord-endpoint.json',n.endpoint('coordinator'))
        def cli(endpoint,op,request=None,admin=False):
            args=[sys.executable,'-B',str(HERE/'p3_node.py'),'call','--endpoint',str(endpoint),'--op',op]
            if admin: args.append('--admin')
            if request is not None: args+=['--params',str(request)]
            p=subprocess.run(args,capture_output=True,timeout=20,cwd=n.root)
            self.assertEqual(p.returncode,0,p.stderr)
            for role in ('source','target','coordinator'):
                self.assertNotIn(n.endpoint(role,True)['admin_token'].encode(),p.stdout+p.stderr)
            return json.loads(p.stdout)
        added=cli(ep,'owner.add',params,True)
        self.assertEqual(added['status'],'COMMITTED')
        self.assertEqual(cli(ep,'owner.add',params,True),added)
        demand=write_private(n.root/'demand.json',{'profile':PROFILE,'demand':1})
        plan=cli(coord_ep,'plan',demand)
        transfer=write_private(n.root/'transfer.json',{'txn_id':'EXTERNAL_T','plan':plan})
        done=cli(coord_ep,'transfer',transfer)
        self.assertEqual((done['status'],done['cargo_ids']),('DONE',['a']))
        page=cli(target_ep,'owner.list',admin=True)
        take=write_private(n.root/'consume.json',{'op_id':'CLIENT_TAKE','items':receipt_items(page['items'])})
        result=cli(target_ep,'owner.consume',take,True)
        self.assertEqual(result['cargo_ids'],['a'])
        self.assertEqual(cli(target_ep,'owner.consume',take,True),result)
        self.assertEqual(cli(coord_ep,'transfer',transfer),done)
        self.assertEqual(cli(target_ep,'owner.list',admin=True)['items'],[])

if __name__=='__main__':
    unittest.main()

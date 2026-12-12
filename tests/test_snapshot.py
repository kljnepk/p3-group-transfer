"""Offline snapshot tests: real standalone nodes, SQLite backup, no activation."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

import p3_runtime as rt
import p3_snapshot as snap
from tests.test_independent_nodes import Nodes
from tests.test_owner_lifecycle import config, item, receipt_items, PROFILE

HERE=Path(__file__).resolve().parents[1]


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.root=Path(self.tmp)
        self.nodes=self.enterContext(Nodes(self.root))
        for role in ('source','target'):
            self.nodes.configs[role]['model']=config(role)
        self.nodes.configs['coordinator']['peers']={r:self.nodes.endpoint(r) for r in ('source','target')}
        self.out=self.root/'snapshots';self.out.mkdir(mode=0o700)

    def start_all(self): self.nodes.start_all()
    def call(self,role,op,p=None,admin=False): return self.nodes.call(role,op,p or {},admin=admin)
    def add(self): return self.call('source','owner.add',{'op_id':'ADD','items':[item('ONE')]},True)
    def transfer(self,stop=None):
        p=self.call('coordinator','plan',{'profile':PROFILE,'demand':1})
        args={'txn_id':'TX','plan':p}
        if stop:args['stop_after']=stop
        return p,self.call('coordinator','transfer',args,bool(stop))
    def capture(self,role):
        path=self.out/(role+'.zip');out=snap.create(self.nodes.folders[role],path)
        self.assertEqual(out['status'],'CREATED')
        self.assertEqual(snap.verify(path),dict(out,status='VERIFIED'))
        with zipfile.ZipFile(path) as z:
            self.assertEqual(set(z.namelist()),{snap.DATABASE,snap.BINDING,snap.MANIFEST})
            b=z.read(snap.BINDING)
            self.assertNotIn(self.nodes.configs[role]['token'].encode(),b)
            self.assertNotIn(self.nodes.configs[role]['admin_token'].encode(),b)
            # Independently compare every persisted row in the stopped owner store.
            with tempfile.TemporaryDirectory() as td:
                copy=Path(td)/'inspection.sqlite3';copy.write_bytes(z.read(snap.DATABASE))
                orig=self.nodes.folders[role]/('coordinator.sqlite3' if role=='coordinator' else 'model.sqlite3')
                with closing(snap.read_db(orig)) as db1, closing(snap.read_db(copy)) as db2:
                    self.assertEqual(list(db1.iterdump()),list(db2.iterdump()))
        return path,out['audit']
    def refusal(self,code,fn,*args):
        with self.assertRaises(rt.Refusal) as e:fn(*args)
        self.assertEqual(e.exception.code,code)

    def test_terminal_snapshots_all_roles_and_original_retry(self):
        self.start_all(); added=self.add();p,done=self.transfer()
        rows=self.call('target','owner.list',admin=True)['items']
        request={'op_id':'TAKE','items':receipt_items(rows)}
        taken=self.call('target','owner.consume',request,True)
        for role in ('coordinator','source','target'):self.nodes.stop(role)
        _,a=self.capture('source');_,b=self.capture('target');_,c=self.capture('coordinator')
        self.assertEqual((a['items'],a['owner_operations'],a['transactions']),({'EXPORTED':1},1,{'EXPORTED':1}))
        self.assertEqual((b['items'],b['consumed_identities'],b['owner_operations']),({},1,1))
        self.assertEqual(c['transactions'],{'DONE':1})
        self.nodes.start_all()
        self.assertEqual(self.call('source','owner.add',{'op_id':'ADD','items':[item('ONE')]},True),added)
        self.assertEqual(self.call('target','owner.consume',request,True),taken)
        self.assertEqual(self.call('coordinator','transfer',{'txn_id':'TX','plan':p}),done)
        self.assertEqual(self.call('target','owner.list',admin=True)['items'],[])

    def test_pending_outbox_is_preserved_not_declared_terminal(self):
        self.start_all();self.add();p,r=self.transfer('OUTBOX');self.assertEqual(r['stage'],'OUTBOX')
        for role in ('coordinator','source','target'):self.nodes.stop(role)
        _,a=self.capture('source');_,b=self.capture('target');_,c=self.capture('coordinator')
        self.assertEqual(a['items'],{'OUTBOX':1})
        self.assertEqual(b['transactions'],{'PREPARED':1})
        self.assertEqual(c['transactions'],{'OUTBOX':1})
        self.assertTrue(all(x['nonterminal_transactions']==1 for x in (a,b,c)))
        self.nodes.start_all();done=self.call('coordinator','resume',{'txn_id':'TX'})
        self.assertEqual((done['status'],done['cargo_ids']),('DONE',['ONE']))

    def test_live_store_refused(self):
        self.nodes.start('source');p=self.out/'live.zip'
        self.refusal('NODE_STORE_IN_USE',snap.create,self.nodes.folders['source'],p)
        self.assertFalse(p.exists());self.assertEqual(self.add()['count'],1)

    def test_existing_output_never_replaced(self):
        self.nodes.start('source');self.nodes.stop('source');p,_=self.capture('source');before=p.read_bytes()
        self.refusal('SNAPSHOT_OUTPUT_EXISTS',snap.create,self.nodes.folders['source'],p)
        self.assertEqual(p.read_bytes(),before)

    def test_output_inside_store_refused(self):
        self.nodes.start('source');self.nodes.stop('source');p=self.nodes.folders['source']/'inside.zip'
        self.refusal('SNAPSHOT_OUTPUT_INSIDE_STORE',snap.create,self.nodes.folders['source'],p)
        self.assertFalse(p.exists())

    def test_tampered_database_with_valid_zip_crc_refused(self):
        self.nodes.start('source');self.nodes.stop('source');p,_=self.capture('source');bad=self.out/'tamper.zip'
        with zipfile.ZipFile(p) as original,zipfile.ZipFile(bad,'x',zipfile.ZIP_STORED) as out:
            for name in original.namelist():
                b=original.read(name)
                if name==snap.DATABASE:b=b[:-1]+bytes([b[-1]^1])
                out.writestr(name,b)
        bad.chmod(0o600)
        with zipfile.ZipFile(bad) as z:self.assertIsNone(z.testzip())
        self.refusal('SNAPSHOT_HASH',snap.verify,bad)

    def test_wrong_binding_refused(self):
        self.nodes.start('source');self.nodes.stop('source')
        folder=self.nodes.folders['source'];bpath=folder/'node-binding.json'
        b=json.loads(bpath.read_bytes());b['model_id']='different';bpath.write_bytes(snap.canonical_bytes(b))
        self.refusal('SNAPSHOT_DB_BINDING',snap.create,folder,self.out/'wrong.zip')
        self.assertFalse((self.out/'wrong.zip').exists())

    def test_shared_or_linked_archive_refused(self):
        self.nodes.start('source');self.nodes.stop('source');p,_=self.capture('source')
        p.chmod(0o644);self.refusal('PRIVATE_FILE_REQUIRED',snap.verify,p);p.chmod(0o600)
        alias=self.out/'alias.zip';alias.symlink_to(p)
        with self.assertRaises(OSError):snap.verify(alias)

    def test_committed_stock_survives_killed_source(self):
        self.nodes.start('source');self.add()
        proc=self.nodes.active.pop('source');proc.kill();proc.wait(timeout=10)
        folder=self.nodes.folders['source'];self.assertTrue((folder/'model.sqlite3').exists())
        p,a=self.capture('source')
        self.assertEqual((a['items'],a['owner_operations']),({'AVAILABLE':1},1))
        self.nodes.start('source');self.assertEqual(self.call('source','owner.receipt',{'op_id':'ADD'},True)['status'],'COMMITTED')

    def test_sqlite_backup_includes_committed_wal_fixture(self):
        self.nodes.start('source');self.nodes.stop('source')
        # Synthetic SQLite maintenance fixture only: the P3 runtime uses DELETE journaling.
        import os
        import p3_node
        folder=self.nodes.folders['source']; dbpath=folder/'model.sqlite3'
        code="import os,sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA wal_autocheckpoint=0'); c.execute(\"INSERT INTO events(event,data) VALUES('WAL_FIXTURE','{}')\"); c.commit(); os._exit(0)"
        with p3_node.exclusive_store(folder):
            cp=subprocess.run([sys.executable,'-B','-c',code,str(dbpath)],capture_output=True,timeout=10)
            self.assertEqual(cp.returncode,0,cp.stderr)
        self.assertTrue((folder/'model.sqlite3-wal').exists())
        path,_=self.capture('source')
        with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as td:
            copy=Path(td)/'inspection.sqlite3';copy.write_bytes(z.read(snap.DATABASE))
            with closing(snap.read_db(copy)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE event='WAL_FIXTURE'").fetchone()[0],1)

    def test_cli_inspection_only(self):
        self.nodes.start('source');self.nodes.stop('source');p=self.out/'cli.zip'
        def cli(*args):return subprocess.run([sys.executable,'-B',str(HERE/'p3_snapshot.py'),*map(str,args)],capture_output=True,timeout=20)
        cp=cli('create','--directory',self.nodes.folders['source'],'--output',p)
        self.assertEqual(cp.returncode,0,cp.stderr);self.assertEqual(json.loads(cp.stdout)['status'],'CREATED')
        cp=cli('verify','--archive',p);self.assertEqual(cp.returncode,0,cp.stderr)
        self.assertEqual(json.loads(cp.stdout)['scope'],'ONE_STOPPED_NODE; NO_ACTIVATION')
        self.assertNotEqual(cli('restore','--archive',p).returncode,0)

if __name__=='__main__':unittest.main()

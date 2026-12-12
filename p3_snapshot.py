"""Private offline SQLite snapshots of one bound P3 node (not live restore)."""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import sys
import tempfile
import zipfile

import p3_node as node
import p3_runtime as rt

SCHEMA = 'P3_NODE_SNAPSHOT_1'
MANIFEST = 'manifest.json'
DATABASE = 'store.sqlite3'
BINDING = 'binding.json'
CHUNK = 1024 * 1024


def require_private_directory(path):
    s = path.lstat()
    rt.require(stat.S_ISDIR(s.st_mode) and s.st_uid == os.getuid()
               and s.st_mode & 0o077 == 0, 'PRIVATE_DIRECTORY_REQUIRED')
    return path


@contextmanager
def private_reader(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        s = os.fstat(f.fileno())
        rt.require(node.private_file(s) and s.st_nlink == 1, 'PRIVATE_FILE_REQUIRED')
        yield f
        t = os.fstat(f.fileno())
        rt.require((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) ==
                   (t.st_dev, t.st_ino, t.st_size, t.st_mtime_ns, t.st_ctime_ns), 'FILE_CHANGED')


def canonical_bytes(value):
    return (rt.canonical(value) + '\n').encode('ascii')


def validate_binding(b):
    rt.fields(b, {'schema', 'role', 'instance_id', 'model_id'}, {'peers'})
    rt.require(b['schema'] == 'P3_NODE_BINDING_1' and b['role'] in node.ROLES,
               'SNAPSHOT_BINDING')
    rt.node_id(b['instance_id']); rt.ident(b['model_id'])
    if b['role'] == 'coordinator':
        rt.require(b['model_id'] == 'coordinator' and 'peers' in b, 'SNAPSHOT_BINDING')
        rt.fields(b['peers'], {'source', 'target'})
        ids = {b['instance_id']}
        for p in b['peers'].values():
            rt.fields(p, {'model_id', 'instance_id'})
            rt.ident(p['model_id']); rt.node_id(p['instance_id'])
            rt.require(p['instance_id'] not in ids, 'SNAPSHOT_BINDING')
            ids.add(p['instance_id'])
    else:
        rt.require('peers' not in b, 'SNAPSHOT_BINDING')
    return b


def read_db(path):
    return sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True, timeout=5)


def audit_database(path, b):
    """Check physical integrity, role binding and basic ledger schema; not global consistency."""
    with closing(read_db(path)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        rt.require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'SNAPSHOT_DB_INTEGRITY')
        rt.require(db.execute('PRAGMA foreign_key_check').fetchall() == [], 'SNAPSHOT_DB_FOREIGN_KEYS')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        def counts(column, table):
            return dict(db.execute('SELECT '+column+',COUNT(*) FROM '+table+' GROUP BY '+column))
        if b['role'] == 'coordinator':
            rt.require({'tx','events'} <= tables and 'items' not in tables and 'elements' not in tables,
                       'SNAPSHOT_DB_SCHEMA')
            stages = counts('stage', 'tx')
            return {'role':b['role'], 'transactions':stages, 'nonterminal_transactions':sum(
                v for k,v in stages.items() if k not in {'DONE','ABORTED'}), 'integrity':'PASS'}
        rt.require({'meta','tx','items','elements','events','owner_operations','owner_consumed','abort_fences'} <= tables,
                   'SNAPSHOT_DB_SCHEMA')
        meta = dict(db.execute('SELECT key,value FROM meta'))
        rt.require(meta.get('role') == b['role'] and meta.get('model') == b['model_id'], 'SNAPSHOT_DB_BINDING')
        states = counts('state', 'tx')
        return {'role':b['role'], 'transactions':states, 'items':counts('state','items'),
                'owner_operations':db.execute('SELECT COUNT(*) FROM owner_operations').fetchone()[0],
                'consumed_identities':db.execute('SELECT COUNT(*) FROM owner_consumed').fetchone()[0],
                'abort_fences':db.execute('SELECT COUNT(*) FROM abort_fences').fetchone()[0],
                'nonterminal_transactions':sum(v for k,v in states.items() if k in {'PREPARED','OUTBOX','INVALIDATED'}),
                'integrity':'PASS'}


def fingerprint(path):
    h=hashlib.sha256(); size=0
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(CHUNK),b''):
            h.update(chunk); size+=len(chunk)
    return {'sha256':h.hexdigest(),'bytes':size}


def verify(path):
    """Verify private archive; extract only database bytes into an ephemeral inspection directory."""
    with private_reader(path) as f, zipfile.ZipFile(f) as z:
        names=z.namelist()
        rt.require(len(names)==3 and set(names)=={DATABASE,BINDING,MANIFEST}, 'SNAPSHOT_FILE_SET')
        for i in z.infolist():
            rt.require(i.compress_type==zipfile.ZIP_STORED and not i.is_dir()
                       and not (i.flag_bits & 1), 'SNAPSHOT_FORMAT')
        rt.require(z.getinfo(MANIFEST).file_size <= 65536 and z.getinfo(BINDING).file_size <= 65536,
                   'SNAPSHOT_METADATA_SIZE')
        m=rt.strict_loads(z.read(MANIFEST)); rt.fields(m,{'schema','files','audit','scope'})
        rt.require(m['schema']==SCHEMA and m['scope']=='ONE_STOPPED_NODE; NO_ACTIVATION', 'SNAPSHOT_SCHEMA')
        rt.fields(m['files'],{DATABASE,BINDING})
        for n in (DATABASE,BINDING):
            row=rt.fields(m['files'][n],{'sha256','bytes'})
            rt.node_id(row['sha256'])
            rt.require(type(row['bytes']) is int and row['bytes']>=0
                       and row['bytes']==z.getinfo(n).file_size,'SNAPSHOT_SIZE')
        raw=z.read(BINDING); b=validate_binding(rt.strict_loads(raw))
        rt.require(hashlib.sha256(raw).hexdigest()==m['files'][BINDING]['sha256'],'SNAPSHOT_HASH')
        with tempfile.TemporaryDirectory(prefix='p3-snapshot-inspect-') as tmp:
            dest=Path(tmp)/'inspection.sqlite3'
            with z.open(DATABASE) as src, dest.open('xb') as out:
                shutil.copyfileobj(src,out,CHUNK)
            rt.require(fingerprint(dest)==m['files'][DATABASE],'SNAPSHOT_HASH')
            audit=audit_database(dest,b)
            rt.require(audit==m['audit'],'SNAPSHOT_AUDIT_MISMATCH')
        return {'schema':SCHEMA,'status':'VERIFIED','scope':m['scope'],'audit':audit}


def create(folder, output):
    """Take a SQLite backup under the same exclusive lock as standalone service startup."""
    folder=Path(folder); output=Path(output)
    require_private_directory(folder); parent=require_private_directory(output.parent)
    rt.require(not any(p.samefile(folder) for p in (parent.resolve(), *parent.resolve().parents)),
               'SNAPSHOT_OUTPUT_INSIDE_STORE')
    rt.require(not os.path.lexists(output),'SNAPSHOT_OUTPUT_EXISTS')
    # The lock covers SQLite backup and all source/binding checks. No service is stopped by this command.
    with node.exclusive_store(folder):
        b=validate_binding(node.private_json(folder/node.BINDING))
        rt.require(node.check_store(folder,b),'SNAPSHOT_UNBOUND_STORE')
        source=folder/('coordinator.sqlite3' if b['role']=='coordinator' else 'model.sqlite3')
        with tempfile.TemporaryDirectory(prefix='.p3-snapshot-',dir=parent) as tmp:
            temp=Path(tmp); dbpath=temp/DATABASE; bind=temp/BINDING; archive=temp/'snapshot.zip'
            with closing(read_db(source)) as src, closing(sqlite3.connect(dbpath,timeout=5)) as dst:
                src.execute('PRAGMA query_only=ON')
                src.backup(dst)
                dst.execute('PRAGMA journal_mode=DELETE').fetchone()
            audit=audit_database(dbpath,b)
            bind.write_bytes(canonical_bytes(b))
            manifest={'schema':SCHEMA,'scope':'ONE_STOPPED_NODE; NO_ACTIVATION','audit':audit,
                      'files':{DATABASE:fingerprint(dbpath),BINDING:fingerprint(bind)}}
            # ZIP_STORED lets verification bound metadata reads and stream exactly one database.
            with zipfile.ZipFile(archive,'x',zipfile.ZIP_STORED) as z:
                z.write(dbpath,DATABASE); z.write(bind,BINDING); z.writestr(MANIFEST,canonical_bytes(manifest))
            archive.chmod(0o600)
            # Verify before publishing filename. link() never replaces existing output.
            result=verify(archive)
            with archive.open('rb') as f: os.fsync(f.fileno())
            os.link(archive,output)
            fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY)
            try: os.fsync(fd)
            finally: os.close(fd)
        rt.require(verify(output)==result,'SNAPSHOT_READBACK')
        return dict(result,status='CREATED')


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    c=commands.add_parser('create',help='Snapshot one stopped standalone node')
    c.add_argument('--directory',type=Path,required=True); c.add_argument('--output',type=Path,required=True)
    v=commands.add_parser('verify',help='Verify snapshot integrity; no activation')
    v.add_argument('--archive',type=Path,required=True)
    a=parser.parse_args()
    try:
        result=create(a.directory,a.output) if a.command=='create' else verify(a.archive)
        print(rt.canonical(result)); return 0
    except rt.Refusal as exc:
        print(rt.canonical({'status':'REFUSED','reason':exc.code}),file=sys.stderr); return 2
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,zipfile.BadZipFile) as exc:
        print(rt.canonical({'status':'STOP','reason':type(exc).__name__}),file=sys.stderr); return 2


if __name__=='__main__': raise SystemExit(main())

"""Exercise real independently launched services, not the supervised harness."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

import demo
import p3_runtime as rt

HERE = Path(__file__).resolve().parents[1]
PROFILE = "pallet-json-v1"


def write_private(path, value):
    with path.open("x", encoding="utf-8") as f:
        path.chmod(0o600)
        f.write(rt.canonical(value) + "\n")
    return path


def ports(count):
    sockets = []
    try:
        for _ in range(count):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sockets.append(sock)
            sock.bind(("127.0.0.1", 0))
        return [s.getsockname()[1] for s in sockets]
    finally:
        for sock in sockets:
            sock.close()


class Nodes:
    def __init__(self, root):
        self.root = root
        self.roles = ("source", "target", "coordinator")
        self.ports = dict(zip(self.roles, ports(3)))
        self.configs = {role: {"role": role, "instance_id": secrets.token_hex(32),
                              "token": secrets.token_hex(32), "admin_token": secrets.token_hex(32)}
                        for role in self.roles}
        self.folders, self.active, self.history = {}, {}, []
        for role in self.roles:
            folder = root / role
            folder.mkdir(mode=0o700)
            self.folders[role] = folder
        for role in ("source", "target"):
            self.configs[role]["model"] = demo.model(role, 2)
        self.configs["coordinator"]["peers"] = {role: self.endpoint(role) for role in ("source", "target")}

    def endpoint(self, role, admin=False):
        cfg = self.configs[role]
        e = {"host": "127.0.0.1", "port": self.ports[role], "role": role,
             "model_id": "coordinator" if role == "coordinator" else cfg["model"]["model"],
             "token": cfg["token"], "instance_id": cfg["instance_id"]}
        if admin:
            e["admin_token"] = cfg["admin_token"]
        return e

    def command(self, role, config=None, port=None):
        path = write_private(self.root / ("cfg-" + secrets.token_hex(8) + ".json"),
                             self.configs[role] if config is None else config)
        return [sys.executable, "-B", "-E", "-s", "-S", str(HERE / "p3_node.py"), "serve",
                "--directory", str(self.folders[role]), "--config", str(path),
                "--port", str(self.ports[role] if port is None else port)]

    def start(self, role):
        prefix = self.root / (role + "-" + str(len(self.history)))
        out, err = prefix.with_suffix(".out"), prefix.with_suffix(".err")
        with out.open("xb") as stdout, err.open("xb") as stderr:
            p = subprocess.Popen(self.command(role), stdin=subprocess.DEVNULL, stdout=stdout,
                                 stderr=stderr, cwd=self.root)
        self.history.append(p)
        self.active[role] = p
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if p.poll() is not None:
                raise AssertionError("Node exited: " + role + " " + err.read_text())
            raw = out.read_bytes()
            if raw.endswith(b"\n"):
                ready = json.loads(raw)
                assert ready["ready"] and ready["pid"] == p.pid
                assert ready["instance_id"] == self.configs[role]["instance_id"]
                assert ready["port"] == self.ports[role] and ready["host"] == "127.0.0.1"
                health = self.call(role, "health", {})
                assert health["pid"] == p.pid and health["instance_id"] == ready["instance_id"]
                return p.pid
            time.sleep(.025)
        raise AssertionError("Node startup timeout: " + role)

    def start_all(self):
        return {r: self.start(r) for r in self.roles}

    def stop(self, role):
        p = self.active.pop(role)
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=12)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=5)
                raise AssertionError("Node did not stop gracefully")
        assert p.returncode == 0, (role, p.returncode)

    def close(self):
        for p in self.history:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=5)

    def call(self, role, op, args=None, admin=False):
        return rt.rpc(self.endpoint(role, admin), op, args or {}, admin=admin,
                      timeout=40.0 if role == "coordinator" else 8.0)

    def start_refused(self, role, reason, **kw):
        cp = subprocess.run(self.command(role, **kw), stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=15, cwd=self.root)
        assert cp.returncode == 2, (cp.returncode, cp.stdout, cp.stderr)
        assert json.loads(cp.stderr) == {"status": "REFUSED", "reason": reason}, cp.stderr
        assert not cp.stdout

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def independent_replay(root):
    """Standalone processes with closed stdin, transfer, two restarts, same receipt."""
    with Nodes(root) as nodes:
        pids = nodes.start_all()
        plan = nodes.call("coordinator", "plan", {"profile": PROFILE, "demand": 4})
        params = {"txn_id": "INDEPENDENT", "plan": plan}
        first = nodes.call("coordinator", "transfer", params)
        assert first["status"] == "DONE" and first["q"] == 4
        nodes.stop("target")
        nodes.stop("coordinator")
        second_target = nodes.start("target")
        second_coordinator = nodes.start("coordinator")
        replay = nodes.call("coordinator", "transfer", params)
        assert replay == first
        src = nodes.call("source", "state")["counts"]
        dst = nodes.call("target", "state")["counts"]
        assert src == {"AVAILABLE": 2, "EXPORTED": 4} and dst == {"AVAILABLE": 4}, (src, dst)
        assert len(set(pids.values())) == 3 and pids["target"] != second_target
        assert pids["coordinator"] != second_coordinator and nodes.active["source"].pid == pids["source"]
        return {"standalone_processes": 3, "stdin_closed": True, "source_restarted": False,
                "target_restarted": True, "coordinator_restarted": True,
                "delivery": first["q"], "identical_receipt": replay == first,
                "source_counts": src, "target_counts": dst}


class IndependentNodeTests(unittest.TestCase):
    def nodes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return self.enterContext(Nodes(Path(tmp.name)))

    def test_independent_lifecycle_and_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(independent_replay(Path(folder))["identical_receipt"])

    def test_wrong_instance_rejected_before_operation(self):
        nodes = self.nodes()
        nodes.start("source")
        peer = nodes.endpoint("source")
        for wrong in (dict(peer, instance_id=secrets.token_hex(32)),
                      {k: v for k, v in peer.items() if k != "instance_id"}):
            with self.assertRaises(rt.Refusal) as exc:
                rt.rpc(wrong, "abort", {"txn_id": "NOT_ISSUED"})
            self.assertEqual(exc.exception.code, "INSTANCE_ID_MISMATCH")
        with closing(sqlite3.connect((nodes.folders["source"] / "model.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM abort_fences").fetchone()[0], 0)
        self.assertEqual(nodes.call("source", "abort", {"txn_id": "NOT_ISSUED"}),
                         {"txn_id": "NOT_ISSUED", "status": "ABORTED"})
        # The credential-bearing endpoint file is consumed by the standalone client.
        ep = write_private(nodes.root / "client.json", peer)
        cp = subprocess.run([sys.executable, "-B", str(HERE / "p3_node.py"), "call",
                             "--endpoint", str(ep), "--op", "health"], capture_output=True, timeout=15)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertEqual(json.loads(cp.stdout)["instance_id"], peer["instance_id"])
        self.assertNotIn(peer["token"].encode(), cp.stdout + cp.stderr)

    def test_single_writer_and_durable_model_identity(self):
        nodes = self.nodes()
        nodes.start("source")
        nodes.start_refused("source", "NODE_STORE_IN_USE", port=ports(1)[0])
        nodes.stop("source")
        new = dict(nodes.configs["source"], instance_id=secrets.token_hex(32))
        nodes.start_refused("source", "NODE_BINDING_MISMATCH", config=new)
        # The port and credentials may change; the durable instance may not.
        nodes.ports["source"] = ports(1)[0]
        nodes.configs["source"]["token"] = secrets.token_hex(32)
        nodes.start("source")
        self.assertEqual(nodes.call("source", "state")["counts"], {"AVAILABLE": 6})

    def test_coordinator_cannot_rebind_durable_peer(self):
        nodes = self.nodes()
        nodes.start("coordinator")
        nodes.stop("coordinator")
        changed = deepcopy(nodes.configs["coordinator"])
        changed["peers"]["target"]["instance_id"] = secrets.token_hex(32)
        nodes.start_refused("coordinator", "NODE_BINDING_MISMATCH", config=changed)
        nodes.configs["coordinator"]["peers"]["target"]["port"] = ports(1)[0]
        nodes.start("coordinator")
        self.assertEqual(nodes.call("coordinator", "state"), {"transactions": []})

    def test_old_or_missing_database_is_not_silently_initialized(self):
        nodes = self.nodes()
        db = nodes.folders["source"] / "model.sqlite3"
        db.write_bytes(b"old-store")
        db.chmod(0o600)
        nodes.start_refused("source", "UNBOUND_EXISTING_DATABASE")
        self.assertEqual(db.read_bytes(), b"old-store")
        db.unlink()
        nodes.start("source")
        nodes.stop("source")
        db.unlink()
        nodes.start_refused("source", "BOUND_DATABASE_MISSING")
        self.assertFalse(db.exists())

    def test_shared_credential_file_refused(self):
        nodes = self.nodes()
        command = nodes.command("source")
        path = Path(command[command.index("--config") + 1])
        path.chmod(0o644)
        cp = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
        self.assertEqual(cp.returncode, 2)
        self.assertEqual(json.loads(cp.stderr), {"status": "REFUSED", "reason": "PRIVATE_FILE_REQUIRED"})
        self.assertFalse((nodes.folders["source"] / "model.sqlite3").exists())

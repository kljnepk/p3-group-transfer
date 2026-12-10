"""Independent, owner-local P3 service and client for loopback or SSH tunnels."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import errno
import fcntl
import os
from pathlib import Path
import stat
import sys

import p3_runtime as rt
from p3_service import create_store

BINDING = "node-binding.json"
LOCK = ".p3-node.lock"
ROLES = {"source", "target", "coordinator"}


def private_file(st):
    return stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and st.st_mode & 0o077 == 0


def private_json(path):
    """Never pass credentials on the command line or accept a shared key file."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        rt.require(private_file(st) and st.st_nlink == 1, "PRIVATE_FILE_REQUIRED")
        rt.require(st.st_size <= rt.MAX_MESSAGE, "CONFIG_TOO_LARGE")
        data = f.read(rt.MAX_MESSAGE + 1)
        last = os.fstat(f.fileno())
        rt.require(len(data) == st.st_size and
                   (last.st_size, last.st_mtime_ns) == (st.st_size, st.st_mtime_ns), "CONFIG_CHANGED")
    return rt.strict_loads(data)


def token(value):
    rt.require(type(value) is str and len(value) == 64 and
               all(c in "0123456789abcdef" for c in value), "INVALID_TOKEN")
    return value


def endpoint(value, *, admin_allowed=False):
    rt.fields(value, {"host", "port", "role", "model_id", "token", "instance_id"},
              {"admin_token"} if admin_allowed else set())
    rt.require(value["host"] == "127.0.0.1", "NON_LOOPBACK_FORBIDDEN")
    rt.integer(value["port"], 1, 65535)
    rt.require(value["role"] in ROLES, "INVALID_ROLE")
    rt.ident(value["model_id"])
    if value["role"] == "coordinator":
        rt.require(value["model_id"] == "coordinator", "MODEL_IDENTITY_MISMATCH")
    rt.node_id(value["instance_id"])
    token(value["token"])
    if "admin_token" in value:
        rt.require(token(value["admin_token"]) != value["token"], "TOKEN_ROLES_MUST_DIFFER")
    return value


def binding_for(config):
    rt.fields(config, {"role", "token", "admin_token", "instance_id"}, {"model", "peers"})
    role = config["role"]
    rt.require(type(role) is str and role in ROLES, "INVALID_ROLE")
    rt.require(token(config["token"]) != token(config["admin_token"]), "TOKEN_ROLES_MUST_DIFFER")
    instance = rt.node_id(config["instance_id"])
    binding = {"schema": "P3_NODE_BINDING_1", "role": role, "instance_id": instance}
    if role == "coordinator":
        rt.require("model" not in config and "peers" in config, "INVALID_PEERS")
        peers = rt.fields(config["peers"], {"source", "target"})
        ids = {instance}
        bound = {}
        for name in ("source", "target"):
            peer = endpoint(peers[name])
            rt.require(peer["role"] == name and peer["instance_id"] not in ids, "PEER_IDENTITY_MISMATCH")
            ids.add(peer["instance_id"])
            bound[name] = {"model_id": peer["model_id"], "instance_id": peer["instance_id"]}
        binding.update(model_id="coordinator", peers=bound)
    else:
        rt.require("peers" not in config and "model" in config, "INVALID_MODEL_CONFIG")
        model = rt.fields(config["model"], {"model", "role", "elements", "items"}, {"topology"})
        rt.require(model["role"] == role, "MODEL_ROLE_MISMATCH")
        binding["model_id"] = rt.ident(model["model"])
    return binding


@contextmanager
def exclusive_store(folder):
    st = folder.lstat()
    rt.require(stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and st.st_mode & 0o077 == 0,
               "PRIVATE_STORE_REQUIRED")
    fd = os.open(folder / LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        st = os.fstat(fd)
        rt.require(private_file(st) and st.st_nlink == 1, "PRIVATE_LOCK_REQUIRED")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN}:
                raise rt.Refusal("NODE_STORE_IN_USE") from exc
            raise
        yield
    finally:
        os.close(fd)


def exists(path):
    return os.path.lexists(path)


def check_store(folder, binding):
    """Do not silently rebind or initialize over an old or incomplete store."""
    path = folder / BINDING
    database = "coordinator.sqlite3" if binding["role"] == "coordinator" else "model.sqlite3"
    present = [p for p in folder.iterdir() if p.name.startswith(("model.sqlite3", "coordinator.sqlite3"))]
    for p in present:
        rt.require(p.name in {database, database + "-wal", database + "-shm", database + "-journal"}
                   and private_file(p.lstat()) and p.lstat().st_nlink == 1, "UNEXPECTED_DATABASE")
    if exists(path):
        rt.require(private_json(path) == binding, "NODE_BINDING_MISMATCH")
        rt.require(exists(folder / database), "BOUND_DATABASE_MISSING")
        return True
    rt.require(not present, "UNBOUND_EXISTING_DATABASE")
    return False


def write_binding(folder, binding):
    with (folder / BINDING).open("xb") as f:
        f.write((rt.canonical(binding) + "\n").encode("ascii"))
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def serve_node(folder, config, port):
    rt.integer(port, 1, 65535)
    binding = binding_for(config)
    with exclusive_store(folder):
        bound = check_store(folder, binding)
        def factory(directory, cfg):
            store = create_store(directory, cfg)
            try:
                if not bound:
                    write_binding(directory, binding)
            except BaseException:
                store.close()
                raise
            return store
        legacy_config = {k: v for k, v in config.items() if k != "instance_id"}
        rt.serve(folder, legacy_config, factory, listen_port=port, supervised=False,
                 lifetime=None, instance_id=binding["instance_id"])


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="Run a persistent loopback node")
    serve.add_argument("--directory", type=Path, required=True)
    serve.add_argument("--config", type=Path, required=True)
    serve.add_argument("--port", type=int, required=True)
    call = commands.add_parser("call", help="Call a node using a private endpoint file")
    call.add_argument("--endpoint", type=Path, required=True)
    call.add_argument("--op", required=True)
    call.add_argument("--params", type=Path)
    call.add_argument("--admin", action="store_true")
    args = parser.parse_args()
    rt.install_loopback_guard()
    try:
        if args.command == "serve":
            serve_node(args.directory, private_json(args.config), args.port)
        else:
            peer = endpoint(private_json(args.endpoint), admin_allowed=True)
            rt.require(not args.admin or "admin_token" in peer, "ADMIN_TOKEN_REQUIRED")
            params = private_json(args.params) if args.params else {}
            result = rt.rpc(peer, args.op, params, admin=args.admin,
                            timeout=40.0 if peer["role"] == "coordinator" else 8.0)
            print(rt.canonical(result), flush=True)
    except rt.Refusal as exc:
        print(rt.canonical({"status": "REFUSED", "reason": exc.code}), file=sys.stderr, flush=True)
        return 2
    except (OSError, ValueError, TypeError, KeyError) as exc:
        # Do not echo configuration data, credentials or sensitive paths.
        print(rt.canonical({"status": "STOP", "reason": type(exc).__name__}), file=sys.stderr, flush=True)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

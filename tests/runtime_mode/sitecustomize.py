"""Permite que os módulos Ansible peçam dono root sem privilégio real.

Carregado apenas pelo interpretador dos módulos durante os testes. Quando o
processo não é root, as trocas de dono para root/root são registradas em
MOCK_EVENTS e ignoradas; qualquer outro dono segue para a chamada original.
"""
import fcntl
import json
import os
import time

if os.geteuid() != 0 and os.environ.get("MOCK_EVENTS"):
    def _wrap(original, label):
        def replacement(target, uid, gid, *args, **kwargs):
            if uid in (0, -1) and gid in (0, -1):
                path = target if isinstance(target, (str, bytes)) else f"fd:{target}"
                if isinstance(path, bytes):
                    path = path.decode()
                with open(os.environ["MOCK_EVENTS"], "a") as stream:
                    fcntl.flock(stream, fcntl.LOCK_EX)
                    stream.write(json.dumps({
                        "t": time.time_ns(), "tool": "chown", "project": None,
                        "args": [label, path, uid, gid],
                    }) + "\n")
                return None
            return original(target, uid, gid, *args, **kwargs)
        return replacement

    os.chown = _wrap(os.chown, "chown")
    os.lchown = _wrap(os.lchown, "lchown")
    os.fchown = _wrap(os.fchown, "fchown")

#!/usr/bin/env python3
"""Dublê dos comandos externos usados pela role runtime_mode.

Um único arquivo é copiado com o nome de cada ferramenta (docker, systemctl,
pgrep, ss, iptables, ip6tables, k3s, k3s-killall.sh e o núcleo TLS). O nome
do executável decide o comportamento. Todo comando é registrado em
MOCK_EVENTS (JSON Lines) e o estado simulado da VPS fica em MOCK_STATE.

Comandos fora do contrato conhecido terminam com código 97, para que uma
mudança na role que introduza uma operação nova não passe despercebida.
"""
import fcntl
import json
import os
import socket
import sys
import time
from pathlib import Path

UNEXPECTED = 97

STATE_PATH = Path(os.environ["MOCK_STATE"])
EVENTS_PATH = Path(os.environ["MOCK_EVENTS"])
TOOL = Path(sys.argv[0]).name
ARGS = sys.argv[1:]


def load_state():
    return json.loads(STATE_PATH.read_text())


def save_state(state):
    temporary = STATE_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2, sort_keys=True))
    temporary.replace(STATE_PATH)


def record(project=None):
    line = json.dumps({
        "t": time.time_ns(),
        "tool": TOOL,
        "project": project,
        "args": ARGS,
    })
    with EVENTS_PATH.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.write(line + "\n")


def finish(code=0, out="", err=""):
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    raise SystemExit(code)


def unexpected():
    finish(UNEXPECTED, err=f"comando não previsto pelo dublê: {TOOL} {ARGS}")


def crash_data_service(state, trigger):
    """Derruba um serviço de dados sem comando da role, simulando uma falha externa."""
    crash = state.get("data_crash")
    if crash and crash["after"] == trigger:
        state["data_services"][crash["container"]]["running"] = False


def api_port_open():
    try:
        with socket.create_connection(("127.0.0.1", 6443), timeout=1):
            return True
    except OSError:
        return False


def project_from_cwd(state):
    return state["project_by_directory"].get(os.getcwd())


def container(project, service):
    return f"{project}-{service}"


def compose(state, project, args):
    """Trata `docker compose [--ansi never] -f ... <subcomando> ...`."""
    rest = list(args)
    if rest[:2] == ["--ansi", "never"]:
        rest = rest[2:]
    while rest[:1] == ["-f"]:
        rest = rest[2:]
    if not rest:
        unexpected()
    sub, rest = rest[0], rest[1:]
    known = state["compose_services"][project]
    running = state["running"]

    if sub == "config":
        if rest == ["--services"]:
            finish(out="\n".join(known))
        if rest == ["--format", "json"]:
            services = {
                name: {"restart": state["restart_config"].get(container(project, name),
                                                              "unless-stopped")}
                for name in known
            }
            finish(out=json.dumps({"name": project, "services": services}))
        if rest[:1] == ["--images"]:
            finish(out="\n".join(f"apae-test/{project}-{name}:fixo" for name in rest[1:]))
        unexpected()

    if sub == "ps":
        if rest[:2] == ["--all", "--quiet"]:
            finish(out="\n".join(f"{container(project, name)}-id" for name in rest[2:]))
        if rest[:3] == ["--status", "running", "--quiet"]:
            finish(out="\n".join(f"{container(project, name)}-id" for name in rest[3:]
                                 if running.get(container(project, name))))
        unexpected()

    if sub == "stop":
        if rest[:2] != ["--timeout", "30"] or not rest[2:]:
            unexpected()
        for name in rest[2:]:
            running[container(project, name)] = False
        save_state(state)
        finish(err="\n".join(f" Container {container(project, name)} Stopped" for name in rest[2:]))

    if sub == "up":
        options = ["--no-deps", "--no-build", "--pull", "never", "--wait", "--wait-timeout"]
        services = rest[len(options) + 1:]
        if rest[:len(options)] != options or not services:
            unexpected()
        block = state.get("block_up")
        if block and block["project"] == project:
            Path(block["blocked_marker"]).touch()
            deadline = time.monotonic() + 120
            while not Path(block["release_marker"]).exists():
                if time.monotonic() > deadline:
                    finish(1, err="liberação do teste de concorrência não recebida")
                time.sleep(0.1)
        if project in state["fail_up"]:
            finish(1, err=f" Container {container(project, services[0])} Error\n"
                          "dependency failed to start: container is unhealthy")
        for name in services:
            running[container(project, name)] = True
        crash_data_service(state, f"up:{project}")
        save_state(state)
        finish(err="\n".join(f" Container {container(project, name)} Started" for name in services))

    unexpected()


def docker(state):
    if ARGS == ["version", "--format", "{{.Server.Version}}"]:
        finish(out="27.0.0-test")
    if ARGS == ["compose", "version"]:
        finish(out="Docker Compose version v2.30.0-test")
    if ARGS[:1] == ["compose"]:
        project = project_from_cwd(state)
        if project is None:
            unexpected()
        compose(state, project, ARGS[1:])

    if ARGS[:2] == ["image", "inspect"]:
        image = ARGS[-1]
        if image in state["missing_images"]:
            finish(1, err=f"Error: No such image: {image}")
        finish(out="sha256:test")

    if ARGS[:1] == ["inspect"] and ARGS[1:3] == ["--format", "{{.HostConfig.RestartPolicy.Name}}"]:
        finish(out="\n".join(state["restart_effective"].get(ident.removesuffix("-id"), "unless-stopped")
                             for ident in ARGS[3:]))

    if ARGS[:1] == ["inspect"] and len(ARGS) == 4:
        name = ARGS[3]
        service = state["data_services"].get(name)
        if service is None:
            finish(1, err=f"Error: No such object: {name}")
        mounts = [{"Type": "volume", "Name": service["volume"],
                   "Destination": service["destination"]}]
        finish(out=json.dumps({"running": service["running"], "mounts": mounts}))

    if ARGS == ["ps", "--format", "{{.Names}}"]:
        names = [name for name, service in state["data_services"].items() if service["running"]]
        names += [name for name, active in state["running"].items() if active]
        names += state["legacy_running"]
        finish(out="\n".join(names))

    if ARGS[:2] == ["ps", "--filter"] and ARGS[3:] == ["--format", "{{.Names}}"]:
        port = ARGS[2].removeprefix("publish=").removesuffix("/tcp")
        owners = list(state["publishers"].get(port, []))
        proxy = state["proxy_container"]
        if state["running"].get(state["proxy_key"]) and int(port) in state["proxy_ports"]:
            owners.append(proxy)
        finish(out="\n".join(owners))

    if ARGS[:2] == ["exec", state["proxy_container"]] and ARGS[2:] == ["nginx", "-t"]:
        if state.get("fail_nginx_test"):
            finish(1, err="nginx: configuration file test failed")
        finish(err="nginx: configuration file /etc/nginx/nginx.conf test is successful")
    if ARGS[:2] == ["exec", state["proxy_container"]] and ARGS[2:] == ["nginx", "-s", "reload"]:
        finish()

    unexpected()


def unit_name(value):
    return value.strip("'").removesuffix(".service")


def systemctl(state):
    units = state["units"]
    if ARGS[:3] == ["show", "--property=LoadState", "--value"]:
        finish(out="loaded" if unit_name(ARGS[3]) in units else "not-found")
    if ARGS[:3] == ["show", "--property=ActiveState", "--value"]:
        unit = units.get(unit_name(ARGS[3]))
        finish(out=unit["active"] if unit else "inactive")
    if len(ARGS) == 2 and ARGS[0] == "show":
        unit = units.get(unit_name(ARGS[1]))
        if unit is None:
            finish(out="LoadState=not-found\nActiveState=inactive")
        sub = "running" if unit["active"] == "active" else "dead"
        finish(out=f"Id={unit_name(ARGS[1])}.service\nLoadState=loaded\n"
                   f"ActiveState={unit['active']}\nSubState={sub}\n"
                   f"UnitFileState={unit['enabled']}")
    if ARGS[:1] == ["is-enabled"]:
        unit = units.get(unit_name(ARGS[1]))
        if unit is None:
            finish(1)
        finish(0 if unit["enabled"] == "enabled" else 1, out=unit["enabled"])
    if len(ARGS) == 2 and ARGS[0] in ("start", "stop", "enable", "disable"):
        name = unit_name(ARGS[1])
        unit = units.get(name)
        if unit is None:
            unexpected()
        if f"{ARGS[0]}:{name}" in state["fail_systemctl"]:
            finish(1, err=f"Job for {name}.service failed.")
        if ARGS[0] == "start":
            unit["active"] = "active"
            if name == state["k3s_service"]:
                state["k3s_shims"] = True
                state["k3s_socket"] = True
            crash_data_service(state, f"start:{name}")
        elif ARGS[0] == "stop":
            unit["active"] = "inactive"
        else:
            unit["enabled"] = "enabled" if ARGS[0] == "enable" else "disabled"
        save_state(state)
        finish()
    unexpected()


def k3s(state):
    if ARGS == ["kubectl", "get", "--raw=/readyz", "--request-timeout=10s"]:
        # A API só responde se a porta local estiver aberta (ver K3sApi no teste).
        if not api_port_open():
            finish(1, err="The connection to the server 127.0.0.1:6443 was refused")
        finish(out="ok")
    if ARGS[:4] == ["kubectl", "wait", "--for=condition=Ready", "nodes"]:
        finish(out="node/apae-test condition met")
    if ARGS[:1] == ["kubectl"] and ARGS[1] == "--namespace" and ARGS[3:5] == ["rollout", "status"]:
        resource = f"{ARGS[2]}/{ARGS[5]}"
        if resource in state["fail_rollout"]:
            finish(1, err=f'error: timed out waiting for the condition on {ARGS[5]}')
        finish(out=f'{ARGS[5]} successfully rolled out')
    unexpected()


def main():
    state = load_state()
    project = project_from_cwd(state) if TOOL == "docker" else None
    record(project)

    if TOOL == "docker":
        docker(state)
    if TOOL == "systemctl":
        systemctl(state)
    if TOOL == "pgrep":
        finish(0 if state["k3s_shims"] else 1, out="4242" if state["k3s_shims"] else "")
    if TOOL == "ss":
        if ARGS == ["-H", "-l", "-x"]:
            finish(out="u_str LISTEN 0 4096 /run/k3s/containerd/containerd.sock 1 * 0"
                   if state["k3s_socket"] else "")
        unexpected()
    if TOOL in ("iptables", "ip6tables"):
        if ARGS[:2] == ["-C", "INPUT"]:
            finish(1 if state.get("missing_firewall_rule") else 0)
        unexpected()
    if TOOL == "k3s-killall.sh":
        if ARGS:
            unexpected()
        state["k3s_shims"] = False
        state["k3s_socket"] = False
        save_state(state)
        finish()
    if TOOL == "k3s":
        k3s(state)
    if TOOL == "renew-compose-tls":
        if ARGS == ["--renew"]:
            finish(out="TLS_UNCHANGED: certificado ainda válido")
        unexpected()
    unexpected()


if __name__ == "__main__":
    main()

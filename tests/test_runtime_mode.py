"""Testes de comportamento da alternância Compose/k3s (issue #163).

Executa os playbooks reais `activate-compose.yml` e `activate-cluster.yml`,
com a role `runtime_mode` e o inventário de produção, contra `localhost`
(conexão local, sem SSH e sem sudo). O que é simulado:

- docker, systemctl, pgrep, ss, iptables/ip6tables, k3s, k3s-killall.sh e o
  núcleo de renovação TLS são substituídos por `tests/runtime_mode/driver.py`,
  que registra cada chamada e mantém um estado fictício da VPS;
- os caminhos do host (projetos Compose, binários, certificado, registro do
  modo e trava) apontam para diretórios temporários;
- as verificações HTTPS consultam um servidor HTTP local;
- a troca de dono para root no registro do modo é registrada e ignorada
  (`tests/runtime_mode/sitecustomize.py`), pois o teste não roda como root.

O que é real: a sequência de tarefas, condições, laços, `block/rescue/always`,
a trava por `mkdir` em `/run/lock/apae-test-*`, `wait_for` nas portas
locais, `openssl`, a coleta de memória e disco e a escrita do arquivo de modo.

Requer `ansible-playbook` (versão de `ansible/requirements.txt`). Sem ele, a
suíte é pulada, exceto se RUNTIME_MODE_TESTS_REQUIRED=1 (usado no CI).
"""
import fcntl
import grp
import json
import os
import pwd
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ANSIBLE_DIR = ROOT / "ansible"
INVENTORY_VARS = ANSIBLE_DIR / "inventories/production/group_vars"
SUPPORT = Path(__file__).resolve().parent / "runtime_mode"
LOCK_PARENT = Path("/run/lock")
API_PORT = 6443  
DATA_NAMES = {"postgres", "minio", "minio-shared", "apae-postgres", "apae-minio-shared"}
MUTATING_COMPOSE = {"up", "stop", "start", "restart", "down", "rm", "kill",
                    "create", "pause", "run", "pull", "build"}
TOOLS = ("docker", "systemctl", "pgrep", "ss", "iptables", "ip6tables")
LOCK_FAILURE = "Não foi possível adquirir o bloqueio"
PARTIAL_STATE = "Pode haver alterações parciais; não foi executada reversão automática"
LOG_DIR = os.environ.get("RUNTIME_MODE_TEST_LOG_DIR")


def find_ansible_playbook():
    candidate = Path(sys.executable).with_name("ansible-playbook")
    if candidate.exists():
        return str(candidate)
    return shutil.which("ansible-playbook")


ANSIBLE_PLAYBOOK = find_ansible_playbook()
REQUIRED = os.environ.get("RUNTIME_MODE_TESTS_REQUIRED") == "1"


def skip_reason():
    if not REQUIRED and os.environ.get("RUNTIME_MODE_TESTS_SKIP") == "1":
        return "suíte de alternância executada no workflow dedicado"
    if ANSIBLE_PLAYBOOK is None:
        return "ansible-playbook não encontrado"
    if not os.access(LOCK_PARENT, os.W_OK):
        return f"{LOCK_PARENT} não permite criar a trava de teste"
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", API_PORT))
        except OSError:
            return f"porta {API_PORT} ocupada nesta máquina"
    return None


SKIP_REASON = skip_reason()


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def listen(port):
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen()
    return server


class K3sApi:
    """Abre a porta da API local somente enquanto o K3s simulado estiver ativo.

    Acompanha o estado mantido pelo dublê, como o kube-apiserver faria após
    `systemctl start k3s`. Com `api_port_stays_closed`, o K3s fica ativo, mas
    a API nunca abre a porta.
    """

    def __init__(self, state_path, unit):
        self.state_path = state_path
        self.unit = unit
        self.listener = None
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def should_listen(self):
        try:
            state = json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return self.listener is not None
        return (state["units"][self.unit]["active"] == "active"
                and not state.get("api_port_stays_closed"))

    def run(self):
        while not self.stopping.wait(0.05):
            wanted = self.should_listen()
            if wanted and self.listener is None:
                self.listener = listen(API_PORT)
            elif not wanted and self.listener is not None:
                self.listener.close()
                self.listener = None

    def close(self):
        self.stopping.set()
        self.thread.join()
        if self.listener is not None:
            self.listener.close()


class HttpChecks:
    """Servidor local que responde às verificações HTTPS do inventário."""

    def __init__(self, events_path):
        self.status = {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self): 
                name = self.path.strip("/")
                with open(outer.events_path, "a") as stream:
                    fcntl.flock(stream, fcntl.LOCK_EX)
                    stream.write(json.dumps({"t": time.time_ns(), "tool": "http",
                                             "project": None, "args": [name]}) + "\n")
                code = outer.status.get(name, 200)
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.events_path = events_path
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@unittest.skipIf(SKIP_REASON and not REQUIRED, SKIP_REASON or "")
class RuntimeModeBehaviourTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        if SKIP_REASON:
            raise RuntimeError(f"RUNTIME_MODE_TESTS_REQUIRED=1, mas {SKIP_REASON}")
        cls.inventory = yaml.safe_load((INVENTORY_VARS / "production.yml").read_text())
        cls.projects = [project["name"] for project in cls.inventory["runtime_mode_compose_projects"]]
        cls.data_services = {item["container"]: item for item in cls.inventory["runtime_mode_data_services"]}
        cls.workloads = [f"{item['namespace']}/{item['resource']}"
                         for item in cls.inventory["runtime_mode_cluster_workloads"]]
        cls.fixtures = tempfile.TemporaryDirectory()
        cls.certificate = Path(cls.fixtures.name) / "fullchain.pem"
        subprocess.run([
            "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-nodes", "-days", "7", "-subj", "/CN=127.0.0.1",
            "-out", str(cls.certificate), "-keyout", str(cls.certificate.with_suffix(".key")),
        ], check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.fixtures.cleanup()

    # ------------------------------------------------------------------
    # Ambiente descartável
    # ------------------------------------------------------------------
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="runtime-mode-")
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)
        self.lock = LOCK_PARENT / f"apae-test-{uuid.uuid4().hex[:12]}"
        self.addCleanup(self.remove_lock)
        self.events_path = self.tmp / "events.jsonl"
        self.events_path.touch()
        self.state_path = self.tmp / "state.json"
        self.mode_file = self.tmp / "var/lib/apae/runtime-mode"
        self.http = HttpChecks(self.events_path)
        self.addCleanup(self.http.close)
        self.listeners = []
        self.addCleanup(self.close_listeners)
        self.compose_ports = [free_port() for _ in range(3)]
        self.cluster_ports = self.compose_ports[:2]

        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        driver = (SUPPORT / "driver.py").read_text()
        for tool in TOOLS:
            self.install(bin_dir / tool, driver)
        k3s_binary = self.install(self.tmp / "usr/local/bin/k3s", driver)
        k3s_stop = self.install(self.tmp / "usr/local/bin/k3s-killall.sh", driver)
        tls_core = self.install(self.tmp / "usr/local/libexec/apae/renew-compose-tls", driver)

        interpreter = self.tmp / "python"
        interpreter.write_text(
            "#!/bin/sh\n"
            f"PYTHONPATH={SUPPORT}${{PYTHONPATH:+:$PYTHONPATH}} exec {sys.executable} \"$@\"\n")
        interpreter.chmod(0o755)

        projects = []
        project_by_directory = {}
        compose_services = {}
        for project in self.inventory["runtime_mode_compose_projects"]:
            directory = self.tmp / "opt/apae" / project["name"]
            directory.mkdir(parents=True)
            for name in project["files"]:
                (directory / name).write_text("services: {}\n")
            projects.append({**project, "directory": str(directory)})
            project_by_directory[str(directory)] = project["name"]
            compose_services[project["name"]] = project["services"] + ["postgres", "minio-shared", "migrate"]

        inventory_dir = self.tmp / "inventory"
        (inventory_dir / "group_vars").mkdir(parents=True)
        (inventory_dir / "host_vars").mkdir()
        for source in INVENTORY_VARS.glob("*.yml"):
            shutil.copyfile(source, inventory_dir / "group_vars" / source.name)
        (inventory_dir / "hosts.yml").write_text(yaml.safe_dump({"all": {"children": {
            "production": {"hosts": {"apae-test": None}}}}}))
        self.host_vars = {
            "ansible_connection": "local",
            "ansible_host": "127.0.0.1",
            "ansible_become": False,
            "ansible_python_interpreter": str(interpreter),
            "runtime_mode_lock_directory": str(self.lock),
            "runtime_mode_state_file": str(self.mode_file),
            "runtime_mode_minimum_total_memory_mb": 1,
            "runtime_mode_minimum_free_disk_mb": 1,
            "runtime_mode_compose_projects": projects,
            "runtime_mode_compose_public_ports": self.compose_ports,
            "runtime_mode_cluster_public_ports": self.cluster_ports,
            "runtime_mode_compose_http_checks": [
                {"name": check["name"],
                 "url": f"http://127.0.0.1:{self.http.port}/check-{index}",
                 "expected_status": check["expected_status"]}
                for index, check in enumerate(self.inventory["runtime_mode_compose_http_checks"])
            ],
            "runtime_mode_compose_tls_certificate": str(self.certificate),
            "runtime_mode_tls_core_script": str(tls_core),
            "runtime_mode_k3s_binary": str(k3s_binary),
            "runtime_mode_k3s_stop_script": str(k3s_stop),
        }
        self.http_names = [f"check-{index}" for index in
                           range(len(self.inventory["runtime_mode_compose_http_checks"]))]
        self.inventory_dir = inventory_dir
        self.write_host_vars()

        proxy = self.inventory["runtime_mode_compose_projects"][-1]
        self.state = {
            "project_by_directory": project_by_directory,
            "compose_services": compose_services,
            "running": {f"{project['name']}-{service}": False
                        for project in self.inventory["runtime_mode_compose_projects"]
                        for service in project["services"]},
            "data_services": {name: {"running": True, "volume": item["volume"],
                                     "destination": item["destination"]}
                              for name, item in self.data_services.items()},
            "legacy_running": [],
            "restart_config": {},
            "restart_effective": {},
            "missing_images": [],
            "publishers": {},
            "proxy_container": self.inventory["runtime_mode_compose_proxy_container"],
            "proxy_key": f"{proxy['name']}-{proxy['services'][0]}",
            "proxy_ports": self.compose_ports,
            "units": {
                self.inventory["runtime_mode_k3s_service"]: {"active": "active", "enabled": "enabled"},
                self.inventory["runtime_mode_k3s_firewall_service"]: {"active": "active",
                                                                      "enabled": "enabled"},
            },
            "k3s_service": self.inventory["runtime_mode_k3s_service"],
            "k3s_shims": True,
            "k3s_socket": True,
            "fail_up": [],
            "fail_systemctl": [],
            "fail_rollout": [],
        }
        self.bin_dir = bin_dir
        self.api = K3sApi(self.state_path, self.state["k3s_service"])
        self.addCleanup(self.api.close)

    def install(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        path.chmod(0o755)
        return path

    def write_host_vars(self):
        (self.inventory_dir / "host_vars/apae-test.yml").write_text(yaml.safe_dump(self.host_vars))

    def remove_lock(self):
        try:
            self.lock.rmdir()
        except FileNotFoundError:
            pass

    def close_listeners(self):
        for listener in self.listeners:
            listener.close()

    def start_listener(self, port):
        self.listeners.append(listen(port))

    # ------------------------------------------------------------------
    # Cenários iniciais
    # ------------------------------------------------------------------
    def given_cluster_mode(self):
        """VPS em modo cluster: K3s ativo e aplicações Compose paradas."""
        self.write_mode("cluster")
        self.save_state()

    def given_compose_mode(self):
        """VPS em modo Compose: K3s parado e aplicações em execução."""
        self.write_mode("compose")
        for key in self.state["running"]:
            self.state["running"][key] = True
        for unit in self.state["units"].values():
            unit.update(active="inactive", enabled="disabled")
        self.state.update(k3s_shims=False, k3s_socket=False)
        self.save_state()

    def write_mode(self, mode):
        self.mode_file.parent.mkdir(parents=True, exist_ok=True)
        self.mode_file.write_text(f"{mode}\n")

    def save_state(self):
        self.state_path.write_text(json.dumps(self.state, indent=2))

    def current_state(self):
        return json.loads(self.state_path.read_text())

    # ------------------------------------------------------------------
    # Execução
    # ------------------------------------------------------------------
    def environment(self, events_path=None):
        return {
            **os.environ,
            "PATH": f"{self.bin_dir}{os.pathsep}{os.environ['PATH']}",
            "MOCK_STATE": str(self.state_path),
            "MOCK_EVENTS": str(events_path or self.events_path),
            "ANSIBLE_CONFIG": str(ANSIBLE_DIR / "ansible.cfg"),
            "ANSIBLE_PIPELINING": "True",
            "ANSIBLE_NOCOLOR": "1",
            "ANSIBLE_FORCE_COLOR": "0",
            "ANSIBLE_DEPRECATION_WARNINGS": "False",
            "ANSIBLE_LOCAL_TEMP": str(self.tmp / "ansible-local"),
            "ANSIBLE_REMOTE_TMP": str(self.tmp / "ansible-remote"),
            "ANSIBLE_HOME": str(self.tmp / "ansible-home"),
        }

    def command(self, mode, *extra):
        return [ANSIBLE_PLAYBOOK, "-i", str(self.inventory_dir / "hosts.yml"),
                str(ANSIBLE_DIR / f"playbooks/activate-{mode}.yml"), *extra]

    def activate(self, mode, *extra, events_path=None):
        result = subprocess.run(self.command(mode, *extra), cwd=ANSIBLE_DIR,
                                env=self.environment(events_path), capture_output=True,
                                text=True, timeout=600)
        self.write_log(mode, result.stdout + result.stderr)
        self.assert_data_services_untouched()
        return result

    def start_activation(self, mode, events_path=None):
        log = open(self.tmp / f"{mode}-background.log", "w+")
        self.addCleanup(log.close)
        process = subprocess.Popen(self.command(mode), cwd=ANSIBLE_DIR,
                                   env=self.environment(events_path),
                                   stdout=log, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        return process, log

    def write_log(self, mode, output):
        if not LOG_DIR:
            return
        target = Path(LOG_DIR)
        target.mkdir(parents=True, exist_ok=True)
        sanitized = self.sanitize(output)
        name = f"{self.id().rsplit('.', 1)[-1]}-{mode}.log"
        with (target / name).open("a") as stream:
            stream.write(sanitized)

    def sanitize(self, text):
        replacements = {str(self.tmp): "<tmp>", str(self.lock): "/run/lock/apae-test-<id>",
                        str(SUPPORT): "<suporte>", str(ANSIBLE_DIR): "<repo>/ansible",
                        sys.executable: "<python>", str(Path.home()): "<home>"}
        for source, target in replacements.items():
            text = text.replace(source, target)
        text = re.sub(r"127\.0\.0\.1:\d{4,5}", "127.0.0.1:<porta>", text)
        for value, label in ((pwd.getpwuid(os.getuid()).pw_name, "<usuario>"),
                             (grp.getgrgid(os.getgid()).gr_name, "<grupo>"),
                             (socket.gethostname(), "<maquina>")):
            text = re.sub(rf"(?<![\w-]){re.escape(value)}(?![\w-])", label, text)
        return text

    # ------------------------------------------------------------------
    # Consulta dos eventos
    # ------------------------------------------------------------------
    def events(self, path=None):
        lines = (path or self.events_path).read_text().splitlines()
        return [json.loads(line) for line in lines if line.strip()]

    def index(self, predicate, events=None, last=False):
        events = self.events() if events is None else events
        positions = [position for position, event in enumerate(events) if predicate(event)]
        self.assertTrue(positions, "evento esperado não encontrado")
        return positions[-1] if last else positions[0]

    @staticmethod
    def compose_sub(event):
        args = list(event["args"][1:])
        if args[:2] == ["--ansi", "never"]:
            args = args[2:]
        while args[:1] == ["-f"]:
            args = args[2:]
        return args[0] if args else None

    def is_compose(self, event, sub, project=None):
        return (event["tool"] == "docker" and event["args"][:1] == ["compose"]
                and self.compose_sub(event) == sub
                and (project is None or event["project"] == project))

    @staticmethod
    def is_systemctl(event, action, unit):
        return event["tool"] == "systemctl" and event["args"][:1] == [action] and \
            event["args"][-1].strip("'").removesuffix(".service") == unit

    @staticmethod
    def is_port_check(event, port):
        return event["tool"] == "docker" and event["args"][:3] == ["ps", "--filter", f"publish={port}/tcp"]

    def mutating(self, events=None):
        """Comandos que alteram o estado simulado da VPS."""
        result = []
        for event in self.events() if events is None else events:
            if event["tool"] == "docker" and event["args"][:1] == ["compose"] \
                    and self.compose_sub(event) in MUTATING_COMPOSE:
                result.append(event)
            elif event["tool"] == "docker" and event["args"][:1] == ["exec"] \
                    and event["args"][-1] == "reload":
                result.append(event)
            elif event["tool"] == "systemctl" and event["args"][:1] and \
                    event["args"][0] in ("start", "stop", "enable", "disable"):
                result.append(event)
            elif event["tool"] in ("k3s-killall.sh", "renew-compose-tls"):
                result.append(event)
        return result

    def assert_data_services_untouched(self):
        for event in self.events():
            if event["tool"] != "docker":
                continue
            args = event["args"]
            if args[:1] == ["compose"]:
                sub = self.compose_sub(event)
                if sub in MUTATING_COMPOSE:
                    services = args[args.index(sub) + 1:]
                    services = [item for item in services if not item.startswith("-")
                                and not item.isdigit() and item != "never"]
                    self.assertTrue(services, f"compose {sub} sem seleção de serviços: {args}")
                    self.assertFalse(DATA_NAMES & set(services),
                                     f"comando para serviço de dados: {args}")
            elif args[:1] not in (["inspect"], ["ps"], ["image"], ["version"], ["exec"]):
                self.fail(f"comando Docker inesperado: {args}")
            elif args[:1] == ["exec"]:
                self.assertNotIn(args[1], DATA_NAMES)
        if getattr(self, "data_crash_expected", False):
            return
        state = self.current_state() if self.state_path.exists() else self.state
        for name, service in state["data_services"].items():
            if self.state["data_services"][name]["running"]:
                self.assertTrue(service["running"], f"{name} foi parado")

    def assert_lock_released(self):
        self.assertFalse(self.lock.exists(), "a trava não foi liberada")

    def assert_mode(self, mode):
        self.assertEqual(self.mode_file.read_text(), f"{mode}\n")

    def assert_failed(self, result, *messages):
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        for message in messages:
            self.assertIn(message, output)

    def assert_succeeded(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    # ------------------------------------------------------------------
    # Sucesso nos dois sentidos
    # ------------------------------------------------------------------
    def test_compose_activation_from_cluster(self):
        self.given_cluster_mode()
        result = self.activate("compose")
        self.assert_succeeded(result)
        self.assert_mode("compose")
        self.assert_lock_released()

        state = self.current_state()
        k3s = state["units"][self.state["k3s_service"]]
        self.assertEqual(k3s, {"active": "inactive", "enabled": "disabled"})
        self.assertFalse(state["k3s_shims"])
        self.assertTrue(all(state["running"].values()), state["running"])

        events = self.events()
        service = self.state["k3s_service"]
        stop_k3s = self.index(lambda e: self.is_systemctl(e, "stop", service), events)
        disable_k3s = self.index(lambda e: self.is_systemctl(e, "disable", service), events)
        killall = self.index(lambda e: e["tool"] == "k3s-killall.sh", events)
        port_checks = [self.index(lambda e, p=port: self.is_port_check(e, p), events)
                       for port in self.compose_ports]
        tls = self.index(lambda e: e["tool"] == "renew-compose-tls", events)
        starts = [self.index(lambda e, p=project: self.is_compose(e, "up", p), events)
                  for project in self.projects]
        nginx_test = self.index(lambda e: e["args"][-2:] == ["nginx", "-t"], events)
        reload = self.index(lambda e: e["args"][-1:] == ["reload"], events)
        http = [self.index(lambda e, n=name: e["tool"] == "http" and e["args"] == [n], events)
                for name in self.http_names]
        final_data_check = self.index(
            lambda e: e["tool"] == "docker" and e["args"][:1] == ["inspect"] and len(e["args"]) == 4,
            events, last=True)

        self.assertLess(max(stop_k3s, disable_k3s), killall)
        self.assertLess(killall, min(port_checks))
        self.assertLess(max(port_checks), tls)
        self.assertLess(tls, starts[0])
        self.assertEqual(starts, sorted(starts), "projetos iniciados fora da ordem do inventário")
        self.assertLess(starts[-1], nginx_test)
        self.assertLess(nginx_test, reload)
        self.assertLess(reload, min(http))
        self.assertLess(max(http), final_data_check)
        self.assertGreater(self.mode_file.stat().st_mtime_ns, events[final_data_check]["t"])
        chowns = [e for e in events if e["tool"] == "chown"]
        if os.geteuid() != 0:
            self.assertTrue(any(e["args"][1] == str(self.mode_file) for e in chowns), chowns)

    def test_cluster_activation_from_compose(self):
        self.given_compose_mode()
        result = self.activate("cluster")
        self.assert_succeeded(result)
        self.assert_mode("cluster")
        self.assert_lock_released()

        state = self.current_state()
        self.assertFalse(any(state["running"].values()), state["running"])
        for unit in state["units"].values():
            self.assertEqual(unit, {"active": "active", "enabled": "enabled"})

        events = self.events()
        stops = [self.index(lambda e, p=project: self.is_compose(e, "stop", p), events)
                 for project in self.projects]
        self.assertEqual(stops, sorted(stops, reverse=True), "parada fora da ordem inversa")
        port_checks = [self.index(lambda e, p=port: self.is_port_check(e, p), events, last=True)
                       for port in self.cluster_ports]
        firewall = self.index(lambda e: self.is_systemctl(
            e, "start", self.inventory["runtime_mode_k3s_firewall_service"]), events)
        rules = [self.index(lambda e, t=tool: e["tool"] == t, events) for tool in ("iptables", "ip6tables")]
        start_k3s = self.index(lambda e: self.is_systemctl(e, "start", self.state["k3s_service"]), events)
        ready = self.index(lambda e: "--raw=/readyz" in e["args"], events)
        nodes = self.index(lambda e: e["args"][:2] == ["kubectl", "wait"], events)
        rollouts = [self.index(lambda e, w=workload: e["tool"] == "k3s" and "rollout" in e["args"]
                               and f"{e['args'][2]}/{e['args'][5]}" == w, events)
                    for workload in self.workloads]

        self.assertLess(max(stops), min(port_checks))
        self.assertLess(max(port_checks), firewall)
        self.assertLess(firewall, min(rules))
        self.assertLess(max(rules), start_k3s)
        self.assertLess(start_k3s, ready)
        self.assertLess(ready, nodes)
        self.assertLess(nodes, min(rollouts))
        self.assertEqual(rollouts, sorted(rollouts))
        final_data_checks = [
            self.index(lambda e, c=name: e["tool"] == "docker" and e["args"][:1] == ["inspect"]
                       and e["args"][-1] == c, events, last=True)
            for name in self.data_services]
        self.assertLess(max(rollouts), min(final_data_checks))
        self.assertGreater(self.mode_file.stat().st_mtime_ns, events[max(final_data_checks)]["t"])

    def test_round_trip_keeps_data_services_and_records_each_mode(self):
        self.given_cluster_mode()
        self.assert_succeeded(self.activate("compose"))
        self.assert_mode("compose")
        self.assert_succeeded(self.activate("cluster"))
        self.assert_mode("cluster")
        self.assert_lock_released()
        state = self.current_state()
        self.assertTrue(all(service["running"] for service in state["data_services"].values()))

    # ------------------------------------------------------------------
    # Bloqueio exclusivo
    # ------------------------------------------------------------------
    def test_existing_lock_blocks_operation_and_is_preserved(self):
        self.given_cluster_mode()
        self.lock.mkdir(mode=0o700)
        inode = self.lock.stat().st_ino
        result = self.activate("compose")
        self.assert_failed(result, LOCK_FAILURE)
        self.assertTrue(self.lock.is_dir())
        self.assertEqual(self.lock.stat().st_ino, inode, "a trava existente foi recriada")
        self.assertEqual(self.events(), [], "comandos executados sem a trava")
        self.assert_mode("cluster")

    def test_concurrent_operation_is_rejected_while_first_holds_lock(self):
        self.given_cluster_mode()
        blocked = self.tmp / "primeira-operacao-em-andamento"
        release = self.tmp / "liberar-primeira-operacao"
        self.state["block_up"] = {"project": self.projects[0], "blocked_marker": str(blocked),
                                  "release_marker": str(release)}
        self.save_state()

        first, log = self.start_activation("compose")
        deadline = time.monotonic() + 300
        while not blocked.exists():
            self.assertIsNone(first.poll(), "a primeira operação terminou antes do ponto de espera")
            self.assertLess(time.monotonic(), deadline, "a primeira operação não chegou ao ponto de espera")
            time.sleep(0.2)
        self.assertTrue(self.lock.is_dir())
        inode = self.lock.stat().st_ino

        second_events = self.tmp / "second-events.jsonl"
        second_events.touch()
        second = self.activate("cluster", events_path=second_events)
        self.assert_failed(second, LOCK_FAILURE)
        self.assertEqual(self.events(second_events), [], "a segunda operação executou comandos")
        self.assertTrue(self.lock.is_dir(), "a segunda operação removeu a trava da primeira")
        self.assertEqual(self.lock.stat().st_ino, inode)

        release.touch()
        code = first.wait(timeout=300)
        log.seek(0)
        output = log.read()
        self.write_log("compose", output)
        self.assertEqual(code, 0, output)
        self.assert_lock_released()
        self.assert_mode("compose")

    def test_check_mode_is_rejected_before_lock(self):
        self.given_cluster_mode()
        result = self.activate("compose", "--check")
        self.assert_failed(result, "não suporta --check")
        self.assertFalse(self.lock.exists())
        self.assertEqual(self.events(), [])
        self.assert_mode("cluster")

    # ------------------------------------------------------------------
    # Conflitos de porta
    # ------------------------------------------------------------------
    def test_compose_port_published_by_other_container_aborts(self):
        self.given_cluster_mode()
        port = self.compose_ports[1]
        self.state["publishers"][str(port)] = ["container-intruso"]
        self.save_state()
        result = self.activate("compose")
        self.assert_failed(result, f"A porta {port}/tcp está publicada por outro container",
                           PARTIAL_STATE)
        self.assertFalse(any(self.is_compose(e, "up") for e in self.events()))
        self.assertFalse(any(e["tool"] == "renew-compose-tls" for e in self.events()))
        self.assert_mode("cluster")
        self.assert_lock_released()

    def test_compose_port_with_foreign_listener_aborts(self):
        self.given_cluster_mode()
        self.start_listener(self.compose_ports[0])
        result = self.activate("compose")
        self.assert_failed(result, "Confirmar portas livres quando não pertencem ao proxy Compose")
        self.assertFalse(any(self.is_compose(e, "up") for e in self.events()))
        self.assert_mode("cluster")
        self.assert_lock_released()

    def test_cluster_port_still_published_aborts_before_starting_k3s(self):
        self.given_compose_mode()
        port = self.cluster_ports[0]
        self.state["publishers"][str(port)] = ["container-remanescente"]
        self.save_state()
        result = self.activate("cluster")
        self.assert_failed(result, f"A porta {port}/tcp continua publicada no Docker", PARTIAL_STATE)
        self.assertFalse(any(e["tool"] == "systemctl" and e["args"][:1] == ["start"]
                             for e in self.events()))
        self.assert_mode("compose")
        self.assert_lock_released()

    def test_cluster_port_with_foreign_listener_aborts_before_starting_k3s(self):
        self.given_compose_mode()
        self.start_listener(self.cluster_ports[1])
        result = self.activate("cluster")
        self.assert_failed(result, "Etapa com falha: Confirmar portas locais livres antes de iniciar o cluster",
                           PARTIAL_STATE)
        self.assertFalse(any(e["tool"] == "systemctl" and e["args"][:1] == ["start"]
                             for e in self.events()))
        self.assert_mode("compose")
        self.assert_lock_released()
        # Sem reversão: as aplicações Compose já paradas continuam paradas.
        self.assertFalse(any(self.current_state()["running"].values()))

    # ------------------------------------------------------------------
    # Falhas de inicialização e de verificação
    # ------------------------------------------------------------------
    def test_compose_start_failure_reports_partial_state(self):
        self.given_cluster_mode()
        failing = self.projects[2]
        self.state["fail_up"] = [failing]
        self.save_state()
        result = self.activate("compose")
        self.assert_failed(result, "Etapa com falha: Iniciar serviços selecionados", PARTIAL_STATE)
        self.assert_mode("cluster")
        self.assert_lock_released()
        state = self.current_state()
        started = [p for p in self.projects if any(self.is_compose(e, "up", p) for e in self.events())]
        self.assertEqual(started, self.projects[:3], "projetos seguintes não deveriam iniciar")
        self.assertEqual(state["units"][self.state["k3s_service"]]["active"], "inactive")
        self.assertTrue(state["running"][f"{self.projects[0]}-api"])
        self.assertFalse(any(self.is_compose(e, "stop") for e in self.events()))
        self.assertFalse(any(e["args"][-1:] == ["reload"] for e in self.events()))

    def test_compose_http_check_failure_does_not_record_mode(self):
        self.given_cluster_mode()
        self.http.status[self.http_names[-1]] = 503
        result = self.activate("compose")
        self.assert_failed(result, "Etapa com falha: Verificar acesso HTTPS aos serviços do Compose",
                           PARTIAL_STATE)
        self.assert_mode("cluster")
        self.assert_lock_released()

    def test_cluster_rollout_failure_does_not_record_mode(self):
        self.given_compose_mode()
        self.state["fail_rollout"] = [self.workloads[-1]]
        self.save_state()
        result = self.activate("cluster")
        self.assert_failed(result, "Etapa com falha: Aguardar disponibilidade dos componentes obrigatórios",
                           PARTIAL_STATE)
        self.assert_mode("compose")
        self.assert_lock_released()
        self.assertFalse(any(self.current_state()["running"].values()))

    def test_k3s_start_failure_does_not_record_mode(self):
        self.given_compose_mode()
        self.state["fail_systemctl"] = [f"start:{self.state['k3s_service']}"]
        self.save_state()
        result = self.activate("cluster")
        self.assert_failed(result, "Etapa com falha: Iniciar K3s e habilitar sua retomada após reboot",
                           PARTIAL_STATE)
        self.assert_mode("compose")
        self.assert_lock_released()

    def test_k3s_api_port_closed_does_not_record_mode(self):
        self.given_compose_mode()
        self.state["api_port_stays_closed"] = True
        self.save_state()
        self.host_vars["runtime_mode_cluster_start_timeout_seconds"] = 5
        self.write_host_vars()
        result = self.activate("cluster")
        self.assert_failed(result, "Etapa com falha: Aguardar porta da API Kubernetes local", PARTIAL_STATE)
        events = self.events()
        self.assertTrue(any(self.is_systemctl(e, "start", self.state["k3s_service"]) for e in events))
        self.assertFalse(any("--raw=/readyz" in e["args"] for e in events), "consultou /readyz sem a API")
        self.assert_mode("compose")
        self.assert_lock_released()

    def test_cluster_data_service_failure_after_start_does_not_record_mode(self):
        self.given_compose_mode()
        # O MinIO cai sozinho depois que o K3s sobe, sem comando da role.
        self.state["data_crash"] = {"after": f"start:{self.state['k3s_service']}",
                                    "container": "apae-minio-shared"}
        self.save_state()
        self.data_crash_expected = True
        result = self.activate("cluster")
        self.assert_failed(result, "Etapa com falha: Confirmar serviços permanentes ativos e volumes corretos",
                           "apae-minio-shared está parado ou não utiliza", PARTIAL_STATE)
        events = self.events()
        self.assertTrue(all(any(e["tool"] == "k3s" and "rollout" in e["args"]
                                and f"{e['args'][2]}/{e['args'][5]}" == workload for e in events)
                            for workload in self.workloads), "a falha deveria vir após os rollouts")
        self.assert_mode("compose")
        self.assert_lock_released()

    def test_data_service_failure_after_switch_does_not_record_mode(self):
        self.given_cluster_mode()
        self.state["data_crash"] = {"after": f"up:{self.projects[-1]}", "container": "apae-minio-shared"}
        self.save_state()
        self.data_crash_expected = True
        result = self.activate("compose")
        self.assert_failed(result, "Etapa com falha: Confirmar serviços permanentes ativos e volumes corretos",
                           "apae-minio-shared está parado ou não utiliza", PARTIAL_STATE)
        self.assertTrue(any(e["tool"] == "http" for e in self.events()))
        self.assert_mode("cluster")
        self.assert_lock_released()

    def test_wrong_data_volume_aborts_without_changes(self):
        self.given_compose_mode()
        self.state["data_services"]["apae-minio-shared"]["volume"] = "volume-incorreto"
        self.save_state()
        result = self.activate("cluster")
        self.assert_failed(result, "apae-minio-shared está parado ou não utiliza")
        self.assertEqual(self.mutating(), [], "a troca prosseguiu com serviço de dados inválido")
        self.assert_mode("compose")
        self.assert_lock_released()

    # ------------------------------------------------------------------
    # Pré-condições e proteção dos serviços de dados
    # ------------------------------------------------------------------
    def test_stopped_data_service_aborts_without_changes(self):
        for mode, given in (("compose", self.given_cluster_mode), ("cluster", self.given_compose_mode)):
            with self.subTest(mode=mode):
                self.events_path.write_text("")
                self.close_listeners()
                self.listeners.clear()
                self.state["data_services"]["apae-postgres"]["running"] = False
                given()
                result = self.activate(mode)
                self.assert_failed(result, "apae-postgres está parado")
                self.assertEqual(self.mutating(), [])
                self.assertFalse(self.current_state()["data_services"]["apae-postgres"]["running"])
                self.assert_lock_released()
                self.state["data_services"]["apae-postgres"]["running"] = True

    def test_data_service_selected_for_switch_is_rejected(self):
        self.given_compose_mode()
        projects = self.host_vars["runtime_mode_compose_projects"]
        projects[0] = {**projects[0], "services": projects[0]["services"] + ["postgres"]}
        self.write_host_vars()
        result = self.activate("cluster")
        self.assert_failed(result, "seleciona serviços de dados ou migrations")
        self.assertEqual(self.mutating(), [])
        self.assert_lock_released()

    def test_restart_always_is_rejected_before_changes(self):
        self.given_compose_mode()
        self.state["restart_effective"][f"{self.projects[1]}-api"] = "always"
        self.save_state()
        result = self.activate("cluster")
        self.assert_failed(result, "ainda possui container com política restart always")
        self.assertEqual(self.mutating(), [])
        self.assert_mode("compose")
        self.assert_lock_released()


if __name__ == "__main__":
    unittest.main()

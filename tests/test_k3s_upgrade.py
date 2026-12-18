"""Testes estáticos das proteções do upgrade controlado do k3s."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLAYBOOK = ROOT / "ansible/playbooks/k3s-upgrade.yml"
HEALTH_TASKS = ROOT / "ansible/playbooks/tasks/k3s-health-tasks.yml"


class K3sUpgradeProtectionTest(unittest.TestCase):
    def setUp(self):
        self.playbook = PLAYBOOK.read_text(encoding="utf-8")
        self.health_tasks = HEALTH_TASKS.read_text(encoding="utf-8")

    def test_lock_is_acquired_before_runtime_mode_and_released_in_always(self):
        lock_acquire = self.playbook.index("Adquirir trava exclusiva")
        runtime_mode = self.playbook.index("Verificar estado do modo de execução")
        lock_release = self.playbook.index("Liberar trava exclusiva")
        always = self.playbook.rindex("      always:")

        self.assertLess(lock_acquire, runtime_mode)
        self.assertLess(always, lock_release)

    def test_post_replacement_health_runs_inside_the_protected_block(self):
        replacement = self.playbook.index("Substituir binário k3s")
        health = self.playbook.index("Validar saúde do cluster após upgrade")
        smoke = self.playbook.index("Executar smoke test após upgrade")
        rescue = self.playbook.index("          rescue:")
        lock_release = self.playbook.index("Liberar trava exclusiva")

        self.assertLess(replacement, health)
        self.assertLess(health, smoke)
        self.assertLess(smoke, rescue)
        self.assertLess(rescue, lock_release)

    def test_minor_version_rollbacks_and_unauthorized_rollbacks_are_separate(self):
        self.assertIn("k3s_upgrade_target_parts[1] != k3s_upgrade_current_parts[1]", self.playbook)
        self.assertIn("k3s_upgrade_binary_rollback=true não é permitido", self.playbook)
        self.assertIn("k3s_upgrade_binary_rollback=false", self.playbook)

    def test_post_upgrade_health_checks_include_node_pods_and_secrets(self):
        self.assertIn("Aguardar nó Kubernetes ficar Ready", self.health_tasks)
        self.assertIn("Aguardar pods essenciais", self.health_tasks)
        self.assertIn("Verificar criptografia de Secrets", self.health_tasks)


if __name__ == "__main__":
    unittest.main()

import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RecoveryTests(unittest.TestCase):
    def module(self):
        spec = importlib.util.spec_from_file_location('rehearse_platform', ROOT / 'tools/rehearse_platform.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_compose_projects_are_always_fresh_and_isolated(self):
        module = self.module()
        first = module.project_name()
        second = module.project_name()
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith('kb-recovery-'))
        self.assertNotEqual(first, 'interview-platform-jd-training-local')

    def test_postgres_health_checks_require_final_tcp_server(self):
        compose = (ROOT / 'code/interview-platform-node/compose.yaml').read_text()
        probes = [line for line in compose.splitlines() if 'pg_isready' in line]
        self.assertEqual(len(probes), 2)
        for probe in probes:
            self.assertIn('pg_isready -h 127.0.0.1 ', probe)

    def test_clean_checkout_environment_has_no_old_home_or_provider_keys(self):
        spec = importlib.util.spec_from_file_location('rehearse_checkout', ROOT / 'tools/rehearse_checkout.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        from unittest.mock import patch
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'fake-probe', 'HOME': '/old-home', 'KB_PRIVATE_TERMS': 'BLOCK probe private-example'}):
            env = module.clean_environment(Path('/new-machine'))
        self.assertEqual(env['HOME'], '/new-machine/home')
        self.assertNotIn('OPENAI_API_KEY', env)
        self.assertEqual(env['KB_PRIVATE_TERMS'], 'BLOCK probe private-example')
        self.assertTrue(env['UV_CACHE_DIR'].startswith('/new-machine/'))

    def test_rehearsal_environment_cannot_inherit_live_configuration(self):
        module = self.module()
        from unittest.mock import patch
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'fake-probe', 'DATABASE_URL': 'https://example.invalid', 'ALLOW_LIVE_MODEL': 'true'}):
            env = module.fixture_environment(12345, 12346)
        self.assertNotIn('OPENAI_API_KEY', env)
        self.assertIn('127.0.0.1:12345', env['DATABASE_URL'])
        self.assertEqual(env['S3_ENDPOINT'], 'http://127.0.0.1:12346')
        self.assertEqual(env['ALLOW_LIVE_MODEL'], 'false')
        self.assertEqual(env['LANGFUSE_BASE_URL'], '')


if __name__ == '__main__':
    unittest.main()

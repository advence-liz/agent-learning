from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def maintenance():
    spec = importlib.util.spec_from_file_location('maintenance_ci', ROOT / 'tools/maintain.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CiTests(unittest.TestCase):
    def test_node_matrix_covers_every_manifest(self):
        module = maintenance()
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(module.main(['matrix', '--kind', 'node']), 0)
        expected = sorted(path.parent.name for path in (ROOT / 'code').glob('*/package.json'))
        self.assertEqual(json.loads(output.getvalue()), {'project': expected})

    def test_python_matrix_opts_into_ml(self):
        module = maintenance()
        for include_ml in (False, True):
            with self.subTest(include_ml=include_ml):
                output = io.StringIO()
                args = ['matrix', '--kind', 'python'] + (['--include-ml'] if include_ml else [])
                with redirect_stdout(output):
                    self.assertEqual(module.main(args), 0)
                expected = sorted(path.parent.name for path in (ROOT / 'code').glob('*/pyproject.toml') if include_ml or path.parent.name != 'ml')
                self.assertEqual(json.loads(output.getvalue()), {'project': expected})

    def test_workflows_keep_maintenance_in_tests_not_page_inputs(self):
        pages = (ROOT / '.github/workflows/pages.yml').read_text()
        tests = (ROOT / '.github/workflows/tests.yml').read_text()
        self.assertIn("'.python-version'", pages)
        self.assertNotIn("'MAINTAINING.md'", pages)
        self.assertNotIn("'.claude/", pages)
        self.assertIn('maintain.py verify-site', (ROOT / 'tools/build_pages.sh').read_text())
        self.assertIn('python-version-file: .python-version', pages)
        self.assertIn('node-version-file: .node-version', tests)
        self.assertIn('python3 tools/maintain.py test', tests)
        self.assertIn('fromJSON(needs.discover.outputs.node)', tests)
        self.assertIn('fromJSON(needs.discover.outputs.python)', tests)
        self.assertIn('SUPPORT_OPENAI_MODEL:', tests)
        self.assertIn('npm run build --prefix code/ai-support-lab', tests)

    def test_context_runtime_job_pins_cli_and_runs_separately(self):
        import yaml
        workflow = yaml.load((ROOT / '.github/workflows/tests.yml').read_text(), Loader=yaml.BaseLoader)
        job = workflow['jobs']['context-runtime']
        commands = '\n'.join(step.get('run', '') for step in job['steps'])
        self.assertIn('tools/context-cli-version', commands)
        self.assertIn('python3 tools/maintain.py test-context', commands)
        self.assertEqual(workflow['permissions'], {'contents': 'read'})
        self.assertLessEqual(int(job['timeout-minutes']), 10)
        self.assertRegex((ROOT / 'tools/context-cli-version').read_text().strip(), r'^\d+\.\d+\.\d+$')
        discover = workflow['jobs']['discover']['steps']
        self.assertTrue(any(step.get('uses', '').startswith('astral-sh/setup-uv@') for step in discover))

    def test_strict_publish_check_rejects_missing_and_comment_only_rules(self):
        for rules in ('', '# only a comment\n'):
            with self.subTest(rules=rules), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / 'tools').mkdir()
                (root / 'publish').mkdir()
                (root / 'publish/private-terms.txt').write_text(rules)
                for name in ('check_publish.py', 'parts.py', 'project_docs.py'):
                    (root / 'tools' / name).write_bytes((ROOT / 'tools' / name).read_bytes())
                result = subprocess.run(
                    [sys.executable, str(root / 'tools/check_publish.py'), '--require-private-rules'],
                    env={**os.environ, 'KB_PRIVATE_TERMS': ''}, capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 1)
                self.assertNotIn('Traceback', result.stderr)
                self.assertIn('缺少私有发布规则', result.stdout)

    def test_private_rule_count_excludes_comments(self):
        import check_publish
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'rules'
            path.write_text('# comment\n\n')
            with patch.object(check_publish, 'PRIVATE_FILE', str(path)), patch.dict(os.environ, {'KB_PRIVATE_TERMS': ''}):
                self.assertEqual(check_publish.private_rules(), 0)


if __name__ == '__main__':
    unittest.main()

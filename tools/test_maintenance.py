from contextlib import redirect_stderr
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class MaintenanceTests(unittest.TestCase):
    def load_module(self):
        spec = importlib.util.spec_from_file_location('maintain', ROOT / 'tools/maintain.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_project_discovery_uses_manifests(self):
        module = self.load_module()
        self.assertIn('ai-support-lab', module.projects())
        self.assertIn('ml', module.projects())
        self.assertIn('site', module.projects())

    def test_rules_with_only_comments_do_not_pass(self):
        module = self.load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'publish').mkdir()
            (root / 'publish/private-terms.txt').write_text('# comment\n\n')
            with patch.object(module, 'ROOT', root), patch.dict(os.environ, {'KB_PRIVATE_TERMS': ''}):
                self.assertFalse(module.has_private_rules())
                with patch.dict(os.environ, {'KB_PRIVATE_TERMS': 'BLOCK demo private-example'}):
                    self.assertTrue(module.has_private_rules())

    def test_missing_rules_block_build_before_any_command(self):
        module = self.load_module()
        with patch.object(module, 'has_private_rules', return_value=False), patch.object(module, 'run') as run, redirect_stderr(io.StringIO()):
            self.assertEqual(module.main(['build']), 1)
            run.assert_not_called()

    def test_setup_keeps_locks_frozen(self):
        module = self.load_module()
        with patch.object(module, 'run') as run:
            module.setup('site')
            self.assertEqual(run.call_args_list[0].args[0], ['uv', 'sync', '--frozen'])
            self.assertEqual(run.call_args_list[0].kwargs['cwd'], ROOT / '.site')
            module.setup('interview-node')
            self.assertEqual(run.call_args.args[0], ['npm', 'ci'])

    def test_node_tests_do_not_launch_live_or_integration_scripts(self):
        module = self.load_module()
        with patch.object(module, 'run') as run:
            module.test_project('interview-platform-node')
            commands = [call.args[0] for call in run.call_args_list]
            self.assertIn(['npm', 'test'], commands)
            self.assertIn(['npm', 'run', 'typecheck'], commands)
            self.assertIn(['npm', 'run', 'lint'], commands)
            self.assertFalse(any('live' in ' '.join(command) or 'integration' in ' '.join(command) for command in commands))
            self.assertTrue(all(call.kwargs['env']['SUPPORT_OPENAI_MODEL'] == '' for call in run.call_args_list))

    def test_timeout_stops_the_entire_spawned_process_group(self):
        module = self.load_module()
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'orphan-was-running'
            child = f'import time; from pathlib import Path; time.sleep(0.5); Path({str(marker)!r}).touch()'
            parent = f'import subprocess, sys, time; subprocess.Popen([sys.executable, "-c", {child!r}]); time.sleep(60)'
            with self.assertRaises(subprocess.TimeoutExpired), redirect_stderr(io.StringIO()):
                module.run([os.sys.executable, '-c', parent], timeout=0.2)
            time.sleep(0.6)
            self.assertFalse(marker.exists(), '超时后孙进程仍在继续运行')

    def test_documented_offline_launch_overrides_dotenv(self):
        text = (ROOT / 'MAINTAINING.md').read_text()
        self.assertIn('SUPPORT_OPENAI_MODEL= npm run dev', text)
        self.assertNotIn('env -u SUPPORT_OPENAI_MODEL npm run dev', text)

    def test_handbook_is_in_publication_scan(self):
        import check_publish
        self.assertIn(str(ROOT / 'MAINTAINING.md'), set(check_publish.files()))

    def test_home_has_a_direct_handbook_link_outside_collapsed_readme(self):
        template = (ROOT / '.site/overrides/partials/course-home.html').read_text()
        visible = template.split('<details', 1)[0]
        self.assertIn("'MAINTAINING.html' | url", visible)

    def test_site_mounts_handbook_on_a_fresh_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tools').mkdir()
            (root / '.site').mkdir()
            (root / 'curriculum.json').write_text('[]')
            (root / 'README.md').write_text('home')
            (root / 'MAINTAINING.md').write_text('maintenance')
            for name in ('build_site.py', 'project_docs.py'):
                shutil.copy2(ROOT / 'tools' / name, root / 'tools' / name)
            subprocess.run([os.sys.executable, str(root / 'tools/build_site.py')], check=True, capture_output=True)
            self.assertEqual((root / '.site/docs/MAINTAINING.md').resolve(), root.resolve() / 'MAINTAINING.md')
            self.assertTrue((root / '.site/docs/MAINTAINING.md').is_file())

    def test_build_exit_status_survives_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tools').mkdir()
            (root / '.site').mkdir()
            (root / 'bin').mkdir()
            shutil.copy2(ROOT / 'tools/build_pages.sh', root / 'tools/build_pages.sh')
            executables = {
                'python3': '#!/bin/sh\nexit 0\n',
                'uv': '#!/bin/sh\nif [ "$1" = sync ]; then exit 0; fi\nmkdir -p build\nprintf partial > build/index.html\nprintf "mkdocs failed\\n"\nexit 17\n',
            }
            for name, text in executables.items():
                path = root / 'bin' / name
                path.write_text(text)
                path.chmod(0o755)
            result = subprocess.run(
                ['bash', str(root / 'tools/build_pages.sh')],
                env={**os.environ, 'PATH': str(root / 'bin') + os.pathsep + os.environ['PATH']},
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 17, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()

from contextlib import redirect_stderr
import importlib.util
import io
import os
from pathlib import Path
import re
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
        text = (ROOT / '.claude/skills/project-maintenance/references/operations.md').read_text()
        self.assertIn('SUPPORT_OPENAI_MODEL= npm run dev', text)
        self.assertNotIn('env -u SUPPORT_OPENAI_MODEL npm run dev', text)

    def test_project_maintenance_is_not_course_content(self):
        import check_publish
        scanned = set(check_publish.files())
        self.assertNotIn(str(ROOT / 'MAINTAINING.md'), scanned)
        self.assertNotIn(str(ROOT / 'CLAUDE.md'), scanned)
        self.assertFalse(any('.claude' in Path(path).relative_to(ROOT).parts for path in scanned))
        self.assertFalse((ROOT / 'MAINTAINING.md').exists())
        template = (ROOT / '.site/overrides/partials/course-home.html').read_text()
        self.assertNotIn('MAINTAINING', template)
        self.assertNotIn('project-maintenance', template)

    def test_home_excludes_repository_maintenance_from_rendering_and_search(self):
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location('maintenance_site_hooks', ROOT / '.site/hooks.py')
        hooks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hooks)
        readme = (ROOT / 'README.md').read_text()
        self.assertIn('<!-- project-maintenance:start -->', readme)
        self.assertIn('.claude/skills/project-maintenance/SKILL.md', readme)
        home = SimpleNamespace(file=SimpleNamespace(src_uri='index.md'))
        result = hooks.on_page_markdown(readme, home)
        self.assertNotIn('project-maintenance', result)
        self.assertNotIn('tools/maintain.py', result)
        self.assertNotIn('## 项目维护', result)
        self.assertIn('## 配套代码', result)

    def test_site_does_not_mount_private_maintenance_even_after_an_old_build(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tools').mkdir()
            (root / '.site/docs').mkdir(parents=True)
            (root / 'curriculum.json').write_text('[]')
            (root / 'README.md').write_text('home')
            legacy = root / '.site/docs/MAINTAINING.md'
            legacy.symlink_to(root / 'MAINTAINING.md')
            for name in ('build_site.py', 'project_docs.py'):
                shutil.copy2(ROOT / 'tools' / name, root / 'tools' / name)
            for _ in range(2):
                subprocess.run([os.sys.executable, str(root / 'tools/build_site.py')], check=True, capture_output=True)
                self.assertFalse(os.path.lexists(legacy))
                self.assertFalse((root / '.site/docs/.claude').exists())

    def test_site_does_not_delete_unrecognized_regular_maintenance_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'tools').mkdir()
            (root / '.site/docs').mkdir(parents=True)
            (root / 'curriculum.json').write_text('[]')
            (root / 'README.md').write_text('home')
            legacy = root / '.site/docs/MAINTAINING.md'
            legacy.write_text('keep local work')
            for name in ('build_site.py', 'project_docs.py'):
                shutil.copy2(ROOT / 'tools' / name, root / 'tools' / name)
            result = subprocess.run([os.sys.executable, str(root / 'tools/build_site.py')], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(legacy.read_text(), 'keep local work')

    def test_site_boundary_check_rejects_private_artifacts_and_indexed_links(self):
        module = self.load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            build = root / '.site/build'
            build.mkdir(parents=True)
            (root / 'code').mkdir()
            index = build / 'index.html'
            index.write_text('course home')
            with patch.object(module, 'ROOT', root), redirect_stderr(io.StringIO()):
                self.assertEqual(module.main(['verify-site']), 0)
                legacy = build / 'MAINTAINING.html'
                legacy.write_text('private maintenance')
                self.assertEqual(module.main(['verify-site']), 1)
                legacy.unlink()
                for name in ('CLAUDE.html', 'CLAUDE.md'):
                    artifact = build / name
                    artifact.write_text('project routing')
                    self.assertEqual(module.main(['verify-site']), 1)
                    artifact.unlink()
                for link in ('.claude/skills/project-maintenance/SKILL.md',
                             '.claude/skills/project-maintenance/', '[维护](MAINTAINING.md)',
                             'tools/maintain.py'):
                    with self.subTest(link=link):
                        index.write_text(link)
                        self.assertEqual(module.main(['verify-site']), 1)
                index.write_text('course home')
                (build / 'search').mkdir()
                (build / 'search/search_index.json').write_text('{"text":"MAINTAINING.html"}')
                self.assertEqual(module.main(['verify-site']), 1)

    def test_site_boundary_allows_maintenance_words_in_a_source_git_ref(self):
        module = self.load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'code').mkdir()
            build = root / '.site/build'
            build.mkdir(parents=True)
            refs = ('docs/project-maintenance', 'docs/MAINTAINING.md', 'docs/MAINTAINING.html',
                    'docs/tools/maintain.py')
            (build / 'index.html').write_text('<a href="NOTMAINTAINING.html">unrelated</a>\n' + '\n'.join(
                f'<a href="https://github.com/owner/repo/blob/{ref}/code/agent/README.md">source</a>' for ref in refs))
            with patch.object(module, 'ROOT', root), redirect_stderr(io.StringIO()):
                self.assertEqual(module.main(['verify-site']), 0)

    def test_site_boundary_rejects_root_context_links_without_artifacts(self):
        module = self.load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            build = root / '.site/build'
            build.mkdir(parents=True)
            (root / 'code').mkdir()
            index = build / 'index.html'
            nested = build / 'course/index.html'
            nested.parent.mkdir()
            site_url = 'https://example.org/course/'
            with patch.object(module, 'ROOT', root), patch.dict(os.environ, {'KB_SITE_URL': site_url}), redirect_stderr(io.StringIO()):
                for page, href in ((index, 'CLAUDE.md'), (index, './CLAUDE.html#intro'),
                                   (nested, '../CLAUDE.md?view=1'),
                                   (nested, '/course/CLAUDE.html'),
                                   (nested, site_url + 'CLAUDE.md')):
                    with self.subTest(page=page.name, href=href):
                        index.write_text('course')
                        nested.write_text('course')
                        page.write_text(f'<a href="{href}">routing</a>')
                        self.assertEqual(module.main(['verify-site']), 1)
                index.write_text('课程介绍 CLAUDE.md 和 CLAUDE.html；&lt;a href="CLAUDE.md"&gt;示例')
                nested.write_text('<a href="examples/CLAUDE.md">example</a>'
                                  '<a href="https://github.com/owner/repo/blob/main/CLAUDE.md">source</a>')
                self.assertEqual(module.main(['verify-site']), 0)

    def test_site_boundary_uses_built_home_canonical_without_environment(self):
        module = self.load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            build = root / '.site/build'
            build.mkdir(parents=True)
            (root / 'code').mkdir()
            for canonical in ('https://example.org/course/', 'https://example.org/course/index.html'):
                for environment in ('', 'https://stale.example.org/old/'):
                    with self.subTest(canonical=canonical, environment=environment):
                        (build / 'index.html').write_text(f'<link rel="canonical" href="{canonical}">'
                                                        '<a href="/course/CLAUDE.html">routing</a>')
                        with patch.object(module, 'ROOT', root), patch.dict(os.environ, {'KB_SITE_URL': environment}), redirect_stderr(io.StringIO()):
                            self.assertEqual(module.main(['verify-site']), 1)

    def test_site_boundary_rejects_private_directories_and_missing_build(self):
        module = self.load_module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'code').mkdir()
            with patch.object(module, 'ROOT', root), redirect_stderr(io.StringIO()):
                self.assertEqual(module.main(['verify-site']), 1)
                build = root / '.site/build'
                build.mkdir(parents=True)
                (build / 'index.html').write_text('course')
                (build / '.claude').mkdir()
                self.assertEqual(module.main(['verify-site']), 1)

    def test_project_context_routes_to_checkout_local_workflows(self):
        text = (ROOT / 'CLAUDE.md').read_text()
        self.assertLessEqual(len(text.splitlines()), 40)
        self.assertNotRegex(text, r'(?m)^\s*@')
        for skill in ('project-maintenance', 'extract-hands-on-project'):
            self.assertIn(f'.claude/skills/{skill}/SKILL.md', text)
        links = re.findall(r'\]\(([^)#]+)(?:#[^)]*)?\)', text)
        self.assertTrue(links)
        for link in links:
            with self.subTest(link=link):
                self.assertFalse(Path(link).is_absolute())
                self.assertNotIn('://', link)
                self.assertTrue((ROOT / link).exists())
        self.assertNotIn('/Users/', text)
        self.assertNotIn('~/.claude/', text)
        self.assertNotRegex(text, r'(?m)^```(?:sh|bash)')

    def test_project_rules_are_scoped_references_not_workflows(self):
        rules = sorted((ROOT / '.claude/rules').glob('*.md'))
        self.assertTrue(rules, '缺少按模块加载的项目规则')
        for rule in rules:
            with self.subTest(rule=rule.name):
                text = rule.read_text()
                self.assertLessEqual(len(text.splitlines()), 40)
                header = re.match(r'\A---\npaths: "([^"\n]+)"\nwhen: "([^"\n]+)"\n---\n', text)
                self.assertIsNotNone(header)
                if rule.name == 'course-home.md':
                    stylesheet = ROOT / '.site/overrides/assets/stylesheets/course-preview.css'
                    self.assertTrue(any(stylesheet in ROOT.glob(pattern) for pattern in header.group(1).split(',')))
                for pattern in header.group(1).split(','):
                    self.assertNotIn(pattern, ('*', '**', '**/*', '**/*.md'))
                    self.assertFalse(Path(pattern).is_absolute())
                    self.assertTrue(next(ROOT.glob(pattern), None), pattern)
                self.assertNotRegex(text, r'(?m)^\s*@|^\d+\. |^```(?:sh|bash)')
                self.assertNotIn('/Users/', text)
                self.assertNotIn('~/.claude/', text)
                for link, fragment in re.findall(r'\]\(([^)#]+)(?:#([^)]*))?\)', text):
                    target = rule.parent / link
                    self.assertTrue(target.exists(), link)
                    if fragment:
                        content = target.read_text()
                        headings = re.findall(r'(?m)^#{1,6} (.+)$', content)
                        anchors = [re.sub(r'[^\w -]', '', heading.lower()).replace(' ', '-') for heading in headings]
                        anchors += re.findall(r'<a id="([^"]+)"', content)
                        self.assertIn(fragment, anchors, link)

    def test_project_skill_and_references_are_checkout_local(self):
        skill = ROOT / '.claude/skills/project-maintenance/SKILL.md'
        text = skill.read_text()
        self.assertTrue(text.startswith('---\nname: project-maintenance\n'))
        self.assertIn('description:', text)
        self.assertIn('references/operations.md', text)
        self.assertIn('tools/maintain.py', text)
        self.assertNotIn('/Users/', text)
        self.assertNotIn('~/.claude/skills', text)
        self.assertTrue((skill.parent / 'references/operations.md').is_file())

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

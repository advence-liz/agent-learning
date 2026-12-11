"""目录按编号展示，推荐路线保留主线 / 选修分流。运行：python3 tools/maintain.py test"""
import importlib.util
import json
from pathlib import Path
import re
import unittest

from parts import ORDER, PARTS

ROOT = Path(__file__).resolve().parents[1]


class NavigationTests(unittest.TestCase):
    def test_service_operations_are_independent_complete_and_scanned(self):
        import check_publish
        from parts import INDEPENDENT_PARTS

        group = 'p11-service-operations'
        self.assertIn(group, INDEPENDENT_PARTS)
        curriculum = json.loads((ROOT / 'curriculum.json').read_text())
        entries = [c for c in curriculum if c['part'] == group]
        self.assertEqual(len(entries), 19)
        self.assertEqual([c['idx'] for c in entries], list(range(19)))
        self.assertEqual([Path(c['out']).name for c in entries[:4]], [
            '00-guide.md', '13-systems-foundations.md', '01-service-map.md', '14-infrastructure-code.md',
        ])
        self.assertEqual(len({c.get('section') for c in entries[1:]}), 7)
        self.assertEqual(entries[0]['out'], f'{group}/00-guide.md')
        paths = {ROOT / c['out'] for c in entries}
        self.assertEqual(paths, set((ROOT / group).glob('*.md')))
        self.assertTrue(paths <= {Path(p) for p in check_publish.files()})
        readme = (ROOT / 'README.md').read_text()
        guide = (ROOT / entries[0]['out']).read_text()
        for chapter in entries:
            self.assertIn(f']({chapter["out"]})', readme)
            self.assertIn(f']({Path(chapter["out"]).name})', guide)
        for path in paths:
            content = path.read_text()
            self.assertTrue(content.startswith('# '))
            from urllib.parse import urlparse
            public_sources = {'argo-cd.readthedocs.io', 'docs.aws.amazon.com', 'docs.docker.com',
                              'docs.github.com', 'github.com', 'kubernetes.io', 'nodejs.org',
                              'openid.net', 'opentelemetry.io', 'prometheus.io', 'www.postgresql.org',
                              'sre.google', 'roadmap.sh', 'developer.hashicorp.com', 'man7.org',
                              'www.man7.org', 'www.gnu.org', 'www.kernel.org', 'docs.python.org',
                              'www.freedesktop.org', 'learn.microsoft.com', 'ocw.mit.edu', 'web.mit.edu'}
            for url in re.findall(r'\]\((https://[^)]+)\)', content):
                self.assertIn(urlparse(url).hostname, public_sources, url)
            self.assertNotRegex(content, r'/Users/|arn:aws:|\b\d{12}\b|https?://(?!127\.0\.0\.1)(?:\d{1,3}\.){3}\d{1,3}')
            for target in re.findall(r'\]\(([^:#)\s]+\.md)(?:#[^)]*)?\)', content):
                self.assertTrue((path.parent / target).is_file(), f'{path.name}: {target}')
            if path.name != '00-guide.md':
                self.assertIn('<summary>提示</summary>', content)
                self.assertIn('## 延伸阅读', content)

    def test_operations_learning_hub_and_project_are_required(self):
        from project_docs import PROJECTS

        guide = (ROOT / 'p11-service-operations/00-guide.md').read_text()
        for marker in ('ops-learning-hub', 'ops-paths', 'ops-coverage', 'ops-project',
                       '13-systems-foundations.md', '15-slo-error-budget.md',
                       'https://sre.google/workbook/table-of-contents/',
                       '../code/service-ops-lab/docs/index.md'):
            self.assertIn(marker, guide)
        project = next(p for p in PROJECTS if p.docs == 'code/service-ops-lab/docs')
        self.assertEqual(len(project.pages), 2)
        self.assertTrue((ROOT / 'code/service-ops-lab/service.py').is_file())
        self.assertTrue((ROOT / 'code/service-ops-lab/test_service.py').is_file())
        self.assertIn('ops-learning-hub', (ROOT / '.site/overrides/assets/stylesheets/course-preview.css').read_text())
        spec = importlib.util.spec_from_file_location('site_hooks', ROOT / '.site/hooks.py')
        hooks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hooks)
        nav = hooks.on_config({})['nav']
        sections = nav[4]['服务运维体系']
        self.assertEqual([next(iter(item)) for item in sections[1:]], [
            '系统与环境', '基础设施与交付', '运行与安全', '可靠性与性能',
            '数据与恢复', '事故与跨区', '治理与实战',
        ])

    def test_service_operations_lab_runs_and_rejects_wrong_evidence(self):
        import subprocess
        import sys

        text = (ROOT / 'p11-service-operations/12-operations-lab.md').read_text()
        code = re.search(r'```python\n(.*?)\n```', text, re.S).group(1)
        result = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS cleanup:', result.stdout)
        for original, wrong in (
            ('== {"version": VERSION}', '== {"version": "wrong-version"}'),
            ('== [(1, "report-ready")]', '== [(1, "wrong-record")]'),
        ):
            self.assertIn(original, code)
            result = subprocess.run([sys.executable, '-I', '-c', code.replace(original, wrong)],
                                    capture_output=True, text=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('AssertionError', result.stderr)

    def test_parts_display_in_numeric_order(self):
        self.assertEqual([p[1] for p in PARTS], list(range(12)))
        self.assertEqual(ORDER[-1], 'p11-service-operations')

    def test_algorithms_are_an_independent_track_and_all_pages_are_scanned(self):
        import check_publish

        group = 'p9-algorithms'
        self.assertEqual(next(p[-1] for p in PARTS if p[0] == group), 'supplement')
        curriculum = json.loads((ROOT / 'curriculum.json').read_text())
        entries = [c for c in curriculum if c['part'] == group]
        self.assertTrue(entries[0]['out'].endswith('/00-guide.md'))
        self.assertEqual([c['idx'] for c in entries], list(range(len(entries))))
        chapters = {ROOT / c['out'] for c in entries}
        self.assertEqual(chapters, set((ROOT / group).glob('*.md')))
        self.assertTrue(chapters <= {Path(p) for p in check_publish.files()})
        text = (ROOT / 'README.md').read_text()
        self.assertTrue(all(f']({c["out"]})' in text for c in entries))
        for page in chapters:
            with self.subTest(chapter=page.name):
                content = page.read_text()
                self.assertTrue(content.startswith('# '))
                if page.name != '00-guide.md':
                    self.assertIn('<summary>', content)
                for target in re.findall(r'\]\(((?:\.\./)?[^:/#\s)]+(?:/[^#\s)]+)*\.(?:md|ts))(?:#[^)]*)?\)', content):
                    self.assertTrue((page.parent / target).is_file(), f'broken link {target}')

    def test_recommended_main_track_can_skip_electives(self):
        self.assertEqual([p[0] for p in PARTS if p[-1] == 'main'], [
            'p0-core', 'p1-tools', 'p2-agent-basics', 'p3-agent-internals',
            'p4-mini-cc', 'p7-interview',
        ])

    def test_site_groups_agent_algorithms_and_backend_into_peer_tabs(self):
        spec = importlib.util.spec_from_file_location('site_hooks', ROOT / '.site/hooks.py')
        hooks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hooks)
        nav = hooks.on_config({})['nav']
        self.assertEqual([next(iter(item)) for item in nav], ['首页', 'Agent 研发', '数据结构与算法', '后端系统', '服务运维体系', '实战项目'])
        self.assertEqual(nav[0]['首页'], 'index.md')
        agent = nav[1]['Agent 研发']
        self.assertEqual(agent[0], {'Agent 导读': 'p0-core/00-guide.md'})
        self.assertEqual([int(next(iter(group)).split(' · ')[0]) for group in agent[1:]], list(range(9)))
        curriculum = json.loads((ROOT / 'curriculum.json').read_text())
        expected_agent = [c['out'] for c in curriculum if c['part'] not in ('p9-algorithms', 'p10-backend-systems', 'p11-service-operations')]
        def chapter_paths(items):
            for item in items:
                path = next(iter(item.values()))
                if isinstance(path, list):
                    yield from chapter_paths(path)
                else:
                    yield path

        self.assertEqual(list(chapter_paths(agent[1:])), expected_agent)
        self.assertEqual(list(chapter_paths(nav[3]['后端系统'])), [
            c['out'] for c in curriculum if c['part'] == 'p10-backend-systems'
        ])
        self.assertEqual(list(chapter_paths(nav[4]['服务运维体系'])), [
            c['out'] for c in curriculum if c['part'] == 'p11-service-operations'
        ])
        algorithms = nav[2]['数据结构与算法']
        self.assertEqual([next(iter(group.values())) for group in algorithms[:4]], [
            'p9-algorithms/00-guide.md', 'p9-algorithms/81-storage-and-traversal.md',
            'p9-algorithms/79-core-frameworks.md', 'p9-algorithms/82-mixed-practice.md',
        ])
        self.assertEqual([next(iter(group)) for group in algorithms[4:]], [
            '准备与解题框架', '数组、容器与有序结构', '树、图与路径',
            '搜索、分治与贪心', '动态规划专项', '字符串、数学与随机化', '综合练习与复盘',
        ])
        practice = next(iter(algorithms[-1].values()))
        self.assertEqual(next(iter(practice[0].values())),
                         'p9-algorithms/83-interview-classics.md')
        self.assertEqual(list(chapter_paths(algorithms)), [
            c['out'] for c in curriculum if c['part'] == 'p9-algorithms'
        ])

    def test_all_hands_on_projects_have_homepages_in_one_tab(self):
        from check_publish import files
        from project_docs import PROJECTS

        spec = importlib.util.spec_from_file_location('site_hooks', ROOT / '.site/hooks.py')
        hooks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hooks)
        projects = hooks.on_config({})['nav'][-1]['实战项目']
        self.assertEqual([next(iter(item)) for item in projects], ['AI 客服实战', 'Research Agent', 'Mini Coding Agent', '服务运维实验室'])
        scanned = {Path(path) for path in files()}
        self.assertEqual(len(PROJECTS), len(projects))
        for project, item in zip(PROJECTS, projects):
            with self.subTest(project=project.title):
                self.assertEqual(item[project.title][0], {'项目首页': project.start})
                self.assertIn(f']({project.start})', (ROOT / 'README.md').read_text())
                expected = {ROOT / path for _, path in project.pages}
                self.assertEqual(expected, set((ROOT / project.docs).glob('*.md')))
                self.assertTrue(expected <= scanned)
                for page in expected:
                    for target in re.findall(r'\]\(([^:#)\s]+)\)', page.read_text()):
                        self.assertTrue((page.parent / target).is_file(), f'{page.name}: {target}')

    def test_backend_curriculum_is_complete_and_scanned(self):
        import check_publish

        group = 'p10-backend-systems'
        curriculum = json.loads((ROOT / 'curriculum.json').read_text())
        paths = [c['out'] for c in curriculum if c['part'] == group]
        self.assertEqual(paths[0], f'{group}/00-guide.md')
        self.assertEqual(len(paths), 7)
        self.assertEqual(paths[1], f'{group}/06-foundations.md')
        self.assertEqual({ROOT / path for path in paths}, set((ROOT / group).glob('*.md')))
        self.assertTrue({ROOT / path for path in paths} <= {Path(p) for p in check_publish.files()})
        guide = (ROOT / paths[0]).read_text()
        self.assertTrue(all(f']({Path(path).name})' in guide for path in paths[1:]))

    def test_course_home_keeps_all_peer_entries(self):
        from types import SimpleNamespace

        spec = importlib.util.spec_from_file_location('site_hooks', ROOT / '.site/hooks.py')
        hooks = importlib.util.module_from_spec(spec)
        pages = [SimpleNamespace(file=SimpleNamespace(src_uri=path), url=path[:-3] + '.html')
                 for path in ['p0-core/00-guide.md', *[c['out'] for c in json.loads((ROOT / 'curriculum.json').read_text())]]]
        hooks_context = {}
        spec.loader.exec_module(hooks)
        home = SimpleNamespace(is_homepage=True)
        nav = SimpleNamespace(pages=pages)
        hooks.on_page_context(hooks_context, home, {}, nav)
        self.assertEqual([step['number'] for step in hooks_context['course_tracks']['main']], [0, 1, 2, 3, 4, 7])
        self.assertEqual([step['number'] for step in hooks_context['course_tracks']['elective']], [5, 6])
        self.assertEqual([start['url'].split('/')[0] for start in hooks_context['course_starts']],
                         ['p2-agent-basics', 'p4-mini-cc', 'p7-interview'])
        self.assertEqual(hooks_context['course_algorithm']['url'], 'p9-algorithms/00-guide.html')
        self.assertEqual(hooks_context['course_backend']['url'], 'p10-backend-systems/00-guide.html')
        self.assertEqual(hooks_context['course_operations']['url'], 'p11-service-operations/00-guide.html')
        self.assertEqual(hooks_context['course_lectures']['url'], 'p8-technical-lectures/00-reading-guide.html')
        untouched = {}
        hooks.on_page_context(untouched, SimpleNamespace(is_homepage=False), {}, nav)
        self.assertEqual(untouched, {})

    def test_footer_links_do_not_cross_tracks(self):
        from types import SimpleNamespace

        spec = importlib.util.spec_from_file_location('site_hooks', ROOT / '.site/hooks.py')
        hooks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hooks)
        agent = SimpleNamespace(parent=None)
        algorithms = SimpleNamespace(parent=None)
        agent_part = SimpleNamespace(parent=agent)
        a = SimpleNamespace(parent=agent_part, previous_page=None, next_page=None)
        b = SimpleNamespace(parent=agent_part, previous_page=a, next_page=None)
        c = SimpleNamespace(parent=algorithms, previous_page=b, next_page=None)
        a.next_page, b.next_page = b, c
        hooks.on_nav(SimpleNamespace(pages=[a, b, c]))
        self.assertIs(a.next_page, b)
        self.assertIs(b.previous_page, a)
        self.assertIsNone(b.next_page)
        self.assertIsNone(c.previous_page)

    def test_readme_sections_match_display_order(self):
        text = (ROOT / 'README.md').read_text()
        offsets = [text.index(f'<a id="{pid}"></a>') for pid in [
            'p0-core', 'p1-tools', 'p2-agent-basics', 'p3-agent-internals',
            'p4-mini-cc', 'p5-ml', 'p6-nn-llm', 'p7-interview', 'p8-technical-lectures',
            'p9-algorithms', 'p10-backend-systems', 'p11-service-operations',
        ]]
        self.assertEqual(offsets, sorted(offsets))

    def test_technical_lectures_are_in_publish_scan(self):
        import check_publish

        group = ROOT / 'p8-technical-lectures'
        chapters = list(group.glob('*.md'))
        self.assertTrue(set(chapters) <= {Path(p) for p in check_publish.files()})


    def test_technical_lectures_list_one_codebase_search_chapter(self):
        curriculum = json.loads((ROOT / 'curriculum.json').read_text())
        chapters = [c['out'] for c in curriculum if c['part'] == 'p8-technical-lectures']
        canonical = 'p8-technical-lectures/02-codebase-search.md'
        legacy = 'p8-technical-lectures/03-repomap-and-agentic-search.md'
        self.assertIn(canonical, chapters)
        self.assertNotIn(legacy, chapters)
        self.assertIn('](02-codebase-search.md)', (ROOT / legacy).read_text())


    def test_harness_guide_is_registered_as_a_supplement(self):
        curriculum = json.loads((ROOT / 'curriculum.json').read_text())
        guide = 'p8-technical-lectures/07-claude-code-harness-guide.md'
        entries = [chapter for chapter in curriculum if chapter['out'] == guide]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['part'], 'p8-technical-lectures')
        self.assertTrue((ROOT / guide).is_file())


    def test_history_industry_and_business_have_distinct_supplement_pages(self):
        curriculum = json.loads((ROOT / 'curriculum.json').read_text())
        chapters = [c['out'] for c in curriculum if c['part'] == 'p8-technical-lectures']
        history = 'p8-technical-lectures/08-ai-history.md'
        business = 'p8-technical-lectures/09-ai-business-adoption.md'
        self.assertEqual(chapters[0], 'p8-technical-lectures/00-reading-guide.md')
        self.assertEqual(chapters[1], history)
        industry = 'p8-technical-lectures/10-ai-industry-watch.md'
        for page in (history, industry, business):
            self.assertEqual(chapters.count(page), 1)
            self.assertTrue((ROOT / page).is_file())

    def test_supplement_groups_match_site_and_readme(self):
        spec = importlib.util.spec_from_file_location('site_hooks', ROOT / '.site/hooks.py')
        hooks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hooks)
        agent = hooks.on_config({})['nav'][1]['Agent 研发']
        items = agent[-1]['8 · 技术讲义与科普']
        prefix = 'p8-technical-lectures/'
        expected = {
            '认识 AI 与 Agent': ['08-ai-history.md', '04-llm-development.md', '05-agent-etymology.md'],
            '拆开 Agent 看它怎么工作': ['01-agent-runtime-map.md', '02-codebase-search.md', '07-claude-code-harness-guide.md'],
            '判断进展和落地价值': ['06-llm-capability-boundaries.md', '10-ai-industry-watch.md', '09-ai-business-adoption.md'],
        }
        self.assertEqual(list(items[0].values()), [prefix + '00-reading-guide.md'])
        self.assertEqual([next(iter(group)) for group in items[1:]], list(expected))
        readme = (ROOT / 'README.md').read_text().split(f'<a id="{prefix.rstrip("/")}"></a>')[1].split('\n## ')[0]
        for group, (title, files) in zip(items[1:], expected.items()):
            paths = [prefix + name for name in files]
            self.assertEqual([next(iter(chapter.values())) for chapter in group[title]], paths)
            body = readme.split(f'#### {title}\n', 1)[1].split('\n#### ', 1)[0]
            offsets = [body.index(f']({path})') for path in paths]
            self.assertEqual(offsets, sorted(offsets))


if __name__ == '__main__':
    unittest.main()

"""仓库维护入口；只做显式选择的本地操作，不提交、不推送、不调用真实模型。"""
import argparse
from html.parser import HTMLParser
import json
import os
import re
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def projects():
    result = {'site': ROOT / '.site'}
    for path in sorted((ROOT / 'code').iterdir()):
        if (path / 'package.json').is_file() or (path / 'pyproject.toml').is_file():
            result[path.name] = path
    return result


def run(command, *, cwd=ROOT, env=None, timeout=1800):
    print('+ ' + ' '.join(map(str, command)), flush=True)
    with subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True) as process:
        try:
            code = process.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            raise
        if code:
            raise subprocess.CalledProcessError(code, command)


def has_private_rules():
    path = ROOT / 'publish/private-terms.txt'
    text = path.read_text(encoding='utf-8') if path.is_file() else ''
    text += '\n' + os.environ.get('KB_PRIVATE_TERMS', '')
    return any(line.strip() and not line.lstrip().startswith('#') for line in text.splitlines())


def setup(project):
    path = projects()[project]
    command = ['npm', 'ci'] if (path / 'package.json').is_file() else ['uv', 'sync', '--frozen']
    run(command, cwd=path)
    if project == 'site':
        run([sys.executable, 'tools/build_site.py'])


def test_project(project):
    if project == 'tools':
        run(['uv', 'run', '--project', str(ROOT / '.site'), '--frozen', 'python', '-m', 'unittest', 'discover', '-s', 'tools', '-p', 'test_*.py'])
        return
    path = projects()[project]
    if project == 'site':
        raise ValueError('站点请用 check 和 build；没有单独的 site 测试。')
    if (path / 'package.json').is_file():
        scripts = json.loads((path / 'package.json').read_text())['scripts']
        env = dict(os.environ)
        env['SUPPORT_OPENAI_MODEL'] = ''
        for script in ('typecheck', 'lint', 'test'):
            if script in scripts:
                command = ['npm', 'test'] if script == 'test' else ['npm', 'run', script]
                run(command, cwd=path, env=env)
    else:
        run(['uv', 'run', '--frozen', 'pytest', '-q'], cwd=path)
        if project == 'agent':
            run(['uv', 'run', '--frozen', 'python', '-m', 'unittest', 'discover', '-s', 'http_analyzer/tests'], cwd=path)


def doctor(project):
    paths = list(projects().values()) if project == 'all' else [projects()[project]]
    node_needed = any((path / 'package.json').is_file() for path in paths)
    python_needed = any((path / 'pyproject.toml').is_file() for path in paths)
    required = ['git'] + (['uv'] if python_needed else []) + (['node', 'npm'] if node_needed else [])
    if project in ('site', 'all'):
        required.append('d2')
    failed = False
    for tool in required:
        found = shutil.which(tool)
        print(f'{"OK" if found else "MISSING"} {tool}: {found or "请按项目 skill 的 references/operations.md 安装"}')
        failed |= not bool(found)
    if node_needed and shutil.which('node'):
        version = subprocess.check_output(['node', '--version'], text=True, timeout=10).strip()
        supported = int(version.lstrip('v').split('.')[0]) >= 24
        print(f'{"OK" if supported else "FAIL"} Node {version}，基线为 24')
        failed |= not supported
    if project in ('site', 'all'):
        present = has_private_rules()
        print(f'{"OK" if present else "MISSING"} 私有发布规则（只检查存在性，不显示内容）')
        failed |= not present
        print('INFO d2 基线版本见 .github/workflows/pages.yml；Python 由 uv 按锁文件恢复。')
    if project in ('interview-platform-node', 'all'):
        print('INFO Docker Compose 仅完整 platform 集成实验需要；本命令不启动容器。')
    print('INFO 本地体检不验证 GitHub 写权限、CI 配置或线上状态；见 .claude/skills/project-maintenance/references/operations.md 的发布验收。')
    return int(failed)


class PublishedLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []
        self.canonical = None

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.hrefs.extend(value for name, value in attrs if name == 'href' and value)
        elif tag == 'link':
            attributes = dict(attrs)
            if attributes.get('rel') == 'canonical':
                self.canonical = attributes.get('href')


def verify_site():
    build = ROOT / '.site/build'
    if not (build / 'index.html').is_file():
        raise ValueError('站点产物不存在，请先构建。')
    maintenance = re.compile(
        r'(?<![\w.-])(?:MAINTAINING\.(?:html|md)|tools/maintain\.py)(?![\w./-])'
        r'|\.claude/skills/project-maintenance(?![\w.-])|<!-- project-maintenance:'
    )
    home = PublishedLinks()
    home.feed((build / 'index.html').read_text(encoding='utf-8'))
    site_url = (os.environ.get('KB_SITE_URL') or 'http://localhost/').rstrip('/') + '/'
    if home.canonical:
        site_url = urljoin(home.canonical, './')
    context_urls = {urlsplit(urljoin(site_url, name)) for name in ('CLAUDE.md', 'CLAUDE.html')}
    for path in build.rglob('*'):
        relative = path.relative_to(build)
        if ('.claude' in relative.parts or path.stem == 'MAINTAINING'
                or 'project-maintenance' in relative.parts
                or relative.as_posix() in ('CLAUDE.md', 'CLAUDE.html')):
            raise ValueError('项目维护文件混入站点：' + str(relative))
        if path.is_file() and path.suffix in ('.html', '.json', '.md'):
            text = path.read_text(encoding='utf-8')
            if maintenance.search(text):
                raise ValueError('项目维护入口混入站点正文或搜索索引：' + str(relative))
            if path.suffix == '.html':
                links = PublishedLinks()
                links.feed(text)
                page_url = urljoin(site_url, relative.as_posix())
                for href in links.hrefs:
                    target = urlsplit(urljoin(page_url, href))._replace(query='', fragment='')
                    if target in context_urls:
                        raise ValueError('项目上下文入口混入站点链接：' + str(relative))
    print('OK 项目维护内容未进入站点产物或搜索索引')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    names = list(projects())
    for name in ('doctor', 'setup'):
        item = sub.add_parser(name)
        item.add_argument('--project', choices=names + ['all'], default='site')
    item = sub.add_parser('test')
    item.add_argument('--project', choices=['tools'] + [name for name in names if name != 'site'] + ['all'], default='tools')
    item = sub.add_parser('matrix', help='按工程 manifest 生成 CI 矩阵')
    item.add_argument('--kind', choices=['node', 'python'], required=True)
    item.add_argument('--include-ml', action='store_true')
    sub.add_parser('check', help='维护测试、衔接、私有发布检查、全部课程图')
    sub.add_parser('build', help='要求私有规则，调用与 Pages 相同的构建脚本')
    sub.add_parser('verify-site', help='检查产物和搜索索引不包含项目维护内容')
    sub.add_parser('test-context', help='真实 CLI 离线加载正负例，不评估模型选择')
    item = sub.add_parser('audit-gates', help='只读回读 required checks、绕过与工作流触发条件')
    item.add_argument('--repo', default='advence-liz/agent-learning')
    item.add_argument('--branch', default='main')
    item = sub.add_parser('serve', help='仅在 loopback 预览已有静态产物')
    item.add_argument('--port', type=int, default=8001)
    args = parser.parse_args(argv)
    try:
        if args.command == 'verify-site':
            return verify_site()
        if args.command == 'test-context':
            run(['node', '--test', '--test-concurrency=1', 'tools/test_context_runtime.cjs'], timeout=600)
            return 0
        if args.command == 'audit-gates':
            run(['uv', 'run', '--project', str(ROOT / '.site'), '--frozen', 'python',
                 'tools/audit_gates.py', '--repo', args.repo, '--branch', args.branch], timeout=600)
            return 0
        if args.command == 'matrix':
            manifest = 'package.json' if args.kind == 'node' else 'pyproject.toml'
            selected = sorted(name for name, path in projects().items() if name != 'site' and (path / manifest).is_file() and (args.include_ml or name != 'ml'))
            print(json.dumps({'project': selected}))
            return 0
        if args.command == 'doctor':
            return doctor(args.project)
        if args.command == 'setup':
            for project in names if args.project == 'all' else [args.project]:
                setup(project)
        elif args.command == 'test':
            selected = ['tools'] + [name for name in names if name != 'site'] if args.project == 'all' else [args.project]
            for project in selected:
                test_project(project)
        elif args.command in ('check', 'build'):
            if not has_private_rules():
                print('FAIL 缺少私有发布规则。恢复 publish/private-terms.txt 或注入 KB_PRIVATE_TERMS；不要用跳过检查冒充可发布。', file=sys.stderr)
                return 1
            if args.command == 'check':
                test_project('tools')
                for script in ('check_path.py', 'check_publish.py', 'check_diagrams.py'):
                    run([sys.executable, 'tools/' + script])
            else:
                env = dict(os.environ)
                env.setdefault('KB_REPO_URL', 'https://github.com/advence-liz/agent-learning')
                run(['bash', 'tools/build_pages.sh'], env=env)
        elif args.command == 'serve':
            if not (ROOT / '.site/build/index.html').is_file():
                print('FAIL 请先运行 python3 tools/maintain.py build。', file=sys.stderr)
                return 1
            run([sys.executable, '-m', 'http.server', str(args.port), '--bind', '127.0.0.1', '--directory', str(ROOT / '.site/build')])
    except (FileNotFoundError, ValueError) as error:
        print(f'FAIL {error}', file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        return error.returncode
    except subprocess.TimeoutExpired:
        print('FAIL 单步超过 1800 秒，已停止；请检查该步骤的依赖、网络或进程。', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == '__main__':
    sys.exit(main())

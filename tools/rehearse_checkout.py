"""从已提交快照、空 HOME 与空依赖缓存恢复站点和最小离线工程。"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from maintain import has_private_rules, run

ROOT = Path(__file__).resolve().parents[1]


def clean_environment(directory):
    return {
        'PATH': os.environ['PATH'],
        'HOME': str(directory / 'home'),
        'UV_CACHE_DIR': str(directory / 'uv-cache'),
        'npm_config_cache': str(directory / 'npm-cache'),
        'KB_PRIVATE_TERMS': os.environ.get('KB_PRIVATE_TERMS', ''),
        'NEXT_TELEMETRY_DISABLED': '1',
        'PYTHONUTF8': '1',
    }


def main():
    if not has_private_rules() or not os.environ.get('KB_PRIVATE_TERMS', '').strip():
        raise ValueError('请通过 KB_PRIVATE_TERMS 注入规则；演练不会复制本机私有文件')
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True, timeout=10).strip():
        raise ValueError('请先提交本次改动；演练只恢复 HEAD 中已提交的文件')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, timeout=10).strip()
    with tempfile.TemporaryDirectory(prefix='kb-clean-machine-') as temporary:
        directory = Path(temporary)
        checkout = directory / 'restored checkout'
        checkout.mkdir()
        (directory / 'home').mkdir()
        archive = directory / 'source.tar'
        run(['git', 'archive', '--format=tar', '--output=' + str(archive), 'HEAD'])
        run(['tar', '-xf', str(archive), '-C', str(checkout)])
        env = clean_environment(directory)
        env['KB_REPO_REF'] = commit
        assert not (checkout / '.site/.venv').exists()
        assert not (checkout / 'publish/private-terms.txt').exists()
        for command in (
            ['doctor'], ['setup'], ['check'], ['build'],
            ['setup', '--project', 'algorithm-node'], ['test', '--project', 'algorithm-node'],
        ):
            run([sys.executable, 'tools/maintain.py', *command], cwd=checkout, env=env)
        skill = checkout / '.claude/skills/project-maintenance'
        assert (skill / 'SKILL.md').is_file()
        assert (skill / 'references/operations.md').is_file()
        assert (checkout / 'CLAUDE.md').is_file()
        for name in ('course-home.md', 'paired-examples.md'):
            assert (checkout / '.claude/rules' / name).is_file()
        assert not (checkout / 'MAINTAINING.md').exists()
        run([sys.executable, 'tools/maintain.py', 'verify-site'], cwd=checkout, env=env)
        print(f'PASS clean recovery: {commit}; empty HOME/cache, path containing spaces, full site and offline example')
    return 0


if __name__ == '__main__':
    sys.exit(main())

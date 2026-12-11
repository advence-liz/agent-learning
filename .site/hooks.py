"""MkDocs hook。

on_config：按 curriculum.json 生成 Agent 与独立栏目，只收已存在的章节；
           `mkdocs serve` 重建时会重新读取课程清单。
on_nav：限制页脚「上一页 / 下一页」留在当前栏目。
on_page_markdown：渲染前改写 markdown（源文件不动）：
  1. `<details>` → `<details markdown="1">`，让折叠答案里的 markdown 也被渲染（配合 md_in_html）
  2. 指向 code/ 下源码的相对链接：
     - 本地：vscode://file/ 绝对路径，点击直接在 VS Code 打开
     - 发布（设了 KB_REPO_URL）：GitHub 上对应文件的 blob 链接
  3. 发布时把本机绝对路径收成 `~`（知识库根目录收成仓库内相对路径）
  4. 每个 ```d2 代码块开头插入 D2_STYLE，统一全站图的样式（源文件里只写结构）
on_post_page：给 d2 渲染出的 SVG 定宽——不放大，最多缩到 D2_MIN_SCALE，再宽就横向滚动
  （插件输出的 SVG 默认撑满正文：小图被放大成大字，宽图缩到字看不清）

发布模式由环境变量控制（CI 里设置，见 .github/workflows/pages.yml）：
  KB_REPO_URL  仓库地址，如 https://github.com/<user>/<repo>
  KB_REPO_REF  链接指向的提交或分支，默认 main
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 指向站点外仓库文件的链接：配套代码 + 根目录的 STYLE.md
CODE_LINK = re.compile(r'\]\(((?:\.\./)+[^)#\s]+)(#[^)]*)?\)')
REPO_URL = os.environ.get('KB_REPO_URL', '').rstrip('/')
REPO_REF = os.environ.get('KB_REPO_REF', 'main')
KB_ROOT_PATH = re.compile(r'/Users/[^/\s`"\')]+/(?:[^/\s`"\')]+/)*agent-learn/')
HOME_PATH = re.compile(r'/Users/[^/\s`"\')]+')
D2_FENCE = re.compile(r'^([ \t]*)```d2[ \t]*\n', re.M)
# 连线标签默认是斜体，中文斜体难看；节点统一小圆角
D2_STYLE = [
    '(** -> **)[*].style.italic: false',
    '(** -> **)[*].style.font-size: 14',
    '**.style.border-radius: 6',
]
D2_SVG = re.compile(r'(<div class="d2-(?:light|dark)"><svg )([^>]*?viewBox="0 0 ([\d.]+) [\d.]+")')
D2_MIN_SCALE = 0.75

# 部分的顺序和标题来自 tools/parts.py（与 README 共用，唯一来源）
import sys
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from parts import AGENT_PARTS, ALGORITHM_PART, BACKEND_PART, OPERATIONS_PART, INDEPENDENT_PARTS, BY_ID, chapter_groups, nav_label  # noqa: E402
from project_docs import PROJECT_PAGE_PATHS, PROJECT_TAB, PROJECTS  # noqa: E402


def on_config(config, **kwargs):
    with open(os.path.join(ROOT, 'curriculum.json'), encoding='utf-8') as source:
        curriculum = json.load(source)

    def part_items(part):
        items = []
        for section, chapters in chapter_groups(curriculum, part):
            pages = [
                {('📖 ' if c['kind'] == 'note' else '') + c['title']: c['out']}
                for c in chapters if os.path.isfile(os.path.join(ROOT, c['out']))
            ]
            if section and pages:
                items.append({section: pages})
            else:
                items.extend(pages)
        return items

    agent = []
    guide = 'p0-core/00-guide.md'
    if os.path.isfile(os.path.join(ROOT, guide)):
        agent.append({'Agent 导读': guide})
    for part in AGENT_PARTS:
        items = part_items(part)
        if items:
            agent.append({nav_label(part): items})

    nav = [{'首页': 'index.md'}]
    if agent:
        nav.append({'Agent 研发': agent})
    for part in INDEPENDENT_PARTS:
        if items := part_items(part):
            nav.append({nav_label(part): items})
    nav.append({PROJECT_TAB: [
        {project.title: [{title: path} for title, path in project.pages]} for project in PROJECTS
    ]})
    config['nav'] = nav
    return config


def on_nav(nav, **kwargs):
    def tab(item):
        while item.parent is not None:
            item = item.parent
        return item

    for page in nav.pages:
        for attr in ('previous_page', 'next_page'):
            neighbor = getattr(page, attr)
            if neighbor is not None and tab(page) is not tab(neighbor):
                setattr(page, attr, None)
    return nav


def on_page_context(context, page, config, nav, **kwargs):
    if not page.is_homepage:
        return

    # Read the first published page per part from MkDocs, not from hard-coded URLs.
    urls = {}
    for chapter in nav.pages:
        part = chapter.file.src_uri.split('/', 1)[0]
        if part in BY_ID:
            urls.setdefault(part, chapter.url)
    entries = {}
    for part, url in urls.items():
        _, number, title, _, _, track = BY_ID[part]
        entries[part] = dict(number=number, title=title, url=url, track=track)

    context['course_tracks'] = {
        track: [entries[part] for part in AGENT_PARTS if part in entries and entries[part]['track'] == track]
        for track in ('main', 'elective')
    }
    context['course_starts'] = [
        dict(label=label, url=entries[part]['url'])
        for part, label in (
            ('p2-agent-basics', '从零做一个 Agent'),
            ('p4-mini-cc', '手搓 mini Claude Code'),
            ('p7-interview', '准备 Agent 面试'),
        )
        if part in entries
    ]
    context['course_algorithm'] = entries.get(ALGORITHM_PART)
    context['course_backend'] = entries.get(BACKEND_PART)
    context['course_operations'] = entries.get(OPERATIONS_PART)
    context['course_lectures'] = entries.get('p8-technical-lectures')
    pages_by_source = {chapter.file.src_uri: chapter.url for chapter in nav.pages}
    context['course_projects'] = [dict(title=p.title, url=pages_by_source[p.start])
                                  for p in PROJECTS if p.start in pages_by_source]


def on_page_markdown(markdown, page, **kwargs):
    if page.file.src_uri == 'index.md':
        markdown = re.sub(r'<!-- project-maintenance:start -->.*?<!-- project-maintenance:end -->', '', markdown, flags=re.S)
    markdown = re.sub(r'<details>', '<details markdown="1">', markdown)
    src_dir = os.path.dirname(os.path.join(ROOT, page.file.src_uri))

    def code_link(m):
        path = os.path.normpath(os.path.join(src_dir, m.group(1)))
        rel = os.path.relpath(path, ROOT)
        if rel in PROJECT_PAGE_PATHS or not (rel.startswith('code/') or rel == 'STYLE.md'):
            return m.group(0)
        line_no = None
        if m.group(2) and re.fullmatch(r'#L(\d+)', m.group(2)):
            line_no = m.group(2)[2:]
        if REPO_URL:
            rel = os.path.relpath(path, ROOT)
            return f'](%s/blob/%s/%s%s)' % (REPO_URL, REPO_REF, rel, f'#L{line_no}' if line_no else '')
        return f'](vscode://file{path}{":" + line_no if line_no else ""})'

    markdown = CODE_LINK.sub(code_link, markdown)
    markdown = D2_FENCE.sub(lambda m: m.group(0) + ''.join(f'{m.group(1)}{line}\n' for line in D2_STYLE), markdown)
    if REPO_URL:
        # 正文里写死的是作者本机路径（不是 CI 机器的路径），按 macOS 家目录格式匹配
        markdown = KB_ROOT_PATH.sub('', markdown)
        markdown = HOME_PATH.sub('~', markdown)
    return markdown


def on_post_page(output, **kwargs):
    def sized(m):
        w = float(m.group(3))
        style = f'display:block;margin:0 auto;height:auto;max-width:none;width:clamp({w * D2_MIN_SCALE:.0f}px,100%,{w:.0f}px)'
        return f'{m.group(1)}style="{style}" {m.group(2)}'

    output = D2_SVG.sub(sized, output)
    return output.replace('<div class="d2">', '<div class="d2" style="overflow-x:auto">')

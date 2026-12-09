"""生成 MkDocs 站点配置：.site/mkdocs.yml + .site/docs/（指向各章节目录的软链接）。

新增/改章节后重跑：python3 tools/build_site.py
本地预览：cd .site && uv run mkdocs serve   →  http://127.0.0.1:8000
"""
import json, os
from project_docs import PROJECT_DOC_DIRS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, '.site')
DOCS = os.path.join(SITE, 'docs')
cur = json.load(open(os.path.join(ROOT, 'curriculum.json')))

# docs/ 只链接课程章节、首页和站点样式，不暴露 .crawl/ 等原站抓取内容
# （nav 的栏目与分组由 .site/hooks.py 生成）
os.makedirs(DOCS, exist_ok=True)
links = {p: os.path.join(ROOT, p) for p in dict.fromkeys(c['part'] for c in cur)}
links['index.md'] = os.path.join(ROOT, 'README.md')
legacy = os.path.join(DOCS, 'MAINTAINING.md')
if os.path.islink(legacy):
    os.remove(legacy)
elif os.path.lexists(legacy):
    raise ValueError('旧维护页位置不是生成软链接，请先核对并移走：' + legacy)
links['stylesheets'] = os.path.join(SITE, 'stylesheets')
links.update((path, os.path.join(ROOT, path)) for path in PROJECT_DOC_DIRS)
for name, target in links.items():
    path = os.path.join(DOCS, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.islink(path):
        os.remove(path)
    if not os.path.exists(target):
        os.makedirs(target, exist_ok=True)  # 还没开写的部分先建空目录
    os.symlink(target, path)


yml = f"""# 由 tools/build_site.py 生成，不要手改
site_name: 开发学习知识库
site_url: !ENV [KB_SITE_URL, '']   # GitHub Pages 构建时由 CI 设置
docs_dir: docs
site_dir: build
use_directory_urls: false
theme:
  name: material
  custom_dir: overrides
  language: zh
  features:
    - navigation.tabs
    - navigation.tabs.sticky
    - navigation.footer
    - navigation.top
    - navigation.indexes
    - toc.follow
    - search.highlight
    - search.suggest
    - content.code.copy
    - content.tabs.link   # 同名标签页全站联动：选一次 Python，所有代码块都切到 Python
  palette:
    - media: "(prefers-color-scheme: light)"
      scheme: default
      primary: indigo
      toggle: {{icon: material/brightness-7, name: 切换到暗色}}
    - media: "(prefers-color-scheme: dark)"
      scheme: slate
      primary: indigo
      toggle: {{icon: material/brightness-4, name: 切换到亮色}}
plugins:
  - search:
      lang: [zh, en]
  - d2:   # ```d2 代码块在构建时渲染成内联 SVG；亮/暗主题各出一份，跟随站点配色切换
      layout: elk
      theme: 0
      dark_theme: 200
      pad: 20
hooks:
  - hooks.py   # on_config 里按 curriculum.json 动态生成 nav
markdown_extensions:
  - toc: {{permalink: true}}
  - tables
  - admonition
  - attr_list
  - md_in_html
  - footnotes
  - pymdownx.details
  - pymdownx.highlight: {{anchor_linenums: true}}
  - pymdownx.inlinehilite
  - pymdownx.tasklist: {{custom_checkbox: true}}
  - pymdownx.arithmatex: {{generic: true}}
  - pymdownx.superfences   # ```d2 围栏由 d2 插件自己注册
  - pymdownx.tabbed: {{alternate_style: true}}   # 代码的 Node / Python 两个版本，第一个标签页（Node）默认展开
extra_css:
  - stylesheets/sidebar.css
extra_javascript:
  - https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-mml-chtml.js
"""

open(os.path.join(SITE, 'mkdocs.yml'), 'w').write(yml)
print('mkdocs.yml + docs/ symlinks written')

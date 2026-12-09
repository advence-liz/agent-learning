---
paths:
  - .site/hooks.py
  - .site/overrides/**/*.html
  - .site/overrides/assets/stylesheets/course-preview.css
  - tools/build_readme.py
---
# 首页首屏与折叠参考是两层内容

适用场景：修改首页、页面转换或 README 生成内容时。

- 首页首屏由 [course-home 模板](../../.site/overrides/partials/course-home.html) 渲染；README 正文在首页的折叠参考区，不等同于首屏布局。
- 折叠区仍承载课程锚点和可搜索正文；调整首屏时保留其深链接语义，不能把视觉上收起的内容当成无用内容删除。
- 课程、栏目与独立实战讲义的修改来源见 [维护参考的来源表](../skills/project-maintenance/references/operations.md#develop)，不在这里维护第二份配置清单或构建流程。

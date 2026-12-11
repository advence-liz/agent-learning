"""Registry for standalone project pages: navigation, source mounts and publication checks."""
from dataclasses import dataclass

PROJECT_TAB = '实战项目'


@dataclass(frozen=True)
class Project:
    title: str
    docs: str
    summary: str
    lessons: tuple[tuple[str, str], ...] = ()

    @property
    def start(self):
        return f'{self.docs}/index.md'

    @property
    def pages(self):
        return (('项目首页', self.start),) + tuple(
            (title, f'{self.docs}/{name}') for title, name in self.lessons
        )


PROJECTS = (
    Project('AI 客服实战', 'code/ai-support-lab/docs',
            '独立运行 LangChain.js 与 Vercel AI SDK 客服，练引用、查单、工单与故障恢复。', (
                ('课前：运行客服', '00-prework.md'),
                ('课堂：跟读源码', '01-code-walkthrough.md'),
                ('实验：故障与恢复', '02-failure-lab.md'),
                ('面试：系统设计', '03-system-design.md'),
            )),
    Project('Research Agent', 'code/interview-node/docs',
            '先跑手写研究 Agent，再对照 LangGraph 工程版的审批、恢复与产物发布。', (
                ('源码对照：恢复与审批', '01-compare.md'),
            )),
    Project('Mini Coding Agent', 'code/mini_cc-node/docs',
            '离线跑通命令行 Agent，再用 21 章递进课程拆解其运行时。'),
    Project('服务运维实验室', 'code/service-ops-lab/docs',
            '运行本地 API 与 worker，验证幂等、背压、指标、备份与重启恢复，不依赖云或模型。', (
                ('六关实操与验收', '01-lab-path.md'),
            )),
)
PROJECT_DOC_DIRS = tuple(project.docs for project in PROJECTS)
PROJECT_PAGE_PATHS = frozenset(path for project in PROJECTS for _, path in project.pages)

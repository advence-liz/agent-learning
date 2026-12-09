"""用 YAML 语义校验项目路径规则，不模拟 Agent 的加载器。"""
from pathlib import Path
import re

import yaml


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise ValueError('规则元数据的字段必须是唯一字符串')
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def parse_rule(text):
    match = re.match(r'\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)(.*)\Z', text, re.S)
    if not match:
        raise ValueError('路径规则缺少 YAML frontmatter')
    try:
        metadata = yaml.load(match.group(1), Loader=UniqueLoader)
    except yaml.YAMLError as error:
        raise ValueError('规则 YAML 无效') from error
    if not isinstance(metadata, dict) or set(metadata) != {'paths'}:
        raise ValueError('规则元数据只接受 paths；适用场景放在正文')
    paths = metadata['paths']
    if isinstance(paths, str):
        paths = [part.strip() for part in paths.split(',')]
    if not isinstance(paths, list) or not paths:
        raise ValueError('paths 必须是非空字符串列表或逗号分隔字符串')
    for pattern in paths:
        if (not isinstance(pattern, str) or not pattern.strip()
                or Path(pattern).is_absolute() or '..' in Path(pattern).parts
                or pattern in ('*', '**', '**/*', '**/*.md')):
            raise ValueError('规则路径必须限定仓库内模块：' + str(pattern))
    if not match.group(2).strip():
        raise ValueError('路径规则缺少正文')
    return paths, match.group(2)

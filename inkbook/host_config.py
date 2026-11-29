"""Merge one local MCP registration without reserializing other host settings."""
import codecs
import json
import re


def document(raw):
    source = raw.decode("utf-8-sig")
    newline = re.search(r"\r\n|\n|\r", source)
    return source, newline.group() if newline else "\n"


def encoded(source, original):
    bom = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b""
    return bom + source.encode("utf-8")


def merge_codex(raw, server, snippet):
    try:
        import tomllib
    except ImportError:  # Python 3.10
        import tomli as tomllib
    source, newline = document(raw)
    try:
        servers = tomllib.loads(source).get("mcp_servers", {})
        if not isinstance(servers, dict):
            raise ValueError("config.toml 中的 mcp_servers 应为表")
        if "inkbook" in servers:
            current = servers["inkbook"]
            if (isinstance(current, dict) and current.get("enabled", True)
                    and all(current.get(k) == v for k, v in server.items())):
                return raw
            raise ValueError("已有不同的 inkbook 注册，请核对笔记目录。用 --show 查看本次设置。")
        gap = newline if source and not source.endswith(("\r", "\n")) else ""
        updated = source + gap + snippet.replace("\n", newline) + newline
        # An inline TOML table may be sealed against new subtables.
        tomllib.loads(updated)
    except tomllib.TOMLDecodeError as error:
        raise ValueError("当前 config.toml 无法直接合并，请用 --show 查看设置。") from error
    return encoded(updated, raw)


def deepseek_patch(server):
    import yaml
    row = {"id": "mcp-inkbook", "name": "@deepseek-ai/dsh-mcp-client",
           "config": {"serverName": "inkbook", "transport": "stdio", **server}}
    return yaml.safe_dump([{"insert": [row]}], allow_unicode=True, sort_keys=False)


def merge_deepseek(raw, snippet):
    import yaml
    source, newline = document(raw)
    # BaseLoader reads !!js and other Cordis tags as data. Preserve their source verbatim.
    try:
        root = yaml.compose(source, Loader=yaml.BaseLoader)
        existing = yaml.load(source, Loader=yaml.BaseLoader)
    except yaml.YAMLError as error:
        raise ValueError("cordis.patch.yml 解析失败，请用 --show 查看要合并的配置。") from error
    patch, = yaml.safe_load(snippet)
    row, = patch["insert"]
    operations = existing or []
    if root is not None and not isinstance(root, yaml.SequenceNode):
        if not isinstance(root, yaml.ScalarNode) or root.value != "":
            raise ValueError("cordis.patch.yml 须为 Cordis 操作列表，请核对后再接入。")
    matches = []
    for operation in operations:
        inserted = operation.get("insert", []) if isinstance(operation, dict) else []
        if isinstance(inserted, dict):
            inserted = [inserted]
        if not isinstance(inserted, list):
            continue
        for other in inserted:
            if not isinstance(other, dict):
                continue
            cfg = other.get("config")
            named = isinstance(cfg, dict) and cfg.get("serverName") == "inkbook"
            if other.get("id") == row["id"] or named:
                matches.append(other)
    if matches == [row]:
        return raw
    if matches:
        raise ValueError("DeepSeek Harness 已有不同的 inkbook 注册。请用 --show 核对现有设置。")
    if isinstance(root, yaml.SequenceNode) and root.flow_style:
        # Insert after the last value, before a possible trailing comma, comment or ']'.
        pos = root.value[-1].end_mark.index if root.value else root.end_mark.index - 1
        addition = (", " if root.value else "") + json.dumps(patch, ensure_ascii=False)
    else:
        pos = root.end_mark.index if root is not None else len(source)
        prefix = newline if pos and source[pos-1] not in "\r\n" else ""
        indent = root.start_mark.column if isinstance(root, yaml.SequenceNode) else 0
        addition = prefix + "".join(" " * indent + line + newline for line in snippet.splitlines())
    updated = source[:pos] + addition + source[pos:]
    try:
        if yaml.load(updated, Loader=yaml.BaseLoader) != [*operations, patch]:
            raise ValueError("合并后会改变已有 Cordis 操作，请用 --show 手动添加。")
    except yaml.YAMLError as error:
        raise ValueError("无法在现有 Cordis 文档中自动插入配置，请用 --show 手动添加。") from error
    return encoded(updated, raw)

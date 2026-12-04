import argparse
import hashlib
import importlib
import json
import os
from collections import Counter
from functools import cache
from pathlib import Path
import re
import subprocess
import sys

from tree_sitter import Language, Parser

BASELINE = Path(".comment-baseline.json")
GENERATED = {
    "ansible/inventories/development.yml", "ansible/inventories/emqx.yml",
    "ansible/inventories/hermes.yml", "ansible/inventories/k3s-nodes.yml",
    "ansible/inventories/llm.yml", "ansible/inventories/zigbee2mqtt.yml",
    "kubernetes/clusters/production/flux-system/gotk-components.yaml",
    "kubernetes/clusters/production/flux-system/gotk-sync.yaml",
}
GRAMMARS = {
    ".yaml": "yaml", ".yml": "yaml", ".py": "python", ".sh": "bash",
    ".tf": "hcl", ".hcl": "hcl", ".tfvars": "hcl", ".mjs": "javascript",
    ".js": "javascript", ".json": "json", ".jsonc": "json", ".html": "html",
    ".toml": "toml",
}
HASH_CONFIGS = {
    ".cfg", ".conf", ".env", ".service", ".timer", ".nmconnection", ".repo",
    ".d", ".src", ".gufo",
}
INI_CONFIGS = {".cfg", ".service", ".timer", ".nmconnection", ".repo"}
DIRECTIVE = re.compile(
    rb"(?:# yaml-language-server: \$schema=https?://\S+|"
    rb"# renovate: datasource=\S+ depName=\S+(?: registryUrl=\S+)?(?: digest=true)?|"
    rb"# renovate-apollo-backend: branch=main|"
    rb"# (?:checkov:skip=CKV_[A-Z0-9_]+:[^\n]+|"
    rb"noqa(?::)? [A-Z]+\d+(?:, ?[A-Z]+\d+)*|"
    rb"noqa(?::)? [a-z]+(?:-[a-z]+)+(?: -- [^\n]+)?|"
    rb"shellcheck (?:disable=SC\d+(?:,SC\d+)*|source=\S+)|"
    rb"yamllint (?:disable|enable|disable-line)(?: rule:[a-z-]+)*|"
    rb"BEGIN oh-my-opencode-slim worktrees|END oh-my-opencode-slim worktrees)|"
    rb"#(?:cloud-config|version=RHEL\d+|include(?: if exists)?\s+\S+)|"
    rb"# (?:syntax=\S+|-\*- coding: [-\w]+ -\*-))"
)
JINJA = re.compile(rb"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}", re.S)
LINE_COMMENT = re.compile(rb"^[ \t]*(#[^\n]*)", re.M)
INI_COMMENT = re.compile(rb"^[ \t]*([#;][^\n]*)", re.M)
ALLOY_COMMENT = re.compile(rb"^[ \t]*(//[^\n]*)", re.M)
SQL_COMMENT = re.compile(rb"^[ \t]*(--[^\n]*)", re.M)
SHEBANG = re.compile(rb"#![ \t]*/\S+(?:[ \t]+[^\n]+)?")
SCRIPT_COMMAND = re.compile(rb"(?:exec\s+)?(?:python[\d.]*|(?:ba)?sh)\b|ssh\s+[^\n]+\b(?:ba)?sh -s\b")


@cache
def parser(language):
    module = importlib.import_module(f"tree_sitter_{language}")
    return Parser(Language(module.language()))


def language_for(path):
    if path.name in {"profile", "bashrc"}:
        return "bash"
    if path.name in {"meta-data", ".yamllint", "user-data.template"}:
        return "yaml"
    if path.suffixes[-2:] == [".conf", ".template"] or path.name == "ks.cfg.template":
        return "hash"
    if path.name in {"CODEOWNERS", ".gitignore", ".ignore"} or path.name.startswith("Dockerfile"):
        return "hash"
    if path.suffix == ".patch":
        return "patch"
    if path.suffix in INI_CONFIGS:
        return "ini"
    if path.suffix in HASH_CONFIGS:
        return "hash"
    return GRAMMARS.get(path.suffix)


def walk(node):
    stack = [node]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.named_children))


def embedded_yaml_language(path, node, body):
    ancestor = node.parent
    while ancestor and ancestor.type not in {"block_mapping_pair", "block_sequence_item"}:
        ancestor = ancestor.parent
    key_node = ancestor.child_by_field_name("key") if ancestor else None
    key = key_node.text.decode().strip("\"'") if key_node else ""
    if key in {"run", "shell", "ansible.builtin.shell", "script"}:
        return "bash"
    if key in {"patch", "values"}:
        return "yaml"
    if key == "content" and "/alloy/install/" in path:
        return "alloy"
    if key == "content" and path.startswith("ansible/"):
        return "hash"
    if key == "expression" and "/authentik/" in path:
        return "python"
    if "." in key:
        return language_for(Path(key)) or {".sql": "sql"}.get(Path(key).suffix)
    if ancestor and ancestor.type == "block_sequence_item" and re.match(
        rb"(?:#!|set -[a-z]+\b|exec (?:python[\d.]*|bash|sh)\b)", body.lstrip()
    ):
        return "bash"
    return None


def scan(path, language, data, offset=0):
    if language in {"hash", "ini", "alloy", "sql"}:
        pattern = {"hash": LINE_COMMENT, "ini": INI_COMMENT, "alloy": ALLOY_COMMENT, "sql": SQL_COMMENT}[language]
        for match in pattern.finditer(data):
            yield offset + match.start(1), offset + match.end(1)
        return
    if language == "patch":
        patched_language = None
        for match in re.finditer(rb"^([^\n]*)", data, re.M):
            line = match[1]
            if line.startswith(b"+++ "):
                name = Path(line[4:].decode())
                patched_language = language_for(name) or ("javascript" if name.suffix in {".cpp", ".c", ".h"} else None)
            elif line.startswith(b"+") and patched_language:
                yield from scan(path, patched_language, line[1:], offset + match.start(1) + 1)
        return
    if not language:
        return
    for node in walk(parser(language).parse(data).root_node):
        if node.type == "comment":
            yield offset + node.start_byte, offset + node.end_byte
        elif language == "yaml" and node.type == "block_scalar" and node.text.startswith(b"|"):
            header, sep, body = node.text.partition(b"\n")
            inner = embedded_yaml_language(path, node, body)
            if sep and inner:
                yield from scan(path, inner, body, offset + node.start_byte + len(header) + 1)
        elif language == "html" and node.type == "script_element":
            script = next((child for child in node.named_children if child.type == "raw_text"), None)
            if script:
                yield from scan(path, "javascript", script.text, offset + script.start_byte)
        elif language == "bash" and node.type == "heredoc_redirect":
            body = next((child for child in node.named_children if child.type == "heredoc_body"), None)
            command = node.parent.child_by_field_name("body")
            if command is None:
                command = next((child for child in node.parent.named_children if child.type == "command"), None)
            if body and command and SCRIPT_COMMAND.match(command.text):
                inner = "python" if re.match(rb"(?:exec\s+)?python[\d.]*\b", command.text) else "bash"
                yield from scan(path, inner, body.text, offset + body.start_byte)


def comments(path, data, *, directives=False, protected=False):
    if not protected and (path in GENERATED or path.endswith((".sops.yaml", ".sops.yml")) and path != ".sops.yaml"):
        return
    name = Path(path)
    lang = language_for(name)
    spans = []
    source = data
    if name.suffix == ".j2":
        name = name.with_suffix("")
        lang = "json" if name.name.startswith("50unattended-upgrades") else language_for(name) or "hash"

        def mask(match):
            is_comment = match[0].startswith(b"{#")
            if is_comment:
                spans.append(match.span())
            return re.sub(rb"[^\r\n]", b"x" if match[0].startswith(b"{{") else b" ", match[0])

        source = JINJA.sub(mask, data)
    elif name.suffix == ".template" and lang == "yaml":
        source = data.replace(b"{{SSH_KEYS}}", b"    - xxxxxx")
    spans.extend(scan(path, lang, source))
    for start, end in sorted(set(spans)):
        text = data[start:end].rstrip()
        prefix = data[data.rfind(b"\n", 0, start) + 1:start]
        functional = (
            SHEBANG.fullmatch(text) is not None and not prefix.strip()
            or DIRECTIVE.fullmatch(text) is not None
        )
        if directives or not functional:
            yield start, start + len(text), functional


def tracked_sources():
    paths = subprocess.check_output(["git", "ls-files", "--cached", "--deduplicate", "-z"])
    for path in paths.decode().split("\0"):
        if path and path != str(BASELINE) and Path(path).is_file() and not Path(path).is_symlink():
            yield path, Path(path).read_bytes()


def entries():
    for path, data in tracked_sources():
        for start, end, _ in comments(path, data):
            text = data[start:end]
            digest = hashlib.sha256(text).hexdigest()
            yield f"{path}:{digest}", path, data.count(b"\n", 0, start) + 1, text


def main():
    cli = argparse.ArgumentParser(description="Reject new prose comments in tracked source files.")
    cli.add_argument("--list", action="store_true", help="List prose comments with their source locations.")
    cli.add_argument("--prune", action="store_true", help="Remove unused baseline entries; never add entries.")
    cli.add_argument("--base", metavar="REVISION", default=os.environ.get("COMMENT_LINT_BASE", "HEAD"),
                     help="Reject baseline additions relative to this Git revision (default: HEAD).")
    args = cli.parse_args()
    if args.list:
        for _, path, line, text in entries():
            print(f"{path}:{line}: {text.decode()}")
        return 0
    baseline = Counter(json.loads(BASELINE.read_text()))
    if args.base:
        old = subprocess.run(["git", "show", f"{args.base}:{BASELINE}"], capture_output=True, check=False)
        if old.returncode == 0 and baseline - Counter(json.loads(old.stdout)):
            print("Comment baseline may only shrink.", file=sys.stderr)
            return 1
        if old.returncode and subprocess.run(["git", "cat-file", "-e", f"{args.base}^{{commit}}"], check=False).returncode:
            return 1
    seen = Counter()
    failed = False
    for key, path, line, _ in entries():
        seen[key] += 1
        if seen[key] > baseline[key]:
            print(f"{path}:{line}: new prose comment; remove it or document the decision in an ADR", file=sys.stderr)
            failed = True
    if baseline - seen:
        if args.prune and not failed:
            BASELINE.write_text(json.dumps(dict(sorted(seen.items())), indent=2) + "\n")
        else:
            print("Unused baseline entries; run pre-commit run prune-comment-baseline --hook-stage manual --all-files.",
                  file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())

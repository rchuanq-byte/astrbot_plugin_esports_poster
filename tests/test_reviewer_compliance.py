"""Static AST and repository compliance checks matching AstrBotDevs/astr-plugin-reviewer."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_PY_FILES = sorted(
    p for p in REPO_ROOT.rglob("*.py") if "tests" not in p.relative_to(REPO_ROOT).parts
)
ALL_PY_FILES = sorted(REPO_ROOT.rglob("*.py"))


def test_python_310_ast_and_no_311_builtins() -> None:
    assert PLUGIN_PY_FILES, "Expected plugin Python files"
    for py_file in ALL_PY_FILES:
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file), feature_version=(3, 10))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "timeout":
                if isinstance(node.value, ast.Name) and node.value.id == "asyncio":
                    raise AssertionError(f"Forbidden asyncio.timeout in {py_file}")
            if isinstance(node, ast.ImportFrom) and node.module == "datetime":
                imported = {alias.name for alias in node.names}
                assert "UTC" not in imported, f"Python 3.11+ datetime.UTC imported in {py_file}"


def test_strict_logger_and_async_network_rules() -> None:
    forbidden_modules = {"logging", "loguru", "requests", "httpx", "urllib.request"}
    for py_file in PLUGIN_PY_FILES:
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file), feature_version=(3, 10))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden_modules, f"Forbidden import {alias.name} in {py_file}"
                    assert not alias.name.startswith("urllib.request"), f"Forbidden urllib.request in {py_file}"
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert mod not in forbidden_modules, f"Forbidden from-import {mod} in {py_file}"
                assert not mod.startswith(("logging.", "loguru.", "requests.", "httpx.", "urllib.request")), (
                    f"Forbidden submodule {mod} in {py_file}"
                )
                if any(alias.name == "logger" for alias in node.names):
                    assert mod == "astrbot.api", f"logger must come from astrbot.api in {py_file}, got {mod}"



def test_main_star_structure_and_commands() -> None:
    main_src = (REPO_ROOT / "main.py").read_text(encoding="utf-8")
    assert "StarTools.get_data_dir" in main_src
    tree = ast.parse(main_src, filename="main.py", feature_version=(3, 10))

    star_cls = next(
        (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EsportsPosterPlugin"),
        None,
    )
    assert star_cls is not None, "EsportsPosterPlugin class missing in main.py"
    base_names = {b.id for b in star_cls.bases if isinstance(b, ast.Name)}
    assert "Star" in base_names

    method_names = {n.name for n in star_cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert "__init__" in method_names
    assert "terminate" in method_names

    for node in star_cls.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        dec_texts = [ast.unparse(d) for d in node.decorator_list]
        if any("llm_tool" in dt for dt in dec_texts):
            assert not any("permission_type" in dt for dt in dec_texts)
        if any("filter.command" in dt for dt in dec_texts):
            args = node.args.args
            assert len(args) >= 2 and args[0].arg == "self" and args[1].arg == "event", (
                f"Command {node.name} must accept (self, event, ...)"
            )


def test_manifest_schema_logo_and_readme_images() -> None:
    meta_bytes = (REPO_ROOT / "metadata.yaml").read_bytes()
    assert not meta_bytes.startswith(b"\xef\xbb\xbf"), "metadata.yaml must not have UTF-8 BOM"
    meta_txt = meta_bytes.decode("utf-8")
    assert "name: astrbot_plugin_esports_poster" in meta_txt
    assert "version: v1.0.1" in meta_txt
    assert "author: rchuanq-byte" in meta_txt
    assert "display_name: 极简电竞战报海报 (CS2 / 无畏契约 Valorant / 英雄联盟 LOL)" in meta_txt

    import yaml

    meta = yaml.safe_load(meta_txt)
    assert isinstance(meta, dict)
    assert isinstance(meta.get("desc"), str) and "\n" not in meta["desc"].strip()
    searchable = f"{meta['display_name']} {meta['desc']}".lower()
    required_seo_terms = (
        "cs2",
        "counter-strike",
        "5e",
        "完美世界",
        "完美",
        "steam",
        "无畏契约",
        "valorant",
        "瓦罗兰特",
        "瓦",
        "掌瓦",
        "瓦商店",
        "每日商店",
        "商店",
        "英雄联盟",
        "lol",
        "wegame",
        "战绩查询",
        "战绩播报",
        "极简海报",
        "ai锐评",
    )
    for term in required_seo_terms:
        assert term in searchable, f"Market search haystack missing SEO term: {term}"

    tags = set(meta.get("tags") or [])
    for required_tag in ("CS2", "无畏契约", "Valorant", "英雄联盟", "LOL", "每日商店", "WeGame", "战绩播报", "5E", "完美世界", "极简海报"):
        assert required_tag in tags, f"Missing tag in metadata.yaml: {required_tag}"

    schema_txt = (REPO_ROOT / "_conf_schema.json").read_text(encoding="utf-8")
    assert "https://github.com/rchuanq-byte/astrbot_plugin_esports_poster" in schema_txt
    schema = json.loads(schema_txt)
    assert isinstance(schema, dict) and "enable_ai_commentary" in schema and "pw_token" in schema
    for k, field in schema.items():
        assert isinstance(field, dict) and "type" in field and "description" in field, f"Invalid schema item {k}"

    reqs = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "aiohttp" in reqs and "Pillow" in reqs

    logo_path = REPO_ROOT / "logo.png"
    assert logo_path.is_file()
    with Image.open(logo_path) as im:
        assert im.size == (256, 256), f"logo.png must be 256x256, got {im.size}"

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "https://github.com/rchuanq-byte/astrbot_plugin_group_wrapped" in readme
    assert "同作者极简美学系列插件" in readme
    img_refs = re.findall(r'!\[[^\]]*\]\(([^)]+)\)|<img[^>]+src="([^"]+)"', readme)
    checked = 0
    for a, b in img_refs:
        ref = (a or b).strip()
        if ref.startswith(("http://", "https://")):
            continue
        assert (REPO_ROOT / ref).is_file(), f"Missing README referenced image: {ref}"
        checked += 1
    assert checked >= 9, f"Expected logo.png + 8 showcase images in README, checked {checked}"


def test_no_hardcoded_ipv4_or_unix_data_paths() -> None:
    ipv4_re = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
    allowed_versions = {"3.5.4.172", "124.0.0.0", "120.0.6099.144", "101.0.4951.61", "2.7.1.10064"}
    for py_file in PLUGIN_PY_FILES:
        txt = py_file.read_text(encoding="utf-8")
        assert "/AstrBot/data" not in txt and '"/data/' not in txt
        for hit in ipv4_re.findall(txt):
            assert hit in allowed_versions, f"Unexpected IPv4 literal {hit} in {py_file}"

"""离线取用内置 Demo 集合；只生成项目数据，不覆盖用户内容或创建网页。"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys

from harness_files import ensure_plain_path

COLLECTIONS = ("articles", "help-center", "changelog")


def json_bytes(value):
    """统一编码，不将用户文字拼入 shell 或模板代码。"""
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def seed_language(language):
    """只复用有真实译文的语言，不把简中冒充繁中或英文冒充其他语言。"""
    if language.lower() in {"zh-cn", "zh-hans", "zh-hans-cn"}:
        return "zh-CN"
    if language.lower() == "en" or language.lower().startswith("en-"):
        return "en"
    raise ValueError(f"no bundled translation for {language}; translate the short seed set explicitly")


def prepare(root: Path, collections: list[str], languages=None, *, apply=False):
    """完整预检后新增选中集合；相同文件复用，任一冲突都在写入前失败。"""
    root = root.absolute()
    ensure_plain_path(root)
    for name in ("harness.json", ".harness/site-profile.json"):
        ensure_plain_path(root / name)
    metadata = json.loads((root / "harness.json").read_bytes())
    if metadata.get("kind") != "project":
        raise ValueError("Demo content is prepared only in an independent website project")
    profile = json.loads((root / ".harness/site-profile.json").read_bytes())
    if profile.get("status") != "configured":
        raise ValueError("configure site choices before preparing Demo content")
    if not collections or len(set(collections)) != len(collections) or not set(collections) <= set(COLLECTIONS):
        raise ValueError("choose distinct supported collections")
    enabled = profile["languages"]
    selected = enabled if languages is None else languages
    if (not isinstance(enabled, list) or not isinstance(selected, list) or not selected or
            any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*", v)
                for v in [*enabled, *selected])):
        raise ValueError("configured language codes must be safe locale identifiers")
    if len(set(selected)) != len(selected) or not set(selected) <= set(enabled):
        raise ValueError("languages must be a nonempty distinct subset of configured languages")
    assets = root / "assets/demo"
    files = {}
    for language in selected:
        source = assets / f"content.{seed_language(language)}.json"
        ensure_plain_path(source)
        data = json.loads(source.read_bytes())
        if data.get("schemaVersion") != 1 or data.get("language") != seed_language(language):
            raise ValueError("invalid bundled content metadata")
        for collection in collections:
            files[f"{collection}.{language}.json"] = json_bytes({
                "language": language, **data["collections"][collection]})
    # 帮助/版本若没有图像需求不复制额外图片；文章全部引用同一个资源。
    if "articles" in collections:
        cover = assets / "shared-cover.svg"
        ensure_plain_path(cover)
        files["shared-cover.svg"] = cover.read_bytes()
    output = root / ".harness/demo-content"
    ensure_plain_path(output)
    if output.exists() and not output.is_dir():
        raise ValueError("Demo output must be a directory")
    reusable = []
    for name, content in files.items():
        path = output / name
        ensure_plain_path(path)
        if path.exists():
            if not path.is_file() or path.read_bytes() != content:
                raise ValueError(f"existing Demo file differs; preserve and adapt it manually: {name}")
            reusable.append(name)
    if apply:
        output.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            path = output / name
            ensure_plain_path(path)
            if name not in reusable:
                with path.open("xb") as stream:
                    stream.write(content)
    return {"status": "prepared" if apply else "preview", "output": str(output),
            "files": sorted(files), "reused": sorted(reusable),
            "languages": selected, "collections": collections,
            "websitePagesCreated": False}


def main():
    """由 Agent 从已选栏目调用；默认只预览，不联网、不重写源素材。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--collections", nargs="+", required=True, choices=COLLECTIONS)
    parser.add_argument("--languages", nargs="+", help="optional subset of configured language codes")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        result = prepare(args.root, args.collections, args.languages, apply=args.apply)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

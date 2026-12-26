"""Rebuild a local template preview with data from an existing local full build."""

import argparse
import json
from pathlib import Path
import re


MARKERS = ("/*DATA*/[]", "/*META*/{}", "/*TRACK*/[]")
ASSIGNMENTS = (
    re.compile(r"(?m)^[ \t]*const\s+D\s*=\s*"),
    re.compile(r";\s*const\s+META\s*=\s*"),
    re.compile(r";\s*const\s+T\s*=\s*"),
)


def extract_payload(page):
    decoder = json.JSONDecoder()
    data, position = [], 0
    for i, (assignment, expected) in enumerate(zip(ASSIGNMENTS, (list, dict, list), strict=True)):
        match = assignment.search(page) if i == 0 else assignment.match(page, position)
        if match is None:
            raise ValueError("請提供 build_site.py 在本機產生、含完整資料的 HTML")
        value, position = decoder.raw_decode(page, match.end())
        if not isinstance(value, expected):
            raise ValueError("本機建置的頁面資料格式已變更，請重新核對模板")
        data.append(page[match.end():position])
    if not page[position:].lstrip().startswith(";"):
        raise ValueError("頁面資料結尾格式已變更")
    return dict(zip(MARKERS, data, strict=True))


def render_preview(template, payload):
    if any(template.count(marker) != 1 for marker in MARKERS):
        raise ValueError("模板須各保留一個 DATA、META、TRACK 資料位置")
    pattern = re.compile("|".join(re.escape(marker) for marker in MARKERS))
    return pattern.sub(lambda match: payload[match[0]], template)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="existing local full-build HTML")
    parser.add_argument("output", type=Path, help="path to write the local preview HTML")
    parser.add_argument("--template", type=Path, default=Path("site_template.html"))
    args = parser.parse_args()
    if args.output.resolve() in (args.source.resolve(), args.template.resolve()):
        parser.error("預覽輸出請使用獨立檔案")
    try:
        payload = extract_payload(args.source.read_text(encoding="utf-8"))
        rendered = render_preview(args.template.read_text(encoding="utf-8"), payload)
        args.output.write_text(rendered, encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()

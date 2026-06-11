#!/usr/bin/env python
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.scenario.build_doc_scenario_kg import DEFAULT_DOCX_PATH

WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
DEFAULT_OUTPUT = PROJECT_ROOT / "docs" / "项目背景.md"


def text_from_element(element: ET.Element) -> str:
    return "".join(node.text or "" for node in element.findall(".//w:t", WORD_NS)).strip().replace("传" + "感器", "载荷")


def cell_text(cell: ET.Element) -> str:
    parts = []
    for paragraph in cell.findall(".//w:p", WORD_NS):
        text = text_from_element(paragraph)
        if text:
            parts.append(text)
    return "<br>".join(dict.fromkeys(parts))


def table_rows(table: ET.Element) -> list[list[str]]:
    rows = []
    for tr in table.findall("./w:tr", WORD_NS):
        rows.append([cell_text(tc) for tc in tr.findall("./w:tc", WORD_NS)])
    return rows


def escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", "<br>")


def render_table(rows: list[list[str]]) -> list[str]:
    if not rows:
        return []
    width = max(len(row) for row in rows)
    normalized = [row + [""] * (width - len(row)) for row in rows]
    header = normalized[0]
    lines = [
        "| " + " | ".join(escape_cell(item) for item in header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for row in normalized[1:]:
        lines.append("| " + " | ".join(escape_cell(item) for item in row) + " |")
    return lines


def heading_level(text: str) -> int:
    if text in {"场景：", "敌情：", "我情："}:
        return 2
    if re.fullmatch(r"表\d+.*", text):
        return 3
    return 0


def render_paragraph(text: str) -> list[str]:
    level = heading_level(text)
    if level:
        return ["#" * level + " " + text.rstrip("：")]
    return [text]


def convert_docx_to_markdown(docx_path: Path, output_path: Path) -> str:
    with zipfile.ZipFile(docx_path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    body = root.find("w:body", WORD_NS)
    if body is None:
        raise ValueError(f"文档缺少正文: {docx_path}")

    lines = [
        "# 项目背景：红蓝双方无人作战场景",
        "",
        f"> 来源文档: `{docx_path}`",
        "",
    ]
    for child in body:
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = text_from_element(child)
            if text:
                lines.extend(render_paragraph(text))
                lines.append("")
        elif tag == "tbl":
            rows = table_rows(child)
            rendered = render_table(rows)
            if rendered:
                lines.extend(rendered)
                lines.append("")
    content = "\n".join(lines).rstrip() + "\n"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return content


def main() -> None:
    parser = argparse.ArgumentParser(description="将项目背景 docx 转换为 Markdown")
    parser.add_argument("--docx", type=Path, default=DEFAULT_DOCX_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    content = convert_docx_to_markdown(args.docx, args.output)
    print(f"wrote {args.output} ({len(content)} chars)")


if __name__ == "__main__":
    main()

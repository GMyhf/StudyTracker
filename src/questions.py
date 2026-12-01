from __future__ import annotations

import re

QUESTION_START = re.compile(
    r"^\s*(?:"
    r"第\s*(?:\d{1,3}|[一二三四五六七八九十百]{1,3})\s*题"
    r"|[（(]\s*(?:\d{1,3}|[一二三四五六七八九十]{1,3})\s*[）)]"
    r"|\d{1,3}\s*(?:[、.．]|\))"
    r"|[一二三四五六七八九十]{1,3}\s*、"
    r")(?!\d)"
)


def split_questions(pages: list[str]) -> tuple[list[str], list[str]]:
    lines: list[str] = []
    for page in pages:
        if not isinstance(page, str):
            raise ValueError("识别结果必须是文本")
        lines.extend(page.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return [], []

    starts = [index for index, line in enumerate(lines) if QUESTION_START.match(line)]
    if not starts:
        return ["\n".join(lines).strip()], ["未检测到明确题号，已保留为一段内容，请人工核对。"]

    questions: list[str] = []
    prefix = "\n".join(lines[:starts[0]]).strip()
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        segment = "\n".join(lines[start:end]).strip()
        if position == 0 and prefix:
            segment = prefix + "\n" + segment
        if segment:
            questions.append(segment)

    warnings = []
    if prefix:
        warnings.append("文件开头的未编号内容已并入第一段，请检查是否属于题目。")
    if len(questions) == 1:
        warnings.append("只检测到一个题号，可能存在漏分，请人工核对。")
    return questions, warnings

from __future__ import annotations

import io
import re
import statistics

from .ocr import OcrError, recognize_elements

WEEKDAYS = {
    "周一": 1, "星期一": 1, "周1": 1,
    "周二": 2, "星期二": 2, "周2": 2,
    "周三": 3, "星期三": 3, "周3": 3,
    "周四": 4, "星期四": 4, "周4": 4,
    "周五": 5, "星期五": 5, "周5": 5,
    "周六": 6, "星期六": 6, "周6": 6,
    "周日": 7, "星期日": 7, "周天": 7, "周7": 7,
}
TIME_RANGE = re.compile(
    r"(?P<h1>\d{1,2})\s*[:：]\s*(?P<m1>\d{2})\s*"
    r"(?:-|–|—|~|～|至|到)\s*"
    r"(?P<h2>\d{1,2})\s*[:：]\s*(?P<m2>\d{2})"
)
NUMERIC_PERIOD = re.compile(r"(\d{1,2})\s*(?:-|–|—|~|～)\s*(\d{1,2})\s*节")
CHINESE_PERIOD = re.compile(r"第\s*([一二两三四五六七八九十\d]{1,3})\s*节")
LOCATION_SUFFIX = re.compile(
    r"\s*[（(]?(?:[一二三四五六七八九十]+教|理教)\s*\d{1,4}[A-Za-z0-9]*[）)]?\s*$"
)
CHINESE_DIGITS = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def weekday_number(text: str) -> int | None:
    compact = re.sub(r"\s", "", str(text))
    return WEEKDAYS.get(compact)


def parse_time_range(text: str) -> tuple[str, str]:
    match = TIME_RANGE.search(str(text))
    if not match:
        return "", ""
    start = f"{int(match.group('h1')):02d}:{match.group('m1')}"
    end = f"{int(match.group('h2')):02d}:{match.group('m2')}"
    return start, end


def _chinese_number(value: str) -> int | None:
    if value.isdigit():
        return int(value)
    if value == "十":
        return 10
    if "十" in value:
        left, right = value.split("十", 1)
        tens = CHINESE_DIGITS.get(left, 1) if left else 1
        ones = CHINESE_DIGITS.get(right, 0) if right else 0
        if left and left not in CHINESE_DIGITS:
            return None
        if right and right not in CHINESE_DIGITS:
            return None
        return tens * 10 + ones
    return CHINESE_DIGITS.get(value)


def parse_period_label(text: str) -> tuple[int | None, int | None]:
    value = str(text)
    match = NUMERIC_PERIOD.search(value)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = CHINESE_PERIOD.search(value)
    if match:
        number = _chinese_number(match.group(1))
        if number is not None:
            return number, number
    return None, None


def _course_name(value) -> str:
    lines = [line.strip() for line in str(value or "").splitlines() if line.strip()]
    if not lines:
        return ""
    return LOCATION_SUFFIX.sub("", lines[0]).strip()


def _merge_name(name: str) -> str:
    compact = re.sub(r"\s+", "", name).replace("（", "(").replace("）", ")")
    return re.sub(r"\((?:1|I)\)", "(I)", compact, flags=re.IGNORECASE)


def _display_name(names: list[str]) -> str:
    for name in names:
        if re.search(r"[（(]I[）)]", name):
            return name
    return names[0]


def _group_courses(courses: list[dict]) -> list[dict]:
    plain = list({
        (course["name"], course["weekday"], course["start"], course["end"]): course
        for course in courses if course.get("period_start") is None
    }.values())
    groups: dict[tuple, list[dict]] = {}
    preferred_names: dict[str, list[str]] = {}
    for course in courses:
        if course.get("period_start") is None:
            continue
        merge_name = _merge_name(course["name"])
        preferred_names.setdefault(merge_name, []).append(course["name"])
        key = (merge_name, course["weekday"], course["start"], course["end"])
        groups.setdefault(key, []).append(course)

    grouped = []
    for (merge_name, weekday, start, end), records in groups.items():
        records.sort(key=lambda item: (item["period_start"], item["period_end"]))
        blocks = []
        for record in records:
            if blocks and record["period_start"] <= blocks[-1]["period_end"] + 1:
                blocks[-1]["period_end"] = max(blocks[-1]["period_end"], record["period_end"])
                blocks[-1]["names"].append(record["name"])
            else:
                blocks.append({
                    "period_start": record["period_start"],
                    "period_end": record["period_end"],
                    "names": [record["name"]],
                })
        for block in blocks:
            grouped.append({
                "name": _display_name(preferred_names[merge_name]),
                "weekday": weekday,
                "start": start,
                "end": end,
                "period_start": block["period_start"],
                "period_end": block["period_end"],
            })
    return sorted(plain + grouped, key=lambda item: (
        item["weekday"], item.get("period_start") or 0, item["start"], item["name"],
    ))


def parse_grid(rows: list[list[str]]) -> tuple[list[dict], list[str]]:
    header_index = -1
    columns: dict[int, int] = {}
    for index, row in enumerate(rows):
        found = {}
        for column, value in enumerate(row):
            weekday = weekday_number(value)
            if weekday:
                found[column] = weekday
        if len(found) >= 2:
            header_index = index
            columns = found
            break
    if header_index < 0:
        raise ValueError("未识别到星期表头，请使用标准周课表或手动添加课程")

    courses = []
    for row in rows[header_index + 1:]:
        first_column = min(columns)
        time_text = " ".join(str(value or "") for value in row[:first_column])
        start, end = parse_time_range(time_text)
        period_start, period_end = parse_period_label(time_text)
        if not start and period_start is None:
            continue
        for column, weekday in columns.items():
            value = row[column] if column < len(row) else ""
            name = _course_name(value)
            if not name:
                continue
            course = {"name": name, "weekday": weekday, "start": start, "end": end}
            if period_start is not None:
                course["period_start"] = period_start
                course["period_end"] = period_end
            courses.append(course)

    deduplicated = _group_courses(courses)
    warnings = []
    missing_time = sum(not course["start"] for course in deduplicated)
    if missing_time:
        warnings.append(f"有 {missing_time} 门课程只识别到节次，请手动补充具体时间。")
    if not deduplicated:
        raise ValueError("表格中未识别到课程，请检查内容或手动添加")
    return deduplicated, warnings


def parse_excel(file_bytes: bytes) -> tuple[list[dict], list[str]]:
    try:
        import openpyxl
    except ImportError as exc:
        raise ValueError("Excel 依赖未安装，请先执行 pip install -r requirements.txt") from exc
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise ValueError("无法读取 Excel，请使用有效的 .xlsx 文件") from exc
    try:
        sheet = workbook.active
        if sheet.max_row > 200 or sheet.max_column > 30:
            raise ValueError("课表过大，请使用不超过 200 行、30 列的 .xlsx 文件")
        rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
        for merged in sheet.merged_cells.ranges:
            value = sheet.cell(merged.min_row, merged.min_col).value
            for row_index in range(merged.min_row, merged.max_row + 1):
                for column_index in range(merged.min_col, merged.max_col + 1):
                    rows[row_index - 1][column_index - 1] = value
    finally:
        workbook.close()
    return parse_grid(rows)


def parse_image(file_bytes: bytes) -> tuple[list[dict], list[str]]:
    elements = recognize_elements(file_bytes)
    headers = [element for element in elements if weekday_number(element["text"])]
    if len(headers) < 2:
        raise ValueError("图片中未识别到完整的星期表头，请使用更清晰的课表或手动添加")
    header_y = min(element["y"] for element in headers)
    columns = []
    for element in headers:
        columns.append({
            "weekday": weekday_number(element["text"]),
            "x": (element["x"] + element["x2"]) / 2,
        })
    columns.sort(key=lambda item: item["x"])
    spacings = [current["x"] - previous["x"] for previous, current in zip(columns, columns[1:])]
    column_spacing = statistics.median(spacings) if spacings else 200

    time_rows = []
    for element in elements:
        center_y = (element["y"] + element["y2"]) / 2
        if center_y <= header_y:
            continue
        start, end = parse_time_range(element["text"])
        period_start, period_end = parse_period_label(element["text"])
        if start or period_start is not None:
            time_rows.append({
                **element,
                "center_y": center_y,
                "start": start,
                "end": end,
                "period_start": period_start,
                "period_end": period_end,
                "source": element,
            })
    if not time_rows:
        raise ValueError("图片中未识别到课程时间或节次，请手动添加课程")
    time_rows.sort(key=lambda item: item["center_y"])
    row_spacings = [
        current["center_y"] - previous["center_y"]
        for previous, current in zip(time_rows, time_rows[1:])
        if current["center_y"] > previous["center_y"]
    ]
    row_spacing = statistics.median(row_spacings) if row_spacings else 100
    vertical_tolerance = max(35, min(120, row_spacing * 0.45))

    grouped: dict[tuple[int, int], list[dict]] = {}
    for element in elements:
        center_y = (element["y"] + element["y2"]) / 2
        if center_y <= header_y or any(element is row["source"] for row in time_rows):
            continue
        row_index, row = min(
            enumerate(time_rows),
            key=lambda pair: abs(pair[1]["center_y"] - center_y),
        )
        if abs(row["center_y"] - center_y) > vertical_tolerance:
            continue
        center_x = (element["x"] + element["x2"]) / 2
        column = min(columns, key=lambda item: abs(item["x"] - center_x))
        if abs(column["x"] - center_x) > column_spacing * 0.6:
            continue
        grouped.setdefault((row_index, column["weekday"]), []).append(element)

    courses = []
    for (row_index, weekday), cell_elements in grouped.items():
        cell_elements.sort(key=lambda item: (item["y"], item["x"]))
        name = _course_name("\n".join(element["text"] for element in cell_elements))
        if not name:
            continue
        row = time_rows[row_index]
        course = {
            "name": name,
            "weekday": weekday,
            "start": row["start"],
            "end": row["end"],
        }
        if row["period_start"] is not None:
            course["period_start"] = row["period_start"]
            course["period_end"] = row["period_end"]
        courses.append(course)
    if not courses:
        raise OcrError("未识别到课程单元格，请使用标准网格课表或手动添加")
    deduplicated = _group_courses(courses)
    warnings = ["图片课表已按版面位置推断，请逐门核对。"]
    if any(course.get("period_start") is not None for course in deduplicated):
        warnings.append("已合并连续节次，并尽量清理教室信息和 `(I)`／`(1)` 识别差异。")
    missing_time = sum(not course["start"] for course in deduplicated)
    if missing_time:
        warnings.append(f"有 {missing_time} 门课程只识别到节次，请手动补充具体时间。")
    return deduplicated, warnings

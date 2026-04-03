from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber


@dataclass(slots=True)
class PositionedLine:
    text: str
    top: float
    bottom: float
    x0: float
    x1: float


@dataclass(slots=True)
class PdfContent:
    text: str
    lines: list[str]
    tables: list[list[list[str]]]
    left_lines: list[PositionedLine] = field(default_factory=list)
    right_lines: list[PositionedLine] = field(default_factory=list)


def extract_pdf_content(pdf_path: str | Path) -> PdfContent:
    path = Path(pdf_path)
    text_parts: list[str] = []
    lines: list[str] = []
    tables: list[list[list[str]]] = []
    left_lines: list[PositionedLine] = []
    right_lines: list[PositionedLine] = []

    with pdfplumber.open(path) as pdf:
        for page_index, page in enumerate(pdf.pages):
            page_text = page.extract_text() or ''
            text_parts.append(page_text)
            lines.extend(_normalize_line(line) for line in page_text.splitlines() if line.strip())

            if page_index == 0:
                left_lines, right_lines = _extract_column_lines(page)

            for table in page.extract_tables() or []:
                normalized_table: list[list[str]] = []
                for row in table:
                    if not row:
                        continue
                    normalized_row = [_normalize_line(cell) for cell in row]
                    if any(cell for cell in normalized_row):
                        normalized_table.append(normalized_row)
                if normalized_table:
                    tables.append(normalized_table)

    return PdfContent(
        text='\n'.join(part for part in text_parts if part).strip(),
        lines=lines,
        tables=tables,
        left_lines=left_lines,
        right_lines=right_lines,
    )


def _normalize_line(value: str | None) -> str:
    return ' '.join((value or '').replace('\xa0', ' ').split())


def _extract_column_lines(page, y_tolerance: float = 3.0) -> tuple[list[PositionedLine], list[PositionedLine]]:
    words = page.extract_words() or []
    if not words:
        return [], []

    sorted_words = sorted(words, key=lambda word: (float(word['top']), float(word['x0'])))
    midpoint = float(page.width) / 2
    grouped_words = _group_words_into_lines(sorted_words, y_tolerance=y_tolerance)

    left_lines: list[PositionedLine] = []
    right_lines: list[PositionedLine] = []

    for group in grouped_words:
        left_words = [word for word in group if float(word['x0']) < midpoint]
        right_words = [word for word in group if float(word['x0']) >= midpoint]

        if left_words:
            left_lines.append(_build_positioned_line(left_words))
        if right_words:
            right_lines.append(_build_positioned_line(right_words))

    return left_lines, right_lines


def _group_words_into_lines(words: list[dict], y_tolerance: float) -> list[list[dict]]:
    grouped: list[list[dict]] = []

    for word in words:
        if not grouped:
            grouped.append([word])
            continue

        current_group = grouped[-1]
        current_top = sum(float(item['top']) for item in current_group) / len(current_group)
        if abs(float(word['top']) - current_top) <= y_tolerance:
            current_group.append(word)
        else:
            grouped.append([word])

    return grouped


def _build_positioned_line(words: list[dict]) -> PositionedLine:
    ordered_words = sorted(words, key=lambda word: float(word['x0']))
    text = ' '.join(_normalize_line(word.get('text')) for word in ordered_words if _normalize_line(word.get('text')))
    return PositionedLine(
        text=text,
        top=min(float(word['top']) for word in ordered_words),
        bottom=max(float(word['bottom']) for word in ordered_words),
        x0=min(float(word['x0']) for word in ordered_words),
        x1=max(float(word['x1']) for word in ordered_words),
    )

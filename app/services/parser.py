from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Iterable

from app.services.pdf_reader import PdfContent, PositionedLine

HEADERS = [
    'Поставщик',
    'Покупатель',
    'Адрес Покупателя',
    'Идентификационный номер покупателя (ИНН)',
    'Дата',
    'Количество',
    'Стоимость  поставки  с учетом НДС',
    'Город Покупателя',
    'Улица покупателя',
    'Номер документа',
    'Уровень риска:',
]

LABELS = {
    'seller': ('Поставщик', 'Продавец', 'Откуда продано'),
    'seller_inn': (
        'Идентификационный номер поставщика (ИНН)',
        'ИНН поставщика',
        'ИНН',
    ),
    'buyer': ('Покупатель',),
    'buyer_inn': (
        'Идентификационный номер покупателя (ИНН)',
        'ИНН покупателя',
        'ИНН',
    ),
    'buyer_address': (
        'Адрес покупателя',
        'Место нахождения покупателя',
        'Юридический адрес покупателя',
    ),
    'generic_address': ('Адрес',),
    'delivery_address': ('Адрес доставки',),
    'risk': ('Уровень риска', 'Уровень риска:'),
    'total_cost': (
        'Стоимость поставки с учетом НДС',
        'Стоимость  поставки  с учетом НДС',
        'Стоимость поставки с учётом НДС',
        'Стоимость товаров (работ, услуг), имущественных прав с учетом налога - всего',
        'Всего к оплате',
    ),
}

BUYER_SECTION_STOP_LABELS = (
    'Идентификационный номер покупателя (ИНН)',
    'Идентификационный номер',
    'ИНН покупателя',
    'ИНН',
    'Грузополучатель',
    'Основание доверенности',
    'Телефон',
    'Дата',
    'Номер документа',
    'Счет-фактура',
    'Счёт-фактура',
    'Наименование',
    'Количество',
    'Стоимость поставки с учетом НДС',
    'Уровень риска',
)

ADDRESS_LABELS = LABELS['buyer_address'] + LABELS['generic_address'] + LABELS['delivery_address']

SELLER_NAME_STOP_LABELS = LABELS['buyer'] + ADDRESS_LABELS + LABELS['buyer_inn'] + BUYER_SECTION_STOP_LABELS
BUYER_NAME_STOP_LABELS = ADDRESS_LABELS + LABELS['buyer_inn'] + BUYER_SECTION_STOP_LABELS
ADDRESS_STOP_LABELS = LABELS['buyer_inn'] + BUYER_SECTION_STOP_LABELS

QUANTITY_HEADER_HINTS = ('количество', 'кол-во', 'qty', 'quantity', 'объем')
COST_HEADER_HINTS = (
    'стоимость поставки с учетом ндс',
    'стоимость поставки с учётом ндс',
    'стоимость с учетом ндс',
    'стоимость с учетом налога',
)
PRODUCT_HEADER_HINTS = ('наименование', 'товар', 'продук')

PRODUCT_SKIP_WORDS = {
    'наименование',
    'итого',
    'всего',
    'сумма',
    'ставка',
    'ндс',
    'код',
    'ед.',
    'единица',
    'цена',
    'стоимость',
    'кол-во',
    'количество',
    'производитель',
}

LINE_SKIP_WORDS = {
    'поставщик',
    'покупатель',
    'адрес',
    'инн',
    'документ',
    'счет-фактура',
    'счёт-фактура',
    'дата',
}

CITY_HINTS = ('город', 'г.', 'shahar')
DISTRICT_HINTS = ('район', 'р-н', 'tuman', 'tumani', 'district')
STREET_HINTS = ('улица', 'ул.', 'ул', 'проспект', 'пр-кт', 'переулок', 'kochasi', "ko'cha", 'ko`cha')
MFY_HINTS = ('мфй', 'mfy', 'mahalla')

KNOWN_CITIES = (
    'ташкент',
    'самарканд',
    'ферган',
    'наманган',
    'андижан',
    'бухара',
    'бухоро',
    'хива',
    'ургенч',
    'нукус',
    'карши',
    'термиз',
    'джизак',
    'навои',
    'гулистан',
    'ангрен',
    'чирчик',
)

DOCUMENT_PATTERNS = (
    re.compile(
        r'Сч[её]т\s*-?\s*фактура\s*№\s*(?P<number>[\w\-/]+)\s*от\s*(?P<date>\d{2}\.\d{2}\.\d{4})',
        re.IGNORECASE,
    ),
    re.compile(
        r'Сч[её]т\s*-?\s*фактура\s*N[oо]?\s*(?P<number>[\w\-/]+)\s*от\s*(?P<date>\d{2}\.\d{2}\.\d{4})',
        re.IGNORECASE,
    ),
)

NEXT_LABELS = tuple(
    dict.fromkeys(
        LABELS['seller']
        + LABELS['buyer']
        + LABELS['buyer_inn']
        + LABELS['buyer_address']
        + LABELS['generic_address']
        + LABELS['delivery_address']
        + LABELS['risk']
        + LABELS['total_cost']
        + BUYER_SECTION_STOP_LABELS
    )
)

PARTY_SECTION_STOP_LABELS = (
    'Идентификационный номер покупателя (ИНН)',
    'Идентификационный номер',
    'ИНН покупателя',
    'ИНН',
    'Грузополучатель',
    'Основание доверенности',
    'Телефон',
    'Дата',
    'Номер документа',
    'Счет-фактура',
    'Счёт-фактура',
    'Наименование',
    'Количество',
    'Стоимость поставки с учетом НДС',
    'Уровень риска',
)


@dataclass(slots=True)
class ProductRow:
    quantity: str
    cost_with_vat: str


def parse_invoice(pdf_content: PdfContent) -> list[dict[str, str]]:
    normalized_lines = [_normalize_text(line) for line in pdf_content.lines if _normalize_text(line)]
    searchable_text = '\n'.join(normalized_lines)

    document_number, document_date = _extract_document_info(searchable_text)
    party_fields = parse_party_fields(pdf_content)
    seller = party_fields['supplier'] or _extract_multiline_field(normalized_lines, LABELS['seller'], SELLER_NAME_STOP_LABELS, allow_address_break=True)
    buyer = party_fields['customer']
    address = party_fields['customer_address']

    buyer_anchor = _find_label_anchor(normalized_lines, LABELS['buyer'])
    buyer_section_lines = _extract_section_lines(
        normalized_lines,
        buyer_anchor,
        BUYER_SECTION_STOP_LABELS,
        max_lines=14,
        stop_at_nine_digit=True,
    )
    inn = party_fields['customer_inn'] or _extract_buyer_inn(normalized_lines, searchable_text, buyer_section_lines)
    city, street = _split_buyer_address(address)
    risk_level = _extract_labeled_value(normalized_lines, searchable_text, LABELS['risk'])
    total_cost = _extract_total_cost(pdf_content.tables, normalized_lines, searchable_text)

    product_rows = _extract_product_rows(pdf_content.tables, normalized_lines)
    if not product_rows:
        product_rows = [ProductRow(quantity='', cost_with_vat=total_cost)]

    base_row = {
        'Поставщик': seller,
        'Покупатель': buyer,
        'Адрес Покупателя': address,
        'Идентификационный номер покупателя (ИНН)': inn,
        'Дата': document_date,
        'Стоимость  поставки  с учетом НДС': total_cost,
        'Город Покупателя': city,
        'Улица покупателя': street,
        'Номер документа': document_number,
        'Уровень риска:': risk_level,
    }

    rows: list[dict[str, str]] = []
    for product in product_rows:
        row = {header: '' for header in HEADERS}
        row.update(base_row)
        row['Количество'] = product.quantity
        if product.cost_with_vat:
            row['Стоимость  поставки  с учетом НДС'] = product.cost_with_vat
        rows.append(row)
    return rows


def parse_party_fields(lines: list[str] | PdfContent) -> dict[str, str]:
    if isinstance(lines, PdfContent):
        normalized_lines = [_normalize_text(line) for line in lines.lines if _normalize_text(line)]
        if lines.left_lines or lines.right_lines:
            layout_fields = _parse_layout_aware_party_fields(lines)
            line_fields = _parse_party_fields_from_lines(normalized_lines)
            return _merge_party_fields(layout_fields, line_fields)
    else:
        normalized_lines = [_normalize_text(line) for line in lines if _normalize_text(line)]

    return _parse_party_fields_from_lines(normalized_lines)


def _parse_party_fields_from_lines(normalized_lines: list[str]) -> dict[str, str]:
    searchable_text = '\n'.join(normalized_lines)

    supplier_section = _extract_section_lines(
        normalized_lines,
        _find_label_anchor(normalized_lines, LABELS['seller']),
        LABELS['buyer'] + PARTY_SECTION_STOP_LABELS,
        max_lines=16,
        stop_at_nine_digit=False,
    )
    customer_section = _extract_section_lines(
        normalized_lines,
        _find_label_anchor(normalized_lines, LABELS['buyer']),
        PARTY_SECTION_STOP_LABELS,
        max_lines=16,
        stop_at_nine_digit=True,
    )

    supplier, supplier_address = _extract_party_name_and_address(supplier_section)
    customer, customer_address = _extract_party_name_and_address(customer_section)

    return {
        'supplier': supplier,
        'supplier_address': supplier_address,
        'supplier_inn': _extract_inn_value(normalized_lines, searchable_text, LABELS['seller_inn']),
        'customer': customer,
        'customer_address': customer_address,
        'customer_inn': _extract_inn_value(normalized_lines, searchable_text, LABELS['buyer_inn']),
    }


def _parse_layout_aware_party_fields(pdf_content: PdfContent) -> dict[str, str]:
    left_fields = _parse_column_fields(
        pdf_content.left_lines,
        {
            'supplier': LABELS['seller'],
            'supplier_address': ('Адрес',),
            'supplier_inn': LABELS['seller_inn'],
        },
    )
    right_fields = _parse_column_fields(
        pdf_content.right_lines,
        {
            'customer': LABELS['buyer'],
            'customer_address': ADDRESS_LABELS,
            'customer_inn': LABELS['buyer_inn'],
        },
    )

    return {
        'supplier': left_fields.get('supplier', ''),
        'supplier_address': left_fields.get('supplier_address', ''),
        'supplier_inn': left_fields.get('supplier_inn', ''),
        'customer': right_fields.get('customer', ''),
        'customer_address': right_fields.get('customer_address', ''),
        'customer_inn': right_fields.get('customer_inn', ''),
    }


def _merge_party_fields(primary: dict[str, str], fallback: dict[str, str]) -> dict[str, str]:
    merged: dict[str, str] = {}
    for key in fallback:
        merged[key] = primary.get(key) or fallback.get(key, '')
    return merged


def _parse_column_fields(
    lines: list[PositionedLine],
    field_labels: dict[str, tuple[str, ...]],
) -> dict[str, str]:
    if not lines:
        return {field_name: '' for field_name in field_labels}

    ordered_lines = sorted(lines, key=lambda line: (line.top, line.x0))
    all_labels = tuple(
        dict.fromkeys(
            tuple(label for labels in field_labels.values() for label in labels)
            + PARTY_SECTION_STOP_LABELS
            + LABELS['risk']
            + LABELS['total_cost']
        )
    )
    result: dict[str, str] = {}

    for field_name, labels in field_labels.items():
        value = _extract_positioned_field_value(ordered_lines, labels, all_labels, field_name=field_name)
        if not value:
            value = _extract_field_by_vertical_fallback(ordered_lines, labels, all_labels, field_name=field_name)
        result[field_name] = value

    return result


def _extract_positioned_field_value(
    lines: list[PositionedLine],
    labels: tuple[str, ...],
    stop_labels: tuple[str, ...],
    *,
    field_name: str,
) -> str:
    for index, line in enumerate(lines):
        match = _find_first_label_in_text(line.text, labels)
        if match is None:
            continue

        _, end = match
        parts: list[str] = []
        inline = line.text[end:]
        inline, _ = _cut_before_markers(inline, stop_labels)
        cleaned_inline = _cleanup_field(inline)
        if cleaned_inline:
            parts.append(cleaned_inline)

        for follow_index in range(index + 1, len(lines)):
            next_line = lines[follow_index]
            if _find_first_label_in_text(next_line.text, stop_labels) is not None:
                break
            current = _cleanup_field(next_line.text)
            if not current:
                continue
            parts.append(current)

        if parts:
            return _join_field_parts(parts, is_address=_is_address_field(labels), is_inn=_is_inn_field(field_name))

    return ''


def _extract_field_by_vertical_fallback(
    lines: list[PositionedLine],
    labels: tuple[str, ...],
    stop_labels: tuple[str, ...],
    *,
    field_name: str,
) -> str:
    label_line = _find_line_with_label(lines, labels)
    if label_line is None:
        return ''

    label_index = lines.index(label_line)
    parts: list[str] = []
    for follow_index in range(label_index + 1, len(lines)):
        current_line = lines[follow_index]
        if _find_first_label_in_text(current_line.text, stop_labels) is not None:
            break
        cleaned = _cleanup_field(current_line.text)
        if not cleaned:
            continue
        parts.append(cleaned)

    return _join_field_parts(parts, is_address=_is_address_field(labels), is_inn=_is_inn_field(field_name))


def _find_line_with_label(lines: list[PositionedLine], labels: tuple[str, ...]) -> PositionedLine | None:
    for line in lines:
        if _find_first_label_in_text(line.text, labels) is not None:
            return line
    return None


def _join_field_parts(parts: list[str], *, is_address: bool, is_inn: bool) -> str:
    if not parts:
        return ''

    if is_inn:
        return _normalize_inn(' '.join(parts))

    separator = ', ' if is_address else ' '
    joined = separator.join(part for part in parts if part)
    joined = _cleanup_field(joined)
    if is_address:
        return _cleanup_extracted_address(joined)
    return joined


def _is_address_field(labels: tuple[str, ...]) -> bool:
    return any(label in ADDRESS_LABELS or label == 'Адрес' for label in labels)


def _is_inn_field(field_name: str) -> bool:
    return field_name.endswith('_inn')


def _normalize_text(value: str | None) -> str:
    return ' '.join((value or '').replace('\xa0', ' ').split())


def _extract_document_info(text: str) -> tuple[str, str]:
    for pattern in DOCUMENT_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group('number').strip(), match.group('date').strip()
    return '', ''


def _extract_labeled_value(lines: list[str], searchable_text: str, labels: Iterable[str]) -> str:
    for label in labels:
        for line in lines:
            values = _extract_label_values(line, label)
            if values:
                return values[0]

        values = _extract_label_values(searchable_text, label)
        if values:
            return values[0]
    return ''


def _extract_label_values(text: str, label: str) -> list[str]:
    parts = re.split(rf'(?i)(?:^|\s){re.escape(label)}\s*:?', text)
    if len(parts) <= 1:
        return []

    values: list[str] = []
    for part in parts[1:]:
        candidate, _ = _cut_before_markers(part, NEXT_LABELS)
        candidate, _ = _cut_before_first_nine_digit(candidate)
        value = _cleanup_field(candidate)
        if value:
            values.append(value)
    return values


def _find_label_anchor(lines: list[str], labels: Iterable[str], start_index: int = 0) -> tuple[int, int, int] | None:
    label_list = tuple(labels)
    for index in range(start_index, len(lines)):
        match = _find_first_label_in_text(lines[index], label_list)
        if match is not None:
            start, end = match
            return index, start, end
    return None


def _find_first_label_in_text(text: str, labels: Iterable[str]) -> tuple[int, int] | None:
    earliest: tuple[int, int] | None = None
    for label in labels:
        match = re.search(rf'(?i)(?:^|\s){re.escape(label)}\s*:?', text)
        if match is None:
            continue
        candidate = (match.start(), match.end())
        if earliest is None or candidate[0] < earliest[0]:
            earliest = candidate
    return earliest


def _extract_section_lines(
    lines: list[str],
    anchor: tuple[int, int, int] | None,
    stop_labels: Iterable[str],
    *,
    max_lines: int,
    stop_at_nine_digit: bool,
) -> list[str]:
    if anchor is None:
        return []

    start_index, _, end_offset = anchor
    stop_list = tuple(stop_labels)
    section_lines: list[str] = []
    last_index = min(len(lines), start_index + max_lines)

    for index in range(start_index, last_index):
        current = lines[index][end_offset:] if index == start_index else lines[index]
        current, hit_label = _cut_before_markers(current, stop_list)
        if stop_at_nine_digit:
            current, hit_nine_digit = _cut_before_first_nine_digit(current)
        else:
            hit_nine_digit = False

        cleaned = _cleanup_field(current)
        if cleaned:
            section_lines.append(cleaned)

        if hit_label or hit_nine_digit:
            break

    return section_lines


def _extract_multiline_field(
    lines: list[str],
    labels: Iterable[str],
    stop_labels: Iterable[str],
    *,
    max_follow_lines: int = 3,
    allow_address_break: bool,
) -> str:
    anchor = _find_label_anchor(lines, labels)
    if anchor is None:
        return ''

    index, _, end_offset = anchor
    stop_list = tuple(stop_labels)
    parts: list[str] = []

    base, hit_stop = _cut_before_markers(lines[index][end_offset:], stop_list)
    base, _ = _cut_before_first_nine_digit(base)
    cleaned_base = _cleanup_field(base)
    if cleaned_base:
        parts.append(cleaned_base)

    for follow_index in range(index + 1, min(index + 1 + max_follow_lines, len(lines))):
        current, hit_label = _cut_before_markers(lines[follow_index], stop_list)
        current, hit_nine_digit = _cut_before_first_nine_digit(current)
        cleaned = _cleanup_field(current)
        if not cleaned:
            if parts:
                break
            continue
        if _looks_like_metadata_line(cleaned):
            break
        if allow_address_break and parts and _looks_like_address_candidate(cleaned):
            break
        parts.append(cleaned)
        if hit_label or hit_nine_digit:
            break

    if hit_stop and parts:
        return ' '.join(parts).strip()
    return ' '.join(parts).strip()


def _extract_party_name_and_address(section_lines: list[str]) -> tuple[str, str]:
    if not section_lines:
        return '', ''

    name_parts: list[str] = []
    address_parts: list[str] = []
    collecting_address = False

    for line in section_lines:
        if not collecting_address:
            prefix, has_address_label = _cut_before_markers(line, ADDRESS_LABELS)
            cleaned_prefix = _cleanup_field(prefix)
            if has_address_label:
                if cleaned_prefix:
                    name_parts.append(cleaned_prefix)
                inline_address = _extract_value_after_any_label(line, ADDRESS_LABELS)
                collecting_address = True
                if inline_address:
                    address_parts.append(inline_address)
                continue

            cleaned_line = _cleanup_field(line)
            if cleaned_line and name_parts and _looks_like_address_candidate(cleaned_line):
                collecting_address = True
                address_parts.append(cleaned_line)
                continue

            if cleaned_line:
                name_parts.append(cleaned_line)
            continue

        current, _ = _cut_before_markers(line, ADDRESS_STOP_LABELS)
        current, _ = _cut_before_first_nine_digit(current)
        cleaned_current = _cleanup_field(current)
        if not cleaned_current:
            continue
        address_parts.append(cleaned_current)

    return ' '.join(name_parts).strip(), _cleanup_extracted_address(', '.join(address_parts))


def _extract_buyer_name_from_section(section_lines: list[str]) -> tuple[str, int]:
    parts: list[str] = []
    consumed_lines = 0

    for index, line in enumerate(section_lines):
        current, has_address_label = _cut_before_markers(line, ADDRESS_LABELS)
        current = _cleanup_field(current)
        if not current and has_address_label:
            break
        if parts and (_looks_like_address_candidate(line) or _starts_with_any_label(line, ADDRESS_LABELS)):
            break
        if current:
            parts.append(current)
            consumed_lines = index + 1
        if has_address_label or len(parts) >= 3:
            break

    return ' '.join(parts).strip(), consumed_lines


def _extract_buyer_address_from_section(section_lines: list[str], used_name_lines: int) -> str:
    if not section_lines:
        return ''

    label_index: int | None = None
    parts: list[str] = []

    for index, line in enumerate(section_lines):
        extracted = _extract_value_after_any_label(line, ADDRESS_LABELS)
        if extracted is not None:
            label_index = index
            if extracted:
                parts.append(extracted)
            break

    start_index = 0
    if label_index is not None:
        start_index = label_index + 1
    else:
        start_index = min(used_name_lines, len(section_lines))

    for index in range(start_index, len(section_lines)):
        line = section_lines[index]
        current, hit_label = _cut_before_markers(line, ADDRESS_STOP_LABELS)
        current, hit_nine_digit = _cut_before_first_nine_digit(current)
        cleaned = _cleanup_field(current)
        if not cleaned:
            if parts:
                break
            continue
        if _looks_like_metadata_line(cleaned) and not _looks_like_address_candidate(cleaned):
            break
        if label_index is None and not parts and not _looks_like_address_candidate(cleaned):
            continue
        parts.append(cleaned)
        if hit_label or hit_nine_digit:
            break
        if len(parts) >= 4:
            break

    return _cleanup_extracted_address(', '.join(parts))


def _extract_value_after_any_label(text: str, labels: Iterable[str]) -> str | None:
    for label in labels:
        values = _extract_label_values(text, label)
        if values:
            return values[-1]
        if re.fullmatch(rf'(?i){re.escape(label)}\s*:?', _cleanup_field(text)):
            return ''
    return None


def _extract_buyer_inn(lines: list[str], searchable_text: str, buyer_section_lines: list[str]) -> str:
    if buyer_section_lines:
        buyer_section_text = '\n'.join(buyer_section_lines)
        value = _extract_inn_value(buyer_section_lines, buyer_section_text, LABELS['buyer_inn'])
        if value:
            return value

        digit_match = re.search(r'(?<!\d)(\d{9})(?!\d)', buyer_section_text)
        if digit_match:
            return digit_match.group(1)

    fallback = _extract_inn_value(lines, searchable_text, LABELS['buyer_inn'])
    if fallback:
        return fallback

    digit_match = re.search(r'(?<!\d)(\d{9})(?!\d)', searchable_text)
    return digit_match.group(1) if digit_match else ''


def _extract_inn_value(lines: list[str], searchable_text: str, labels: Iterable[str]) -> str:
    for label in labels:
        for line in lines:
            match = re.search(rf'(?i)(?:^|\s){re.escape(label)}\s*:?\s*(?P<tail>.*)', line)
            if match:
                inn = _normalize_inn(match.group('tail'))
                if inn:
                    return inn

    for label in labels:
        match = re.search(rf'(?i)(?:^|\s){re.escape(label)}\s*:?\s*(?P<tail>.*)', searchable_text)
        if match:
            inn = _normalize_inn(match.group('tail'))
            if inn:
                return inn
    return ''


def _normalize_inn(value: str) -> str:
    match = re.search(r'(?<!\d)(\d{9})(?!\d)', value)
    return match.group(1) if match else _cleanup_field(value)


def _cut_before_markers(value: str, markers: Iterable[str]) -> tuple[str, bool]:
    earliest = len(value)
    found = False
    for marker in markers:
        match = re.search(rf'(?i)(?:^|\s){re.escape(marker)}\b\s*:?', value)
        if match and match.start() < earliest:
            earliest = match.start()
            found = True
    return value[:earliest], found


def _cut_before_first_nine_digit(value: str) -> tuple[str, bool]:
    match = re.search(r'(?<!\d)\d{9}(?!\d)', value)
    if match is None:
        return value, False
    return value[: match.start()], True


def _cleanup_extracted_address(value: str) -> str:
    current, _ = _cut_before_markers(value, ADDRESS_STOP_LABELS)
    current, _ = _cut_before_first_nine_digit(current)
    cleaned = _cleanup_field(current)
    cleaned = re.sub(r'\s*,\s*,\s*', ', ', cleaned)
    cleaned = re.sub(r'\s{2,}', ' ', cleaned)
    return cleaned.strip(' ,;')


def _starts_with_any_label(value: str, labels: Iterable[str]) -> bool:
    for label in labels:
        if re.search(rf'(?i)(?:^|\s){re.escape(label)}\s*:?', value):
            return True
    return False


def _looks_like_metadata_line(line: str) -> bool:
    lowered = line.lower()
    return any(word in lowered for word in LINE_SKIP_WORDS)


def _looks_like_address_candidate(line: str) -> bool:
    lowered = line.lower()
    if any(hint in lowered for hint in CITY_HINTS + DISTRICT_HINTS + STREET_HINTS + MFY_HINTS):
        return True
    if ',' in line or ';' in line:
        return True
    return bool(re.search(r'\d+\s*[-/]?\s*(?:uy|дом)', lowered))


def _split_buyer_address(address: str) -> tuple[str, str]:
    if not address:
        return '', ''

    normalized = _normalize_address_for_parsing(address)
    parts = [_cleanup_address_part(part) for part in re.split(r',|;', normalized) if _cleanup_address_part(part)]

    city = _extract_city_from_address(normalized, parts)
    street = _extract_street_from_parts(parts, city)
    if not street:
        street = _extract_street_from_address(normalized)

    return city, street


def _extract_city_from_address(address: str, parts: list[str]) -> str:
    city_match = re.search(r'(?i)(?:\bг\.?\b|\bгород\b)\s+(?P<city>[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳʼ`\'-]+)', address)
    if city_match:
        return _cleanup_location_value(city_match.group('city'))

    for part in parts:
        lowered = part.lower()
        if any(city in lowered for city in KNOWN_CITIES):
            return _cleanup_location_value(re.sub(r'(?i)^(?:город|г\.|city|shahar)\s+', '', part))

    if parts:
        first = re.sub(r'(?i)^(?:город|г\.|city|shahar)\s+', '', parts[0])
        tokens = [token for token in first.split() if token]
        return tokens[0] if tokens else ''
    return ''


def _extract_street_from_parts(parts: list[str], city: str) -> str:
    street_parts: list[str] = []
    for part in parts:
        lowered = part.lower()
        if city and _cleanup_location_value(part).upper() == city.upper():
            continue
        if any(marker in lowered for marker in DISTRICT_HINTS):
            continue
        if any(marker in lowered for marker in MFY_HINTS) and not any(marker in lowered for marker in STREET_HINTS + ('дом', 'uy')):
            continue
        cleaned = _normalize_street_part(part)
        if cleaned:
            street_parts.append(cleaned)
    return ', '.join(street_parts)


def _extract_street_from_address(address: str) -> str:
    search_area = address
    street_match = re.search(
        r'(?i)(?P<street>[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ0-9\'` -]+(?:kochasi|ko`cha|ko\'cha|улица|ул\.?|проспект|переулок)[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ0-9\'` .,/ -]*)',
        search_area,
    )
    if street_match:
        cleaned = _normalize_street_part(street_match.group('street'))
        return cleaned
    return ''


def _cleanup_address_part(value: str) -> str:
    cleaned = _cleanup_field(value)
    cleaned = re.sub(r'(?i)^(?:адрес|address)\s*:?\s*', '', cleaned)
    return cleaned.strip(' ,;')


def _normalize_street_part(value: str) -> str:
    cleaned = _cleanup_address_part(value)
    cleaned = re.sub(r'(?i)^(?:город|г\.|city|shahar)\s+', '', cleaned)
    cleaned = re.sub(r'(?i)^[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ\'` -]+\s+(?:район|р-н|tumani|tuman)\s*,?\s*', '', cleaned)
    cleaned = re.sub(r'(?i)^(?:мфй|mfy|mahalla)\s+', '', cleaned)
    return cleaned.strip(' ,;')


def _normalize_address_for_parsing(address: str) -> str:
    normalized = _normalize_text(address)
    normalized = re.sub(r'(?i)\bko`chasi\b', 'KOCHASI', normalized)
    normalized = re.sub(r'(?i)\bko‘chasi\b', 'KOCHASI', normalized)
    normalized = re.sub(r"(?i)\bko'chasi\b", 'KOCHASI', normalized)
    normalized = re.sub(r'(?i)\bko`cha\b', 'KOCHA', normalized)
    normalized = re.sub(r"(?i)\bko'cha\b", 'KOCHA', normalized)
    normalized = re.sub(r'(?i)\bўй\b', 'UY', normalized)
    normalized = re.sub(r'(?i)\bуй\b', 'UY', normalized)
    return normalized


def _cleanup_location_value(value: str | None) -> str:
    cleaned = _cleanup_field(value)
    cleaned = re.sub(r'(?i)^(город|г\.|район|р-н)\s+', '', cleaned)
    tokens = [token for token in cleaned.split() if token]
    return tokens[0] if tokens else cleaned.strip(' ,;')


def _extract_total_cost(tables: list[list[list[str]]], lines: list[str], searchable_text: str) -> str:
    table_cost = _extract_total_cost_from_tables(tables)
    if table_cost:
        return table_cost

    normalized_text = _normalize_text(searchable_text)
    patterns = (
        r'Стоимость\s*поставки\s*с\s*уч[её]том\s*НДС',
        r'Стоимость\s*товаров\s*\(работ,\s*услуг\),\s*имущественных\s*прав\s*с\s*учетом\s*налога\s*-\s*всего',
        r'Всего\s*к\s*оплате',
    )

    for pattern in patterns:
        fragment_match = re.search(rf'{pattern}(?P<tail>.{{0,160}})', normalized_text, re.IGNORECASE)
        if fragment_match:
            amount = _pick_best_amount(_extract_amount_candidates(fragment_match.group('tail')))
            if amount:
                return amount

    for index, line in enumerate(lines):
        if any(re.search(pattern, line, re.IGNORECASE) for pattern in patterns):
            candidates: list[str] = []
            for offset in range(0, 4):
                candidate_index = index + offset
                if candidate_index >= len(lines):
                    break
                candidates.extend(_extract_amount_candidates(lines[candidate_index]))
            amount = _pick_best_amount(candidates)
            if amount:
                return amount
    return ''


def _extract_total_cost_from_tables(tables: list[list[list[str]]]) -> str:
    keywords = ('стоимость', 'ндс', 'всего к оплате')
    for table in tables:
        for row in table:
            cleaned = [_cleanup_field(cell) for cell in row]
            joined = ' '.join(cell for cell in cleaned if cell).lower()
            if not joined or not any(keyword in joined for keyword in keywords):
                continue
            candidates: list[str] = []
            for cell in cleaned:
                candidates.extend(_extract_amount_candidates(cell))
            amount = _pick_best_amount(candidates)
            if amount:
                return amount
    return ''


def _extract_product_rows(tables: list[list[list[str]]], lines: list[str]) -> list[ProductRow]:
    table_rows = _extract_product_rows_from_tables(tables)
    if table_rows:
        return table_rows
    return _extract_product_rows_from_lines(lines)


def _extract_product_rows_from_tables(tables: list[list[list[str]]]) -> list[ProductRow]:
    result: list[ProductRow] = []
    for table in tables:
        if not table:
            continue

        product_column = _find_table_column(table, PRODUCT_HEADER_HINTS)
        quantity_column = _find_table_column(table, QUANTITY_HEADER_HINTS)
        cost_column = _find_table_column(table, COST_HEADER_HINTS)
        if quantity_column is None and cost_column is None:
            continue

        for row in table:
            cells = [_cleanup_field(cell) for cell in row]
            joined = ' '.join(cell for cell in cells if cell).lower()
            if not joined:
                continue
            if any(skip in joined for skip in PRODUCT_SKIP_WORDS):
                continue
            if 'итого' in joined or 'всего к оплате' in joined:
                continue

            if product_column is not None and product_column < len(cells):
                product_name = cells[product_column]
                if not re.search(r'[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ]', product_name):
                    continue

            quantity = ''
            if quantity_column is not None and quantity_column < len(cells):
                quantity = _normalize_quantity(cells[quantity_column])
            if not quantity:
                quantity = _extract_quantity_from_cells(cells, quantity_column)

            cost = ''
            if cost_column is not None and cost_column < len(cells):
                cost = _normalize_amount(cells[cost_column])
            if not cost:
                numeric_cells = [_normalize_amount(cell) for cell in cells if _normalize_amount(cell)]
                cost = _pick_best_amount(numeric_cells)

            if quantity or cost:
                result.append(ProductRow(quantity=quantity, cost_with_vat=cost))

    return _deduplicate_product_rows(result)


def _extract_product_rows_from_lines(lines: list[str]) -> list[ProductRow]:
    result: list[ProductRow] = []
    for line in lines:
        lowered = line.lower()
        if any(skip in lowered for skip in PRODUCT_SKIP_WORDS):
            continue
        if any(skip in lowered for skip in LINE_SKIP_WORDS):
            continue
        if not re.search(r'[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ]', line):
            continue

        raw_numbers = re.findall(r'\d+(?:[.,]\d+)?', line)
        if len(raw_numbers) < 2:
            continue

        if re.match(r'^\d+[\.)]?\s+', line):
            raw_numbers = raw_numbers[1:]
        if not raw_numbers:
            continue

        quantity = _normalize_quantity(raw_numbers[0])
        cost = _normalize_amount(raw_numbers[-1]) if len(raw_numbers) > 1 else ''
        if quantity or cost:
            result.append(ProductRow(quantity=quantity, cost_with_vat=cost))

    return _deduplicate_product_rows(result)


def _find_table_column(table: list[list[str]], hints: tuple[str, ...]) -> int | None:
    max_columns = max(len(row) for row in table)
    header_rows = table[: min(4, len(table))]
    for column_index in range(max_columns):
        combined = ' '.join(
            _cleanup_field(row[column_index])
            for row in header_rows
            if column_index < len(row) and _cleanup_field(row[column_index])
        ).lower()
        if combined and any(hint in combined for hint in hints):
            return column_index
    return None


def _extract_quantity_from_cells(cells: list[str], quantity_column: int | None) -> str:
    if quantity_column is not None and quantity_column < len(cells):
        return _normalize_quantity(cells[quantity_column])

    seen_text = False
    for cell in cells:
        if re.search(r'[A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ]', cell):
            seen_text = True
            continue
        if not seen_text:
            continue
        quantity = _normalize_quantity(cell)
        if quantity:
            return quantity
    return ''


def _extract_amount_candidates(value: str) -> list[str]:
    candidates: list[str] = []
    amount_pattern = r'(?<!\d)(?:\d{1,3}(?:[ \u202f.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?!\d)'
    for match in re.finditer(amount_pattern, value):
        normalized = _normalize_amount(match.group(0))
        if normalized:
            candidates.append(normalized)
    return candidates


def _pick_best_amount(candidates: list[str]) -> str:
    best_text = ''
    best_value = Decimal('-1')
    for candidate in candidates:
        try:
            numeric = Decimal(candidate.replace(',', '.'))
        except InvalidOperation:
            continue
        if numeric > best_value:
            best_value = numeric
            best_text = candidate
    return best_text


def _deduplicate_product_rows(rows: list[ProductRow]) -> list[ProductRow]:
    seen: set[tuple[str, str]] = set()
    result: list[ProductRow] = []
    for row in rows:
        key = (row.quantity, row.cost_with_vat)
        if key in seen:
            continue
        seen.add(key)
        result.append(row)
    return result


def _cleanup_field(value: str | None) -> str:
    return _normalize_text(value).strip(' :;')


def _normalize_quantity(value: str) -> str:
    cleaned = value.replace(' ', '')
    if not re.fullmatch(r'\d+(?:[.,]\d+)?', cleaned):
        return ''
    try:
        number = Decimal(cleaned.replace(',', '.'))
    except InvalidOperation:
        return ''
    if number == number.to_integral():
        return str(int(number))
    return format(number.normalize(), 'f').rstrip('0').rstrip('.')


def _normalize_amount(value: str) -> str:
    if not value:
        return ''
    cleaned = value.replace(' ', '').replace('\u202f', '').replace(',', '.')
    match = re.search(r'\d+(?:\.\d+)?', cleaned)
    if not match:
        return ''
    number = match.group(0)
    if '.' not in number:
        return number
    if number.endswith('.00'):
        return number[:-3]
    return number.rstrip('0').rstrip('.')

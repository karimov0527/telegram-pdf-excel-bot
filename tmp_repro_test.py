from app.services.parser import parse_invoice
from app.services.pdf_reader import PdfContent

cases = [
    [
        'Поставщик: SELLER LLC',
        'Адрес: ГОРОД ТАШКЕНТ, УЧТЕПИНСКИЙ РАЙОН, SELLER STREET 5-UY',
        'Покупатель: BUYER LLC',
        'Адрес: ГОРОД ТАШКЕНТ, ЯШНАБАДСКИЙ РАЙОН,',
        'OHANGRABO KOCHASI 1-UY',
        'Идентификационный номер покупателя (ИНН): 123456789',
        '1 Товар A 50 125000',
    ],
    [
        'Поставщик: SELLER LLC Адрес: ГОРОД ТАШКЕНТ, УЧТЕПИНСКИЙ РАЙОН, SELLER STREET 5-UY',
        'Покупатель: BUYER LLC Адрес: ГОРОД ТАШКЕНТ, ЯШНАБАДСКИЙ РАЙОН,',
        'OHANGRABO KOCHASI 1-UY',
        'Идентификационный номер покупателя (ИНН): 123456789',
        '1 Товар A 50 125000',
    ],
    [
        'Поставщик: SELLER LLC Адрес: ГОРОД ТАШКЕНТ, УЧТЕПИНСКИЙ РАЙОН, SELLER STREET 5-UY Покупатель: BUYER LLC Адрес: ГОРОД ТАШКЕНТ, ЯШНАБАДСКИЙ РАЙОН,',
        'OHANGRABO KOCHASI 1-UY',
        'Идентификационный номер покупателя (ИНН): 123456789',
        '1 Товар A 50 125000',
    ],
]
for idx, lines in enumerate(cases, start=1):
    rows = parse_invoice(PdfContent(text='\n'.join(lines), lines=lines, tables=[]))
    print('CASE', idx, rows[0]['Адрес Покупателя'], rows[0]['Город Покупателя'], rows[0]['Район покупателя'], rows[0]['Улица покупателя'])

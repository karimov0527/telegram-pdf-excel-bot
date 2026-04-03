from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    Document,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

from app.services.document_store import StoredDocument, delete_document, get_document, list_documents, save_document, update_document
from app.services.excel_writer import append_invoice_rows_to_excel, get_existing_rows, write_invoice_rows_to_excel
from app.services.parser import HEADERS, parse_invoice
from app.services.pdf_reader import extract_pdf_content
from app.utils.config import Settings

router = Router(name='documents')
logger = logging.getLogger(__name__)

HISTORY_BUTTON = 'Eski hujjatlar'
PDF_TO_EXCEL_BUTTON = 'PDF to Excel'

_pending_rows: dict[int, list[dict[str, str]]] = {}
_pending_names: dict[int, str] = {}
_pending_append_confirm: dict[int, tuple[list[dict[str, str]], int]] = {}
_doc_pick_lists: dict[tuple[int, str], list[StoredDocument]] = {}


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    await message.answer(
        'Pastdagi tugmalardan foydalaning: `Eski hujjatlar` yoki `PDF to Excel`.',
        reply_markup=_build_main_keyboard(),
    )


@router.message(Command('help'))
async def help_handler(message: Message) -> None:
    await message.answer(
        'Pastdagi tugmalar ishlaydi:\n'
        '1. Eski hujjatlar\n'
        '2. PDF to Excel\n\n'
        'Shahar va ko\'cha oluvchining manzilidan olinadi.\n'
        'Excel ustunlari: Поставщик, Покупатель, Адрес Покупателя, '
        'Идентификационный номер покупателя (ИНН), Дата, Количество, '
        'Стоимость  поставки  с учетом НДС, Город Покупателя, '
        'Улица покупателя, Номер документа, Уровень риска:',
        reply_markup=_build_main_keyboard(),
    )


@router.message(Command('files'))
@router.message(F.text == HISTORY_BUTTON)
async def files_handler(message: Message, settings: Settings) -> None:
    user_id = _get_message_user_id(message)
    documents = list_documents(settings.db_path, user_id)
    if not documents:
        await message.answer('Sizda hali saqlangan Excel fayllar yo\'q.', reply_markup=_build_main_keyboard())
        return

    _doc_pick_lists[(user_id, 'view')] = documents
    _doc_pick_lists[(user_id, 'delete')] = documents
    await message.answer(
        'Sizning oldin yaratilgan Excel fayllaringiz:',
        reply_markup=_build_history_keyboard(documents),
    )


@router.callback_query(F.data == 'history_delete_mode')
async def history_delete_mode(callback: CallbackQuery, settings: Settings) -> None:
    user_id = _get_user_id(callback)
    if user_id is None:
        await callback.answer('Foydalanuvchi topilmadi.', show_alert=True)
        return

    documents = list_documents(settings.db_path, user_id)
    if not documents:
        await callback.answer('O\'chirish uchun hujjat topilmadi.', show_alert=True)
        return

    _doc_pick_lists[(user_id, 'delete')] = documents
    await callback.message.answer(
        'Qaysi eski hujjatni o\'chirmoqchisiz?',
        reply_markup=_build_pick_keyboard(documents, action='delete'),
    )
    await callback.answer('Delete rejimi ochildi')


@router.message(F.text == PDF_TO_EXCEL_BUTTON)
async def pdf_to_excel_info_handler(message: Message) -> None:
    await message.answer('PDF faylni document sifatida yuboring. Men uni Excelga aylantiraman.', reply_markup=_build_main_keyboard())


@router.message(F.document)
async def document_handler(message: Message, settings: Settings) -> None:
    document = message.document
    if document is None:
        await message.answer('Fayl topilmadi. PDF hujjat yuboring.', reply_markup=_build_main_keyboard())
        return

    if not _is_pdf(document):
        await message.answer('Faqat PDF hujjatlar qabul qilinadi.', reply_markup=_build_main_keyboard())
        return

    input_path = _build_storage_path(settings.input_dir, document.file_name)
    user_id = _get_message_user_id(message)

    try:
        telegram_file = await message.bot.get_file(document.file_id)
        await message.bot.download_file(telegram_file.file_path, destination=input_path)

        pdf_content = extract_pdf_content(input_path)
        rows = parse_invoice(pdf_content)

        _pending_rows[user_id] = rows
        _pending_names[user_id] = _build_output_stem(document)

        await message.answer(
            'PDF o\'qildi. Qaysi usulni tanlaysiz?',
            reply_markup=_build_action_keyboard(),
        )
    except Exception:
        logger.exception('Failed to process document %s', document.file_name)
        await message.answer(
            'PDF ni qayta ishlashda xatolik yuz berdi. Hujjat formatini tekshirib qayta urinib ko\'ring.',
            reply_markup=_build_main_keyboard(),
        )
    finally:
        _safe_unlink(input_path)


@router.callback_query(F.data == 'excel_append')
async def append_to_previous_excel(callback: CallbackQuery, settings: Settings) -> None:
    user_id = _get_user_id(callback)
    if user_id is None:
        await callback.answer('Foydalanuvchi topilmadi.', show_alert=True)
        return

    rows = _pending_rows.get(user_id)
    if not rows:
        await callback.answer('Avval PDF yuboring.', show_alert=True)
        return

    documents = list_documents(settings.db_path, user_id)
    if not documents:
        await callback.answer('Sizda qo\'shish uchun eski Excel fayl yo\'q.', show_alert=True)
        return

    _doc_pick_lists[(user_id, 'append')] = documents
    await callback.message.answer(
        'Qaysi eski Excel faylga qo\'shilsin?',
        reply_markup=_build_pick_keyboard(documents, action='append'),
    )
    await callback.answer('Faylni tanlang')
    await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data.startswith('pick:'))
async def pick_file_action(callback: CallbackQuery, settings: Settings) -> None:
    user_id = _get_user_id(callback)
    if user_id is None:
        await callback.answer('Foydalanuvchi topilmadi.', show_alert=True)
        return

    _, action, index_raw = callback.data.split(':', 2)
    documents = _doc_pick_lists.get((user_id, action), [])
    try:
        index = int(index_raw)
    except ValueError:
        await callback.answer('Fayl tanlashda xato.', show_alert=True)
        return

    if index < 0 or index >= len(documents):
        await callback.answer('Fayl topilmadi.', show_alert=True)
        return

    document = documents[index]

    if action == 'view':
        await callback.message.answer_document(
            document=BufferedInputFile(document.content, filename=document.filename),
            caption='Sizning saqlangan Excel faylingiz.',
        )
        await callback.answer('Yuborildi')
        return

    if action == 'delete':
        deleted = delete_document(settings.db_path, document.id, user_id)
        if not deleted:
            await callback.answer('Hujjat topilmadi.', show_alert=True)
            return
        await callback.answer('O\'chirildi')
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer('Tanlangan eski hujjat o\'chirildi.', reply_markup=_build_main_keyboard())
        return

    rows = _pending_rows.get(user_id)
    if not rows:
        await callback.answer('Avval PDF yuboring.', show_alert=True)
        return

    duplicate_count = _count_duplicate_rows(rows, get_existing_rows(document.content))
    if duplicate_count > 0:
        _pending_append_confirm[user_id] = (rows, document.id)
        await callback.message.answer(
            f'{duplicate_count} ta satr shu Excel ichida allaqachon bor. Baribir qo\'shilsinmi?',
            reply_markup=_build_confirmation_keyboard(),
        )
        await callback.answer('Tasdiqlash kerak')
        await callback.message.edit_reply_markup(reply_markup=None)
        return

    await _complete_append(callback, settings, user_id, rows, document)


@router.callback_query(F.data == 'excel_new')
async def create_new_excel(callback: CallbackQuery, settings: Settings) -> None:
    user_id = _get_user_id(callback)
    if user_id is None:
        await callback.answer('Foydalanuvchi topilmadi.', show_alert=True)
        return

    rows = _pending_rows.pop(user_id, None)
    source_name = _pending_names.pop(user_id, 'invoice')
    if not rows:
        await callback.answer('Avval PDF yuboring.', show_alert=True)
        return

    date_prefix = datetime.now().strftime('%Y-%m-%d')
    filename = f'{date_prefix}_{source_name}_{uuid4().hex[:8]}.xlsx'
    content = write_invoice_rows_to_excel(rows)
    save_document(settings.db_path, user_id, filename, content)

    await callback.message.answer_document(
        document=BufferedInputFile(content, filename=filename),
        caption='Hozirgi PDF bo\'yicha yangi Excel fayl tayyorlandi.',
    )
    await callback.answer('Tayyor')
    await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data == 'confirm_append_yes')
async def confirm_append_yes(callback: CallbackQuery, settings: Settings) -> None:
    user_id = _get_user_id(callback)
    if user_id is None:
        await callback.answer('Foydalanuvchi topilmadi.', show_alert=True)
        return

    pending = _pending_append_confirm.pop(user_id, None)
    if pending is None:
        await callback.answer('Tasdiqlash uchun ma\'lumot topilmadi.', show_alert=True)
        return

    rows, document_id = pending
    document = get_document(settings.db_path, document_id, user_id)
    if document is None:
        await callback.answer('Excel hujjat topilmadi.', show_alert=True)
        return
    await _complete_append(callback, settings, user_id, rows, document)


@router.callback_query(F.data == 'confirm_append_no')
async def confirm_append_no(callback: CallbackQuery) -> None:
    user_id = _get_user_id(callback)
    if user_id is not None:
        _pending_append_confirm.pop(user_id, None)
        _pending_rows.pop(user_id, None)
        _pending_names.pop(user_id, None)
    await callback.answer('Qo\'shish bekor qilindi')
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer('Ma\'lumot eski Excelga qo\'shilmadi.', reply_markup=_build_main_keyboard())


@router.message()
async def fallback_handler(message: Message) -> None:
    await message.answer('Pastdagi tugmalardan foydalaning yoki PDF hujjat yuboring.', reply_markup=_build_main_keyboard())


async def _complete_append(
    callback: CallbackQuery,
    settings: Settings,
    user_id: int,
    rows: list[dict[str, str]],
    document: StoredDocument,
) -> None:
    content = append_invoice_rows_to_excel(rows, document.content)
    update_document(settings.db_path, document.id, document.filename, content)
    _pending_rows.pop(user_id, None)
    _pending_names.pop(user_id, None)

    await callback.message.answer_document(
        document=BufferedInputFile(content, filename=document.filename),
        caption='Yangi ma\'lumotlar tanlangan eski Excel faylga qo\'shildi.',
    )
    await callback.answer('Tayyor')
    await callback.message.edit_reply_markup(reply_markup=None)


def _count_duplicate_rows(new_rows: list[dict[str, str]], existing_rows: list[dict[str, str]]) -> int:
    existing_keys = {_row_key(row) for row in existing_rows}
    return sum(1 for row in new_rows if _row_key(row) in existing_keys)


def _row_key(row: dict[str, str]) -> tuple[str, ...]:
    return tuple(str(row.get(header, '') or '').strip() for header in HEADERS)


def _build_main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=HISTORY_BUTTON), KeyboardButton(text=PDF_TO_EXCEL_BUTTON)]],
        resize_keyboard=True,
        persistent=True,
    )


def _build_action_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text='Eski Excelga qo\'shish', callback_data='excel_append')],
            [InlineKeyboardButton(text='Faqat shu PDFni Excel qilish', callback_data='excel_new')],
        ]
    )


def _build_confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text='Ha, baribir qo\'shilsin', callback_data='confirm_append_yes')],
            [InlineKeyboardButton(text='Yo\'q, bekor qilish', callback_data='confirm_append_no')],
        ]
    )


def _build_history_keyboard(documents: list[StoredDocument]) -> InlineKeyboardMarkup:
    keyboard = _build_pick_keyboard(documents, action='view').inline_keyboard
    keyboard.append([InlineKeyboardButton(text='Eski hujjatlarni ochirish', callback_data='history_delete_mode')])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def _build_pick_keyboard(documents: list[StoredDocument], action: str) -> InlineKeyboardMarkup:
    buttons = []
    for index, document in enumerate(documents[:10]):
        label = _shorten_filename(document.filename)
        buttons.append([InlineKeyboardButton(text=label, callback_data=f'pick:{action}:{index}')])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def _shorten_filename(name: str, max_length: int = 40) -> str:
    return name if len(name) <= max_length else f'{name[:37]}...'


def _get_user_id(callback: CallbackQuery) -> int | None:
    user = callback.from_user
    return user.id if user else None


def _get_message_user_id(message: Message) -> int:
    return message.from_user.id if message.from_user else message.chat.id


def _is_pdf(document: Document) -> bool:
    if document.mime_type == 'application/pdf':
        return True
    return bool(document.file_name and document.file_name.lower().endswith('.pdf'))


def _build_storage_path(base_dir: Path, original_name: str | None) -> Path:
    safe_name = Path(original_name or 'invoice.pdf').name
    suffix = Path(safe_name).suffix or '.pdf'
    return base_dir / f'{uuid4().hex}{suffix}'


def _build_output_stem(document: Document) -> str:
    original_name = Path(document.file_name or 'invoice.pdf').stem
    sanitized_name = ''.join(char if char.isalnum() or char in ('-', '_') else '_' for char in original_name)
    return sanitized_name.strip('_') or 'invoice'


def _safe_unlink(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        logger.warning('Failed to remove temporary file %s', path)


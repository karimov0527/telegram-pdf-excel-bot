# Telegram PDF -> Excel Bot

Python Telegram bot using `aiogram 3`.

## Features

- accepts PDF invoice files from Telegram users;
- extracts text and tables with `pdfplumber`;
- creates Excel files with buyer-focused columns;
- stores generated Excel documents in local SQLite database;
- lets each user view, append to, and delete only their own old documents;
- returns `.xlsx` files back in Telegram.

## Project structure

```text
telegram-pdf-excel-bot/
├─ app/
│  ├─ handlers/
│  │  └─ documents.py
│  ├─ services/
│  │  ├─ document_store.py
│  │  ├─ excel_writer.py
│  │  ├─ parser.py
│  │  └─ pdf_reader.py
│  ├─ utils/
│  │  ├─ config.py
│  │  └─ logging_setup.py
│  └─ bot.py
├─ data/
│  ├─ input/
│  └─ output/
├─ .env.example
├─ main.py
├─ requirements.txt
└─ README.md
```

## Excel columns

- Поставщик
- Покупатель
- Адрес Покупателя
- Идентификационный номер покупателя (ИНН)
- Дата
- Количество
- Город Покупателя
- Район покупателя
- Улица покупателя
- Номер документа

## Environment

Create `.env` from `.env.example` and fill token:

```env
BOT_TOKEN=your_telegram_bot_token_here
```

## Run locally

### Windows PowerShell

```powershell
cd telegram-pdf-excel-bot
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# set BOT_TOKEN inside .env
python main.py
```

### Linux/macOS

```bash
cd telegram-pdf-excel-bot
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# set BOT_TOKEN inside .env
python main.py
```

## SQLite notes

On startup the bot creates local database `data/bot.sqlite3` automatically if it does not exist.
Generated Excel files are stored inside SQLite as BLOB, so the bot can run on one computer without a separate database server.

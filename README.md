# Утилиты для работы с email и Telegram

Набор Python-скриптов для проверки email-адресов и отправки сообщений в Telegram.

## Содержание

- [email_domain_check.py](#email_domain_checkpy) - Проверка валидности email-доменов
- [telegram_send_text.py](#telegram_send_textpy) - Отправка текста в Telegram через бота

---

## email_domain_check.py

Скрипт для проверки валидности email-адресов через DNS и SMTP handshake.

### Функциональность

- ✅ Проверка формата email-адреса
- ✅ Проверка существования домена через DNS (A/AAAA/SOA записи)
- ✅ Проверка MX-записей домена (с учётом Null MX RFC 7505)
- ✅ SMTP handshake проверка существования пользователя (без отправки письма)
- ✅ Многопоточная проверка для ускорения работы
- ✅ Вывод результатов в различных форматах (TSV, CSV, JSON)
- ✅ Опциональный прогресс-бар

### Установка

```bash
pip install -r requirements.txt
```

Или напрямую:
```bash
pip install dnspython tqdm
```

**Примечание:** `tqdm` опционален - используется только для прогресс-бара.

### Использование

#### Базовые примеры

**Проверка отдельных email-адресов:**
```bash
python email_domain_check.py user@example.com admin@test.com
```

**Проверка из файла:**
```bash
python email_domain_check.py -i emails.txt
```

**Чтение из stdin:**
```bash
echo "user@example.com" | python email_domain_check.py
```

#### Расширенные опции

**Многопоточная проверка:**
```bash
python email_domain_check.py -i emails.txt --threads 10
```

**Пропуск SMTP проверки (только DNS/MX):**
```bash
python email_domain_check.py -i emails.txt --no-smtp
```

**Настройка таймаутов:**
```bash
python email_domain_check.py -i emails.txt --dns-timeout 5 --smtp-timeout 10
```

**Вывод в JSON:**
```bash
python email_domain_check.py -i emails.txt --format json -o results.json
```

**Вывод в CSV:**
```bash
python email_domain_check.py -i emails.txt --format csv -o results.csv
```

**С прогресс-баром:**
```bash
python email_domain_check.py -i emails.txt --progress
```

### Параметры командной строки

```
-i, --input FILE          Файл со списком email (если не указан — читаем stdin/аргументы)
emails                    Email адреса для проkверки (если не указан -i)
--dns-timeout SECONDS     Таймаут DNS запросов в секундах (по умолчанию: 4.0)
--smtp-timeout SECONDS    Таймаут SMTP соединений в секундах (по умолчанию: 6.0)
--no-smtp                 Пропустить SMTP handshake проверку
--threads N               Количество потоков для параллельной проверки (по умолчанию: 1)
--format {tsv,csv,json}   Формат вывода (по умолчанию: tsv)
-o, --output FILE         Файл для сохранения результатов (если не задан — stdout)
--progress                Показать прогресс-бар (требует tqdm)
```

### Формат входного файла

Файл может содержать email адреса в различных форматах:
```
user1@example.com
user2@test.com, user3@domain.org
user4@mail.com user5@site.net
# Комментарии игнорируются
```

### Возможные статусы

- **"домен валиден"** - Домен существует и имеет MX-записи
- **"домен отсутствует"** - Домен не существует (NXDOMAIN) или некорректный формат email
- **"MX-записи отсутствуют или некорректны"** - Домен существует, но не имеет MX-записей (включая Null MX)

### Дополнительные поля в выводе

- `mx_status`: `MX ok` / `MX отсутствуют или некорректны`
- `smtp_status`: `smtp ok` / `smtp rejected` / `smtp blocked` / `smtp unknown`
- `mx_host_used`: MX-сервер, использованный для проверки
- `details`: Детальная информация о проверке

### Примеры вывода

**TSV формат (по умолчанию):**
```
email	status	domain	mx_status	smtp_status	mx_host_used	details
user@example.com	домен валиден	example.com	MX ok	smtp ok	mail.example.com	mx=mail.example.com; RCPT accepted (250)
```

**JSON формат:**
```json
[
  {
    "email": "user@example.com",
    "status": "домен валиден",
    "domain": "example.com",
    "mx_status": "MX ok",
    "smtp_status": "smtp ok",
    "mx_host_used": "mail.example.com",
    "details": "mx=mail.example.com; RCPT accepted (250)"
  }
]
```

### Примечания

- **SMTP проверка best-effort**: Многие почтовые серверы (Gmail, Outlook и др.) блокируют или искажают RCPT TO проверки для защиты от перечисления адресов (anti-enumeration)
- **Null MX**: Скрипт учитывает Null MX записи (MX 0 .) согласно RFC 7505
- **Многопоточность**: Рекомендуется использовать `--threads 5-10` для оптимальной производительности при проверке больших списков
- **Таймауты**: При проблемах с сетью можно увеличить таймауты через `--dns-timeout` и `--smtp-timeout`

---

## telegram_send_text.py

Скрипт для отправки текста из файла в приватный Telegram-чат через бота.

### Функциональность

- ✅ Отправка текста из .txt файла в Telegram
- ✅ Поддержка переменных окружения для токена и chat_id
- ✅ Обработка ошибок API
- ✅ Таймаут для предотвращения зависаний

### Установка

```bash
pip install requests
```

### Настройка

#### 1. Создание бота

1. Откройте Telegram и найдите [@BotFather](https://t.me/BotFather)
2. Отправьте команду `/newbot`
3. Следуйте инструкциям и получите **TOKEN** бота (формат: `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`)

#### 2. Получение Chat ID

**Способ 1: Через getUpdates API**
1. Напишите вашему боту любое сообщение
2. Откройте в браузере: `https://api.telegram.org/bot<TOKEN>/getUpdates`
3. Найдите в ответе поле `"chat":{"id":123456789}` - это ваш **CHAT_ID**

**Способ 2: Через специального бота**
1. Найдите [@userinfobot](https://t.me/userinfobot) или [@getidsbot](https://t.me/getidsbot)
2. Бот покажет ваш ID

### Использование

#### Вариант 1: Переменные окружения (рекомендуется)

```bash
export TG_BOT_TOKEN="123456789:ABCdefGHIjklMNOpqrsTUVwxyz"
export TG_CHAT_ID="123456789"
python telegram_send_text.py --file message.txt
```

#### Вариант 2: Параметры командной строки

```bash
python telegram_send_text.py \
  --file message.txt \
  --token "123456789:ABCdefGHIjklMNOpqrsTUVwxyz" \
  --chat-id "123456789"
```

#### Вариант 3: Комбинация

```bash
export TG_BOT_TOKEN="123456789:ABCdefGHIjklMNOpqrsTUVwxyz"
python telegram_send_text.py --file message.txt --chat-id "123456789"
```

### Параметры командной строки

```
--file FILE          Путь к .txt файлу с текстом (обязательный)
--token TOKEN         Токен бота (или переменная окружения TG_BOT_TOKEN)
--chat-id ID          Chat ID получателя (или переменная окружения TG_CHAT_ID)
```

### Примеры

**Отправка простого сообщения:**
```bash
echo "Привет из скрипта!" > message.txt
python telegram_send_text.py --file message.txt
```

**Отправка многострочного текста:**
```bash
cat > report.txt << EOF
Отчёт о проверке email:
- Проверено: 100 адресов
- Валидных: 85
- Невалидных: 15
EOF

python telegram_send_text.py --file report.txt
```

**Использование в скрипте:**
```bash
#!/bin/bash
export TG_BOT_TOKEN="your_token"
export TG_CHAT_ID="your_chat_id"

# Проверяем email и отправляем результат
python email_domain_check.py -i emails.txt --format json -o results.json
python telegram_send_text.py --file results.json
```

### Обработка ошибок

Скрипт выводит понятные сообщения об ошибках:

- **Не указан token/chat-id**: Проверьте переменные окружения или параметры командной строки
- **Файл пустой**: Убедитесь, что файл содержит текст
- **Ошибка Telegram API**: Проверьте токен, chat_id и доступность API Telegram

### Безопасность

⚠️ **Важно**: Не коммитьте токены и chat_id в репозиторий!

Рекомендуется:
- Использовать переменные окружения
- Добавить `.env` файл в `.gitignore` (если используете)
- Не передавать токены через параметры командной строки в публичных местах

---

## Общие зависимости

Все зависимости указаны в `requirements.txt`:

```
dnspython
tqdm
requests
```

Установка всех зависимостей:
```bash
pip install -r requirements.txt
```

---

## Примеры совместного использования

### Проверка email и отправка результатов в Telegram

```bash
#!/bin/bash
export TG_BOT_TOKEN="your_token"
export TG_CHAT_ID="your_chat_id"

# Проверяем email
python email_domain_check.py -i emails.txt --format json -o results.json

# Отправляем результаты
python telegram_send_text.py --file results.json
```

### Автоматическая проверка с уведомлениями

```bash
#!/bin/bash
export TG_BOT_TOKEN="your_token"
export TG_CHAT_ID="your_chat_id"

# Проверяем email с прогресс-баром
python email_domain_check.py -i emails.txt --threads 10 --progress -o results.tsv

# Формируем краткий отчёт
echo "Проверка завершена. Результаты сохранены в results.tsv" > report.txt
python telegram_send_text.py --file report.txt
```

---

## Лицензия

Скрипты предоставляются "как есть" для использования.


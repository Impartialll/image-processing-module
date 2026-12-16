# Модуль обробки зображень (Image-Processing-модуль)

Індивідуальне завдання з технологічної практики, варіант 14.
Виконавець: Мельничук Максим Русланович, група ІПЗ-41, РДГУ.

Модуль зменшує та обрізає зображення JPEG, PNG і WebP. Працює через REST API та вебсторінку.

## Швидкий запуск

Потрібен лише [Docker Desktop](https://www.docker.com/products/docker-desktop/) (у Linux – Docker Engine з Docker Compose v2). Перед запуском він має працювати: статус **Engine running**. Під час першого запуску потрібен Інтернет.

**Windows.** Розпакуйте архів і двічі клацніть `start.bat`. Він створить ключ, запустить модуль, покаже ключ у вікні та відкриє вебсторінку.

**Linux, macOS, Git Bash або WSL:**

```bash
./scripts/deploy.sh 1.1.0
grep API_KEY .env
```

**Перевірка роботи:**

1. Відкрийте http://127.0.0.1:8000 і вставте ключ у поле «API-ключ».
2. Виберіть файл `samples/landscape.jpg`, вкажіть ширину 640 і натисніть «Обробити». Результат матиме розмір 640×427.
3. Виберіть «Обрізка», виділіть область мишею та знову натисніть «Обробити».

Зупинка: `docker compose down`.

<details>
<summary>Windows: запуск вручну з командного рядка (cmd)</summary>

```bat
copy /Y .env.example .env
powershell -NoProfile -Command "$k = -join (1..2 | ForEach-Object { [guid]::NewGuid().ToString('N') }); (Get-Content .env) -replace '^API_KEY=.*', ('API_KEY=' + $k) | Set-Content .env -Encoding ascii"
docker compose up -d --build --wait
type .env
```

</details>

| Проблема | Рішення |
|---|---|
| `failed to connect to the docker API` | запустити Docker Desktop і дочекатися **Engine running** |
| `port is already allocated` | закрити програму, яка займає порт 8000 або 9090 |
| `Неправильний або відсутній API-ключ` | скопіювати з `.env` лише значення після `API_KEY=` |

Адреси після запуску:

| Адреса | Призначення |
|---|---|
| http://127.0.0.1:8000 | вебсторінка модуля |
| http://127.0.0.1:8000/docs | документація API |
| http://127.0.0.1:9090 | Prometheus |

Ключ записано у файлі `.env` у змінній `API_KEY`. Сценарій `deploy.sh` після оновлення чекає на перевірку стану. Якщо нова версія не запускається, він повертає попередню. Коротка автоматична перевірка: `./scripts/smoke.sh`.

## API

Заголовок `X-API-Key` обов'язковий. Дані передаються як `multipart/form-data`.

| Запит | Поля | Дія |
|---|---|---|
| `POST /api/v1/images/resize` | `file`, `width` та/або `height`, `keep_aspect` | зменшення |
| `POST /api/v1/images/crop` | `file`, `x`, `y`, `width`, `height` | обрізка |
| `GET /health/live`, `GET /health/ready` | – | стан модуля |

Необов'язкові поля обох операцій: `output_format` (`original`, `jpeg`, `png`, `webp`) і `quality` (1–95, для JPEG та WebP).

```bash
API_KEY="$(sed -n 's/^API_KEY=//p' .env)"

curl -H "X-API-Key: $API_KEY" -F file=@samples/landscape.jpg \
  -F width=640 http://127.0.0.1:8000/api/v1/images/resize -o resized.jpg

curl -H "X-API-Key: $API_KEY" -F file=@samples/landscape.jpg \
  -F x=1000 -F y=150 -F width=768 -F height=640 -F output_format=webp \
  http://127.0.0.1:8000/api/v1/images/crop -o cropped.webp
```

| Код | Причина |
|---|---|
| 401 | немає ключа або він неправильний |
| 411 | немає заголовка `Content-Length` |
| 413 | перевищено розмір файлу або кількість пікселів |
| 415 | формат не підтримується або файл пошкоджений |
| 422 | неправильні параметри |
| 429 | перевищено ліміт запитів |
| 503 | усі місця для обробки зайняті |

## Налаштування

| Змінна | Типове значення | Призначення |
|---|---|---|
| `API_KEY` | – | ключ доступу, щонайменше 24 символи |
| `LOG_LEVEL` | `INFO` | рівень журналу |
| `MAX_UPLOAD_MB` | `10` | найбільший розмір файлу |
| `MAX_PIXELS` | `16000000` | найбільша кількість пікселів |
| `MAX_CONCURRENT_JOBS` | `2` | кількість одночасних операцій |
| `RATE_LIMIT_PER_MINUTE` | `120` | запитів за хвилину з однієї адреси |

Після зміни `.env` виконайте `docker compose up -d`, вказавши ту саму `APP_VERSION`, або повторіть `deploy.sh`.

## Тести

Потрібен Python 3.13. Команди виконуються в папці проєкту.

Windows (cmd):

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Linux і macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

### Навантажувальні тести

Модуль має бути запущений. Тест надсилає більше запитів, ніж дозволяє типовий ліміт, тому спершу вкажіть у `.env` значення `RATE_LIMIT_PER_MINUTE=1000000` і виконайте `docker compose up -d --wait`. Після тесту поверніть 120 і повторіть цю команду.

Windows (cmd):

```bat
for /f "tokens=2 delims==" %k in ('findstr /b "API_KEY=" .env') do set "API_KEY=%k"
python loadtest/load_test.py --users 10 --requests 1000
python loadtest/limit_test.py
```

Linux і macOS:

```bash
export API_KEY="$(sed -n 's/^API_KEY=//p' .env)"
python loadtest/load_test.py --users 10 --requests 1000
python loadtest/limit_test.py
```

## Структура

| Шлях | Вміст |
|---|---|
| `app/` | код модуля та вебсторінка |
| `tests/` | автоматичні тести |
| `loadtest/` | навантажувальні тести |
| `scripts/` | розгортання та перевірка після нього |
| `monitoring/` | налаштування Prometheus і сповіщень |
| `.github/workflows/ci.yml` | тести, пробне розгортання, публікація образу |
| `docs/` | архітектура та супровід |

## Демонстрація роботи

![Зменшення та обрізка зображення на вебсторінці модуля, метрики в Prometheus](docs/demo.gif)

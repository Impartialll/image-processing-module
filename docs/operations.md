# Супровід

| Дія | Команда |
|---|---|
| Стан контейнерів | `docker compose ps` |
| Журнал модуля | `docker compose logs -f app` |
| Використання ресурсів | `docker stats` |
| Оновлення | `./scripts/deploy.sh <версія>` |
| Перевірка після розгортання | `./scripts/smoke.sh` |

Відповідь API містить `X-Request-ID`. За цим значенням можна знайти запит у журналі.

## Метрики

| Запит у Prometheus | Значення |
|---|---|
| `up{job="image-module"}` | доступність |
| `sum by (route, status) (rate(http_requests_total[1m]))` | запити за секунду |
| `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{route=~"/api/.*"}[5m])))` | 95-й процентиль часу відповіді |
| `process_resident_memory_bytes` | пам'ять процесу |
| `sum by (operation, result) (image_operations_total)` | результати операцій |

Правила сповіщень: `ModuleDown`, `ServerErrors`, `SlowRequests`. Вони видимі в Prometheus на сторінці Alerts. Надсилання сповіщень потребує Alertmanager.

## Типові несправності

| Ознака | Причина | Дія |
|---|---|---|
| Контейнер не запускається, у журналі `API_KEY` | ключ відсутній або коротший за 24 символи | виправити `.env` |
| Код 429 | перевищено ліміт | зачекати хвилину або змінити `RATE_LIMIT_PER_MINUTE` |
| Код 503 | черга довша за 10 секунд | повторити запит або збільшити ресурси |
| `OOMKilled` | замало пам'яті для нових лімітів | зменшити `MAX_PIXELS` або збільшити `mem_limit` |

## Зміна ключа

Замініть `API_KEY` у `.env`, повторіть розгортання та передайте новий ключ клієнтам.

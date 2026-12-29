# Внутренний JSON API DSH Worker

API предназначен только для контейнера `dsh-worker`. Worker обращается напрямую к Django backend по внутренней Docker-сети. Nginx возвращает `404` для `/api/internal/`.

## Транспорт и безопасность

- Задания по-прежнему доставляются через отдельную Celery-очередь `dsh`. Это сохраняет текущую доставку, тайм-ауты, блокировку workspace и восстановление DSH-сессии.
- Worker отправляет события и heartbeat в Django по HTTP POST.
- Формат тела — JSON, версия контракта указывается в `schema_version`.
- Каждый запрос содержит `Authorization: Bearer <DSH_WORKER_API_TOKEN>`.
- При пустом токене Django отвечает `503`, при неверном токене — `401`.
- Worker не подключается напрямую к PostgreSQL. Redis нужен ему только для доставки Celery-заданий.

## События этапа

`POST /api/internal/v1/worker/steps/{step_id}/events/`

```json
{
  "schema_version": "1.0",
  "worker_id": "dsh-worker:1234:task-id",
  "event_type": "dsh.progress",
  "message": "Проанализирована структура проекта.",
  "event_id": "task-id:worker-id:progress-1",
  "payload": {
    "progress": 25
  }
}
```

Поддерживаемые типы: `dsh.started`, `dsh.progress`, `dsh.message`, `review.started`, `approval.required`, `step.waiting`, `dsh.completed`, `dsh.failed`. Результат передаётся в `payload.result`, идентификатор DSH-сессии — в `payload.session_id`.

Успешный ответ:

```json
{
  "schema_version": "1.0",
  "event_id": "persisted-event-uuid",
  "step_status": "running"
}
```

Повторная отправка с тем же `event_id` идемпотентна. Событие `dsh.started` назначает владельца этапа. Для задания без проекта Worker блокирует каталог шага; для задания с проектом — общий lock-файл проекта. Это не допускает одновременную работу двух DSH-сессий в одной рабочей копии. Django-диспетчер дополнительно сериализует отправку шагов одного проекта. При повторной доставке того же шага новый Worker получает файловую блокировку после освобождения предыдущим процессом. События прежнего Worker после смены владельца отклоняются с `409`.

## Heartbeat

`POST /api/internal/v1/worker/steps/{step_id}/heartbeat/`

```json
{
  "schema_version": "1.0",
  "worker_id": "dsh-worker:1234:task-id"
}
```

Успешный ответ — `{"schema_version":"1.0","ok":true}`. Heartbeat обновляет `WorkflowStep.heartbeat_at`, не создавая запись в ленте офиса.

## Конфигурация

- `DSH_WORKER_API_TOKEN` — отдельный случайный bearer token, обязательный для включения API.
- `DSH_WORKER_HEARTBEAT_INTERVAL_SECONDS` — интервал heartbeat, по умолчанию 20 секунд.
- `DSH_WORKER_API_URL` — внутренний адрес API в контейнере Worker.

## Ошибки

| HTTP | Значение |
|---|---|
| 400 | Некорректный JSON, версия или поля контракта |
| 401 | Отсутствует или неверен bearer token |
| 404 | Этап workflow не найден |
| 409 | Worker потерял владение этапом или lease ещё активен |
| 413 | JSON больше 1 MiB |
| 503 | Секрет API не настроен |

Все события проходят через `record_workflow_event`: Django атомарно сохраняет историю, меняет состояние workflow и публикует обновление офиса.

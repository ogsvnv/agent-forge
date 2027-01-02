# MEMORY.md — Agent Forge

## Production

- Production-хост: **park**.
- Production-клон: **`/home/ogsvnv/agent-forge`** (домашняя папка, «корневой» клон).
- Клон в `~/Develop/agent-forge` — НЕ production (dev-копия).
- Production запускается из `~/agent-forge`: `docker compose up -d --build`.
- Фронт публикуется только на `127.0.0.1:8850` (`APP_PORT=8850` в `.env`, proxy → nginx :80).
- Доступ с lenovo: user-служба `agent-forge-tunnel.service` (autossh),
  `127.0.0.1:8850` (lenovo) → `127.0.0.1:8850` (park).
- `.env` на park: скопирован из dev-клона при переносе стека, чтобы сохранить
  пароль уже инициализированной БД (volumes общие: имя проекта `agent-forge`).
  Секреты не коммитить.

## DSH воркер: известные «грабли»

- DSH не стартует в контейнере с `read_only: true` или tmpfs на `/tmp`:
  ошибка `No usable native binding found for node-addon-require-builtin`.
  `cap_drop: ALL` и `no-new-privileges` не мешают. Проверено одноразовыми
  контейнерами 29.12.2026 (PR #43).
- `DSH_PROVIDER` должен быть зарегистрированным адаптером рантайма
  (`deepseek-official`); `zalman` не зарегистрирован — даёт
  `no adapter registered for provider`. Маршрут задаётся `DEEPSEEK_BASE_URL`.
- Дефолт рантайма `max_tokens=256000` превышает контекст basalt (131072)
  → `CONTEXT_WINDOW_EXCEEDED`. Воркер ставит дефолт из `DSH_MAX_TOKENS`
  (65536) при отсутствии явного значения (PR #44).
- `event_id` воркера обязан быть уникальным на попытку: `task_id`
  детерминирован на шаг, pid повторяется после пересоздания контейнера —
  совпадение `external_id` срабатывает идемпотентность
  `record_workflow_event`, и `dsh.started` не обновляет `worker_id`/статус
  (heartbeat → 409). Используется случайный `attempt_id` (PR #46).
- Режим `openai-completions` (PR #47) требует установки адаптера
  `@deepseek-ai/dsh-llm-pi-ai` в DSH-профиль. Профиль — корень pnpm
  workspace, поэтому без `ignore-workspace-root-check=true` установка
  падает с `ERR_PNPM_ADDING_TO_ROOT`; воркер выставляет настройку сам
  (PR #48). Production: `DSH_API_PROTOCOL=openai-completions`,
  `DSH_OPENAI_COMPAT_PROVIDER=zalman`, `DSH_PROVIDER_BASE_URL=
  http://192.168.1.179:8088/v1`, `DSH_MODEL=muse35`,
  `OPENAI_COMPAT_API_KEY` = тот же ключ, что `DEEPSEEK_API_KEY`.
- Публичный домен: `agents.relayfabric.tech` обслуживает хостовый nginx
  на park (`/etc/nginx/conf.d/agents.relayfabric.tech.conf` -> proxy
  `127.0.0.1:8850`), сертификат Let's Encrypt через certbot (HTTP-01,
  порт 80 проброшен на park:80). Docker-nginx для домена не трогать.
  `DJANGO_SECURE_SSL_REDIRECT=True`, `DJANGO_SECURE_COOKIES=True`.
- State-файл `/workspaces/.state/<step_uuid>.json` со статусом `running`
  от упавшей до создания сессии попытки раньше приводил к падению на
  `resume_session`; теперь fallback на свежий запуск (PR #44).

## Домашний роутер и проброс портов

- Домашние хосты за роутером RouteRich (OpenWrt 24.10.5), WAN через PPPoE,
  публичный IP 80.234.95.156. Роутер по SSH: `root@192.168.1.1`
  (доступен только из домашней сети, например с park).
- Проброс портов (проверено в `uci show firewall` на роутере):
  - 2222 → 192.168.1.217:22 (park)
  - 2220 → 192.168.1.179:22 (zalman)
  - 2221 → 192.168.1.117:22 (deck)
- Если все домашние хосты недоступны одновременно, вероятная причина —
  перезагрузка роутера; проброс восстанавливается после поднятия PPPoE-сессии.

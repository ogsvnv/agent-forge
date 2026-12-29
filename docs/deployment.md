# Развёртывание Agent Forge

Система запускает Django ASGI, SvelteKit, PostgreSQL, Redis, Celery Worker, Celery Beat, отдельный DSH Worker и Nginx.

## Требования к серверу

- Linux x86_64 или ARM64;
- Docker Engine и Docker Compose plugin;
- доступ к GitHub для клонирования репозитория и загрузки базовых образов;
- свободные порты и место для PostgreSQL/Redis volumes.

Для первого запуска достаточно одной машины.

## Первый запуск

Клонируйте репозиторий и перейдите в каталог:

```bash
git clone https://github.com/ogsvnv/agent-forge.git
cd agent-forge
```

Создайте локальный файл окружения:

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Скопируйте секрет в `DJANGO_SECRET_KEY`, затем сгенерируйте отдельный токен командой `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` и запишите его в `DSH_WORKER_API_TOKEN`. Токен защищает внутренний JSON API DSH Worker. Обязательно замените `POSTGRES_PASSWORD` на отдельный длинный пароль. Файл `.env` не должен попадать в Git.

Для автоматического создания приватных GitHub-репозиториев добавьте в `.env` переменную `GITHUB_TOKEN`. Для fine-grained token включите разрешение репозитория `Administration: Read and write` и предоставьте доступ к нужному аккаунту. `GITHUB_TOKEN` наследуется процессом DSH и используется его GitHub CLI (`gh`) для создания приватного репозитория. DSH Worker не обращается к GitHub API самостоятельно. Отдельно настройте `GITHUB_SSH_PRIVATE_KEY`: DSH Worker загружает ключ в `ssh-agent`, а DSH использует агент для Git-операций по SSH. Backend и Worker обмениваются данными через внутреннюю Docker-сеть; endpoint `/api/internal/` закрыт на Nginx и требует bearer token. После изменения переменных перезапустите `dsh-worker`:

```bash
docker compose up -d --force-recreate dsh-worker
```

Для доступа через SSH-туннель оставьте `APP_BIND_ADDRESS=127.0.0.1`. На сервере добавьте реальный домен или IP в `DJANGO_ALLOWED_HOSTS`. Если используется внешний HTTPS reverse proxy, укажите origin в `CSRF_TRUSTED_ORIGINS` и включите:

```dotenv
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SECURE_COOKIES=True
```

Запустите сервисы:

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f backend worker beat dsh-worker
```

После применения миграций откройте приложение и перейдите на `/setup`. Создайте первого администратора. Создание первого пользователя атомарно; после него первичная форма закрывается. Не открывайте приложение в публичный интернет до создания администратора. При штатной настройке первый вход и дальнейшая работа выполняются через страницу входа `/login`.

Администратор управляет учётными записями в разделе «Пользователи». Новые аккаунты по умолчанию создаются без прав администратора; роль администратора назначается отдельно. Раздел «Журнал действий» показывает входы и успешные изменения в API и Django Admin. Содержимое паролей и тел запросов не записывается.

Создание суперпользователя через Django Admin CLI остаётся резервным способом восстановления доступа:

```bash
docker compose exec backend python manage.py createsuperuser
```

Проверьте API readiness:

```bash
curl http://127.0.0.1:8850/api/v1/health/
```

Health endpoint не требует авторизации, чтобы Docker мог выполнять проверку готовности. Данные офиса и проектов требуют активной пользовательской сессии.

## Подключение OpenAI Chat Completions

По умолчанию DSH использует встроенный провайдер `deepseek-official` и протокол Messages API. Чтобы использовать шлюз или локальный сервер с OpenAI-совместимым Chat Completions API, укажите в `.env`:

```dotenv
DSH_API_PROTOCOL=openai-completions
DSH_OPENAI_COMPAT_PROVIDER=openai-compatible
DSH_PROVIDER_BASE_URL=https://gateway.example/v1
DSH_MODEL=exact-model-id
OPENAI_COMPAT_API_KEY=your-key
DSH_PROVIDER_API_KEY_ENV=OPENAI_COMPAT_API_KEY
DSH_OPENAI_COMPAT_MAX_TOKENS_FIELD=max_tokens
DSH_MAX_TOKENS=32768
DSH_MODEL_CONTEXT_WINDOW=131072
```

`DSH_PROVIDER_BASE_URL` должен указывать на корень API, например `https://gateway.example/v1`, без `/chat/completions`. Точный идентификатор модели задаётся в `DSH_MODEL`. Для сервера без авторизации оставьте `OPENAI_COMPAT_API_KEY` пустым и задайте `DSH_PROVIDER_API_KEY_ENV=`. Если шлюз ожидает поле `max_completion_tokens`, замените значение `DSH_OPENAI_COMPAT_MAX_TOKENS_FIELD`.

При первом запуске OpenAI-совместимого режима в конкретной DSH-сессии Worker устанавливает закреплённый адаптер `@deepseek-ai/dsh-llm-pi-ai@0.3.0-rc.2`. Поэтому DSH Worker image содержит Node.js и pnpm, а контейнеру нужен доступ к npm registry. Сообщения и настройки встроенного `deepseek-official` не меняются; для возврата переключите `DSH_API_PROTOCOL=messages`.

После изменения настроек пересоздайте Worker:

```bash
docker compose up -d --build --force-recreate dsh-worker
```

## Подключение с рабочей станции

При стандартной привязке к localhost используйте SSH-туннель:

```bash
ssh -L 8850:127.0.0.1:8850 user@server
```

Затем откройте `http://127.0.0.1:8850` на рабочей станции.

Не публикуйте порт 8850 в интернет без HTTPS, ограничения доступа и корректной конфигурации reverse proxy. Не выставляйте наружу порты PostgreSQL и Redis.

## Обновление прототипа

После получения изменений в нужной ветке:

```bash
git pull
docker compose up -d --build
docker compose ps
```

Логи отдельного сервиса:

```bash
docker compose logs -f backend
docker compose logs -f worker
docker compose logs -f beat
docker compose logs -f dsh-worker
```

## Состав сервисов

| Сервис | Назначение |
|---|---|
| proxy | Nginx, единая точка входа |
| frontend | SvelteKit / Node adapter |
| backend | Django ASGI, REST API и WebSocket |
| db | PostgreSQL с постоянным volume |
| redis | Celery broker и Channels layer |
| worker | Celery worker |
| dsh-worker | Изолированный DSH/Celery worker с внутренним JSON API для событий и heartbeat |
| beat | Периодические Celery-задачи |

## Безопасность

- Используйте HTTPS и включайте secure cookies при внешнем доступе.
- Первого администратора создавайте до публикации приложения в открытой сети.
- Не передавайте пароли и секреты в URL или журнал действий.
- API пользователей и журнал действий доступны только администраторам.
- WebSocket офиса и API офиса/проектов требуют аутентификации.
- Не открывайте порты PostgreSQL и Redis наружу.
- Настройте резервное копирование PostgreSQL и рабочих артефактов DSH.

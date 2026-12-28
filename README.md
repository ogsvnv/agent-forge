# Agent Forge

**From Task to Product** — «От задания до продукта».

Agent Forge — прототип системы управления командой AI-разработчиков: от постановки задачи до проверенного результата и подготовленного pull request.

## Запуск прототипа на сервере

Требуются Docker Engine и Docker Compose plugin.

1. Клонируйте репозиторий: `git clone https://github.com/ogsvnv/agent-forge.git`.
2. Перейдите в каталог проекта и создайте настройки: `cp .env.example .env`.
3. Сгенерируйте секрет: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`.
4. Запишите его в `DJANGO_SECRET_KEY`, замените `POSTGRES_PASSWORD` в `.env`. Для запуска DSH задайте `DEEPSEEK_API_KEY`, `DSH_MODEL` и `GITHUB_SSH_PRIVATE_KEY`. Чтобы Project Manager мог автоматически создавать приватные GitHub-репозитории, задайте `GITHUB_TOKEN` с правом создания репозиториев (fine-grained token: `Administration: Read and write`). Токен наследуется процессом DSH и используется его GitHub CLI (gh); DSH Worker сам не вызывает GitHub API.
5. Запустите: `docker compose up -d --build`.
6. Откройте приложение и создайте первого администратора на странице `/setup`. Эта форма доступна только до создания первой учётной записи.

По умолчанию приложение слушает только `127.0.0.1:8850`. Для доступа с рабочей станции используйте SSH-туннель:

```bash
ssh -L 8850:127.0.0.1:8850 user@server
```

Затем откройте `http://127.0.0.1:8850`. Не публикуйте первичную настройку в открытый интернет до создания администратора. Не публикуйте прототип без HTTPS и ограничения доступа. Подробности — в [инструкции развёртывания](docs/deployment.md).

## Что уже работает в прототипе

- Django ASGI backend с REST health endpoint и WebSocket endpoint.
- Вход по логину и паролю через защищённую Django-сессию; первый пользователь становится администратором.
- Управление пользователями и ролями, блокировка учётных записей, журнал действий.
- PostgreSQL для постоянного хранилища.
- Redis для Celery broker и Channels.
- Celery Worker и Beat с периодической тестовой задачей.
- SvelteKit интерфейс с обзором инфраструктуры и офисом, подключённым к моделям Django через REST и WebSocket.
- Nginx как единая точка входа.
- Docker Compose для запуска сервисов.

Директор создаётся по умолчанию; системные профили Project Manager, Architect, Developer, Reviewer, QA Engineer и Release Manager используются проектным workflow. В разделе «Сотрудники» можно нанимать специалистов, выбирать им аватар, задавать должность и сохранять персональную инструкцию в формате AGENTS.md с предпросмотром Markdown. Инструкция сотрудника передаётся в prompt его этапа workflow. В профиле каждого сотрудника можно вести личный список задач и менять их статусы. В профиле можно включить отпуск: новые задачи не назначаются, уже запущенный этап завершается, после чего workflow ждёт возвращения сотрудника. Нанятого сотрудника можно безвозвратно уволить из профиля: вместе с профилем удаляются аватар, инструкции, личные задачи и история его workflow. Проекты создаются из веб-интерфейса и хранятся вместе с восемью автоматически создаваемыми этапами управления в PostgreSQL; Project Manager открывает список проектов и карточку этапов каждого проекта. Статусы этапов пока обновляются через Django Admin. Запуски, этапы и история событий workflow также хранятся в PostgreSQL. Отдельный контейнер `dsh-worker` получает задания из очереди `dsh`, запускает DSH через Python SDK в отдельной пустой рабочей директории и передаёт полученные события обратно в Django через очередь `default`. DSH Worker не создаёт репозитории, не клонирует их и не выполняет Git-команды. Все операции с GitHub и Git выполняет сам DSH через `gh` и `git`, используя переданные ему `GITHUB_TOKEN` и SSH-agent. Если поле GitHub Repository пустое, Project Manager через DSH самостоятельно создаёт приватный репозиторий и готовит `README.md`. Django назначает сотрудников по этапам и сохраняет результаты, которые DSH передаёт следующему сотруднику. Ревью и QA выполняются соответствующими DSH-сотрудниками; Agent Forge не анализирует их текстовые маркеры и не подменяет их работу Python-проверками.

## Структура

```text
.
├── backend/                 # Django, Channels, Celery
├── frontend/                # SvelteKit + TypeScript
├── deployment/              # Nginx
├── dsh_worker/              # изолированный DSH/Celery worker
├── docs/deployment.md       # Запуск на сервере
├── docker-compose.yml
├── .env.example
├── src/agent_forge/         # Начальный Python-пакет
└── tests/                   # Тесты Python-пакета
```

## Архитектура и план развития

- [Целевая архитектура](docs/architecture.md) — компоненты, интеграция с DSH, модель выполнения и безопасность.
- [Дорожная карта](docs/roadmap.md) — этапы реализации и критерии приёмки.

## Проверки

Python-пакет:

```bash
pip install -e ".[dev]"
ruff check .
ruff format --check .
pytest
```

Backend:

```bash
cd backend
pip install -r requirements.txt pytest pytest-django
pytest
python manage.py makemigrations --check --dry-run
```

Frontend:

```bash
cd frontend
npm install
npm run check
npm run build
```

## Разработка

- Перед изменениями читайте [AGENTS.md](AGENTS.md).
- Не коммитьте секреты и `.env`.
- Перед реализацией новых компонентов сверяйтесь с [целевой архитектурой](docs/architecture.md) и [дорожной картой](docs/roadmap.md).

## Лицензия

MIT — см. [LICENSE](LICENSE).

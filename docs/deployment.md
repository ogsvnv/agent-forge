# Развёртывание Agent Forge

Этот прототип запускает веб-контур Agent Forge: Django ASGI, SvelteKit, PostgreSQL, Redis, Celery Worker, Celery Beat и Nginx. DSH Runtime и реальные workflow пока не подключены.

## Требования к серверу

- Linux x86_64 или ARM64;
- Docker Engine и Docker Compose plugin;
- доступ к GitHub для клонирования репозитория и загрузки базовых образов;
- свободные порты и место для PostgreSQL/Redis volumes.

Для первого запуска достаточно одной машины. DSH на этом этапе устанавливать не требуется.

## Первый запуск

Клонируйте репозиторий и перейдите в каталог:

\`\`\`bash
git clone https://github.com/ogsvnv/agent-forge.git
cd agent-forge
\`\`\`

Создайте локальный файл окружения:

\`\`\`bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
\`\`\`

Скопируйте полученный секрет в \`DJANGO_SECRET_KEY\` в \`.env\`. Обязательно замените \`POSTGRES_PASSWORD\` на отдельный длинный пароль. Файл \`.env\` не должен попадать в Git.

Для доступа через SSH-туннель оставьте \`APP_BIND_ADDRESS=127.0.0.1\`. На сервере добавьте реальный домен или IP в \`DJANGO_ALLOWED_HOSTS\`. Если используется внешний HTTPS reverse proxy, укажите origin в \`CSRF_TRUSTED_ORIGINS\` и включите:

\`\`\`dotenv
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SECURE_COOKIES=True
\`\`\`

Запустите сервисы:

\`\`\`bash
docker compose up -d --build
docker compose ps
docker compose logs -f backend worker beat
\`\`\`

Создайте администратора Django:

\`\`\`bash
docker compose exec backend python manage.py createsuperuser
\`\`\`

Проверьте API:

\`\`\`bash
curl http://127.0.0.1:8080/api/v1/health/
\`\`\`

Ожидаемый ответ содержит \`status: ok\` и компоненты \`database: true\`, \`redis: true\`. В браузере главная страница доступна по адресу \`http://127.0.0.1:8080\`, административная — \`/admin/\`.

## Подключение с рабочей станции

При стандартной привязке к localhost используйте SSH-туннель:

\`\`\`bash
ssh -L 8080:127.0.0.1:8080 user@server
\`\`\`

Затем откройте \`http://127.0.0.1:8080\` на рабочей станции.

Не публикуйте порт 8080 в интернет без HTTPS, ограничения доступа и корректной конфигурации reverse proxy. Не выставляйте наружу порты PostgreSQL и Redis.

## Обновление прототипа

После получения изменений в нужной ветке:

\`\`\`bash
git pull
docker compose up -d --build
docker compose ps
\`\`\`

Логи отдельного сервиса:

\`\`\`bash
docker compose logs -f backend
docker compose logs -f worker
docker compose logs -f beat
\`\`\`

## Состав сервисов

| Сервис | Назначение |
|---|---|
| proxy | Nginx, единая точка входа |
| frontend | SvelteKit / Node adapter |
| backend | Django ASGI, REST API и WebSocket |
| db | PostgreSQL с постоянным volume |
| redis | Celery broker и Channels layer |
| worker | Celery worker |
| beat | периодические Celery-задачи |

## Границы текущего прототипа

- Основной экран и схема офиса доступны в браузере.
- API readiness проверяет PostgreSQL и Redis.
- WebSocket endpoint подтверждает подключение.
- Celery Beat отправляет тестовую heartbeat-задачу worker каждую минуту.
- Сотрудники на плане офиса и их статусы пока демонстрационные.
- Нет моделей проектов/задач/запусков, GitHub-интеграции и DSH adapter.
- Миграции выполняются при старте backend-контейнера; данные БД хранятся в Docker volume.

Для дальнейшей эксплуатации потребуются TLS, резервное копирование PostgreSQL и артефактов, политика обновлений и ограничение доступа к Django Admin.

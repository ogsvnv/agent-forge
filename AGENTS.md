# AGENTS.md — Agent Forge

## Проект

Agent Forge — система управления командой AI-разработчиков.
Репозиторий: https://github.com/ogsvnv/agent-forge

## Рабочий процесс

1. Перед изменениями проверяйте Git status и текущую ветку.
2. Читайте README.md и связанные инструкции.
3. Работайте в отдельной ветке; не меняйте main напрямую.
4. Не перезаписывайте чужие незакоммиченные изменения.
5. Не коммитьте секреты, токены и файлы .env.
6. Не выполняйте reset --hard, clean -fd и force-push без разрешения владельца.

## Структура и стиль

- backend/: Django, DRF, Channels, Celery; соблюдайте PEP 8 и стиль Django.
- frontend/: SvelteKit + TypeScript; используйте существующие компоненты и типы.
- src/agent_forge/: начальный Python-пакет; сохраняйте обратную совместимость до его отдельного удаления.
- tests/: тесты Python-пакета; тесты backend находятся в backend/health/tests.py.
- deployment/: конфигурация reverse proxy и развёртывания.
- docs/: архитектурные и эксплуатационные документы.

Зависимости добавляйте только при необходимости. Версию корневого Python-пакета меняйте синхронно в pyproject.toml и src/agent_forge/__init__.py.

## Проверки

Перед завершением изменений запускайте применимые проверки:

\`\`\`bash
ruff check .
ruff format --check .
pytest
(cd backend && pytest)
(cd frontend && npm run check && npm run build)
docker compose config --quiet
\`\`\`

Если проверка падает — исправьте причину, не отключайте тесты и линтер. Для deployment changes проверяйте Compose-конфигурацию и health-check.

## Безопасность

- Не публикуйте PostgreSQL, Redis или Django напрямую наружу.
- Не коммитьте .env и секреты.
- По умолчанию публикуйте входной порт только на localhost.
- Не считайте промпт AI-агента границей безопасности.
- Слияние PR выполняет только менеджер проектов (Джейсон, `employee-c5da85ed`) — после чистого ревью Code Reviewer, зелёного CI и собственной проверки PR. Остальным сотрудникам слияние PR запрещено.

## CI

GitHub Actions запускает Python lint/test, backend tests, frontend check/build и проверку Docker Compose.

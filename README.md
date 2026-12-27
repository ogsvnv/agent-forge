# Agent Forge

**From Task to Product** — «От задания до продукта».

Agent Forge — инструмент для превращения задания в готовый продукт:
от постановки задачи до проверяемого результата.

> Статус: начальная основа проекта (этап 1). Функциональность ещё не
> реализована — в репозитории только каркас, тесты и CI.

## Быстрый старт

Требуется Python 3.11+.

```bash
# Установка зависимостей разработки
pip install -e ".[dev]"

# Проверка
ruff check .
ruff format --check .
pytest
```

С `uv` (рекомендуется):

```bash
uv sync --group dev
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## Структура

```text
.
├── .github/workflows/ci.yml   # GitHub Actions: тесты и линтер
├── src/agent_forge/           # Исходный код пакета
├── tests/                     # Тесты pytest
├── pyproject.toml             # Метаданные, зависимости, настройки Ruff/pytest
├── AGENTS.md                  # Инструкции для AI-агентов
└── README.md
```

## Архитектура и план развития

- [Целевая архитектура](docs/architecture.md) — компоненты, интеграция с DSH, модель выполнения и безопасность.
- [Дорожная карта](docs/roadmap.md) — этапы реализации и критерии приёмки.

## Разработка

- Перед изменениями читайте `AGENTS.md`.
- Код в `src/agent_forge/`, тесты в `tests/`.
- Версия пакета задаётся в `pyproject.toml` и в `src/agent_forge/__init__.py`
  (тест `tests/test_package.py` проверяет их совпадение).
- Не коммитьте секреты и файлы `.env`.

## Лицензия

MIT — см. [LICENSE](LICENSE).

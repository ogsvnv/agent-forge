# Agent Forge

**From Task to Product** — «От задания до продукта».

Agent Forge — инструмент для превращения задания в готовый продукт:
от постановки задачи до проверяемого результата.

> Статус: MVP последовательного оркестратора. Для запуска с DSH нужен
> внешний адаптер; см. [описание workflow](docs/workflow.md).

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

## Офис разработки

Запустите локальную страницу офиса с планом помещения, рабочими местами и карточками AI-сотрудников:

```bash
agent-forge-office
```

Откройте http://127.0.0.1:8765. Сейчас интерфейс работает на демонстрационных данных; подключение к реальным сессиям DSH и состоянию workflow запланировано отдельно.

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
├── src/agent_forge/           # Исходный код и офисный интерфейс
├── tests/                     # Тесты pytest
├── pyproject.toml             # Метаданные, зависимости, настройки Ruff/pytest
├── AGENTS.md                  # Инструкции для AI-агентов
└── README.md
```

## Разработка

- Перед изменениями читайте `AGENTS.md`.
- Код в `src/agent_forge/`, тесты в `tests/`.
- Версия пакета задаётся в `pyproject.toml` и в `src/agent_forge/__init__.py`
  (тест `tests/test_package.py` проверяет их совпадение).
- Не коммитьте секреты и файлы `.env`.

## Лицензия

MIT — см. [LICENSE](LICENSE).

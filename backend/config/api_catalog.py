"""Single source of truth for OpenAPI and employee API discovery."""

import re

GENERIC_RESPONSE = {"$ref": "#/components/schemas/GenericObject"}
ERROR_RESPONSE = {"$ref": "#/components/schemas/ErrorResponse"}
CHAT_INPUT = {"$ref": "#/components/schemas/ChatMessageInput"}
CHAT_RESPONSE = {"$ref": "#/components/schemas/ChatMessageEnvelope"}
CAPABILITIES_RESPONSE = {"$ref": "#/components/schemas/CapabilitiesResponse"}
MEMORY_CREATE = {"$ref": "#/components/schemas/ProjectMemoryCreate"}
MEMORY_UPDATE = {"$ref": "#/components/schemas/ProjectMemoryUpdate"}
MEMORY_ENVELOPE = {"$ref": "#/components/schemas/ProjectMemoryEnvelope"}
MEMORY_LIST_RESPONSE = {"$ref": "#/components/schemas/ProjectMemoryListResponse"}

SESSION_ERRORS = {
    "400": "Некорректные данные или параметры.",
    "401": "Требуется авторизация.",
}
ADMIN_ERRORS = {
    **SESSION_ERRORS,
    "403": "Недостаточно прав администратора.",
}
NOT_FOUND_ERRORS = {"404": "Объект не найден."}


def _operation(method, path, operation_id, summary, tag, **metadata):
    operation = {
        "method": method,
        "path": path,
        "operation_id": operation_id,
        "summary": summary,
        "tag": tag,
        "access": "session",
        "description": "",
        "path_parameters": (),
        "query_parameters": (),
        "request_schema": None,
        "request_content_types": ("application/json",),
        "success_status": "200",
        "success_description": "Успешный ответ.",
        "response_schema": GENERIC_RESPONSE,
        "errors": {},
        "employee_scopes": (),
        "employee_roles": (),
    }
    operation.update(metadata)
    return operation


API_OPERATIONS = (
    _operation(
        "get",
        "/api/v1/health/",
        "healthCheck",
        "Проверить состояние сервисов",
        "Система",
        access="none",
        description="Проверяет доступность backend, PostgreSQL и Redis.",
        success_description="Состояние компонентов; при деградации возвращается HTTP 503.",
        errors={"503": "Одна или несколько зависимостей недоступны."},
    ),
    _operation(
        "get",
        "/api/v1/auth/session/",
        "getSession",
        "Получить состояние сессии",
        "Авторизация",
        access="none",
        description="Возвращает признак авторизации и необходимость первичной настройки.",
    ),
    _operation(
        "post",
        "/api/v1/auth/setup/",
        "setupAdministrator",
        "Создать первого администратора",
        "Авторизация",
        access="none",
        description="Доступен только до создания первой учётной записи.",
        request_schema={
            "type": "object",
            "required": ["username", "password"],
            "properties": {
                "username": {"type": "string"},
                "email": {"type": "string", "format": "email"},
                "password": {"type": "string", "format": "password"},
            },
        },
        success_status="201",
        errors={"400": "Ошибка валидации.", "409": "Первичная настройка уже выполнена."},
    ),
    _operation(
        "post",
        "/api/v1/auth/login/",
        "login",
        "Войти в систему",
        "Авторизация",
        access="none",
        request_schema={
            "type": "object",
            "required": ["username", "password"],
            "properties": {
                "username": {"type": "string"},
                "password": {"type": "string", "format": "password"},
            },
        },
        errors={
            "400": "Некорректные данные.",
            "401": "Неверный логин или пароль.",
            "409": "Сначала создайте администратора.",
        },
    ),
    _operation(
        "post",
        "/api/v1/auth/logout/",
        "logout",
        "Завершить сессию",
        "Авторизация",
        description="Завершает текущую Django-сессию.",
    ),
    _operation(
        "get",
        "/api/v1/users/",
        "listUsers",
        "Получить учётные записи",
        "Администрирование",
        access="admin",
        description="Только для активного суперпользователя.",
        errors=ADMIN_ERRORS,
    ),
    _operation(
        "post",
        "/api/v1/users/",
        "createUser",
        "Создать учётную запись",
        "Администрирование",
        access="admin",
        description=(
            "Создаёт обычную учётную запись; права администратора не выдаются автоматически."
        ),
        request_schema=GENERIC_RESPONSE,
        success_status="201",
        errors=ADMIN_ERRORS,
    ),
    _operation(
        "patch",
        "/api/v1/users/{user_id}/",
        "updateUser",
        "Изменить учётную запись",
        "Администрирование",
        access="admin",
        path_parameters=(("user_id", "integer", "ID пользователя."),),
        request_schema=GENERIC_RESPONSE,
        errors={**ADMIN_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "get",
        "/api/v1/audit/",
        "listAuditLogs",
        "Получить журнал аудита",
        "Администрирование",
        access="admin",
        query_parameters=(("limit", "integer", "Количество записей, от 1 до 200.", False),),
        description="По умолчанию возвращает 100 последних записей.",
        errors=ADMIN_ERRORS,
    ),
    _operation(
        "get",
        "/api/v1/positions/",
        "listPositions",
        "Получить должности",
        "Сотрудники",
        description="Возвращает справочник должностей.",
    ),
    _operation(
        "get",
        "/api/v1/agents/",
        "listAgents",
        "Получить сотрудников",
        "Сотрудники",
        description="Возвращает активных нанятых сотрудников и директора.",
    ),
    _operation(
        "post",
        "/api/v1/agents/",
        "hireAgent",
        "Нанять сотрудника",
        "Сотрудники",
        description=(
            "Создаёт сотрудника и инструкцию AGENTS.md; поддерживает JSON и multipart/form-data."
        ),
        request_schema=GENERIC_RESPONSE,
        request_content_types=("application/json", "multipart/form-data"),
        success_status="201",
    ),
    _operation(
        "get",
        "/api/v1/agents/{agent_slug}/",
        "getAgent",
        "Получить профиль сотрудника",
        "Сотрудники",
        path_parameters=(("agent_slug", "string", "Slug сотрудника."),),
        description="В ответ включены личные задачи сотрудника.",
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "patch",
        "/api/v1/agents/{agent_slug}/",
        "updateAgent",
        "Изменить профиль сотрудника",
        "Сотрудники",
        path_parameters=(("agent_slug", "string", "Slug сотрудника."),),
        description=(
            "Частично изменяет профиль, аватар или состояние отпуска; "
            "поддерживает JSON и multipart/form-data."
        ),
        request_schema=GENERIC_RESPONSE,
        request_content_types=("application/json", "multipart/form-data"),
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "delete",
        "/api/v1/agents/{agent_slug}/",
        "dismissAgent",
        "Уволить сотрудника",
        "Сотрудники",
        path_parameters=(("agent_slug", "string", "Slug сотрудника."),),
        description="Удаление возможно при отсутствии активных назначений и общих задач.",
        success_status="204",
        response_schema=None,
        errors={
            **SESSION_ERRORS,
            **NOT_FOUND_ERRORS,
            "409": "Сотрудника нельзя уволить при активных назначениях.",
        },
    ),
    _operation(
        "post",
        "/api/v1/agents/{agent_slug}/tasks/",
        "createAgentTask",
        "Добавить личную задачу",
        "Сотрудники",
        path_parameters=(("agent_slug", "string", "Slug сотрудника."),),
        request_schema=GENERIC_RESPONSE,
        success_status="201",
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "patch",
        "/api/v1/agents/{agent_slug}/tasks/{task_id}/",
        "updateAgentTask",
        "Изменить личную задачу",
        "Сотрудники",
        path_parameters=(
            ("agent_slug", "string", "Slug сотрудника."),
            ("task_id", "integer", "ID задачи."),
        ),
        request_schema=GENERIC_RESPONSE,
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "delete",
        "/api/v1/agents/{agent_slug}/tasks/{task_id}/",
        "deleteAgentTask",
        "Удалить личную задачу",
        "Сотрудники",
        path_parameters=(
            ("agent_slug", "string", "Slug сотрудника."),
            ("task_id", "integer", "ID задачи."),
        ),
        success_status="204",
        response_schema=None,
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "get",
        "/api/v1/projects/",
        "listProjects",
        "Получить проекты",
        "Проекты",
        description="Возвращает список проектов и агрегированный прогресс.",
    ),
    _operation(
        "post",
        "/api/v1/projects/",
        "createProject",
        "Создать проект",
        "Проекты",
        request_schema=GENERIC_RESPONSE,
        success_status="201",
        description="Создаёт проект и восемь стандартных этапов.",
    ),
    _operation(
        "get",
        "/api/v1/projects/{project_id}/",
        "getProject",
        "Получить проект",
        "Проекты",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        description="Возвращает проект и его этапы.",
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "patch",
        "/api/v1/projects/{project_id}/",
        "updateProject",
        "Изменить проект",
        "Проекты",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        request_schema=GENERIC_RESPONSE,
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "get",
        "/api/v1/projects/{project_id}/memory/",
        "listProjectMemory",
        "Получить память проекта",
        "Память проекта",
        access="chat",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        query_parameters=(
            (
                "q",
                "string",
                "Необязательный поиск по заголовку и содержанию, до 200 символов.",
                False,
            ),
            ("status", "string", "Фильтр по статусу: draft, approved или archived.", False),
            ("kind", "string", "Фильтр по типу записи.", False),
            ("limit", "integer", "Количество записей от 1 до 200; по умолчанию 100.", False),
        ),
        description=(
            "Возвращает видимые сотруднику записи. Доступ требует членства в команде проекта "
            "либо роли Project Manager или Director; черновики ограничены правами автора."
        ),
        response_schema=MEMORY_LIST_RESPONSE,
        errors={
            "400": "Некорректный фильтр или limit.",
            "401": "Требуется авторизация.",
            "403": "Нет доступа к памяти проекта.",
            "404": "Проект не найден.",
        },
        employee_scopes=("project_memory",),
    ),
    _operation(
        "post",
        "/api/v1/projects/{project_id}/memory/",
        "createProjectMemory",
        "Добавить запись в память проекта",
        "Память проекта",
        access="chat",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        description=(
            "Создаёт запись памяти. Сотрудники создают только собственные черновики; "
            "Director и Project Manager могут создавать утверждённые записи."
        ),
        request_schema=MEMORY_CREATE,
        response_schema=MEMORY_ENVELOPE,
        success_status="201",
        errors={
            "400": "Некорректные поля записи.",
            "401": "Требуется авторизация.",
            "403": "Нет доступа к проекту или недостаточно прав для выбранного статуса.",
            "404": "Проект не найден.",
        },
        employee_scopes=("project_memory",),
    ),
    _operation(
        "get",
        "/api/v1/projects/{project_id}/memory/search/",
        "searchProjectMemory",
        "Найти записи в памяти проекта",
        "Память проекта",
        access="chat",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        query_parameters=(
            ("q", "string", "Обязательный поисковый запрос, до 200 символов.", True),
            ("status", "string", "Фильтр по статусу: draft, approved или archived.", False),
            ("kind", "string", "Фильтр по типу записи.", False),
            ("limit", "integer", "Количество записей от 1 до 200; по умолчанию 100.", False),
        ),
        description="Ищет по заголовку и содержанию видимых сотруднику записей без учёта регистра.",
        response_schema=MEMORY_LIST_RESPONSE,
        errors={
            "400": "Не указан q или некорректен limit.",
            "401": "Требуется авторизация.",
            "403": "Нет доступа к памяти проекта.",
            "404": "Проект не найден.",
        },
        employee_scopes=("project_memory",),
    ),
    _operation(
        "get",
        "/api/v1/projects/{project_id}/memory/{memory_id}/",
        "getProjectMemory",
        "Получить запись памяти проекта",
        "Память проекта",
        access="chat",
        path_parameters=(
            ("project_id", "uuid", "UUID проекта."),
            ("memory_id", "integer", "ID записи памяти."),
        ),
        description=("Возвращает запись с учётом роли сотрудника и авторства черновика."),
        response_schema=MEMORY_ENVELOPE,
        errors={
            "401": "Требуется авторизация.",
            "403": "Нет доступа к памяти проекта.",
            "404": "Проект или видимая запись не найдены.",
        },
        employee_scopes=("project_memory",),
    ),
    _operation(
        "patch",
        "/api/v1/projects/{project_id}/memory/{memory_id}/",
        "updateProjectMemory",
        "Изменить запись памяти проекта",
        "Память проекта",
        access="chat",
        path_parameters=(
            ("project_id", "uuid", "UUID проекта."),
            ("memory_id", "integer", "ID записи памяти."),
        ),
        description=(
            "Сотрудник может изменить только собственный черновик. Project Manager и Director "
            "могут редактировать записи и управлять статусом; изменение утверждённого содержимого "
            "возвращает запись в черновики, если в том же запросе нет status=approved."
        ),
        request_schema=MEMORY_UPDATE,
        response_schema=MEMORY_ENVELOPE,
        errors={
            "400": "Некорректные поля записи.",
            "401": "Требуется авторизация.",
            "403": "Нет доступа или недостаточно прав для изменения записи.",
            "404": "Проект или видимая запись не найдены.",
        },
        employee_scopes=("project_memory",),
    ),
    _operation(
        "delete",
        "/api/v1/projects/{project_id}/memory/{memory_id}/",
        "deleteProjectMemory",
        "Удалить запись памяти проекта",
        "Память проекта",
        access="chat",
        path_parameters=(
            ("project_id", "uuid", "UUID проекта."),
            ("memory_id", "integer", "ID записи памяти."),
        ),
        description="Удаление разрешено только Director.",
        success_status="204",
        response_schema=None,
        errors={
            "401": "Требуется авторизация.",
            "403": "Удалять записи памяти может только Director.",
            "404": "Проект или видимая запись не найдены.",
        },
        employee_scopes=("project_memory",),
        employee_roles=("director",),
    ),
    _operation(
        "get",
        "/api/v1/projects/{project_id}/workflow-tasks/",
        "listWorkflowTasks",
        "Получить workflow-задачи проекта",
        "Проекты",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "post",
        "/api/v1/projects/{project_id}/workflow-tasks/",
        "createWorkflowTask",
        "Создать workflow-задачу",
        "Проекты",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        request_schema=GENERIC_RESPONSE,
        success_status="201",
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "get",
        "/api/v1/projects/{project_id}/workflow-tasks/{task_id}/",
        "getWorkflowTask",
        "Получить workflow-задачу",
        "Проекты",
        path_parameters=(
            ("project_id", "uuid", "UUID проекта."),
            ("task_id", "uuid", "UUID задачи."),
        ),
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "patch",
        "/api/v1/projects/{project_id}/workflow-tasks/{task_id}/",
        "updateWorkflowTask",
        "Изменить workflow-задачу",
        "Проекты",
        path_parameters=(
            ("project_id", "uuid", "UUID проекта."),
            ("task_id", "uuid", "UUID задачи."),
        ),
        request_schema=GENERIC_RESPONSE,
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "get",
        "/api/v1/tasks/options/",
        "getTaskOptions",
        "Получить параметры назначения задач",
        "Задачи",
        description="Возвращает должности с доступными исполнителями и список проектов.",
    ),
    _operation(
        "get",
        "/api/v1/tasks/",
        "listTasks",
        "Получить общие задачи",
        "Задачи",
        query_parameters=(
            ("status", "string", "Фильтр по статусу задачи.", False),
            ("page", "integer", "Номер страницы; включает пагинацию.", False),
            ("page_size", "integer", "Размер страницы, максимум 100.", False),
        ),
        description="Без page и page_size список возвращается без пагинации.",
    ),
    _operation(
        "post",
        "/api/v1/tasks/",
        "createTask",
        "Создать общую задачу",
        "Задачи",
        request_schema=GENERIC_RESPONSE,
        success_status="201",
        description=(
            "Опциональное поле scheduled_at — время отложенного запуска "
            "в формате ISO 8601 с часовым поясом; без него задача запускается сразу."
        ),
    ),
    _operation(
        "get",
        "/api/v1/tasks/{task_id}/",
        "getTask",
        "Получить общую задачу",
        "Задачи",
        path_parameters=(("task_id", "integer", "ID задачи."),),
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "patch",
        "/api/v1/tasks/{task_id}/",
        "updateTask",
        "Изменить общую задачу",
        "Задачи",
        path_parameters=(("task_id", "integer", "ID задачи."),),
        request_schema=GENERIC_RESPONSE,
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "delete",
        "/api/v1/tasks/{task_id}/",
        "deleteTask",
        "Удалить общую задачу",
        "Задачи",
        path_parameters=(("task_id", "integer", "ID задачи."),),
        success_status="204",
        response_schema=None,
        errors={**SESSION_ERRORS, **NOT_FOUND_ERRORS},
    ),
    _operation(
        "get",
        "/api/v1/office/",
        "getOfficeSummary",
        "Получить состояние офиса",
        "Офис",
        query_parameters=(
            ("project_id", "string", "UUID проекта; по умолчанию последний обновлённый.", False),
        ),
        description="Возвращает команду проекта, назначения, счётчики и события.",
    ),
    _operation(
        "post",
        "/api/v1/chat/messages/",
        "createChatMessage",
        "Опубликовать сообщение в офисном чате",
        "Офисный чат",
        access="chat",
        description="Текст до 4000 символов; токен сотрудника публикует сообщение от его имени.",
        request_schema=CHAT_INPUT,
        response_schema=CHAT_RESPONSE,
        success_status="201",
        errors={
            "400": "Пустой или слишком длинный текст либо некорректный JSON.",
            "401": "Требуется авторизация.",
        },
        employee_scopes=("office_chat",),
    ),
    _operation(
        "patch",
        "/api/v1/chat/messages/{message_id}/",
        "updateChatMessage",
        "Изменить своё сообщение",
        "Офисный чат",
        access="chat",
        path_parameters=(("message_id", "uuid", "UUID сообщения."),),
        description="Разрешено изменять только сообщения, созданные текущим пользователем.",
        request_schema=CHAT_INPUT,
        response_schema=CHAT_RESPONSE,
        errors={
            "400": "Некорректный текст или JSON.",
            "401": "Требуется авторизация.",
            "403": "Сообщение принадлежит другому пользователю.",
            "404": "Сообщение не найдено.",
        },
        employee_scopes=("office_chat",),
    ),
    _operation(
        "delete",
        "/api/v1/chat/messages/{message_id}/",
        "deleteChatMessage",
        "Удалить своё сообщение",
        "Офисный чат",
        access="chat",
        path_parameters=(("message_id", "uuid", "UUID сообщения."),),
        description="Разрешено удалять только сообщения, созданные текущим пользователем.",
        success_status="204",
        response_schema=None,
        errors={
            "401": "Требуется авторизация.",
            "403": "Сообщение принадлежит другому пользователю.",
            "404": "Сообщение не найдено.",
        },
        employee_scopes=("office_chat",),
    ),
    _operation(
        "get",
        "/api/v1/capabilities/",
        "getEmployeeCapabilities",
        "Получить доступные API-операции сотрудника",
        "Discovery",
        access="employee_token",
        description=(
            "Возвращает операции, разрешённые действующему токену сотрудника "
            "(Authorization: Token <token>)."
        ),
        response_schema=CAPABILITIES_RESPONSE,
        errors={"401": "Токен отсутствует, отозван или отключён."},
        employee_scopes=("discovery",),
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/steps/{step_id}/events/",
        "workerStepEvent",
        "Передать событие этапа",
        "DSH Worker",
        access="worker",
        path_parameters=(("step_id", "uuid", "UUID этапа workflow."),),
        description="Внутренний маршрут DSH Worker; доступен только через внутреннюю сеть.",
        request_schema=GENERIC_RESPONSE,
        errors={
            "400": "Ошибка контракта события.",
            "401": "Неверный Bearer-токен.",
            "404": "Этап не найден.",
            "409": "Worker потерял владение этапом.",
            "503": "Токен Worker не настроен.",
        },
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/steps/{step_id}/heartbeat/",
        "workerStepHeartbeat",
        "Передать heartbeat этапа",
        "DSH Worker",
        access="worker",
        path_parameters=(("step_id", "uuid", "UUID этапа workflow."),),
        description="Внутренний маршрут DSH Worker; доступен только через внутреннюю сеть.",
        request_schema=GENERIC_RESPONSE,
        errors={
            "401": "Неверный Bearer-токен.",
            "404": "Этап не найден.",
            "503": "Токен Worker не настроен.",
        },
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/steps/{step_id}/prompts/",
        "workerStepPrompt",
        "Передать prompt этапа",
        "DSH Worker",
        access="worker",
        path_parameters=(("step_id", "uuid", "UUID этапа workflow."),),
        description="Внутренний маршрут DSH Worker; доступен только через внутреннюю сеть.",
        request_schema=GENERIC_RESPONSE,
        errors={
            "400": "Некорректный prompt.",
            "401": "Неверный Bearer-токен.",
            "404": "Этап не найден.",
            "503": "Токен Worker не настроен.",
        },
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/tasks/{task_id}/events/",
        "workerTaskEvent",
        "Передать событие общей задачи",
        "DSH Worker",
        access="worker",
        path_parameters=(("task_id", "uuid", "UUID workflow-задачи."),),
        description="Внутренний маршрут DSH Worker; доступен только через внутреннюю сеть.",
        request_schema=GENERIC_RESPONSE,
        errors={
            "400": "Ошибка контракта события.",
            "401": "Неверный Bearer-токен.",
            "404": "Задача не найдена.",
            "409": "Worker потерял владение задачей.",
            "503": "Токен Worker не настроен.",
        },
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/tasks/{task_id}/heartbeat/",
        "workerTaskHeartbeat",
        "Передать heartbeat общей задачи",
        "DSH Worker",
        access="worker",
        path_parameters=(("task_id", "uuid", "UUID workflow-задачи."),),
        description="Внутренний маршрут DSH Worker; доступен только через внутреннюю сеть.",
        request_schema=GENERIC_RESPONSE,
        errors={
            "401": "Неверный Bearer-токен.",
            "404": "Задача не найдена.",
            "503": "Токен Worker не настроен.",
        },
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/projects/{project_id}/github-credentials/",
        "workerProjectCredentials",
        "Получить GitHub-реквизиты проекта",
        "DSH Worker",
        access="worker",
        path_parameters=(("project_id", "uuid", "UUID проекта."),),
        description="Внутренний маршрут DSH Worker; выдаёт credentials только Worker.",
        request_schema=GENERIC_RESPONSE,
        errors={
            "401": "Неверный Bearer-токен.",
            "404": "Проект не найден.",
            "503": "Токен Worker не настроен.",
        },
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/cleanup/candidates/",
        "workerCleanupCandidates",
        "Получить кандидатов на очистку workspace",
        "DSH Worker",
        access="worker",
        description="Внутренний маршрут DSH Worker; доступен только через внутреннюю сеть.",
        request_schema=GENERIC_RESPONSE,
        errors={"401": "Неверный Bearer-токен.", "503": "Токен Worker не настроен."},
    ),
    _operation(
        "post",
        "/api/internal/v1/worker/cleanup/complete/",
        "workerCleanupComplete",
        "Подтвердить очистку workspace",
        "DSH Worker",
        access="worker",
        description="Внутренний маршрут DSH Worker; доступен только через внутреннюю сеть.",
        request_schema=GENERIC_RESPONSE,
        errors={
            "400": "Некорректные данные.",
            "401": "Неверный Bearer-токен.",
            "503": "Токен Worker не настроен.",
        },
    ),
)


def get_employee_api_operations(profile=None):
    """Return operations allowed by the employee token and employee role."""
    role = "contributor"
    if profile is not None:
        if profile.slug == "director" or profile.user.is_superuser:
            role = "director"
        elif profile.slug == "project-manager" or (
            profile.position_id and profile.position.workflow_key == "project-manager"
        ):
            role = "manager"
    return [
        {
            "id": operation["operation_id"],
            "method": operation["method"].upper(),
            "path": operation["path"],
            "summary": operation["summary"],
            "description": operation["description"],
            "scopes": list(operation["employee_scopes"]),
            "request_schema": operation["request_schema"],
            "request_content_types": list(operation["request_content_types"]),
            "success_status": operation["success_status"],
            "success_description": operation["success_description"],
            "response_schema": operation["response_schema"],
            "errors": operation["errors"],
        }
        for operation in API_OPERATIONS
        if operation["employee_scopes"]
        and (not operation["employee_roles"] or role in operation["employee_roles"])
    ]


def _security(access):
    if access == "none":
        return []
    if access == "chat":
        return [{"sessionCookie": []}, {"employeeToken": []}]
    schemes = {
        "session": "sessionCookie",
        "admin": "sessionCookie",
        "employee_token": "employeeToken",
        "worker": "workerBearer",
    }
    return [{schemes[access]: []}]


def _content(schema):
    if schema is None:
        return {}
    return {"application/json": {"schema": schema}}


def build_openapi_schema():
    """Build the OpenAPI document from the same catalog used by API discovery."""
    paths = {}
    for operation in API_OPERATIONS:
        path = operation["path"]
        method = operation["method"]
        parameters = []
        parameter_definitions = {
            item[0]: {"name": item[0], "type": item[1], "description": item[2]}
            for item in operation["path_parameters"]
        }
        for name in re.findall(r"{([^}]+)}", path):
            parameter = parameter_definitions.get(
                name, {"name": name, "type": "string", "description": ""}
            )
            schema_type = "integer" if parameter["type"] == "integer" else "string"
            schema = {"type": schema_type}
            if parameter["type"] == "uuid":
                schema["format"] = "uuid"
            parameters.append(
                {
                    "name": name,
                    "in": "path",
                    "required": True,
                    "description": parameter["description"],
                    "schema": schema,
                }
            )
        for name, parameter_type, description, required in operation["query_parameters"]:
            parameters.append(
                {
                    "name": name,
                    "in": "query",
                    "required": required,
                    "description": description,
                    "schema": {"type": parameter_type},
                }
            )

        result = {
            "tags": [operation["tag"]],
            "operationId": operation["operation_id"],
            "summary": operation["summary"],
            "description": operation["description"],
            "security": _security(operation["access"]),
            "responses": {
                operation["success_status"]: {
                    "description": operation["success_description"],
                    **(
                        {"content": _content(operation["response_schema"])}
                        if operation["response_schema"] is not None
                        else {}
                    ),
                }
            },
        }
        if parameters:
            result["parameters"] = parameters
        if operation["request_schema"] is not None:
            content = {
                content_type: {"schema": operation["request_schema"]}
                for content_type in operation["request_content_types"]
            }
            result["requestBody"] = {
                "required": True,
                "content": content,
            }
        for code, description in operation["errors"].items():
            result["responses"][code] = {
                "description": description,
                "content": _content(ERROR_RESPONSE),
            }
        paths.setdefault(path, {})[method] = result

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Agent Forge API",
            "version": "1.0.0",
            "description": (
                "HTTP API Agent Forge. Внутренние DSH Worker routes описаны для "
                "разработчиков, но доступны только из внутренней Docker-сети. "
                "WebSocket-маршруты описаны отдельно в docs/api-reference.md."
            ),
        },
        "servers": [{"url": "/"}],
        "tags": [
            {"name": "Система"},
            {"name": "Авторизация"},
            {"name": "Администрирование"},
            {"name": "Сотрудники"},
            {"name": "Проекты"},
            {"name": "Задачи"},
            {"name": "Офис"},
            {"name": "Офисный чат"},
            {"name": "Discovery"},
            {"name": "DSH Worker", "description": "Внутренние маршруты, не проксируемые Nginx."},
        ],
        "paths": paths,
        "components": {
            "securitySchemes": {
                "sessionCookie": {
                    "type": "apiKey",
                    "in": "cookie",
                    "name": "sessionid",
                    "description": (
                        "Django session cookie. Для изменяющих запросов нужен X-CSRFToken."
                    ),
                },
                "employeeToken": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "Authorization",
                    "description": "Токен сотрудника в формате: Token <token>.",
                },
                "workerBearer": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "DSH_WORKER_API_TOKEN",
                    "description": "Только для внутреннего DSH Worker.",
                },
            },
            "schemas": {
                "GenericObject": {
                    "type": "object",
                    "description": "JSON-объект; поля описаны в профильной документации API.",
                    "additionalProperties": True,
                },
                "ErrorResponse": {
                    "type": "object",
                    "required": ["detail"],
                    "properties": {"detail": {"type": "string"}},
                },
                "ChatMessageInput": {
                    "type": "object",
                    "required": ["text"],
                    "properties": {"text": {"type": "string", "minLength": 1, "maxLength": 4000}},
                },
                "ChatMessage": {
                    "type": "object",
                    "required": ["id", "author", "text", "is_edited", "created_at", "updated_at"],
                    "properties": {
                        "id": {"type": "string", "format": "uuid"},
                        "author": {"type": "string"},
                        "text": {"type": "string"},
                        "is_edited": {"type": "boolean"},
                        "created_at": {"type": "string", "format": "date-time"},
                        "updated_at": {"type": "string", "format": "date-time"},
                    },
                },
                "ChatMessageEnvelope": {
                    "type": "object",
                    "properties": {"message": {"$ref": "#/components/schemas/ChatMessage"}},
                },
                "ProjectMemoryCreate": {
                    "type": "object",
                    "required": ["title", "content"],
                    "properties": {
                        "title": {"type": "string", "minLength": 1, "maxLength": 180},
                        "content": {"type": "string", "minLength": 1, "maxLength": 20000},
                        "kind": {
                            "type": "string",
                            "enum": [
                                "architecture",
                                "decision",
                                "convention",
                                "issue",
                                "experience",
                            ],
                            "default": "experience",
                        },
                        "tags": {
                            "type": "array",
                            "maxItems": 20,
                            "items": {"type": "string", "minLength": 1, "maxLength": 40},
                        },
                        "status": {"type": "string", "enum": ["draft", "approved"]},
                    },
                },
                "ProjectMemoryUpdate": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "minLength": 1, "maxLength": 180},
                        "content": {"type": "string", "minLength": 1, "maxLength": 20000},
                        "kind": {
                            "type": "string",
                            "enum": [
                                "architecture",
                                "decision",
                                "convention",
                                "issue",
                                "experience",
                            ],
                        },
                        "tags": {
                            "type": "array",
                            "maxItems": 20,
                            "items": {"type": "string", "minLength": 1, "maxLength": 40},
                        },
                        "status": {"type": "string", "enum": ["draft", "approved", "archived"]},
                    },
                    "minProperties": 1,
                },
                "ProjectMemory": {
                    "type": "object",
                    "required": [
                        "id",
                        "project_id",
                        "title",
                        "content",
                        "kind",
                        "kind_label",
                        "tags",
                        "status",
                        "status_label",
                        "created_by",
                        "updated_by",
                        "approved_by",
                        "created_at",
                        "updated_at",
                    ],
                    "properties": {
                        "id": {"type": "integer"},
                        "project_id": {"type": "string", "format": "uuid"},
                        "title": {"type": "string"},
                        "content": {"type": "string"},
                        "kind": {"type": "string"},
                        "kind_label": {"type": "string"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                        "status": {"type": "string"},
                        "status_label": {"type": "string"},
                        "created_by": {"type": ["string", "null"]},
                        "updated_by": {"type": ["string", "null"]},
                        "approved_by": {"type": ["string", "null"]},
                        "created_at": {"type": "string", "format": "date-time"},
                        "updated_at": {"type": "string", "format": "date-time"},
                    },
                },
                "ProjectMemoryEnvelope": {
                    "type": "object",
                    "required": ["memory"],
                    "properties": {"memory": {"$ref": "#/components/schemas/ProjectMemory"}},
                },
                "ProjectMemoryListResponse": {
                    "type": "object",
                    "required": ["memories", "count"],
                    "properties": {
                        "memories": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/ProjectMemory"},
                        },
                        "count": {"type": "integer"},
                    },
                },
                "CapabilitiesResponse": {
                    "type": "object",
                    "required": [
                        "api_version",
                        "employee",
                        "scopes",
                        "authentication",
                        "endpoints",
                    ],
                    "properties": {
                        "api_version": {"type": "string"},
                        "employee": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string"},
                                "name": {"type": "string"},
                                "role": {"type": "string"},
                            },
                        },
                        "scopes": {"type": "array", "items": {"type": "string"}},
                        "authentication": {
                            "type": "object",
                            "properties": {
                                "header": {"type": "string"},
                                "scheme": {"type": "string"},
                                "format": {"type": "string"},
                            },
                        },
                        "endpoints": {"type": "array", "items": {"type": "object"}},
                    },
                },
            },
        },
        "externalDocs": {
            "description": "Подробная документация API Agent Forge",
            "url": "https://github.com/ogsvnv/agent-forge/tree/main/docs",
        },
    }

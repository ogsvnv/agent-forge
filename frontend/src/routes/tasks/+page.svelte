<script lang="ts">
  import { page } from "$app/state";
  import { onMount } from "svelte";

  type TaskStatus = "pending" | "in_progress" | "completed" | "blocked";
  type EmployeeOption = { id: string; name: string; role: string; is_on_vacation: boolean };
  type PositionOption = { id: number; name: string; employees: EmployeeOption[] };
  type ProjectOption = { id: string; name: string };
  type WorkflowEvent = {
    id: string;
    source: string;
    event_type: string;
    message: string;
    created_at: string;
  };
  type ProjectTask = {
    id: number;
    title: string;
    description: string;
    project: ProjectOption | null;
    position: { id: number; name: string };
    executor: EmployeeOption;
    status: TaskStatus;
    status_label: string;
    workflow_step: {
      id: string;
      status: string;
      last_message: string;
      result: string;
      started_at: string | null;
      finished_at: string | null;
      events?: WorkflowEvent[];
    } | null;
    created_at: string;
    updated_at: string;
  };

  let tasks = $state<ProjectTask[]>([]);
  let currentTime = $state(Date.now());
  let projectFilterId = $state(page.url.searchParams.get("project_id") ?? "all");
  let positions = $state<PositionOption[]>([]);
  let projects = $state<ProjectOption[]>([]);
  let isLoading = $state(true);
  let loadError = $state("");
  let notice = $state("");
  let filterStatus = $state("all");
  let taskDialog: HTMLDialogElement | undefined;
  let detailDialog: HTMLDialogElement | undefined;
  let selectedTask = $state<ProjectTask | null>(null);
  let detailLoading = $state(false);
  let detailError = $state("");
  let detailRequestId = 0;
  let detailRefreshInFlight = false;
  let editingTaskId = $state<number | null>(null);
  let title = $state("");
  let description = $state("");
  let projectId = $state(projectFilterId === "all" ? "" : projectFilterId);
  let positionId = $state("");
  let executorId = $state("");
  let isSaving = $state(false);
  let actionTaskId = $state<number | null>(null);

  const projectFilteredTasks = $derived(
    projectFilterId === "all"
      ? tasks
      : tasks.filter((task) => task.project?.id === projectFilterId)
  );
  const filteredTasks = $derived(
    filterStatus === "all"
      ? projectFilteredTasks
      : projectFilteredTasks.filter((task) => task.status === filterStatus)
  );
  const pendingCount = $derived(
    projectFilteredTasks.filter((task) => task.status === "pending").length
  );
  const activeCount = $derived(
    projectFilteredTasks.filter((task) => task.status === "in_progress").length
  );
  const completedCount = $derived(
    projectFilteredTasks.filter((task) => task.status === "completed").length
  );
  const availableEmployees = $derived(
    positions.find((position) => String(position.id) === positionId)?.employees ?? []
  );

  function workflowIsActive(task: ProjectTask): boolean {
    return ["queued", "running", "review", "waiting"].includes(
      task.workflow_step?.status ?? ""
    );
  }

  function csrfToken(): string {
    const value = document.cookie
      .split("; ")
      .find((item) => item.startsWith("csrftoken="))
      ?.split("=")[1];
    return value ? decodeURIComponent(value) : "";
  }

  function formatDateTime(value: string): string {
    return new Date(value).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit"
    });
  }

  function formatExecutionDuration(
    workflowStep: ProjectTask["workflow_step"]
  ): string {
    if (!workflowStep?.started_at) return "—";

    const startedAt = Date.parse(workflowStep.started_at);
    const finishedAt = workflowStep.finished_at
      ? Date.parse(workflowStep.finished_at)
      : currentTime;
    if (!Number.isFinite(startedAt) || !Number.isFinite(finishedAt)) return "—";

    const totalSeconds = Math.max(0, Math.floor((finishedAt - startedAt) / 1000));
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;

    if (hours > 0) {
      const hourLabel = hours === 1 ? "час" : hours < 5 ? "часа" : "часов";
      return `${hours} ${hourLabel} ${minutes} мин. ${seconds} сек.`;
    }
    if (minutes > 0) return `${minutes} мин. ${seconds} сек.`;
    return `${seconds} сек.`;
  }

  function workflowStatusLabel(status: string): string {
    const labels: Record<string, string> = {
      queued: "В очереди",
      running: "В работе",
      review: "На ревью",
      waiting: "Ожидает подтверждения",
      succeeded: "Завершена",
      failed: "Ошибка",
      cancelled: "Отменена"
    };
    return labels[status] ?? status;
  }

  async function loadTaskOptions(selectedProjectId: string): Promise<void> {
    const query = selectedProjectId
      ? "?project_id=" + encodeURIComponent(selectedProjectId)
      : "";
    const response = await fetch("/api/v1/tasks/options/" + query, {
      headers: { Accept: "application/json" },
      cache: "no-store"
    });
    const payload = (await response.json()) as {
      positions?: PositionOption[];
      projects?: ProjectOption[];
      detail?: string;
    };
    if (!response.ok) {
      throw new Error(payload.detail || "Не удалось загрузить данные для назначения.");
    }
    positions = payload.positions ?? [];
    projects = payload.projects ?? [];
  }

  async function loadData(): Promise<void> {
    try {
      const [tasksResponse] = await Promise.all([
        fetch("/api/v1/tasks/", {
          headers: { Accept: "application/json" },
          cache: "no-store"
        }),
        loadTaskOptions(projectId)
      ]);
      const tasksPayload = (await tasksResponse.json()) as {
        tasks?: ProjectTask[];
        detail?: string;
      };
      if (!tasksResponse.ok) {
        throw new Error(tasksPayload.detail || "Не удалось загрузить задачи.");
      }
      tasks = tasksPayload.tasks ?? [];
      loadError = "";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки задач.";
    } finally {
      isLoading = false;
    }
  }

  function formatEventTime(value: string): string {
    return new Date(value).toLocaleTimeString("ru-RU", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit"
    });
  }

  function workflowEventLabel(eventType: string): string {
    const labels: Record<string, string> = {
      "dsh.started": "Сессия запущена",
      "dsh.tool_call": "Вызов инструмента",
      "dsh.tool_result": "Результат инструмента",
      "dsh.assistant": "Объяснение агента",
      "dsh.activity": "Ход выполнения",
      "dsh.completed": "Сессия завершена",
      "dsh.failed": "Ошибка DSH"
    };
    return labels[eventType] ?? eventType;
  }

  async function refreshSelectedTask(): Promise<void> {
    const taskId = selectedTask?.id;
    if (
      taskId === undefined ||
      !detailDialog?.open ||
      detailLoading ||
      detailRefreshInFlight
    ) {
      return;
    }

    detailRefreshInFlight = true;
    const requestId = detailRequestId;
    try {
      const response = await fetch("/api/v1/tasks/" + taskId + "/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      const payload = (await response.json().catch(() => null)) as {
        task?: ProjectTask;
        detail?: string;
      } | null;
      if (!response.ok || !payload?.task) {
        throw new Error(payload?.detail || "Не удалось обновить выполнение задачи.");
      }
      if (requestId === detailRequestId && selectedTask?.id === taskId) {
        selectedTask = payload.task;
      }
    } catch (error) {
      if (selectedTask?.id === taskId) {
        detailError = error instanceof Error ? error.message : "Ошибка обновления задачи.";
      }
    } finally {
      detailRefreshInFlight = false;
    }
  }

  async function openTaskDetails(task: ProjectTask): Promise<void> {
    const requestId = ++detailRequestId;
    selectedTask = task;
    detailError = "";
    detailLoading = true;
    detailDialog?.showModal();

    try {
      const response = await fetch("/api/v1/tasks/" + task.id + "/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      const payload = (await response.json().catch(() => null)) as {
        task?: ProjectTask;
        detail?: string;
      } | null;
      if (!response.ok || !payload?.task) {
        throw new Error(payload?.detail || "Не удалось загрузить задачу.");
      }
      if (requestId === detailRequestId) {
        selectedTask = payload.task;
      }
    } catch (error) {
      if (requestId === detailRequestId) {
        detailError = error instanceof Error ? error.message : "Ошибка загрузки задачи.";
      }
    } finally {
      if (requestId === detailRequestId) {
        detailLoading = false;
      }
    }
  }

  function resetForm(): void {
    editingTaskId = null;
    title = "";
    description = "";
    projectId = projectFilterId === "all" ? "" : projectFilterId;
    positionId = "";
    executorId = "";
  }

  async function openCreateDialog(): Promise<void> {
    resetForm();
    notice = "";
    loadError = "";
    try {
      await loadTaskOptions(projectId);
      taskDialog?.showModal();
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки сотрудников.";
    }
  }

  async function openEditDialog(task: ProjectTask): Promise<void> {
    editingTaskId = task.id;
    title = task.title;
    description = task.description;
    projectId = task.project?.id ?? "";
    positionId = String(task.position.id);
    executorId = task.executor.id;
    notice = "";
    loadError = "";
    try {
      await loadTaskOptions(projectId);
      if (!availableEmployees.some((employee) => employee.id === executorId)) {
        executorId = "";
      }
      taskDialog?.showModal();
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки сотрудников.";
    }
  }

  async function changeProject(): Promise<void> {
    executorId = "";
    loadError = "";
    try {
      await loadTaskOptions(projectId);
      if (!availableEmployees.length) {
        executorId = "";
      }
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки команды проекта.";
    }
  }

  function changePosition(): void {
    executorId = "";
  }

  async function changeProjectFilter(): Promise<void> {
    projectId = projectFilterId === "all" ? "" : projectFilterId;
    try {
      await loadTaskOptions(projectId);
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки данных проекта.";
    }
  }

  async function saveTask(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (isSaving) return;
    if (!csrfToken()) {
      loadError = "Не найден CSRF-токен. Обновите страницу и повторите попытку.";
      return;
    }
    loadError = "";
    notice = "";
    isSaving = true;

    const method = editingTaskId === null ? "POST" : "PATCH";
    const url = editingTaskId === null
      ? "/api/v1/tasks/"
      : "/api/v1/tasks/" + editingTaskId + "/";
    try {
      const response = await fetch(url, {
        method,
        credentials: "same-origin",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({
          title,
          description,
          project_id: projectId || null,
          position_id: Number(positionId),
          executor_id: executorId
        })
      });
      const payload = (await response.json().catch(() => null)) as {
        task?: ProjectTask;
        detail?: string;
      } | null;
      if (!response.ok) {
        throw new Error(payload?.detail || "Не удалось сохранить задачу (" + response.status + ").");
      }
      taskDialog?.close();
      notice = editingTaskId === null ? "Задача создана." : "Изменения задачи сохранены.";
      await loadData();
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка сохранения задачи.";
    } finally {
      isSaving = false;
    }
  }

  async function updateStatus(task: ProjectTask, status: TaskStatus): Promise<void> {
    if (task.workflow_step || task.status === status || actionTaskId !== null) return;
    actionTaskId = task.id;
    loadError = "";
    notice = "";
    try {
      const response = await fetch("/api/v1/tasks/" + task.id + "/", {
        method: "PATCH",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ status })
      });
      const payload = (await response.json().catch(() => null)) as {
        task?: ProjectTask;
        detail?: string;
      } | null;
      if (!response.ok) {
        throw new Error(payload?.detail || "Не удалось изменить статус задачи.");
      }
      await loadData();
      notice = "Статус задачи обновлён.";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка обновления статуса.";
    } finally {
      actionTaskId = null;
    }
  }

  async function deleteTask(task: ProjectTask): Promise<void> {
    if (actionTaskId !== null || !window.confirm("Удалить задачу «" + task.title + "»?")) return;
    actionTaskId = task.id;
    loadError = "";
    notice = "";
    try {
      const response = await fetch("/api/v1/tasks/" + task.id + "/", {
        method: "DELETE",
        headers: { "X-CSRFToken": csrfToken() }
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(payload?.detail || "Не удалось удалить задачу.");
      }
      await loadData();
      notice = "Задача удалена.";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка удаления задачи.";
    } finally {
      actionTaskId = null;
    }
  }

  onMount(() => {
    let socket: WebSocket | undefined;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;

    function connectOfficeUpdates(): void {
      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(protocol + "://" + window.location.host + "/ws/office/");
      socket.onmessage = (message) => {
        try {
          const update = JSON.parse(message.data) as { type?: string };
          if (update.type === "office.changed") {
            void refreshSelectedTask();
          }
        } catch {
          // Ignore malformed office notifications; periodic refresh remains available.
        }
      };
      socket.onclose = () => {
        if (!stopped) {
          reconnectTimer = window.setTimeout(connectOfficeUpdates, 3000);
        }
      };
      socket.onerror = () => socket?.close();
    }

    void loadData();
    connectOfficeUpdates();
    const refreshTimer = window.setInterval(() => {
      void loadData();
      void refreshSelectedTask();
    }, 15000);
    const durationTimer = window.setInterval(() => {
      if (tasks.some((task) => task.workflow_step?.started_at && !task.workflow_step.finished_at)) {
        currentTime = Date.now();
      }
    }, 1000);
    return () => {
      stopped = true;
      if (reconnectTimer) {
        window.clearTimeout(reconnectTimer);
      }
      socket?.close();
      window.clearInterval(refreshTimer);
      window.clearInterval(durationTimer);
    };
  });
</script>

<svelte:head>
  <title>Задачи — Agent Forge</title>
  <meta name="description" content="Общий список задач, проектов и назначенных AI-исполнителей." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / TASK MANAGEMENT</div>
    <h1>Задачи</h1>
    <p>Планируйте работу и назначайте исполнителей по должностям.</p>
  </div>
  <button class="primary-link create-button" type="button" onclick={() => void openCreateDialog()}>
    ＋ Новая задача
  </button>
</section>

{#if loadError}
  <div class="notice error" role="alert">{loadError}</div>
{/if}
{#if notice}
  <div class="notice success" role="status">{notice}</div>
{/if}

<section class="summary-grid" aria-label="Сводка задач">
  <article class="panel summary-card">
    <span>Всего задач</span>
    <strong>{projectFilteredTasks.length}</strong>
  </article>
  <article class="panel summary-card">
    <span>В плане</span>
    <strong>{pendingCount}</strong>
  </article>
  <article class="panel summary-card">
    <span>В работе</span>
    <strong>{activeCount}</strong>
  </article>
  <article class="panel summary-card">
    <span>Выполнено</span>
    <strong>{completedCount}</strong>
  </article>
</section>

<section class="task-section">
  <div class="section-heading">
    <div>
      <h2>Список задач</h2>
      <p>Исполнитель закрепляется за задачей вместе с выбранной должностью.</p>
    </div>
    <div class="task-filters">
      <label class="filter-label">
        <span>Проект</span>
        <select bind:value={projectFilterId} aria-label="Фильтр задач по проекту" onchange={() => void changeProjectFilter()}>
          <option value="all">Все проекты</option>
          {#each projects as project (project.id)}
            <option value={project.id}>{project.name}</option>
          {/each}
        </select>
      </label>
      <label class="filter-label">
        <span>Статус</span>
        <select bind:value={filterStatus} aria-label="Фильтр задач по статусу">
          <option value="all">Все задачи</option>
          <option value="pending">В плане</option>
          <option value="in_progress">В работе</option>
          <option value="completed">Выполнена</option>
          <option value="blocked">Заблокирована</option>
        </select>
      </label>
    </div>
  </div>

  {#if isLoading}
    <div class="panel state-panel">Загружаем задачи…</div>
  {:else if projectFilteredTasks.length === 0}
    <div class="panel empty-state">
      <div class="empty-icon">☷</div>
      <h3>{projectFilterId === "all" ? "Задач пока нет" : "У проекта пока нет задач"}</h3>
      <p>Создайте задачу, выберите должность и назначьте сотрудника, который будет её выполнять.</p>
      <button class="primary-link" type="button" onclick={openCreateDialog}>Создать задачу</button>
    </div>
  {:else if filteredTasks.length === 0}
    <div class="panel state-panel">Нет задач с выбранными фильтрами.</div>
  {:else}
    <div class="panel table-panel">
      <div class="table-scroll">
        <table class="tasks-table">
          <thead>
            <tr>
              <th>Задача</th>
              <th>Проект</th>
              <th>Должность</th>
              <th>Исполнитель</th>
              <th>Статус</th>
              <th>Создана</th>
              <th>Время выполнения</th>
              <th><span class="sr-only">Действия</span></th>
            </tr>
          </thead>
          <tbody>
            {#each filteredTasks as task (task.id)}
              <tr>
                <td class="task-title-cell">
                  <button
                    class="task-detail-link"
                    type="button"
                    aria-label={"Открыть задачу " + task.title}
                    onclick={() => void openTaskDetails(task)}
                  >{task.title}</button>
                  {#if task.description}<small>{task.description}</small>{/if}
                  {#if task.workflow_step?.last_message}
                    <small class="workflow-message">{task.workflow_step.last_message}</small>
                  {/if}
                </td>
                <td>{task.project?.name ?? "Без проекта"}</td>
                <td>{task.position.name}</td>
                <td class="executor-cell">{task.executor.name}</td>
                <td>
                  <select
                    class={"status-select " + task.status}
                    aria-label={"Статус задачи: " + task.title}
                    value={task.status}
                    disabled={task.workflow_step !== null || actionTaskId === task.id}
                    title={task.workflow_step ? "Статус обновляется по событиям DSH" : ""}
                    onchange={(event) => void updateStatus(task, (event.currentTarget as HTMLSelectElement).value as TaskStatus)}
                  >
                    <option value="pending">В плане</option>
                    <option value="in_progress">В работе</option>
                    <option value="completed">Выполнена</option>
                    <option value="blocked">Заблокирована</option>
                  </select>
                </td>
                <td class="date-cell">{formatDateTime(task.created_at)}</td>
                <td
                  class="duration-cell"
                  title="От получения задания DSH до его ответа"
                >{formatExecutionDuration(task.workflow_step)}</td>
                <td>
                  <div class="row-actions">
                    <button type="button" aria-label={"Изменить задачу " + task.title} title={task.workflow_step ? "Задача передана DSH и не редактируется" : ""} disabled={task.workflow_step !== null} onclick={() => void openEditDialog(task)}>Изменить</button>
                    <button class="delete-button" type="button" aria-label={"Удалить задачу " + task.title} disabled={workflowIsActive(task) || actionTaskId === task.id} onclick={() => void deleteTask(task)}>×</button>
                  </div>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </div>
  {/if}
</section>

<dialog
  bind:this={detailDialog}
  class="task-dialog task-detail-dialog"
  aria-labelledby="task-detail-title"
>
  {#if selectedTask}
    <div class="task-form">
      <div class="dialog-heading">
        <div>
          <span class="eyebrow">TASK DETAILS · #{selectedTask.id}</span>
          <h2 id="task-detail-title">{selectedTask.title}</h2>
          <p>{selectedTask.status_label}</p>
        </div>
        <button class="dialog-close" type="button" aria-label="Закрыть" onclick={() => detailDialog?.close()}>×</button>
      </div>

      {#if detailLoading}
        <p class="detail-state">Загружаем подробности задачи…</p>
      {:else if detailError}
        <div class="notice error" role="alert">{detailError}</div>
      {:else}
        <dl class="task-details-grid">
          <div><dt>Проект</dt><dd>{selectedTask.project?.name ?? "Без проекта"}</dd></div>
          <div><dt>Должность</dt><dd>{selectedTask.position.name}</dd></div>
          <div><dt>Исполнитель</dt><dd>{selectedTask.executor.name}</dd></div>
          <div><dt>Статус задачи</dt><dd>{selectedTask.status_label}</dd></div>
          <div><dt>Создана</dt><dd>{formatDateTime(selectedTask.created_at)}</dd></div>
          <div><dt>Обновлена</dt><dd>{formatDateTime(selectedTask.updated_at)}</dd></div>
        </dl>

        {#if selectedTask.description}
          <section class="detail-section">
            <h3>Описание</h3>
            <p class="detail-copy">{selectedTask.description}</p>
          </section>
        {/if}

        {#if selectedTask.workflow_step}
          <section class="detail-section">
            <h3>Выполнение DSH</h3>
            <dl class="task-details-grid">
              <div><dt>Этап</dt><dd>{workflowStatusLabel(selectedTask.workflow_step.status)}</dd></div>
              <div>
                <dt>Время выполнения</dt>
                <dd>{formatExecutionDuration(selectedTask.workflow_step)}</dd>
              </div>
              {#if selectedTask.workflow_step.started_at}
                <div><dt>Начало</dt><dd>{formatDateTime(selectedTask.workflow_step.started_at)}</dd></div>
              {/if}
              {#if selectedTask.workflow_step.finished_at}
                <div><dt>Завершение</dt><dd>{formatDateTime(selectedTask.workflow_step.finished_at)}</dd></div>
              {/if}
            </dl>
            {#if selectedTask.workflow_step.last_message}
              <div class="detail-section">
                <h4>Последнее сообщение</h4>
                <p class="detail-copy">{selectedTask.workflow_step.last_message}</p>
              </div>
            {/if}
            <div class="detail-section">
              <h4>Ход выполнения DSH</h4>
              {#if selectedTask.workflow_step.events?.length}
                <div class="execution-timeline" aria-live="polite">
                  {#each selectedTask.workflow_step.events as event (event.id)}
                    <article
                      class={{
                        "execution-event": true,
                        "tool-call": event.event_type === "dsh.tool_call",
                        "tool-result": event.event_type === "dsh.tool_result",
                        "event-error": event.event_type === "dsh.failed"
                      }}
                    >
                      <div class="execution-event-heading">
                        <strong>{workflowEventLabel(event.event_type)}</strong>
                        <time datetime={event.created_at}>{formatEventTime(event.created_at)}</time>
                      </div>
                      <p>{event.message}</p>
                    </article>
                  {/each}
                </div>
              {:else}
                <p class="detail-state">События появятся, когда DSH начнёт выполнять задачу.</p>
              {/if}
            </div>
            {#if selectedTask.workflow_step.result}
              <div class="detail-section">
                <h4>Результат</h4>
                <pre class="task-result">{selectedTask.workflow_step.result}</pre>
              </div>
            {/if}
          </section>
        {/if}
      {/if}

      <div class="dialog-actions">
        <button class="secondary-button" type="button" onclick={() => detailDialog?.close()}>Закрыть</button>
      </div>
    </div>
  {/if}
</dialog>

<dialog bind:this={taskDialog} class="task-dialog">
  <form class="task-form" onsubmit={saveTask}>
    <div class="dialog-heading">
      <div>
        <span class="eyebrow">TASK MANAGEMENT</span>
        <h2>{editingTaskId === null ? "Новая задача" : "Изменение задачи"}</h2>
        <p>Для каждой задачи обязательно выберите должность и исполнителя.</p>
      </div>
      <button class="dialog-close" type="button" aria-label="Закрыть" onclick={() => taskDialog?.close()}>×</button>
    </div>

    <label>
      Название задачи <span>*</span>
      <input bind:value={title} maxlength="160" required autofocus placeholder="Например, подготовить техническое задание" />
    </label>
    <label>
      Описание
      <textarea bind:value={description} rows="4" maxlength="5000" placeholder="Что необходимо сделать и какой результат ожидается?"></textarea>
    </label>
    <label>
      Проект
      <select bind:value={projectId} onchange={() => void changeProject()}>
        <option value="">Без привязки к проекту</option>
        {#each projects as project (project.id)}
          <option value={project.id}>{project.name}</option>
        {/each}
      </select>
    </label>
    <div class="assignment-grid">
      <label>
        Должность <span>*</span>
        <select bind:value={positionId} onchange={changePosition} required>
          <option value="" disabled>Выберите должность</option>
          {#each positions as position (position.id)}
            <option value={String(position.id)}>{position.name}</option>
          {/each}
        </select>
      </label>
      <label>
        Исполнитель <span>*</span>
        <select bind:value={executorId} required disabled={!positionId || availableEmployees.length === 0}>
          <option value="" disabled>Выберите сотрудника</option>
          {#each availableEmployees as employee (employee.id)}
            <option value={employee.id} disabled={employee.is_on_vacation && executorId !== employee.id}>{employee.name}{employee.is_on_vacation ? " (в отпуске)" : ""}</option>
          {/each}
        </select>
      </label>
    </div>
    {#if positions.length === 0}
      <p class="form-hint warning">Нет доступных сотрудников. Сначала наймите сотрудника и назначьте ему должность.</p>
    {:else if positionId && availableEmployees.length === 0}
      <p class="form-hint">На выбранной должности сейчас нет доступных сотрудников.</p>
    {/if}

    <div class="dialog-actions">
      <button class="secondary-button" type="button" onclick={() => taskDialog?.close()}>Отмена</button>
      <button class="primary-link" type="submit" disabled={isSaving || !positionId || !executorId}>
        {isSaving ? "Сохраняем…" : editingTaskId === null ? "Создать задачу" : "Сохранить"}
      </button>
    </div>
  </form>
</dialog>

<style>
  .page-heading { align-items: center; }
  .create-button { min-height: 40px; border: 0; cursor: pointer; }
  .notice { margin-bottom: 14px; padding: 11px 14px; border-radius: 9px; font-size: 11px; }
  .notice.error { color: #984f47; background: #fbefed; }
  .notice.success { color: #3d704d; background: #edf7ed; }
  .summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 13px; margin-bottom: 27px; }
  .summary-card { display: grid; gap: 9px; padding: 17px 19px; }
  .summary-card span { color: #87948a; font-size: 11px; }
  .summary-card strong { color: #2f4a39; font: 600 25px "Space Grotesk", sans-serif; }
  .task-section { margin-top: 10px; }
  .section-heading { display: flex; align-items: center; justify-content: space-between; gap: 15px; margin-bottom: 14px; }
  .section-heading h2 { margin: 0 0 5px; color: #34473b; font: 600 16px "Space Grotesk", sans-serif; }
  .section-heading p { margin: 0; color: #89968d; font-size: 11px; }
  .task-filters { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
  .filter-label { display: flex; align-items: center; gap: 9px; color: #87948a; font-size: 10px; }
  .filter-label select { min-height: 35px; max-width: 240px; padding: 0 28px 0 10px; border: 1px solid #e1e9df; border-radius: 8px; color: #52685a; background: #fff; font: inherit; }
  .table-panel { padding: 0; overflow: hidden; }
  .table-scroll { overflow-x: auto; }
  .tasks-table { width: 100%; min-width: 1040px; border-collapse: collapse; text-align: left; }
  .tasks-table th { padding: 14px 13px; border-bottom: 1px solid #e9eee8; color: #93a096; background: #fafcf9; font-size: 9px; font-weight: 700; letter-spacing: .5px; text-transform: uppercase; white-space: nowrap; }
  .tasks-table td { padding: 14px 13px; border-bottom: 1px solid #edf1ec; color: #647469; font-size: 10px; vertical-align: middle; }
  .tasks-table tbody tr:last-child td { border-bottom: 0; }
  .tasks-table tbody tr:hover { background: #fbfdfb; }
  .tasks-table .task-title-cell { min-width: 190px; max-width: 280px; }
  .task-detail-link { display: block; max-width: 100%; padding: 0; border: 0; color: #3f5747; background: transparent; cursor: pointer; font: inherit; font-size: 11px; font-weight: 650; text-align: left; }
  .task-detail-link:hover { color: #52765a; text-decoration: underline; text-underline-offset: 3px; }
  .task-detail-link:focus-visible { outline: 2px solid #9eb99f; outline-offset: 3px; border-radius: 2px; }
  .task-title-cell small { display: -webkit-box; overflow: hidden; margin-top: 5px; color: #97a39a; font-size: 9px; line-height: 1.5; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
  .task-title-cell .workflow-message { color: #63846b; }
  .executor-cell { color: #3e6048 !important; font-weight: 650; white-space: nowrap; }
  .date-cell { white-space: nowrap; }
  .duration-cell { color: #52685a !important; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .status-select { min-height: 29px; padding: 0 22px 0 8px; border: 1px solid #e6ece5; border-radius: 7px; color: #77877b; background: #f7f9f6; font: inherit; font-size: 9px; }
  .status-select.in_progress { color: #44754e; border-color: #d7e8d7; background: #edf7ed; }
  .status-select.completed { color: #426e91; border-color: #dce8f0; background: #edf3f8; }
  .status-select.blocked { color: #9a6551; border-color: #f0dfd6; background: #fbf1ed; }
  .row-actions { display: flex; align-items: center; gap: 6px; white-space: nowrap; }
  .row-actions button { min-height: 29px; padding: 0 8px; border: 1px solid #e2eae1; border-radius: 6px; color: #52765a; background: #fff; cursor: pointer; font-size: 9px; }
  .row-actions button:hover { border-color: #cdddcf; background: #f1f7ef; }
  .row-actions .delete-button { width: 29px; padding: 0; color: #a45e55; font-size: 17px; }
  .row-actions button:disabled { opacity: .5; cursor: wait; }
  .state-panel, .empty-state { padding: 34px; text-align: center; }
  .state-panel { color: #87948a; font-size: 12px; }
  .empty-icon { display: grid; width: 48px; height: 48px; margin: 0 auto 14px; place-items: center; border-radius: 14px; color: #4b7458; background: #edf5eb; font-size: 24px; }
  .empty-state h3 { margin: 0 0 7px; color: #405747; font: 600 16px "Space Grotesk", sans-serif; }
  .empty-state p { margin: 0 auto 14px; color: #8a968d; font-size: 11px; line-height: 1.6; }
  .empty-state button { border: 0; cursor: pointer; }
  .task-dialog { width: min(620px, calc(100% - 30px)); max-height: 88vh; overflow-y: auto; padding: 0; border: 1px solid #dfe8df; border-radius: 16px; color: #34473b; box-shadow: 0 24px 80px #172d1d30; }
  .task-dialog::backdrop { background: #14251c70; backdrop-filter: blur(3px); }
  .task-form { display: grid; gap: 14px; padding: 22px; }
  .task-details-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 0; }
  .task-details-grid > div { min-width: 0; padding: 11px 12px; border: 1px solid #e8eee7; border-radius: 9px; background: #fbfdfb; }
  .task-details-grid dt { margin-bottom: 5px; color: #8a988d; font-size: 9px; }
  .task-details-grid dd { margin: 0; color: #405747; font-size: 11px; font-weight: 650; overflow-wrap: anywhere; }
  .detail-section { display: grid; gap: 8px; padding-top: 12px; border-top: 1px solid #edf0ec; }
  .detail-section h3 { margin: 0; color: #405747; font-size: 12px; font-weight: 700; }
  .detail-section h4 { margin: 0; color: #627568; font-size: 10px; font-weight: 700; }
  .detail-copy { margin: 0; color: #66766b; font-size: 11px; line-height: 1.7; white-space: pre-wrap; overflow-wrap: anywhere; }
  .task-result { max-height: 320px; overflow: auto; margin: 0; padding: 12px; border-radius: 8px; color: #52685a; background: #f5f8f4; font: 10px/1.6 ui-monospace, SFMono-Regular, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
  .execution-timeline { display: grid; gap: 7px; max-height: 310px; overflow-y: auto; padding-right: 3px; }
  .execution-event { padding: 9px 11px; border: 1px solid #e8eee7; border-radius: 8px; background: #fbfdfb; }
  .execution-event.tool-call { border-color: #dce8dc; background: #f7faf6; }
  .execution-event.tool-result { background: #fff; }
  .execution-event.event-error { border-color: #f0d8d2; background: #fff8f6; }
  .execution-event-heading { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .execution-event-heading strong { color: #58705d; font-size: 9px; }
  .execution-event-heading time { flex: 0 0 auto; color: #9aa69c; font-size: 9px; }
  .execution-event p { margin: 6px 0 0; color: #596b5e; font: 10px/1.55 ui-monospace, SFMono-Regular, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
  .detail-state { margin: 0; padding: 16px 0; color: #87948a; font-size: 11px; }
  .dialog-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; margin-bottom: 3px; }
  .dialog-heading h2 { margin: 5px 0; color: #344b3c; font: 600 19px "Space Grotesk", sans-serif; }
  .dialog-heading p { margin: 0; color: #87948a; font-size: 10px; line-height: 1.5; }
  .dialog-close { width: 31px; height: 31px; flex: 0 0 auto; border: 0; border-radius: 8px; color: #7c8b80; background: #f3f6f2; cursor: pointer; font-size: 20px; }
  .task-form label { display: grid; gap: 7px; color: #627568; font-size: 10px; font-weight: 650; }
  .task-form label > span { display: inline; color: #b66a58; }
  .task-form input, .task-form textarea, .task-form select { width: 100%; min-height: 39px; padding: 9px 11px; border: 1px solid #e0e8df; border-radius: 8px; outline: none; color: #405747; background: #fff; font: inherit; font-size: 11px; font-weight: 400; }
  .task-form textarea { resize: vertical; }
  .task-form input:focus, .task-form textarea:focus, .task-form select:focus { border-color: #9eb99f; box-shadow: 0 0 0 3px #dcebdc80; }
  .assignment-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .form-hint { margin: -5px 0 0; color: #8a968d; font-size: 9px; }
  .form-hint.warning { color: #9a7040; }
  .dialog-actions { display: flex; justify-content: flex-end; gap: 9px; margin-top: 4px; padding-top: 14px; border-top: 1px solid #edf0ec; }
  .dialog-actions .primary-link { min-height: 36px; border: 0; cursor: pointer; }
  .dialog-actions .primary-link:disabled { opacity: .55; cursor: not-allowed; }
  .secondary-button { min-height: 36px; padding: 0 13px; border: 1px solid #e2e9e1; border-radius: 8px; color: #66766b; background: #fff; cursor: pointer; font-size: 10px; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; clip-path: inset(50%); }
  @media (max-width: 760px) {
    .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .section-heading { align-items: flex-start; flex-direction: column; }
  }
  @media (max-width: 560px) {
    .page-heading { align-items: flex-start; flex-direction: column; }
    .create-button { width: 100%; justify-content: center; }
    .summary-grid { gap: 9px; }
    .summary-card { padding: 14px; }
    .summary-card strong { font-size: 21px; }
    .assignment-grid, .task-details-grid { grid-template-columns: 1fr; }
    .task-form { padding: 17px; }
  }
</style>

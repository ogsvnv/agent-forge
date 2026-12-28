<script lang="ts">
  import { goto } from "$app/navigation";
  import { onMount } from "svelte";
  import { page } from "$app/state";
  import { renderMarkdown } from "../../../lib/markdown";

  type TaskStatus = "pending" | "in_progress" | "completed";
  type EmployeeTask = {
    id: number;
    title: string;
    description: string;
    status: TaskStatus;
    status_label: string;
    created_at: string;
    updated_at: string;
  };
  type Employee = {
    id: string;
    name: string;
    initials: string;
    role: string;
    position_id: number | null;
    duties: string;
    instructions: string;
    avatar_url: string;
    tasks_count: number;
    is_hired: boolean;
    is_on_vacation: boolean;
    director_enabled: boolean;
    director_interval_minutes: number;
    director_last_run_at: string | null;
    tasks: EmployeeTask[];
  };
  type Position = { id: number; name: string; workflow_key: string | null };

  const NEW_POSITION = "__new__";
  let employee = $state<Employee | null>(null);
  let taskTitle = $state("");
  let taskDescription = $state("");
  let loadError = $state("");
  let notice = $state("");
  let isLoading = $state(true);
  let isSubmitting = $state(false);
  let isDismissing = $state(false);
  let isUpdatingVacation = $state(false);

  let positions = $state<Position[]>([]);
  let isEditing = $state(false);
  let editName = $state("");
  let editPositionId = $state("");
  let editRole = $state("");
  let editDuties = $state("");
  let editInstructions = $state("");
  let editDirectorEnabled = $state(true);
  let editDirectorIntervalMinutes = $state(15);
  let editAvatar = $state<File | null>(null);
  let editAvatarPreview = $state("");
  let removeEditAvatar = $state(false);
  let profileError = $state("");
  let isSavingProfile = $state(false);

  const employeeSlug = $derived(page.params.slug ?? "");
  const activeCount = $derived(
    employee?.tasks.filter((task) => task.status === "in_progress").length ?? 0
  );
  const pendingCount = $derived(
    employee?.tasks.filter((task) => task.status === "pending").length ?? 0
  );
  const completedCount = $derived(
    employee?.tasks.filter((task) => task.status === "completed").length ?? 0
  );

  function csrfToken(): string {
    const value = document.cookie
      .split("; ")
      .find((item) => item.startsWith("csrftoken="))
      ?.split("=")[1];
    return value ? decodeURIComponent(value) : "";
  }

  function taskStatusLabel(status: TaskStatus): string {
    if (status === "completed") return "Выполнена";
    if (status === "in_progress") return "Выполняется";
    return "В плане";
  }

  function formatDate(value: string): string {
    return new Date(value).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit"
    });
  }

  async function loadEmployee(slug: string): Promise<void> {
    try {
      const response = await fetch("/api/v1/agents/" + slug + "/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      const payload = (await response.json()) as { agent?: Employee; detail?: string };
      if (!response.ok || !payload.agent) {
        throw new Error(payload.detail || "Не удалось загрузить профиль сотрудника.");
      }
      employee = payload.agent;
      loadError = "";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки профиля.";
    } finally {
      isLoading = false;
    }
  }

  async function toggleVacation(): Promise<void> {
    if (!employee || isUpdatingVacation) return;
    const nextValue = !employee.is_on_vacation;
    isUpdatingVacation = true;
    loadError = "";
    notice = "";

    try {
      const response = await fetch("/api/v1/agents/" + employee.id + "/", {
        method: "PATCH",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ is_on_vacation: nextValue })
      });
      const payload = (await response.json()) as {
        agent?: Employee;
        detail?: string;
      };
      if (!response.ok || !payload.agent) {
        throw new Error(payload.detail || "Не удалось изменить статус отпуска.");
      }
      employee = payload.agent;
      notice = payload.detail || (nextValue ? "Сотрудник ушёл в отпуск." : "Сотрудник вернулся из отпуска.");
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка изменения статуса отпуска.";
    } finally {
      isUpdatingVacation = false;
    }
  }

  async function dismissEmployee(): Promise<void> {
    if (!employee || !employee.is_hired || isDismissing) return;
    const confirmed = window.confirm(
      "Уволить " +
        employee.name +
        "? Профиль, аватар, личные задачи и история workflow будут удалены. Сначала переназначьте общие задачи сотрудника."
    );
    if (!confirmed) return;

    isDismissing = true;
    loadError = "";
    notice = "";
    try {
      const response = await fetch("/api/v1/agents/" + employee.id + "/", {
        method: "DELETE",
        headers: {
          Accept: "application/json",
          "X-CSRFToken": csrfToken()
        }
      });
      if (!response.ok) {
        const payload = (await response.json()) as { detail?: string };
        throw new Error(payload.detail || "Не удалось уволить сотрудника.");
      }
      await goto("/employees");
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка увольнения сотрудника.";
    } finally {
      isDismissing = false;
    }
  }

  async function createTask(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (!employee) return;
    loadError = "";
    notice = "";
    isSubmitting = true;

    try {
      const response = await fetch("/api/v1/agents/" + employee.id + "/tasks/", {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ title: taskTitle, description: taskDescription })
      });
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) throw new Error(payload.detail || "Не удалось добавить задачу.");
      taskTitle = "";
      taskDescription = "";
      notice = "Задача добавлена в список сотрудника.";
      await loadEmployee(employee.id);
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка добавления задачи.";
    } finally {
      isSubmitting = false;
    }
  }

  async function updateTaskStatus(task: EmployeeTask, status: TaskStatus): Promise<void> {
    if (!employee || task.status === status) return;
    loadError = "";
    notice = "";
    try {
      const response = await fetch(
        "/api/v1/agents/" + employee.id + "/tasks/" + task.id + "/",
        {
          method: "PATCH",
          headers: {
            Accept: "application/json",
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken()
          },
          body: JSON.stringify({ status })
        }
      );
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) throw new Error(payload.detail || "Не удалось изменить статус задачи.");
      await loadEmployee(employee.id);
      notice = "Статус задачи обновлён.";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка обновления задачи.";
    }
  }

  async function deleteTask(task: EmployeeTask): Promise<void> {
    if (!employee || !window.confirm("Удалить задачу «" + task.title + "»?")) return;
    loadError = "";
    notice = "";
    try {
      const response = await fetch(
        "/api/v1/agents/" + employee.id + "/tasks/" + task.id + "/",
        {
          method: "DELETE",
          headers: { "X-CSRFToken": csrfToken() }
        }
      );
      if (!response.ok) throw new Error("Не удалось удалить задачу.");
      await loadEmployee(employee.id);
      notice = "Задача удалена.";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка удаления задачи.";
    }
  }

  async function loadPositions(): Promise<void> {
    try {
      const response = await fetch("/api/v1/positions/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) return;
      const payload = (await response.json()) as { positions?: Position[] };
      positions = payload.positions ?? [];
    } catch {
      positions = [];
    }
  }

  function startEdit(): void {
    if (!employee) return;
    isEditing = true;
    profileError = "";
    editName = employee.name;
    editPositionId = employee.position_id ? String(employee.position_id) : NEW_POSITION;
    editRole = employee.role;
    editDuties = employee.duties;
    editInstructions = employee.instructions;
    editDirectorEnabled = employee.director_enabled;
    editDirectorIntervalMinutes = employee.director_interval_minutes;
    editAvatar = null;
    editAvatarPreview = employee.avatar_url;
    removeEditAvatar = false;
  }

  function cancelEdit(): void {
    if (editAvatarPreview.startsWith("blob:")) URL.revokeObjectURL(editAvatarPreview);
    isEditing = false;
    editAvatar = null;
    editAvatarPreview = "";
    removeEditAvatar = false;
    profileError = "";
  }

  function selectEditAvatar(event: Event): void {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0] ?? null;
    profileError = "";

    if (!file) {
      editAvatar = null;
      if (editAvatarPreview.startsWith("blob:")) URL.revokeObjectURL(editAvatarPreview);
      editAvatarPreview = employee?.avatar_url ?? "";
      removeEditAvatar = false;
      return;
    }

    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      profileError = "Выберите изображение PNG, JPEG или WEBP.";
      input.value = "";
      editAvatar = null;
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      profileError = "Размер изображения не должен превышать 2 МБ.";
      input.value = "";
      editAvatar = null;
      return;
    }

    if (editAvatarPreview.startsWith("blob:")) URL.revokeObjectURL(editAvatarPreview);
    editAvatar = file;
    editAvatarPreview = URL.createObjectURL(file);
    removeEditAvatar = false;
  }

  async function saveProfile(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    if (!employee || isSavingProfile) return;
    profileError = "";
    if (!editName.trim() || (editPositionId === NEW_POSITION && !editRole.trim())) {
      profileError = "Укажите имя и должность сотрудника.";
      return;
    }
    isSavingProfile = true;

    try {
      const formData = new FormData();
      formData.set("name", editName.trim());
      formData.set("duties", editDuties);
      formData.set("instructions", editInstructions);
      if (employee.id === "director") {
        formData.set("director_enabled", String(editDirectorEnabled));
        formData.set("director_interval_minutes", String(editDirectorIntervalMinutes));
      }
      if (editPositionId === NEW_POSITION) {
        formData.set("role", editRole.trim());
      } else {
        formData.set("position_id", editPositionId);
      }
      if (editAvatar) formData.set("avatar", editAvatar);
      if (removeEditAvatar && !editAvatar) formData.set("remove_avatar", "true");

      const response = await fetch("/api/v1/agents/" + employee.id + "/", {
        method: "PATCH",
        headers: {
          Accept: "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: formData
      });
      const payload = (await response.json()) as { agent?: Employee; detail?: string };
      if (!response.ok || !payload.agent) {
        throw new Error(payload.detail || "Не удалось сохранить профиль.");
      }
      employee = payload.agent;
      isEditing = false;
      editAvatar = null;
      editAvatarPreview = "";
      removeEditAvatar = false;
      notice = "Профиль сотрудника обновлён.";
    } catch (error) {
      profileError = error instanceof Error ? error.message : "Ошибка сохранения профиля.";
    } finally {
      isSavingProfile = false;
    }
  }

  onMount(() => {
    void loadEmployee(employeeSlug);
    void loadPositions();
  });
</script>

<svelte:head>
  <title>{employee ? employee.name + " — Сотрудники" : "Профиль сотрудника — Agent Forge"}</title>
  <meta name="description" content="Профиль AI-сотрудника и список его задач." />
</svelte:head>

{#if isLoading}
  <div class="panel state-panel">Загружаем профиль сотрудника…</div>
{:else if loadError && !employee}
  <div class="panel state-panel error">
    <p>{loadError}</p>
    <a href="/employees">← К списку сотрудников</a>
  </div>
{:else if employee}
  <section class="page-heading">
    <div>
      <div class="eyebrow">EMPLOYEE PROFILE / COMPANY</div>
      <h1>{employee.name}</h1>
      <p>{employee.role}</p>
    </div>
    <div class="profile-actions">
      <button class="edit-button" type="button" onclick={startEdit} disabled={isEditing}>
        ✎ Редактировать
      </button>
      <button
        class={employee.is_on_vacation ? "vacation-button vacation-active" : "vacation-button"}
        type="button"
        onclick={toggleVacation}
        disabled={isUpdatingVacation}
      >
        {isUpdatingVacation
          ? "Обновляем…"
          : employee.is_on_vacation
            ? "Вернуться из отпуска"
            : "🌴 В отпуск"}
      </button>
      {#if employee.is_hired}
        <button
          class="dismiss-button"
          type="button"
          onclick={dismissEmployee}
          disabled={isDismissing}
        >
          {isDismissing ? "Увольняем…" : "Уволить"}
        </button>
      {/if}
      <a class="back-link" href="/employees">← Все сотрудники</a>
    </div>
  </section>

  {#if loadError}<div class="notice error" role="alert">{loadError}</div>{/if}
  {#if notice}<div class="notice success" role="status">{notice}</div>{/if}

  {#if isEditing}
    <section class="panel edit-panel">
      <div class="section-heading">
        <div>
          <h2>Редактирование профиля</h2>
          <p>Изменения применяются сразу, включая аватар и должность.</p>
        </div>
      </div>
      {#if profileError}<div class="notice error" role="alert">{profileError}</div>{/if}
      <form class="edit-form" onsubmit={saveProfile}>
        <div class="edit-identity">
          {#if editAvatarPreview}
            <img class="employee-avatar" src={editAvatarPreview} alt={"Аватар " + editName} />
          {:else}
            <span class="employee-avatar initials">{employee.initials}</span>
          {/if}
          <div class="edit-avatar-fields">
            <label>
              Аватар
              <input type="file" accept="image/png,image/jpeg,image/webp" onchange={selectEditAvatar} />
            </label>
            <label class="remove-avatar">
              <input type="checkbox" bind:checked={removeEditAvatar} /> Убрать аватар
            </label>
          </div>
        </div>
        <label>
          Имя
          <input bind:value={editName} maxlength="80" required />
        </label>
        <label>
          Должность
          <select bind:value={editPositionId} onchange={() => { if (editPositionId !== NEW_POSITION) editRole = positions.find((p) => String(p.id) === editPositionId)?.name ?? editRole; }}>
            {#each positions as position (position.id)}
              <option value={String(position.id)}>{position.name}</option>
            {/each}
            <option value={NEW_POSITION}>Новая должность…</option>
          </select>
        </label>
        {#if editPositionId === NEW_POSITION}
          <label>
            Название должности
            <input bind:value={editRole} maxlength="100" required />
          </label>
        {/if}
        <label>
          Должностные обязанности
          <textarea bind:value={editDuties} rows="4" maxlength="50000"></textarea>
        </label>
        <label>
          Инструкция (Markdown)
          <textarea bind:value={editInstructions} rows="10" maxlength="50000"></textarea>
        </label>
        {#if employee.id === "director"}
          <section class="director-settings">
            <h3>Автоматическая работа директора</h3>
            <label class="director-toggle">
              <input type="checkbox" bind:checked={editDirectorEnabled} />
              Включить периодическое управление проектами
            </label>
            <label>
              Интервал запуска, минут
              <input
                type="number"
                bind:value={editDirectorIntervalMinutes}
                min="1"
                max="1440"
                step="1"
                required
              />
            </label>
            <small>Директор проверяет проекты с указанным интервалом. Значение от 1 до 1440 минут.</small>
          </section>
        {/if}
        <div class="form-footer">
          <small>Имя, должность, обязанности, инструкция и аватар сохраняются в профиле.</small>
          <div class="edit-actions">
            <button type="button" class="cancel-button" onclick={cancelEdit}>Отмена</button>
            <button type="submit" class="primary-link" disabled={isSavingProfile || !editName.trim()}>
              {isSavingProfile ? "Сохраняем…" : "Сохранить"}
            </button>
          </div>
        </div>
      </form>
    </section>
  {:else}
  <section class="panel employee-overview">
    <div class="employee-identity">
      {#if employee.avatar_url}
        <img class="employee-avatar" src={employee.avatar_url} alt={"Аватар " + employee.name} />
      {:else}
        <span class="employee-avatar initials">{employee.id === "director" ? "👑" : employee.initials}</span>
      {/if}
      <div>
        <span class="eyebrow">СОТРУДНИК AGENT FORGE</span>
        <h2>{employee.name}</h2>
        <p>{employee.role}</p>
      </div>
    </div>
    {#if employee.id === "director"}
      <div class="director-summary">
        <div>
          <span class="section-kicker">АВТОМАТИЧЕСКАЯ РАБОТА</span>
          <strong>{employee.director_enabled ? "Включена" : "Отключена"}</strong>
        </div>
        <div>
          <span class="section-kicker">ИНТЕРВАЛ</span>
          <strong>{employee.director_interval_minutes} мин.</strong>
        </div>
        <div>
          <span class="section-kicker">ПОСЛЕДНИЙ ЗАПУСК</span>
          <strong>{employee.director_last_run_at ? formatDate(employee.director_last_run_at) : "Ещё не запускался"}</strong>
        </div>
      </div>
    {/if}
    <div class="duties-block">
      <span class="section-kicker">ДОЛЖНОСТНЫЕ ОБЯЗАННОСТИ</span>
      <p>{employee.duties || "Должностные обязанности отдельно не указаны."}</p>
    </div>
    <div class="instructions-block">
      <div class="instructions-heading">
        <span class="section-kicker">ИНСТРУКЦИЯ AGENTS.md</span>
        <span class="markdown-label">MARKDOWN</span>
      </div>
      {#if employee.instructions}
        <article class="markdown-preview">{@html renderMarkdown(employee.instructions)}</article>
      {:else}
        <p class="no-instructions">Для этого сотрудника пока не добавлена персональная инструкция.</p>
      {/if}
    </div>
  </section>
  {/if}

  <section class="task-stats" aria-label="Статистика задач сотрудника">
    <article class="panel stat-card"><span>Всего задач</span><strong>{employee.tasks.length}</strong></article>
    <article class="panel stat-card"><span>В плане</span><strong>{pendingCount}</strong></article>
    <article class="panel stat-card"><span>Выполняется</span><strong>{activeCount}</strong></article>
    <article class="panel stat-card"><span>Выполнено</span><strong>{completedCount}</strong></article>
  </section>

  <section class="panel create-task-panel">
    <div class="section-heading">
      <div>
        <h2>Добавить задачу</h2>
        <p>Новая задача появится в личном списке сотрудника со статусом «В плане».</p>
      </div>
    </div>
    <form class="task-form" onsubmit={createTask}>
      <label>
        Название задачи
        <input bind:value={taskTitle} maxlength="160" placeholder="Например, подготовить технический план" required />
      </label>
      <label>
        Описание
        <textarea bind:value={taskDescription} maxlength="5000" rows="3" placeholder="Дополнительные детали и ожидаемый результат"></textarea>
      </label>
      <div class="form-footer">
        <small>Задачи сохраняются в профиле сотрудника.</small>
        <button class="primary-link" type="submit" disabled={isSubmitting || !taskTitle.trim()}>
          {isSubmitting ? "Добавляем…" : "+ Добавить задачу"}
        </button>
      </div>
    </form>
  </section>

  <section class="tasks-section">
    <div class="section-heading">
      <div>
        <h2>Задачи сотрудника</h2>
        <p>Меняйте статус по мере выполнения работы.</p>
      </div>
      <span class="task-total">{employee.tasks.length.toString().padStart(2, "0")}</span>
    </div>

    {#if employee.tasks.length === 0}
      <div class="panel empty-state">
        <span aria-hidden="true">☷</span>
        <h3>Задач пока нет</h3>
        <p>Добавьте первую задачу в форму выше.</p>
      </div>
    {:else}
      <div class="task-list">
        {#each employee.tasks as task (task.id)}
          <article class={"panel task-card " + task.status}>
            <div class="task-marker" aria-hidden="true">
              {task.status === "completed" ? "✓" : task.status === "in_progress" ? "↗" : "○"}
            </div>
            <div class="task-content">
              <div class="task-title-row">
                <h3>{task.title}</h3>
                <span class={"task-status " + task.status}>{task.status_label}</span>
              </div>
              {#if task.description}
                <p>{task.description}</p>
              {/if}
              <small>Добавлена {formatDate(task.created_at)}</small>
            </div>
            <div class="task-actions">
              <label>
                <span class="visually-hidden">Статус задачи {task.title}</span>
                <select
                  value={task.status}
                  onchange={(event) => updateTaskStatus(task, event.currentTarget.value as TaskStatus)}
                >
                  <option value="pending">В плане</option>
                  <option value="in_progress">Выполняется</option>
                  <option value="completed">Выполнена</option>
                </select>
              </label>
              <button type="button" class="delete-task" aria-label={"Удалить задачу " + task.title} onclick={() => deleteTask(task)}>Удалить</button>
            </div>
          </article>
        {/each}
      </div>
    {/if}
  </section>
{/if}

<style>
  .profile-actions { display: flex; align-items: center; gap: 12px; }
  .edit-button { min-height: 37px; padding: 0 13px; border: 1px solid #d9e6d7; border-radius: 9px; color: #4f7457; background: #f4faf2; cursor: pointer; font: inherit; font-size: 10px; font-weight: 700; }
  .edit-button:hover { border-color: #a9c6a8; background: #edf6e9; }
  .edit-button:disabled { cursor: wait; opacity: .6; }
  .edit-panel { padding: 20px; }
  .edit-form { display: grid; gap: 13px; }
  .edit-form label { display: grid; gap: 6px; color: #68786d; font-size: 10px; font-weight: 650; }
  .edit-form select { min-height: 40px; padding: 0 11px; border: 1px solid #e0e7df; border-radius: 8px; background: #fbfcfa; color: #35483b; font: inherit; font-size: 11px; }
  .edit-form input[type="file"] { padding: 8px 11px; }
  .edit-identity { display: flex; align-items: center; gap: 15px; }
  .edit-avatar-fields { display: grid; gap: 8px; }
  .director-settings { display: grid; gap: 12px; padding: 16px; border: 1px solid #dfe9dd; border-radius: 12px; background: #f8fbf7; }
  .director-settings h3 { margin: 0; color: #405747; font: 600 13px "Space Grotesk", sans-serif; }
  .director-settings small { color: #87948a; font-size: 10px; }
  .director-toggle { display: flex !important; align-items: center; gap: 8px; }
  .director-toggle input { width: auto; min-height: 0; }
  .director-summary { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; padding: 16px; border: 1px solid #e3ebe1; border-radius: 12px; background: #f9fbf8; }
  .director-summary > div { display: grid; gap: 6px; }
  .director-summary strong { color: #405747; font-size: 12px; }
  @media (max-width: 560px) { .director-summary { grid-template-columns: 1fr; } }
  .remove-avatar { display: flex !important; align-items: center; gap: 7px; }
  .remove-avatar input { width: auto; min-height: 0; }
  .edit-actions { display: flex; align-items: center; gap: 10px; }
  .cancel-button { min-height: 37px; padding: 0 13px; border: 1px solid #e0e7df; border-radius: 9px; color: #68786d; background: #fff; cursor: pointer; font: inherit; font-size: 10px; font-weight: 700; }
  .cancel-button:hover { border-color: #c3d2c4; }
  .vacation-button { min-height: 37px; padding: 0 13px; border: 1px solid #d9e6d7; border-radius: 9px; color: #4f7457; background: #f4faf2; cursor: pointer; font: inherit; font-size: 10px; font-weight: 700; }
  .vacation-button:hover { border-color: #a9c6a8; background: #edf6e9; }
  .vacation-button.vacation-active { color: #8a6532; border-color: #ead9b8; background: #fff9ed; }
  .vacation-button:disabled { cursor: wait; opacity: .6; }
  .dismiss-button { min-height: 37px; padding: 0 13px; border: 1px solid #e7c7c1; border-radius: 9px; color: #a14d44; background: #fff8f7; cursor: pointer; font: inherit; font-size: 10px; font-weight: 700; }
  .dismiss-button:hover { border-color: #d79d94; background: #fdf0ee; }
  .dismiss-button:disabled { cursor: wait; opacity: .6; }
  .back-link { color: #54705d; font-size: 12px; font-weight: 650; white-space: nowrap; }
  .back-link:hover { color: #244d3b; }
  .state-panel { padding: 30px; color: #87948a; font-size: 11px; text-align: center; }
  .state-panel.error { color: #a45e55; }
  .state-panel p { margin: 0 0 10px; }
  .state-panel a { color: #477456; font-weight: 650; }
  .employee-overview { padding: 21px; }
  .employee-identity { display: flex; align-items: center; gap: 15px; padding-bottom: 19px; border-bottom: 1px solid #edf0ec; }
  .employee-avatar { display: grid; width: 65px; height: 65px; flex: 0 0 auto; place-items: center; overflow: hidden; border-radius: 18px; object-fit: cover; color: #fff; background: #52765a; font: 700 17px "Space Grotesk", sans-serif; }
  .employee-identity h2 { margin: 5px 0; color: #344b3c; font: 600 20px "Space Grotesk", sans-serif; }
  .employee-identity p { margin: 0; color: #87948a; font-size: 11px; }
  .section-kicker { color: #9aa69c; font-size: 9px; font-weight: 750; letter-spacing: 1.2px; }
  .duties-block { padding-top: 17px; }
  .duties-block p { margin: 8px 0 0; color: #697a6e; font-size: 11px; line-height: 1.75; white-space: pre-line; }
  .instructions-block { margin-top: 18px; padding-top: 16px; border-top: 1px solid #edf0ec; }
  .instructions-heading { display: flex; align-items: center; justify-content: space-between; }
  .markdown-label { padding: 5px 8px; border-radius: 20px; color: #52765a; background: #edf5eb; font-size: 8px; font-weight: 750; letter-spacing: 1px; }
  .markdown-preview { margin-top: 10px; padding: 13px 15px; border: 1px solid #e4eae2; border-radius: 9px; color: #627368; background: #fff; font-size: 10px; line-height: 1.7; overflow-wrap: anywhere; }
  .markdown-preview :global(h1), .markdown-preview :global(h2), .markdown-preview :global(h3) { margin: 12px 0 7px; color: #405747; font-weight: 700; }
  .markdown-preview :global(p) { margin: 7px 0; }
  .markdown-preview :global(ul), .markdown-preview :global(ol) { padding-left: 22px; }
  .markdown-preview :global(li) { margin: 4px 0; }
  .markdown-preview :global(pre) { overflow-x: auto; padding: 11px; border-radius: 8px; color: #edf4ee; background: #1d3026; }
  .markdown-preview :global(code) { padding: 2px 5px; border-radius: 4px; background: #edf2ec; font-size: 9px; }
  .markdown-preview :global(pre code) { padding: 0; color: inherit; background: transparent; }
  .markdown-preview :global(blockquote) { margin: 10px 0; padding: 7px 12px; border-left: 3px solid #9ab99d; color: #78887d; background: #f6f9f5; }
  .no-instructions { margin: 9px 0 0; color: #99a39c; font-size: 10px; }
  .task-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 11px; margin: 15px 0 25px; }
  .stat-card { display: grid; gap: 7px; padding: 14px 16px; }
  .stat-card span { color: #87948a; font-size: 10px; }
  .stat-card strong { color: #385440; font: 600 22px "Space Grotesk", sans-serif; }
  .create-task-panel { padding: 20px; }
  .section-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 15px; }
  .section-heading h2 { margin: 0 0 5px; color: #34473b; font: 600 15px "Space Grotesk", sans-serif; }
  .section-heading p { margin: 0; color: #89968d; font-size: 10px; }
  .task-form { display: grid; gap: 13px; }
  .task-form label { display: grid; gap: 6px; color: #68786d; font-size: 10px; font-weight: 650; }
  input, textarea { width: 100%; border: 1px solid #e0e7df; border-radius: 8px; background: #fbfcfa; color: #35483b; font: inherit; font-size: 11px; }
  input { min-height: 40px; padding: 0 11px; }
  textarea { min-height: 75px; padding: 10px 11px; resize: vertical; line-height: 1.5; }
  input:focus, textarea:focus, select:focus { outline: 2px solid #d5e5d4; border-color: #8fb497; }
  .form-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .form-footer small { color: #9aa59d; font-size: 9px; }
  .form-footer button { border: 0; cursor: pointer; }
  .form-footer button:disabled { cursor: not-allowed; opacity: .55; }
  .tasks-section { margin-top: 27px; }
  .task-total { display: grid; width: 33px; height: 29px; place-items: center; border-radius: 8px; color: #52765a; background: #edf5eb; font-size: 10px; font-weight: 750; }
  .task-list { display: grid; gap: 10px; }
  .task-card { display: grid; grid-template-columns: 38px minmax(0, 1fr) auto; align-items: start; gap: 13px; padding: 15px; }
  .task-card.completed { border-color: #dce9dd; background: #fcfefb; }
  .task-marker { display: grid; width: 34px; height: 34px; place-items: center; border-radius: 10px; color: #8c998f; background: #f0f3ef; font-size: 15px; font-weight: 750; }
  .task-card.in_progress .task-marker { color: #33744c; background: #edf7ed; }
  .task-card.completed .task-marker { color: #fff; background: #79a987; }
  .task-content { min-width: 0; }
  .task-title-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .task-title-row h3 { margin: 1px 0 0; color: #405747; font: 600 12px "Space Grotesk", sans-serif; }
  .task-content p { margin: 7px 0; color: #7d8b81; font-size: 10px; line-height: 1.6; white-space: pre-line; }
  .task-content small { display: block; margin-top: 8px; color: #a0aaa2; font-size: 8px; }
  .task-status { flex: 0 0 auto; padding: 5px 8px; border-radius: 20px; color: #8a968d; background: #f0f2ef; font-size: 8px; font-weight: 650; }
  .task-status.in_progress { color: #34734c; background: #edf7ed; }
  .task-status.completed { color: #426e54; background: #eaf4eb; }
  .task-actions { display: grid; justify-items: end; gap: 8px; }
  .task-actions select { min-height: 31px; max-width: 135px; padding: 0 7px; border: 1px solid #e2e9e1; border-radius: 7px; color: #607469; background: #fff; font-size: 9px; }
  .delete-task { padding: 4px 6px; border: 0; color: #a15e55; background: transparent; cursor: pointer; font-size: 8px; }
  .delete-task:hover { text-decoration: underline; }
  .empty-state { padding: 28px; border: 1px solid #e4e9e3; border-radius: 15px; background: #fff; text-align: center; }
  .empty-state > span { display: inline-grid; width: 43px; height: 43px; place-items: center; border-radius: 13px; color: #52765a; background: #edf5eb; font-size: 20px; }
  .empty-state h3 { margin: 10px 0 5px; color: #405747; font: 600 14px "Space Grotesk", sans-serif; }
  .empty-state p { margin: 0; color: #89968d; font-size: 10px; }
  .notice { margin-bottom: 12px; padding: 11px 14px; border-radius: 9px; font-size: 10px; }
  .notice.error { color: #984f47; background: #fbefed; }
  .notice.success { color: #426d4d; background: #edf7ed; }
  .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; }
  @media (max-width: 760px) { .task-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 560px) {
    .task-card { grid-template-columns: 34px minmax(0, 1fr); }
    .task-actions { grid-column: 2; grid-row: 2; display: flex; justify-items: start; justify-content: space-between; width: 100%; }
    .task-title-row { align-items: flex-start; flex-direction: column; }
    .form-footer { align-items: flex-start; flex-direction: column; }
    .form-footer button { width: 100%; }
    .page-heading { align-items: flex-start; flex-direction: column; }
    .profile-actions { width: 100%; justify-content: space-between; flex-wrap: wrap; }
  }
</style>

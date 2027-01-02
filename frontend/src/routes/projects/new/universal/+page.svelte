<script lang="ts">
  import { goto } from "$app/navigation";
  import { onMount } from "svelte";

  type AgentOption = {
    id: string;
    name: string;
    role: string;
    is_hired: boolean;
    is_on_vacation: boolean;
    position_id: number | null;
    api_access_enabled: boolean;
  };
  type CreateProjectResponse = { project?: { id: string }; detail?: string };

  let name = $state("");
  let direction = $state("");
  let description = $state("");
  let goal = $state("");
  let expectedResult = $state("");
  let successCriteria = $state("");
  let initialContext = $state("");
  let constraints = $state("");
  let referenceMaterials = $state("");
  let instructions = $state("");
  let startupMode = $state<"auto" | "manual">("manual");
  let responsibleEmployeeId = $state("");
  let agents = $state<AgentOption[]>([]);
  let selectedTeamMemberIds = $state<string[]>([]);
  let isLoadingAgents = $state(true);
  let agentsLoadError = $state("");
  let error = $state("");
  let isSubmitting = $state(false);

  const hiredAgents = $derived(agents.filter((agent) => agent.is_hired));
  const startupAgents = $derived(
    hiredAgents.filter(
      (agent) => agent.position_id !== null && agent.api_access_enabled && !agent.is_on_vacation
    )
  );

  async function loadAgents(): Promise<void> {
    try {
      const response = await fetch("/api/v1/agents/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) throw new Error("Не удалось загрузить сотрудников (" + response.status + ").");
      const payload = (await response.json()) as { agents?: AgentOption[] };
      agents = payload.agents ?? [];
      agentsLoadError = "";
    } catch (caught) {
      agentsLoadError = caught instanceof Error ? caught.message : "Ошибка загрузки сотрудников.";
    } finally {
      isLoadingAgents = false;
    }
  }

  function toggleAllTeamMembers(): void {
    const allSelected = selectedTeamMemberIds.length === hiredAgents.length;
    selectedTeamMemberIds = allSelected
      ? (startupMode === "auto" && responsibleEmployeeId ? [responsibleEmployeeId] : [])
      : hiredAgents.map((agent) => agent.id);
  }

  function changeResponsibleEmployee(): void {
    if (responsibleEmployeeId && !selectedTeamMemberIds.includes(responsibleEmployeeId)) {
      selectedTeamMemberIds = [...selectedTeamMemberIds, responsibleEmployeeId];
    }
  }

  function csrfToken(): string {
    const value = document.cookie
      .split("; ")
      .find((item) => item.startsWith("csrftoken="))
      ?.split("=")[1];
    return value ? decodeURIComponent(value) : "";
  }

  async function createProject(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    error = "";
    isSubmitting = true;
    try {
      const token = csrfToken();
      if (!token) throw new Error("Не найден CSRF-токен. Обновите страницу и повторите попытку.");

      const response = await fetch("/api/v1/projects/", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": token
        },
        body: JSON.stringify({
          project_type: "universal",
          name,
          direction,
          description,
          goal,
          expected_result: expectedResult,
          success_criteria: successCriteria,
          initial_context: initialContext,
          constraints,
          reference_materials: referenceMaterials,
          instructions,
          startup_mode: startupMode,
          responsible_employee_id: startupMode === "auto" ? responsibleEmployeeId : undefined,
          team_member_ids: startupMode === "auto" && responsibleEmployeeId
            ? [...new Set([...selectedTeamMemberIds, responsibleEmployeeId])]
            : selectedTeamMemberIds
        })
      });
      const payload = (await response.json().catch(() => null)) as CreateProjectResponse | null;
      if (!response.ok) {
        const fallback = response.status === 403
          ? "Запрос отклонён проверкой CSRF. Обновите страницу и повторите попытку."
          : "Не удалось создать проект (" + response.status + ").";
        throw new Error(payload?.detail || fallback);
      }
      if (!payload?.project?.id) throw new Error("Сервер не вернул идентификатор проекта.");
      await goto("/tasks?project_id=" + encodeURIComponent(payload.project.id));
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка создания проекта.";
    } finally {
      isSubmitting = false;
    }
  }

  onMount(() => { void loadAgents(); });
</script>

<svelte:head>
  <title>Универсальный проект — Agent Forge</title>
  <meta name="description" content="Создание универсального проекта в Agent Forge." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / UNIVERSAL PROJECT</div>
    <h1>Универсальный проект</h1>
    <p>Опишите задачу, контекст и ожидаемый результат. GitHub-репозиторий не требуется.</p>
  </div>
  <a class="back-link" href="/projects/new">← Выбрать тип проекта</a>
</section>

{#if error}<div class="form-error" role="alert">{error}</div>{/if}

<section class="panel form-panel">
  <form class="project-form" onsubmit={createProject}>
    <div class="form-heading field-wide">
      <h2>Описание проекта</h2>
      <p>Название, направление и назначение проекта.</p>
    </div>

    <label class="field-wide">
      Название проекта <span>*</span>
      <input bind:value={name} maxlength="160" required autofocus placeholder="Например, Анализ рынка" />
    </label>
    <label>
      Направление / сфера
      <input bind:value={direction} maxlength="120" placeholder="Исследования, бизнес, образование…" />
    </label>
    <label class="field-wide">
      Краткое описание
      <textarea bind:value={description} rows="3" placeholder="Кратко о проекте"></textarea>
    </label>
    <label class="field-wide">
      Цель проекта <span>*</span>
      <textarea bind:value={goal} rows="4" required placeholder="Какую задачу необходимо решить?"></textarea>
    </label>
    <label class="field-wide">
      Ожидаемый результат <span>*</span>
      <textarea bind:value={expectedResult} rows="4" required placeholder="Что должно быть получено в результате работы?"></textarea>
    </label>
    <label class="field-wide">
      Критерии успешного выполнения
      <textarea bind:value={successCriteria} rows="3" placeholder="По каким признакам оценивать результат?"></textarea>
    </label>

    <div class="form-heading field-wide context-heading">
      <h2>Контекст и правила</h2>
      <p>Эта информация будет передаваться сотрудникам как общий контекст проекта.</p>
    </div>
    <label class="field-wide">
      Исходная информация
      <textarea bind:value={initialContext} rows="4" placeholder="Что команде нужно знать перед началом работы?"></textarea>
    </label>
    <label class="field-wide">
      Ограничения
      <textarea bind:value={constraints} rows="3" placeholder="Бюджет, сроки, запрещённые действия, обязательные условия…"></textarea>
    </label>
    <label class="field-wide">
      Материалы и ссылки
      <textarea bind:value={referenceMaterials} rows="3" placeholder="Документы, сайты, API, источники данных…"></textarea>
    </label>
    <label class="field-wide">
      Дополнительные инструкции
      <textarea bind:value={instructions} rows="4" placeholder="Правила взаимодействия и особые требования к работе команды…"></textarea>
    </label>

    <fieldset class="launch-mode field-wide">
      <legend>Способ запуска</legend>
      <div class="mode-options">
        <label class:selected={startupMode === "auto"}>
          <input type="radio" name="startup-mode" value="auto" bind:group={startupMode} />
          <span>
            <strong>Автозапуск</strong>
            <small>Агент самостоятельно организует дальнейшую работу.</small>
          </span>
        </label>
        <label class:selected={startupMode === "manual"}>
          <input type="radio" name="startup-mode" value="manual" bind:group={startupMode} />
          <span>
            <strong>Ручной</strong>
            <small>Первую задачу вы создадите самостоятельно.</small>
          </span>
        </label>
      </div>
      {#if startupMode === "auto"}
        <label class="responsible-field">
          Ответственный за начало работы <span>*</span>
          <select bind:value={responsibleEmployeeId} required onchange={changeResponsibleEmployee}>
            <option value="">Выберите сотрудника</option>
            {#each startupAgents as agent (agent.id)}
              <option value={agent.id}>{agent.name} — {agent.role}</option>
            {/each}
          </select>
          <small>Доступны сотрудники с назначенной должностью и включённым API-доступом. Выбранный сотрудник автоматически добавляется в команду проекта.</small>
        </label>
        {#if startupAgents.length === 0}
          <small class="team-error">Нет подходящих сотрудников. Назначьте сотруднику должность, включите API-доступ и убедитесь, что он не в отпуске.</small>
        {/if}
      {/if}
    </fieldset>

    <fieldset class="team-selection field-wide">
      <legend>Команда проекта</legend>
      <p>Выберите сотрудников, которым можно будет назначать задачи проекта. Ответственный при автозапуске добавляется автоматически; добавьте коллег, которым он сможет делегировать работу.</p>
      {#if isLoadingAgents}
        <small>Загружаем сотрудников…</small>
      {:else if agentsLoadError}
        <small class="team-error">{agentsLoadError}</small>
      {:else if hiredAgents.length === 0}
        <small>Нанятых сотрудников пока нет. Их можно добавить в разделе «Сотрудники».</small>
      {:else}
        <button type="button" class="team-toggle" onclick={toggleAllTeamMembers}>
          {selectedTeamMemberIds.length === hiredAgents.length ? "Снять выделение" : "Выбрать всех"}
        </button>
        <div class="team-grid">
          {#each hiredAgents as agent (agent.id)}
            <label class="team-option">
              <input
                type="checkbox"
                checked={selectedTeamMemberIds.includes(agent.id)}
                onchange={(event) => {
                  const checked = (event.currentTarget as HTMLInputElement).checked;
                  if (!checked && startupMode === "auto" && agent.id === responsibleEmployeeId) {
                    return;
                  }
                  selectedTeamMemberIds = checked
                    ? [...selectedTeamMemberIds, agent.id]
                    : selectedTeamMemberIds.filter((id) => id !== agent.id);
                }}
              />
              <span><strong>{agent.name}</strong><small>{agent.role}</small></span>
            </label>
          {/each}
        </div>
        <small>Выбрано: {selectedTeamMemberIds.length} из {hiredAgents.length}</small>
      {/if}
    </fieldset>

    <div class="workflow-note field-wide">
      <span class="note-icon">◎</span>
      <div>
        <strong>{startupMode === "auto" ? "Автономный запуск проекта" : "Ручной запуск проекта"}</strong>
        <p>
          {startupMode === "auto"
            ? "После создания выбранный сотрудник получит задачу со всеми параметрами проекта, самостоятельно определит дальнейшие действия и сможет создавать задачи другим сотрудникам."
            : "Проект будет сохранён без запуска агента. После создания откроется раздел задач этого проекта, где вы сможете вручную назначить первое поручение."}
        </p>
      </div>
    </div>
    <div class="form-actions field-wide">
      <a class="cancel-link" href="/projects">Отмена</a>
      <button
        class="primary-link"
        type="submit"
        disabled={isSubmitting || isLoadingAgents || Boolean(agentsLoadError) || (startupMode === "auto" && (!responsibleEmployeeId || startupAgents.length === 0))}
      >
        {isSubmitting ? "Создаём…" : startupMode === "auto" ? "Создать и запустить →" : "Создать проект →"}
      </button>
    </div>
  </form>
</section>

<style>
  .back-link { color: #54705d; font-size: 12px; font-weight: 650; white-space: nowrap; }
  .back-link:hover, .cancel-link:hover { color: #244d3b; }
  .form-panel { padding: 24px; }
  .form-heading { margin-bottom: 2px; }
  .form-heading h2 { margin: 0 0 5px; color: #34473b; font: 600 16px "Space Grotesk", sans-serif; }
  .form-heading p { margin: 0; color: #97a198; font-size: 10px; line-height: 1.5; }
  .context-heading { padding-top: 8px; border-top: 1px solid #edf0ec; }
  .project-form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 17px; }
  label { display: grid; align-content: start; gap: 7px; color: #68786d; font-size: 11px; font-weight: 650; }
  label > span { display: inline; color: #a45e55; }
  input, textarea { width: 100%; min-height: 42px; padding: 10px 12px; border: 1px solid #e0e7df; border-radius: 8px; color: #35483b; background: #fbfcfa; font: inherit; font-weight: 400; outline: none; }
  textarea { min-height: 88px; resize: vertical; line-height: 1.6; }
  input:focus, textarea:focus { border-color: #83a88a; box-shadow: 0 0 0 3px #83a88a20; }
  label small { color: #9aa59d; font-size: 9px; font-weight: 400; }
  .field-wide { grid-column: 1 / -1; }
  .launch-mode { min-width: 0; border: 1px solid #e0e7df; border-radius: 9px; padding: 14px; }
  .launch-mode legend { padding: 0 6px; color: #68786d; font-size: 11px; font-weight: 700; }
  .mode-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
  .mode-options label { display: flex; align-items: flex-start; gap: 9px; padding: 11px; border: 1px solid #edf1ec; border-radius: 8px; background: #fbfcfa; cursor: pointer; }
  .mode-options label.selected { border-color: #b8d0ba; background: #f3f8f1; }
  .mode-options input { width: auto; min-height: auto; margin-top: 2px; accent-color: #477456; }
  .mode-options span { display: grid; gap: 4px; }
  .mode-options strong { color: #44564a; font-size: 10px; }
  .mode-options small { color: #97a198; font-size: 9px; font-weight: 400; line-height: 1.5; }
  .responsible-field { margin-top: 14px; }
  .responsible-field select { width: 100%; min-height: 39px; padding: 9px 11px; border: 1px solid #e0e8df; border-radius: 8px; color: #405747; background: #fff; font: inherit; font-size: 11px; font-weight: 400; }
  .launch-mode > small { display: block; margin-top: 8px; color: #9a7040; font-size: 9px; }
  .team-selection { min-width: 0; border: 1px solid #e0e7df; border-radius: 9px; padding: 14px; }
  .team-selection legend { padding: 0 6px; color: #68786d; font-size: 11px; font-weight: 700; }
  .team-selection > p { margin: 0 0 12px; color: #97a198; font-size: 10px; line-height: 1.5; }
  .team-selection > small { color: #97a198; font-size: 9px; }
  .team-selection .team-error { color: #a45e55; }
  .team-toggle { margin-bottom: 10px; padding: 5px 8px; border: 1px solid #dfe7df; border-radius: 6px; color: #54705d; background: #fff; cursor: pointer; font-size: 9px; }
  .team-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; margin-bottom: 10px; }
  .team-option { display: flex; align-items: center; gap: 8px; min-width: 0; padding: 8px; border: 1px solid #edf1ec; border-radius: 7px; background: #fbfcfa; }
  .team-option input { width: auto; min-height: auto; flex: 0 0 auto; accent-color: #477456; }
  .team-option span { display: grid; min-width: 0; gap: 3px; }
  .team-option strong { overflow: hidden; color: #44564a; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
  .team-option small { overflow: hidden; color: #9aa49c; font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }
  .workflow-note { display: flex; align-items: flex-start; gap: 12px; padding: 14px; border: 1px solid #e1ecdf; border-radius: 9px; background: #f6faf4; }
  .note-icon { display: grid; width: 25px; height: 25px; flex: 0 0 25px; place-items: center; border-radius: 50%; color: #477456; background: #e4f0e1; font-size: 13px; font-weight: 700; }
  .workflow-note strong { color: #49644f; font-size: 11px; }
  .workflow-note p { margin: 5px 0 0; color: #849087; font-size: 10px; line-height: 1.5; }
  .form-actions { display: flex; align-items: center; justify-content: flex-end; gap: 16px; padding-top: 3px; }
  .cancel-link { color: #718176; font-size: 11px; font-weight: 600; }
  .form-actions button { border: 0; cursor: pointer; }
  .form-actions button:disabled { cursor: wait; opacity: .65; }
  .form-error { margin-bottom: 14px; padding: 11px 14px; border-radius: 9px; color: #984f47; background: #fbefed; font-size: 11px; }
  @media (max-width: 640px) {
    .form-panel { padding: 18px; }
    .project-form { grid-template-columns: 1fr; }
    .field-wide { grid-column: auto; }
    .team-grid, .mode-options { grid-template-columns: 1fr; }
    .form-actions { justify-content: space-between; }
  }
</style>

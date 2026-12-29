<script lang="ts">
  import { onMount } from "svelte";
  import { page } from "$app/state";

  type Project = {
    id: string;
    name: string;
    description: string;
    repository_url: string;
    default_branch: string;
    status_label: string;
  };

  type WorkflowTask = {
    id: string;
    agent: { id: string; name: string; role: string } | null;
    title: string;
    description: string;
    base_branch: string;
    status: string;
    status_label: string;
    result: string;
    dependencies: { id: string; title: string }[];
  };

  type AgentOption = {
    id: string;
    name: string;
    role: string;
    is_hired: boolean;
  };

  let project = $state<Project | null>(null);
  let isLoading = $state(true);
  let loadError = $state("");
  let workflowTasks = $state<WorkflowTask[]>([]);
  let agents = $state<AgentOption[]>([]);
  let newTitle = $state("");
  let newDescription = $state("");
  let newAgentId = $state("");
  let newBaseBranch = $state("");
  let newDependencyIds = $state<string[]>([]);
  let createError = $state("");
  let isCreating = $state(false);

  const projectId = $derived(page.params.projectId ?? "");
  const hiredAgents = $derived(agents.filter((agent) => agent.is_hired));

  async function loadProject(id: string): Promise<void> {
    try {
      const response = await fetch("/api/v1/projects/" + id + "/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) {
        throw new Error(response.status === 404 ? "Проект не найден." : "Не удалось загрузить проект (" + response.status + ").");
      }
      const payload = (await response.json()) as { project: Project };
      project = payload.project;
      newBaseBranch = payload.project.default_branch || "main";
      loadError = "";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки проекта.";
    } finally {
      isLoading = false;
    }
  }

  async function loadWorkflowTasks(id: string): Promise<void> {
    try {
      const response = await fetch("/api/v1/projects/" + id + "/workflow-tasks/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) {
        return;
      }
      const payload = (await response.json()) as { tasks: WorkflowTask[] };
      workflowTasks = payload.tasks ?? [];
    } catch {
      /* Keep the current list when a refresh fails. */
    }
  }

  async function loadAgents(): Promise<void> {
    try {
      const response = await fetch("/api/v1/agents/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) {
        return;
      }
      const payload = (await response.json()) as { agents?: AgentOption[] };
      agents = payload.agents ?? [];
    } catch {
      /* Agent select stays empty when the list cannot be loaded. */
    }
  }

  async function createWorkflowTask(): Promise<void> {
    createError = "";
    if (!newTitle.trim() || !newAgentId) {
      createError = "Укажите название задачи и сотрудника.";
      return;
    }
    isCreating = true;
    try {
      const response = await fetch("/api/v1/projects/" + projectId + "/workflow-tasks/", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          title: newTitle.trim(),
          description: newDescription.trim(),
          agent_id: newAgentId,
          base_branch: newBaseBranch.trim() || "main",
          dependencies: newDependencyIds
        })
      });
      const payload = (await response.json().catch(() => ({}))) as { detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail || "Не удалось создать задачу (" + response.status + ").");
      }
      newTitle = "";
      newDescription = "";
      newDependencyIds = [];
      await loadWorkflowTasks(projectId);
    } catch (error) {
      createError = error instanceof Error ? error.message : "Не удалось создать задачу.";
    } finally {
      isCreating = false;
    }
  }

  onMount(() => {
    void loadProject(projectId);
    void loadWorkflowTasks(projectId);
    void loadAgents();
    const refresh = window.setInterval(() => {
      void loadWorkflowTasks(projectId);
    }, 15000);
    return () => window.clearInterval(refresh);
  });
</script>

<svelte:head>
  <title>{project ? project.name + " — Проекты" : "Проект — Agent Forge"}</title>
  <meta name="description" content="Состояние проекта в Agent Forge." />
</svelte:head>

{#if isLoading}
  <div class="panel state-panel">Загружаем проект…</div>
{:else if loadError}
  <div class="panel state-panel error">
    <p>{loadError}</p>
    <a href="/projects">← К списку проектов</a>
  </div>
{:else if project}
  <section class="page-heading">
    <div>
      <div class="eyebrow">PROJECT MANAGER / PROJECT OVERVIEW</div>
      <h1>{project.name}</h1>
      <p>{project.description || "Описание проекта не добавлено."}</p>
    </div>
    <a class="back-link" href="/projects">← Все проекты</a>
  </section>

  <section class="panel project-overview">
    <div class="overview-main">
      <div>
        <span class="label">СТАТУС ПРОЕКТА</span>
        <strong class="project-status">{project.status_label}</strong>
      </div>
      {#if project.repository_url}
        <div>
          <span class="label">GITHUB REPOSITORY</span>
          {#if project.repository_url.startsWith("https://")}
            <a class="repository" href={project.repository_url} target="_blank" rel="noreferrer">{project.repository_url}</a>
          {:else}
            <span class="repository">{project.repository_url}</span>
          {/if}
        </div>
      {/if}
      <div>
        <span class="label">ОСНОВНАЯ ВЕТКА</span>
        <strong class="branch">{project.default_branch}</strong>
      </div>
    </div>
  </section>

  <section class="panel tasks-panel">
    <div class="tasks-heading">
      <h2>Workflow-задачи</h2>
      <p>Задачи запускаются автоматически, когда все зависимости выполнены.</p>
    </div>
    {#if workflowTasks.length === 0}
      <p class="empty">Задач пока нет. Создайте первую ниже.</p>
    {:else}
      <ul class="task-list">
        {#each workflowTasks as task (task.id)}
          <li>
            <div class="task-main">
              <strong>{task.title}</strong>
              <span class="task-status">{task.status_label}</span>
            </div>
            <div class="task-meta">
              <span>Исполнитель: {task.agent ? task.agent.name : "не назначен"}</span>
              <span>Ветка-основа: {task.base_branch}</span>
              {#if task.dependencies.length}
                <span>Зависимости: {task.dependencies.map((dependency) => dependency.title).join(", ")}</span>
              {/if}
            </div>
            {#if task.result}
              <p class="task-result">{task.result.slice(0, 240)}</p>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}

    <form class="task-form" onsubmit={(event) => { event.preventDefault(); void createWorkflowTask(); }}>
      <div class="form-row">
        <label>
          Название
          <input bind:value={newTitle} maxlength="160" required />
        </label>
        <label>
          Сотрудник
          <select bind:value={newAgentId} required>
            <option value="" disabled>Выберите сотрудника</option>
            {#each hiredAgents as agent (agent.id)}
              <option value={agent.id}>{agent.name} — {agent.role}</option>
            {/each}
          </select>
        </label>
        <label>
          Ветка-основа
          <input bind:value={newBaseBranch} maxlength="255" />
        </label>
      </div>
      <label class="form-wide">
        Описание
        <textarea bind:value={newDescription} rows="3" maxlength="5000"></textarea>
      </label>
      {#if workflowTasks.length}
        <fieldset class="form-wide dependencies">
          <legend>Зависимости</legend>
          {#each workflowTasks as dependency (dependency.id)}
            <label class="dependency">
              <input
                type="checkbox"
                checked={newDependencyIds.includes(dependency.id)}
                onchange={(event) => {
                  const checked = (event.currentTarget as HTMLInputElement).checked;
                  newDependencyIds = checked
                    ? [...newDependencyIds, dependency.id]
                    : newDependencyIds.filter((id) => id !== dependency.id);
                }}
              />
              {dependency.title}
            </label>
          {/each}
        </fieldset>
      {/if}
      {#if createError}
        <p class="form-error">{createError}</p>
      {/if}
      <button type="submit" disabled={isCreating}>
        {isCreating ? "Создаём…" : "Создать задачу"}
      </button>
    </form>
  </section>
{/if}

<style>
  .back-link { color: #54705d; font-size: 12px; font-weight: 650; white-space: nowrap; }
  .back-link:hover { color: #244d3b; }
  .project-overview { padding: 20px; }
  .overview-main { display: grid; grid-template-columns: 1fr 2fr 1fr; gap: 22px; align-items: center; }
  .overview-main > div { display: grid; min-width: 0; gap: 7px; }
  .label { color: #9aa59d; font-size: 8px; font-weight: 750; letter-spacing: 1.2px; }
  .project-status, .branch { color: #435b49; font-size: 12px; font-weight: 650; }
  .repository { overflow: hidden; color: #587a62; font: 10px monospace; text-overflow: ellipsis; white-space: nowrap; }
  .state-panel { padding: 28px; color: #87948a; text-align: center; font-size: 12px; }
  .state-panel.error { color: #a45e55; }
  .state-panel p { margin: 0 0 10px; }
  .state-panel a { color: #477456; font-weight: 650; }
  .tasks-panel { margin-top: 20px; padding: 20px; }
  .tasks-heading h2 { margin: 0; font-size: 15px; }
  .tasks-heading p { margin: 6px 0 0; color: #87948a; font-size: 12px; }
  .empty { color: #87948a; font-size: 12px; }
  .task-list { display: grid; gap: 12px; margin: 16px 0 0; padding: 0; list-style: none; }
  .task-list li { border: 1px solid #dde5dd; border-radius: 10px; padding: 12px 14px; }
  .task-main { display: flex; align-items: center; gap: 12px; justify-content: space-between; }
  .task-main strong { font-size: 13px; }
  .task-status { color: #54705d; font-size: 11px; font-weight: 650; }
  .task-meta { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 6px; color: #87948a; font-size: 11px; }
  .task-result { margin: 8px 0 0; color: #435b49; font-size: 12px; white-space: pre-wrap; }
  .task-form { display: grid; gap: 12px; margin-top: 20px; border-top: 1px solid #dde5dd; padding-top: 16px; }
  .form-row { display: grid; grid-template-columns: 2fr 1fr 1fr; gap: 12px; }
  .form-wide { display: grid; gap: 6px; }
  .task-form label { display: grid; gap: 6px; color: #87948a; font-size: 11px; font-weight: 650; }
  .task-form input, .task-form select, .task-form textarea { border: 1px solid #ccd6cc; border-radius: 8px; padding: 8px 10px; font: inherit; }
  .dependencies { border: 1px solid #dde5dd; border-radius: 8px; padding: 10px 12px; }
  .dependencies legend { padding: 0 6px; color: #87948a; font-size: 11px; font-weight: 650; }
  .dependency { display: inline-flex !important; align-items: center; gap: 6px; margin-right: 14px; color: #435b49; font-weight: 500 !important; }
  .form-error { margin: 0; color: #a45e55; font-size: 12px; }
  .task-form button { justify-self: start; border: 1px solid #244d3b; border-radius: 8px; background: #244d3b; color: #fff; padding: 8px 14px; font-weight: 650; }
  .task-form button:disabled { opacity: 0.6; }
  @media (max-width: 700px) {
    .form-row { grid-template-columns: 1fr; }
  }
  @media (max-width: 700px) {
    .overview-main { grid-template-columns: 1fr 1fr; }
  }
</style>

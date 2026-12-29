<script lang="ts">
  import { goto } from "$app/navigation";
  import { onMount } from "svelte";

  type CreateProjectResponse = {
    project?: { id: string };
    detail?: string;
  };
  type AgentOption = { id: string; name: string; role: string; is_hired: boolean };

  let name = $state("");
  let description = $state("");
  let repositoryUrl = $state("");
  let defaultBranch = $state("main");
  let sshPrivateKey = $state("");
  let githubToken = $state("");
  let agents = $state<AgentOption[]>([]);
  let selectedTeamMemberIds = $state<string[]>([]);
  let isLoadingAgents = $state(true);
  let agentsLoadError = $state("");
  let error = $state("");
  let isSubmitting = $state(false);

  const hiredAgents = $derived(agents.filter((agent) => agent.is_hired));

  async function loadAgents(): Promise<void> {
    try {
      const response = await fetch("/api/v1/agents/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) {
        throw new Error("Не удалось загрузить сотрудников (" + response.status + ").");
      }
      const payload = (await response.json()) as { agents?: AgentOption[] };
      agents = payload.agents ?? [];
      selectedTeamMemberIds = agents.filter((agent) => agent.is_hired).map((agent) => agent.id);
      agentsLoadError = "";
    } catch (caught) {
      agentsLoadError = caught instanceof Error ? caught.message : "Ошибка загрузки сотрудников.";
    } finally {
      isLoadingAgents = false;
    }
  }

  function toggleAllTeamMembers(): void {
    selectedTeamMemberIds = selectedTeamMemberIds.length === hiredAgents.length
      ? []
      : hiredAgents.map((agent) => agent.id);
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
      if (!token) {
        throw new Error("Не найден CSRF-токен. Обновите страницу и повторите попытку.");
      }

      const response = await fetch("/api/v1/projects/", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": token
        },
        body: JSON.stringify({
          name,
          description,
          repository_url: repositoryUrl,
          default_branch: defaultBranch,
          github_ssh_private_key: sshPrivateKey,
          github_token: githubToken,
          team_member_ids: selectedTeamMemberIds
        })
      });
      const payload = (await response.json().catch(() => null)) as CreateProjectResponse | null;

      if (!response.ok) {
        const fallback = response.status === 403
          ? "Запрос отклонён проверкой CSRF. Проверьте CSRF_TRUSTED_ORIGINS и обновите страницу."
          : "Не удалось создать проект (" + response.status + ").";
        throw new Error(payload?.detail || fallback);
      }

      if (!payload?.project?.id) {
        throw new Error("Сервер не вернул идентификатор созданного проекта.");
      }
      await goto("/projects/" + payload.project.id);
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка создания проекта.";
    } finally {
      isSubmitting = false;
    }
  }
  onMount(() => {
    void loadAgents();
  });
</script>

<svelte:head>
  <title>Новый проект — Agent Forge</title>
  <meta name="description" content="Создание проекта под управлением Project Manager Agent Forge." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / PROJECT MANAGEMENT</div>
    <h1>Новый проект</h1>
    <p>Укажите основные сведения о проекте. Его работа будет организована по восьми стандартным этапам.</p>
  </div>
  <a class="back-link" href="/projects">← Все проекты</a>
</section>

{#if error}
  <div class="form-error" role="alert">{error}</div>
{/if}

<section class="panel form-panel">
  <div class="form-heading">
    <h2>Основная информация</h2>
    <p>Поля со звёздочкой обязательны для заполнения.</p>
  </div>

  <form class="project-form" onsubmit={createProject}>
    <label class="field-wide">
      Название проекта <span>*</span>
      <input
        bind:value={name}
        name="name"
        maxlength="160"
        placeholder="Например, Agent Forge"
        required
        autofocus
      />
    </label>

    <label class="field-wide">
      Описание и цели
      <textarea
        bind:value={description}
        name="description"
        rows="5"
        placeholder="Что необходимо разработать? Какой результат ожидается?"
      ></textarea>
    </label>

    <label class="field-wide">
      GitHub Repository
      <input
        bind:value={repositoryUrl}
        name="repository_url"
        maxlength="500"
        placeholder="https://github.com/owner/repository или git@github.com:owner/repository.git"
      />
      <small>Необязательно. Если оставить пустым, Project Manager создаст приватный репозиторий с README.md.</small>
    </label>

    <label>
      Основная ветка
      <input bind:value={defaultBranch} name="default_branch" maxlength="255" placeholder="main" />
    </label>

    <label class="field-wide">
      SSH-ключ для GitHub (приватный)
      <textarea
        bind:value={sshPrivateKey}
        name="github_ssh_private_key"
        rows="5"
        autocomplete="off"
        placeholder="-----BEGIN OPENSSH PRIVATE KEY-----&#10;...&#10;-----END OPENSSH PRIVATE KEY-----"
      ></textarea>
      <small>Необязательно. Ключ хранится только для этого проекта и не возвращается в интерфейсе.</small>
    </label>

    <label>
      GitHub-токен
      <input
        bind:value={githubToken}
        name="github_token"
        type="password"
        maxlength="255"
        autocomplete="off"
        placeholder="ghp_…"
      />
      <small>Для gh CLI и создания PR. Хранится только для этого проекта.</small>
    </label>

    <fieldset class="team-selection field-wide">
      <legend>Команда проекта</legend>
      <p>Выберите сотрудников, которые будут работать над этим проектом. Одного сотрудника можно включать в команды разных проектов.</p>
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
      <span class="note-icon">✓</span>
      <div>
        <strong>Проект будет передан в workflow</strong>
        <p>Для запуска этапов в команду нужно включить сотрудников с соответствующими должностями. Если нужной должности нет, workflow будет ожидать назначения сотрудника.</p>
      </div>
    </div>

    <div class="form-actions field-wide">
      <a class="cancel-link" href="/projects">Отмена</a>
      <button class="primary-link" type="submit" disabled={isSubmitting || isLoadingAgents || Boolean(agentsLoadError)}>
        {isSubmitting ? "Создаём…" : "Создать проект →"}
      </button>
    </div>
  </form>
</section>

<style>
  .back-link { color: #54705d; font-size: 12px; font-weight: 650; white-space: nowrap; }
  .back-link:hover, .cancel-link:hover { color: #244d3b; }
  .form-panel { padding: 24px; }
  .form-heading { margin-bottom: 20px; }
  .form-heading h2 { margin: 0 0 5px; color: #34473b; font: 600 16px "Space Grotesk", sans-serif; }
  .form-heading p { margin: 0; color: #97a198; font-size: 10px; }
  .project-form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 17px; }
  label { display: grid; align-content: start; gap: 7px; color: #68786d; font-size: 11px; font-weight: 650; }
  label > span { display: inline; color: #a45e55; }
  input, textarea {
    width: 100%;
    min-height: 42px;
    padding: 10px 12px;
    border: 1px solid #e0e7df;
    border-radius: 8px;
    color: #35483b;
    background: #fbfcfa;
    font: inherit;
    font-weight: 400;
    outline: none;
  }
  textarea { min-height: 116px; resize: vertical; line-height: 1.6; }
  input:focus, textarea:focus { border-color: #83a88a; box-shadow: 0 0 0 3px #83a88a20; }
  label small { color: #9aa59d; font-size: 9px; font-weight: 400; }
  .field-wide { grid-column: 1 / -1; }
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
    .team-grid { grid-template-columns: 1fr; }
    .form-actions { justify-content: space-between; }
  }
</style>

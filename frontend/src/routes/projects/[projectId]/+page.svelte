<script lang="ts">
  import { onMount } from "svelte";
  import { page } from "$app/state";

  type Stage = {
    id: string;
    number: number;
    title: string;
    description: string;
    status: string;
    status_label: string;
    responsible_agent: { name: string; role: string; slug: string } | null;
    last_message: string;
    started_at: string | null;
    finished_at: string | null;
  };

  type Project = {
    id: string;
    name: string;
    description: string;
    repository_url: string;
    default_branch: string;
    status_label: string;
    stages_total: number;
    stages_completed: number;
    stages: Stage[];
  };

  let project = $state<Project | null>(null);
  let isLoading = $state(true);
  let loadError = $state("");

  const projectId = $derived(page.params.projectId ?? "");
  const progress = $derived(
    project && project.stages_total
      ? Math.round(project.stages_completed / project.stages_total * 100)
      : 0
  );

  function formatDate(value: string | null): string {
    return value
      ? new Date(value).toLocaleString("ru-RU", {
          day: "2-digit",
          month: "short",
          hour: "2-digit",
          minute: "2-digit"
        })
      : "";
  }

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
      loadError = "";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки проекта.";
    } finally {
      isLoading = false;
    }
  }

  onMount(() => {
    void loadProject(projectId);
  });
</script>

<svelte:head>
  <title>{project ? project.name + " — Проекты" : "Проект — Agent Forge"}</title>
  <meta name="description" content="Этапы и состояние проекта в Agent Forge." />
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
    <div class="progress-block">
      <div class="progress-copy"><span>Общий прогресс</span><strong>{project.stages_completed} из {project.stages_total} · {progress}%</strong></div>
      <div class="progress-track"><span style={"width: " + progress + "%"}></span></div>
    </div>
  </section>

  <section class="stages-section">
    <div class="section-heading">
      <div>
        <h2>Этапы проекта</h2>
        <p>Последовательность управления и выполнения проекта.</p>
      </div>
      <span class="count">08 ЭТАПОВ</span>
    </div>

    <div class="stage-list">
      {#each project.stages as stage (stage.id)}
        <article class={"panel stage-card " + stage.status}>
          <div class="stage-number">{stage.number.toString().padStart(2, "0")}</div>
          <div class="stage-content">
            <div class="stage-title-row">
              <h3>{stage.title}</h3>
              <span class={"stage-status " + stage.status}>{stage.status_label}</span>
            </div>
            <p>{stage.description}</p>
            {#if stage.responsible_agent}
              <div class="responsible"><span>Ответственный:</span> <strong>{stage.responsible_agent.name}</strong> <small>{stage.responsible_agent.role}</small></div>
            {/if}
            {#if stage.last_message}
              <div class="stage-message">{stage.last_message}</div>
            {/if}
            {#if stage.started_at || stage.finished_at}
              <div class="stage-dates">
                {#if stage.started_at}<span>Начат: {formatDate(stage.started_at)}</span>{/if}
                {#if stage.finished_at}<span>Завершён: {formatDate(stage.finished_at)}</span>{/if}
              </div>
            {/if}
          </div>
        </article>
      {/each}
    </div>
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
  .progress-block { margin-top: 22px; padding-top: 16px; border-top: 1px solid #edf0ec; }
  .progress-copy { display: flex; justify-content: space-between; color: #89968d; font-size: 10px; }
  .progress-copy strong { color: #52765a; }
  .progress-track { height: 7px; overflow: hidden; margin-top: 9px; border-radius: 10px; background: #edf1ec; }
  .progress-track span { display: block; height: 100%; border-radius: inherit; background: #79a987; }
  .stages-section { margin-top: 27px; }
  .section-heading { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
  .section-heading h2 { margin: 0 0 5px; font: 600 16px "Space Grotesk", sans-serif; }
  .section-heading p { margin: 0; color: #89968d; font-size: 11px; }
  .count { color: #52765a; font-size: 9px; font-weight: 750; letter-spacing: 1px; }
  .stage-list { display: grid; gap: 10px; }
  .stage-card { display: grid; grid-template-columns: 48px minmax(0, 1fr); gap: 15px; padding: 17px; }
  .stage-card.in_progress { border-color: #c5ddc8; background: #fbfdfb; }
  .stage-card.completed { border-color: #dce9dd; }
  .stage-card.blocked { border-color: #ead9d2; background: #fffdfc; }
  .stage-number { display: grid; width: 43px; height: 43px; place-items: center; border-radius: 12px; color: #52765a; background: #edf5eb; font: 700 13px "Space Grotesk", sans-serif; }
  .stage-card.in_progress .stage-number { color: #fff; background: #5c946b; }
  .stage-card.completed .stage-number { color: #fff; background: #789e80; }
  .stage-card.blocked .stage-number { color: #9a5e53; background: #f8ebe7; }
  .stage-title-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .stage-title-row h3 { margin: 1px 0 0; color: #3f5546; font: 600 13px "Space Grotesk", sans-serif; }
  .stage-status { padding: 5px 8px; border-radius: 20px; color: #87938b; background: #f0f2ef; font-size: 8px; font-weight: 650; white-space: nowrap; }
  .stage-status.in_progress { color: #34734c; background: #edf7ed; }
  .stage-status.completed { color: #426e54; background: #eaf4eb; }
  .stage-status.blocked { color: #9a5e53; background: #fbefed; }
  .stage-content > p { margin: 7px 0 0; color: #87948a; font-size: 10px; line-height: 1.6; }
  .responsible { margin-top: 10px; color: #87948a; font-size: 9px; }
  .responsible strong { margin-left: 4px; color: #536e5a; }
  .responsible small { margin-left: 5px; color: #a0aaa2; }
  .stage-message { margin-top: 9px; padding: 8px 10px; border-radius: 7px; color: #728276; background: #f6f8f5; font-size: 9px; }
  .stage-dates { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 8px; color: #a0aaa2; font-size: 8px; }
  .state-panel { padding: 28px; color: #87948a; text-align: center; font-size: 12px; }
  .state-panel.error { color: #a45e55; }
  .state-panel p { margin: 0 0 10px; }
  .state-panel a { color: #477456; font-weight: 650; }
  @media (max-width: 700px) {
    .overview-main { grid-template-columns: 1fr 1fr; }
    .stage-card { grid-template-columns: 37px minmax(0, 1fr); gap: 10px; padding: 13px; }
    .stage-number { width: 36px; height: 36px; }
    .stage-title-row { align-items: flex-start; flex-direction: column; }
  }
</style>

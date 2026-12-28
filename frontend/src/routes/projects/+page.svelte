<script lang="ts">
  import { onMount } from "svelte";

  type Project = {
    id: string;
    name: string;
    description: string;
    repository_url: string;
    default_branch: string;
    status: string;
    status_label: string;
    stages_total: number;
    stages_completed: number;
    updated_at: string;
  };

  let projects = $state<Project[]>([]);
  let isLoading = $state(true);
  let loadError = $state("");

  const activeCount = $derived(projects.filter((project) => project.status === "active").length);

  function formatDate(value: string): string {
    return new Date(value).toLocaleDateString("ru-RU", {
      day: "2-digit",
      month: "long",
      year: "numeric"
    });
  }

  async function loadProjects(): Promise<void> {
    try {
      const response = await fetch("/api/v1/projects/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) {
        throw new Error("Не удалось загрузить проекты (" + response.status + ").");
      }
      const payload = (await response.json()) as { projects: Project[] };
      projects = payload.projects;
      loadError = "";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки проектов.";
    } finally {
      isLoading = false;
    }
  }

  onMount(() => {
    void loadProjects();
  });
</script>

<svelte:head>
  <title>Проекты — Agent Forge</title>
  <meta name="description" content="Проекты под управлением Project Manager Agent Forge." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / PROJECT MANAGEMENT</div>
    <h1>Проекты</h1>
    <p>Project Manager координирует задачи, этапы и работу AI-команды.</p>
  </div>
  <div class="heading-actions">
    <a class="back-link" href="/office">← Вернуться в офис</a>
    <a class="primary-link" href="/projects/new">+ Новый проект</a>
  </div>
</section>

<section class="summary-grid" aria-label="Сводка проектов">
  <article class="panel summary-card">
    <span>Всего проектов</span>
    <strong>{projects.length}</strong>
  </article>
  <article class="panel summary-card">
    <span>В работе</span>
    <strong>{activeCount}</strong>
  </article>
  <article class="panel summary-card">
    <span>Этапов в каждом проекте</span>
    <strong>8</strong>
  </article>
</section>

<section class="projects-section">
  <div class="section-heading">
    <div>
      <h2>Портфель проектов</h2>
      <p>Выберите проект, чтобы открыть его этапы управления.</p>
    </div>
    <span class="count">{projects.length.toString().padStart(2, "0")}</span>
  </div>

  {#if isLoading}
    <div class="panel state-panel">Загружаем проекты…</div>
  {:else if loadError}
    <div class="panel state-panel error">{loadError}</div>
  {:else if projects.length === 0}
    <div class="panel empty-state">
      <div class="empty-icon">◫</div>
      <h3>Проектов пока нет</h3>
      <p>Создайте первый проект. Для него автоматически появятся восемь этапов управления.</p>
      <a class="primary-link" href="/projects/new">Создать проект</a>
    </div>
  {:else}
    <div class="project-grid">
      {#each projects as project (project.id)}
        <a class="panel project-card" href={"/projects/" + project.id}>
          <div class="card-topline">
            <span class="project-mark">AF</span>
            <span class={"status-badge " + project.status}>{project.status_label}</span>
          </div>
          <h3>{project.name}</h3>
          <p class="description">{project.description || "Описание проекта не добавлено."}</p>
          {#if project.repository_url}
            <div class="repository">{project.repository_url}</div>
          {/if}
          <div class="progress-heading">
            <span>Прогресс этапов</span>
            <strong>{project.stages_completed}/{project.stages_total}</strong>
          </div>
          <div class="progress-track" aria-label={"Завершено этапов: " + project.stages_completed + " из " + project.stages_total}>
            <span style={"width: " + (project.stages_total ? project.stages_completed / project.stages_total * 100 : 0) + "%"}></span>
          </div>
          <div class="card-footer">
            <small>Обновлён {formatDate(project.updated_at)}</small>
            <strong>Открыть проект <span>→</span></strong>
          </div>
        </a>
      {/each}
    </div>
  {/if}
</section>

<style>
  .heading-actions { display: flex; align-items: center; gap: 18px; }
  .back-link { color: #54705d; font-size: 12px; font-weight: 650; }
  .back-link:hover { color: #244d3b; }
  .summary-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 13px; margin-bottom: 27px; }
  .summary-card { display: grid; gap: 9px; padding: 17px 19px; }
  .summary-card span { color: #87948a; font-size: 11px; }
  .summary-card strong { color: #2f4a39; font: 600 25px "Space Grotesk", sans-serif; }
  .projects-section { margin-top: 10px; }
  .section-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px; }
  .section-heading h2 { margin: 0 0 5px; font: 600 16px "Space Grotesk", sans-serif; }
  .section-heading p { margin: 0; color: #89968d; font-size: 11px; }
  .count { display: grid; width: 32px; height: 29px; place-items: center; border-radius: 8px; color: #52765a; background: #edf5eb; font-size: 10px; font-weight: 700; }
  .project-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
  .project-card { display: block; min-width: 0; padding: 19px; transition: transform .15s ease, border-color .15s ease, box-shadow .15s ease; }
  .project-card:hover { transform: translateY(-2px); border-color: #cdddcf; box-shadow: 0 9px 24px #253b2c10; }
  .card-topline { display: flex; align-items: center; justify-content: space-between; }
  .project-mark { display: grid; width: 35px; height: 35px; place-items: center; border-radius: 10px; color: #315840; background: #e8f0e5; font: 700 10px "Space Grotesk", sans-serif; }
  .status-badge { padding: 6px 9px; border-radius: 20px; color: #7f8b82; background: #f0f2ef; font-size: 9px; font-weight: 650; }
  .status-badge.active { color: #34734c; background: #edf7ed; }
  .status-badge.completed { color: #426e91; background: #edf3f8; }
  .status-badge.on_hold { color: #98743b; background: #fbf5e8; }
  .status-badge.cancelled { color: #9a5f59; background: #fbefed; }
  .project-card h3 { margin: 16px 0 7px; color: #344b3c; font: 600 16px "Space Grotesk", sans-serif; }
  .description { min-height: 37px; margin: 0; color: #87948a; font-size: 11px; line-height: 1.65; }
  .repository { overflow: hidden; margin-top: 10px; color: #718679; font: 10px monospace; text-overflow: ellipsis; white-space: nowrap; }
  .progress-heading { display: flex; justify-content: space-between; margin-top: 19px; color: #89968d; font-size: 10px; }
  .progress-heading strong { color: #4e6956; }
  .progress-track { height: 6px; overflow: hidden; margin-top: 8px; border-radius: 10px; background: #edf1ec; }
  .progress-track span { display: block; height: 100%; border-radius: inherit; background: #79a987; }
  .card-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 16px; padding-top: 13px; border-top: 1px solid #edf0ec; }
  .card-footer small { color: #a0aaa2; font-size: 9px; }
  .card-footer strong { color: #477456; font-size: 10px; white-space: nowrap; }
  .card-footer strong span { margin-left: 5px; }
  .state-panel, .empty-state { padding: 34px; text-align: center; }
  .state-panel { color: #87948a; font-size: 12px; }
  .state-panel.error { color: #a45e55; }
  .empty-icon { display: grid; width: 48px; height: 48px; margin: 0 auto 14px; place-items: center; border-radius: 14px; color: #4b7458; background: #edf5eb; font-size: 24px; }
  .empty-state h3 { margin: 0 0 7px; color: #405747; font: 600 16px "Space Grotesk", sans-serif; }
  .empty-state p { margin: 0 auto 14px; color: #8a968d; font-size: 11px; line-height: 1.6; }
  .empty-state .primary-link { margin-top: 2px; }
  @media (max-width: 760px) { .project-grid { grid-template-columns: 1fr; } }
  @media (max-width: 560px) {
    .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .summary-card:last-child { grid-column: span 2; }
    .card-footer { align-items: flex-start; flex-direction: column; }
    .heading-actions { width: 100%; justify-content: space-between; }
  }
</style>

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

  let project = $state<Project | null>(null);
  let isLoading = $state(true);
  let loadError = $state("");

  const projectId = $derived(page.params.projectId ?? "");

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
  @media (max-width: 700px) {
    .overview-main { grid-template-columns: 1fr 1fr; }
  }
</style>

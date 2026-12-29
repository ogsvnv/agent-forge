<script lang="ts">
  import { goto } from "$app/navigation";

  type CreateProjectResponse = {
    project?: { id: string };
    detail?: string;
  };

  let name = $state("");
  let description = $state("");
  let repositoryUrl = $state("");
  let defaultBranch = $state("main");
  let sshPrivateKey = $state("");
  let githubToken = $state("");
  let error = $state("");
  let isSubmitting = $state(false);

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
          github_token: githubToken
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

    <div class="workflow-note field-wide">
      <span class="note-icon">✓</span>
      <div>
        <strong>Project Manager автоматически начнёт работу</strong>
        <p>После создания запустится последовательная работа Project Manager, Architect, Developer, Reviewer, QA Engineer и Release Manager.</p>
      </div>
    </div>

    <div class="form-actions field-wide">
      <a class="cancel-link" href="/projects">Отмена</a>
      <button class="primary-link" type="submit" disabled={isSubmitting}>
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
    .form-actions { justify-content: space-between; }
  }
</style>

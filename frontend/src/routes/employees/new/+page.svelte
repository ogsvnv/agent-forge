<script lang="ts">
  import { goto } from "$app/navigation";
  import { onMount } from "svelte";
  import { renderMarkdown } from "../../../lib/markdown";

  type Position = { id: number; name: string; workflow_key: string | null };

  const NEW_POSITION = "__new__";
  let positions = $state<Position[]>([]);
  let selectedPositionId = $state("");
  let name = $state("");
  let role = $state("");
  let instructions = $state(
    "# Цель сотрудника\n\nОпиши назначение и ожидаемый результат работы.\n\n" +
    "## Обязанности\n\n- Основные направления работы\n- Зона ответственности\n\n" +
    "## Правила работы\n\n- Изучай контекст проекта перед изменениями\n- Проверяй результат своей работы"
  );
  let selectedAvatar = $state<File | null>(null);
  let avatarPreview = $state("");
  let error = $state("");
  let isSaving = $state(false);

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

  function changePosition(event: Event): void {
    selectedPositionId = (event.currentTarget as HTMLSelectElement).value;
    role =
      selectedPositionId === NEW_POSITION
        ? ""
        : positions.find((position) => String(position.id) === selectedPositionId)?.name ?? "";
  }

  onMount(() => {
    void loadPositions();
  });

  function csrfToken(): string {
    const value = document.cookie
      .split("; ")
      .find((item) => item.startsWith("csrftoken="))
      ?.split("=")[1];
    return value ? decodeURIComponent(value) : "";
  }

  function selectAvatar(event: Event): void {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0] ?? null;
    error = "";

    if (!file) {
      selectedAvatar = null;
      if (avatarPreview) URL.revokeObjectURL(avatarPreview);
      avatarPreview = "";
      return;
    }

    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      error = "Выберите изображение PNG, JPEG или WEBP.";
      input.value = "";
      selectedAvatar = null;
      if (avatarPreview) URL.revokeObjectURL(avatarPreview);
      avatarPreview = "";
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      error = "Размер изображения не должен превышать 2 МБ.";
      input.value = "";
      selectedAvatar = null;
      if (avatarPreview) URL.revokeObjectURL(avatarPreview);
      avatarPreview = "";
      return;
    }

    if (avatarPreview) URL.revokeObjectURL(avatarPreview);
    selectedAvatar = file;
    avatarPreview = URL.createObjectURL(file);
  }

  async function hireEmployee(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    error = "";
    if (!name.trim() || !role.trim()) {
      error = "Укажите имя и должность сотрудника.";
      return;
    }
    isSaving = true;

    try {
      const formData = new FormData();
      formData.set("name", name.trim());
      formData.set("role", role.trim());
      formData.set("instructions", instructions);
      if (selectedAvatar) formData.set("avatar", selectedAvatar);

      const response = await fetch("/api/v1/agents/", {
        method: "POST",
        headers: {
          Accept: "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: formData
      });
      const payload = (await response.json()) as {
        agent?: { id: string };
        detail?: string;
      };
      if (!response.ok || !payload.agent) {
        throw new Error(payload.detail || "Не удалось нанять сотрудника.");
      }
      await goto("/employees/" + payload.agent.id);
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка сохранения сотрудника.";
    } finally {
      isSaving = false;
    }
  }
</script>

<svelte:head>
  <title>Нанять сотрудника — Agent Forge</title>
  <meta name="description" content="Добавление сотрудника и настройка его инструкции AGENTS.md." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">DIRECTOR / HIRING</div>
    <h1>Нанять сотрудника</h1>
    <p>Создайте профиль и задайте инструкции, по которым сотрудник будет работать.</p>
  </div>
  <a class="back-link" href="/employees">← Все сотрудники</a>
</section>

{#if error}
  <div class="notice error" role="alert">{error}</div>
{/if}

<form class="hire-form" onsubmit={hireEmployee}>
  <section class="panel identity-panel">
    <div class="section-heading">
      <div><h2>Профиль сотрудника</h2><p>Основные сведения и изображение сотрудника.</p></div>
    </div>
    <div class="identity-fields">
      <div class="avatar-field">
        <span class="field-label">Аватар</span>
        {#if avatarPreview}
          <img class="avatar-preview" src={avatarPreview} alt="Предпросмотр аватара" />
        {:else}
          <div class="avatar-placeholder" aria-hidden="true">👤</div>
        {/if}
        <label class="file-picker">
          <span>Выбрать изображение</span>
          <input type="file" accept="image/png,image/jpeg,image/webp" onchange={selectAvatar} />
        </label>
        <small>PNG, JPEG или WEBP · не более 2 МБ</small>
      </div>
      <div class="text-fields">
        <label>
          Имя сотрудника
          <input bind:value={name} maxlength="80" autocomplete="off" placeholder="Например, Алексей" required />
        </label>
        <label>
          Должность
          <select value={selectedPositionId} onchange={changePosition} required>
            <option value="" disabled>Выберите должность</option>
            {#each positions as position (position.id)}
              <option value={String(position.id)}>{position.name}</option>
            {/each}
            <option value={NEW_POSITION}>＋ Добавить новую должность</option>
          </select>
          {#if selectedPositionId === NEW_POSITION}
            <input
              bind:value={role}
              maxlength="100"
              autocomplete="off"
              placeholder="Например, DevOps-инженер"
              required
            />
          {:else}
            <small>Выберите должность из справочника или добавьте новую.</small>
          {/if}
        </label>
      </div>
    </div>
  </section>

  <section class="panel instructions-panel">
    <div class="section-heading">
      <div>
        <h2>Инструкция сотрудника</h2>
        <p>Текст будет сохранён как персональная инструкция в формате AGENTS.md.</p>
      </div>
      <span class="markdown-badge">MARKDOWN</span>
    </div>

    <div class="editor-grid">
      <label class="editor-column">
        <span class="field-label">Редактор Markdown</span>
        <textarea
          bind:value={instructions}
          maxlength="50000"
          spellcheck="false"
          aria-label="Текст инструкции AGENTS.md"
        ></textarea>
      </label>
      <div class="editor-column">
        <span class="field-label">Предпросмотр</span>
        <article class="markdown-preview">
          {#if instructions.trim()}
            {@html renderMarkdown(instructions)}
          {:else}
            <p class="preview-empty">Предпросмотр Markdown появится здесь.</p>
          {/if}
        </article>
      </div>
    </div>
    <div class="markdown-hint">
      Поддерживаются заголовки, списки, выделение текста, цитаты и блоки кода.
    </div>
  </section>

  <div class="form-footer">
    <a class="cancel-link" href="/employees">Отмена</a>
    <button class="primary-link" type="submit" disabled={isSaving || !name.trim() || !role.trim()}>
      {isSaving ? "Сохраняем…" : "Сохранить сотрудника"}
    </button>
  </div>
</form>

<style>
  .back-link { color: #54705d; font-size: 12px; font-weight: 650; white-space: nowrap; }
  .back-link:hover { color: #244d3b; }
  .notice { margin-bottom: 14px; padding: 11px 14px; border-radius: 9px; font-size: 11px; }
  .notice.error { color: #984f47; background: #fbefed; }
  .hire-form { display: grid; gap: 15px; }
  .identity-panel, .instructions-panel { padding: 20px; }
  .section-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 17px; }
  .section-heading h2 { margin: 0 0 5px; color: #34473b; font: 600 15px "Space Grotesk", sans-serif; }
  .section-heading p { margin: 0; color: #89968d; font-size: 10px; }
  .identity-fields { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 22px; }
  .avatar-field { display: grid; justify-items: center; align-content: start; gap: 9px; padding: 13px; border: 1px dashed #dce6dc; border-radius: 11px; background: #fbfdfb; }
  .field-label { display: block; width: 100%; color: #68786d; font-size: 10px; font-weight: 700; }
  .avatar-preview, .avatar-placeholder { display: grid; width: 92px; height: 92px; place-items: center; overflow: hidden; border-radius: 22px; object-fit: cover; color: #52765a; background: #eaf2e9; font-size: 37px; }
  .file-picker { position: relative; display: inline-flex; min-height: 34px; align-items: center; justify-content: center; padding: 0 12px; border: 1px solid #dce8dc; border-radius: 7px; color: #52765a; background: #fff; cursor: pointer; font-size: 9px; font-weight: 650; }
  .file-picker:hover { background: #f2f8f1; }
  .file-picker input { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; }
  .avatar-field small { color: #9aa59d; font-size: 8px; text-align: center; }
  .text-fields { display: grid; align-content: start; gap: 15px; }
  .text-fields label { display: grid; gap: 7px; color: #68786d; font-size: 10px; font-weight: 650; }
  .text-fields input, .text-fields select { width: 100%; min-height: 42px; padding: 0 11px; border: 1px solid #e0e7df; border-radius: 8px; color: #35483b; background: #fbfcfa; font: inherit; font-size: 11px; }
  .text-fields small { color: #9aa59d; font-size: 9px; font-weight: 400; }
  input:focus, textarea:focus { outline: 2px solid #d5e5d4; border-color: #8fb497; }
  .markdown-badge { padding: 6px 9px; border-radius: 20px; color: #52765a; background: #edf5eb; font-size: 8px; font-weight: 750; letter-spacing: 1px; }
  .editor-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 13px; }
  .editor-column { display: grid; min-width: 0; align-content: start; gap: 8px; }
  textarea { width: 100%; min-height: 410px; padding: 13px; border: 1px solid #dfe7de; border-radius: 9px; color: #405447; background: #fbfcfa; font: 11px/1.75 "SFMono-Regular", Consolas, monospace; resize: vertical; tab-size: 2; }
  .markdown-preview { min-height: 410px; overflow-wrap: anywhere; padding: 13px 16px; border: 1px solid #e4eae2; border-radius: 9px; color: #627368; background: #fff; font-size: 11px; line-height: 1.75; }
  .markdown-preview :global(h1), .markdown-preview :global(h2), .markdown-preview :global(h3), .markdown-preview :global(h4) { margin: 14px 0 7px; color: #405747; font-weight: 700; }
  .markdown-preview :global(h1) { font-size: 19px; }
  .markdown-preview :global(h2) { font-size: 16px; }
  .markdown-preview :global(h3) { font-size: 13px; }
  .markdown-preview :global(p) { margin: 7px 0 11px; }
  .markdown-preview :global(ul), .markdown-preview :global(ol) { padding-left: 22px; }
  .markdown-preview :global(li) { margin: 4px 0; }
  .markdown-preview :global(pre) { overflow-x: auto; padding: 11px; border-radius: 8px; color: #edf4ee; background: #1d3026; }
  .markdown-preview :global(code) { padding: 2px 5px; border-radius: 4px; background: #edf2ec; font-size: 10px; }
  .markdown-preview :global(pre code) { padding: 0; color: inherit; background: transparent; }
  .markdown-preview :global(blockquote) { margin: 10px 0; padding: 7px 12px; border-left: 3px solid #9ab99d; color: #78887d; background: #f6f9f5; }
  .markdown-preview :global(hr) { border: 0; border-top: 1px solid #e6ece5; }
  .preview-empty { color: #a0aaa2; }
  .markdown-hint { margin-top: 10px; color: #9aa59d; font-size: 9px; }
  .form-footer { display: flex; align-items: center; justify-content: flex-end; gap: 17px; padding: 3px 0; }
  .cancel-link { color: #7f8d83; font-size: 11px; font-weight: 600; }
  .form-footer button { border: 0; cursor: pointer; }
  .form-footer button:disabled { cursor: not-allowed; opacity: .5; }
  @media (max-width: 760px) {
    .identity-fields { grid-template-columns: 1fr; }
    .avatar-field { justify-items: start; }
    .field-label { width: auto; }
    .editor-grid { grid-template-columns: 1fr; }
    textarea, .markdown-preview { min-height: 300px; }
  }
  @media (max-width: 560px) {
    .page-heading { align-items: flex-start; flex-direction: column; }
    .form-footer { align-items: stretch; flex-direction: column-reverse; }
    .form-footer .primary-link { width: 100%; }
    .cancel-link { text-align: center; }
  }
</style>

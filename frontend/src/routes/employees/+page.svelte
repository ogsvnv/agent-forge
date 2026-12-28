<script lang="ts">
  import { onMount } from "svelte";
  import { renderMarkdown } from "../../lib/markdown";

  type Employee = {
    id: string;
    name: string;
    initials: string;
    role: string;
    duties: string;
    instructions: string;
    avatar_url: string;
    tasks_count: number;
    is_on_vacation: boolean;
  };

  const dutyIcons: Record<string, string> = {
    director: "👑",
    "project-manager": "📋",
    architect: "🏛️",
    developer: "💻",
    reviewer: "🛡️",
    tester: "🧪",
    release: "🚀"
  };

  let employees = $state<Employee[]>([]);
  let selectedEmployee = $state<Employee | null>(null);
  let dutiesDialog: HTMLDialogElement | undefined;
  let isLoading = $state(true);
  let loadError = $state("");

  function openDuties(employee: Employee): void {
    selectedEmployee = employee;
    dutiesDialog?.showModal();
  }

  function instructionPreview(employee: Employee): string {
    return employee.instructions || employee.duties || "Инструкция пока не добавлена.";
  }

  async function loadEmployees(): Promise<void> {
    try {
      const response = await fetch("/api/v1/agents/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      const payload = (await response.json()) as { agents?: Employee[]; detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail || "Не удалось загрузить сотрудников.");
      }
      employees = payload.agents ?? [];
      loadError = "";
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки сотрудников.";
    } finally {
      isLoading = false;
    }
  }

  onMount(() => {
    void loadEmployees();
  });
</script>

<svelte:head>
  <title>Сотрудники — Agent Forge</title>
  <meta name="description" content="Состав AI-команды, инструкции сотрудников и управление задачами." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">COMPANY / EMPLOYEE DIRECTORY</div>
    <h1>Сотрудники</h1>
    <p>Состав AI-команды, должности, инструкции и личные задачи.</p>
  </div>
  <div class="heading-actions">
    <span class="environment-badge">{employees.length.toString().padStart(2, "0")} СОТРУДНИКОВ</span>
    <a class="primary-link" href="/employees/new">＋ Нанять</a>
  </div>
</section>

<section class="panel director-intro">
  <div class="director-avatar">👑</div>
  <div class="director-copy">
    <span class="eyebrow">РУКОВОДСТВО КОМПАНИИ</span>
    <h2>Директор</h2>
    <p>Управляет командой и принимает решения о найме новых сотрудников.</p>
  </div>
  <a class="director-link" href="/employees/director">Профиль директора <span>↗</span></a>
</section>

{#if loadError}
  <div class="notice error" role="alert">{loadError}</div>
{/if}

<section class="employee-section">
  <div class="section-heading">
    <div>
      <h2>Состав команды</h2>
      <p>Откройте профиль сотрудника или посмотрите его инструкции.</p>
    </div>
    <span class="employee-count">{employees.length.toString().padStart(2, "0")}</span>
  </div>

  {#if isLoading}
    <div class="panel state-panel">Загружаем сотрудников…</div>
  {:else if employees.length === 0}
    <div class="panel empty-state">
      <div class="empty-icon">♧</div>
      <h3>Пока нанят только директор</h3>
      <p>Добавьте первого сотрудника, указав должность и инструкцию в формате AGENTS.md.</p>
      <a class="primary-link" href="/employees/new">Нанять сотрудника</a>
    </div>
  {:else}
    <div class="employee-grid">
      {#each employees as employee (employee.id)}
        <article class="panel employee-card">
          <a class="employee-main" href={"/employees/" + employee.id}>
            {#if employee.avatar_url}
              <img class="employee-avatar" src={employee.avatar_url} alt={"Аватар " + employee.name} />
            {:else}
              <span class="employee-avatar initials">{employee.id === "director" ? "👑" : employee.initials}</span>
            {/if}
            <span class="employee-identity">
              <strong>{employee.name}</strong>
              <small>{employee.role}</small>
              {#if employee.is_on_vacation}
                <span class="vacation-badge">🌴 В отпуске</span>
              {/if}
            </span>
            <span class="open-profile" aria-hidden="true">↗</span>
          </a>

          <p class="employee-summary">
            {employee.instructions || employee.duties || "Инструкция пока не добавлена."}
          </p>

          <div class="employee-footer">
            <span class="task-count">Задач: <strong>{employee.tasks_count}</strong></span>
            <button type="button" class="duties-button" onclick={() => openDuties(employee)}>
              <span aria-hidden="true">{dutyIcons[employee.id] ?? "📄"}</span>
              Обязанности
            </button>
          </div>
        </article>
      {/each}
    </div>
  {/if}
</section>

<dialog bind:this={dutiesDialog} class="duties-dialog" aria-labelledby="duties-title">
  {#if selectedEmployee}
    <div class="dialog-head">
      <div class="dialog-icon" aria-hidden="true">{dutyIcons[selectedEmployee.id] ?? "📄"}</div>
      <div>
        <span class="eyebrow">ДОЛЖНОСТНЫЕ ОБЯЗАННОСТИ</span>
        <h2 id="duties-title">{selectedEmployee.name}</h2>
        <p>{selectedEmployee.role}</p>
      </div>
      <button class="dialog-close" type="button" aria-label="Закрыть" onclick={() => dutiesDialog?.close()}>×</button>
    </div>
    <div class="duties-copy markdown-preview">
      {@html renderMarkdown(instructionPreview(selectedEmployee))}
    </div>
    <div class="dialog-actions">
      <a class="primary-link" href={"/employees/" + selectedEmployee.id}>Открыть профиль <span>→</span></a>
      <button class="secondary-button" type="button" onclick={() => dutiesDialog?.close()}>Закрыть</button>
    </div>
  {/if}
</dialog>

<style>
  .heading-actions { display: flex; align-items: center; gap: 12px; }
  .heading-actions .primary-link { min-height: 40px; }
  .director-intro { display: flex; align-items: center; gap: 17px; padding: 19px 21px; margin-bottom: 28px; }
  .director-avatar { display: grid; width: 58px; height: 58px; flex: 0 0 auto; place-items: center; border-radius: 17px; color: #fff; background: #52765a; font-size: 27px; box-shadow: 0 5px 14px #244d3b20; }
  .director-copy { min-width: 0; flex: 1; }
  .director-copy h2 { margin: 5px 0; color: #344b3c; font: 600 16px "Space Grotesk", sans-serif; }
  .director-copy p { margin: 0; color: #87948a; font-size: 11px; line-height: 1.6; }
  .director-link { display: inline-flex; align-items: center; gap: 8px; color: #52765a; font-size: 11px; font-weight: 650; white-space: nowrap; }
  .director-link:hover { color: #244d3b; }
  .employee-section { margin-top: 8px; }
  .section-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14px; }
  .section-heading h2 { margin: 0 0 5px; color: #34473b; font: 600 16px "Space Grotesk", sans-serif; }
  .section-heading p { margin: 0; color: #89968d; font-size: 11px; }
  .employee-count { display: grid; width: 34px; height: 30px; place-items: center; border-radius: 8px; color: #52765a; background: #edf5eb; font-size: 10px; font-weight: 750; }
  .employee-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 13px; }
  .employee-card { min-width: 0; padding: 17px; transition: border-color .15s ease, box-shadow .15s ease, transform .15s ease; }
  .employee-card:hover { transform: translateY(-2px); border-color: #cdddcf; box-shadow: 0 9px 24px #253b2c10; }
  .employee-main { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .employee-avatar { display: grid; width: 49px; height: 49px; flex: 0 0 auto; place-items: center; overflow: hidden; border-radius: 15px; object-fit: cover; color: #fff; background: #52765a; font: 700 13px "Space Grotesk", sans-serif; }
  .employee-identity { display: grid; min-width: 0; flex: 1; gap: 5px; }
  .employee-identity strong { overflow: hidden; color: #3e5546; font: 600 14px "Space Grotesk", sans-serif; text-overflow: ellipsis; white-space: nowrap; }
  .employee-identity small { overflow: hidden; color: #87948a; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
  .vacation-badge { width: fit-content; padding: 4px 7px; border-radius: 20px; color: #876632; background: #fff6e7; font-size: 8px; font-weight: 700; }
  .open-profile { color: #9aa79e; font-size: 15px; }
  .employee-summary { display: -webkit-box; min-height: 48px; overflow: hidden; margin: 15px 0 14px; color: #7d8b81; font-size: 10px; line-height: 1.65; -webkit-box-orient: vertical; -webkit-line-clamp: 3; }
  .employee-footer { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-top: 12px; border-top: 1px solid #edf0ec; }
  .task-count { color: #95a198; font-size: 9px; }
  .task-count strong { color: #54745a; font-size: 11px; }
  .duties-button { display: inline-flex; align-items: center; gap: 7px; min-height: 32px; padding: 0 10px; border: 1px solid #e2eae1; border-radius: 7px; color: #52765a; background: #fbfdfb; cursor: pointer; font-size: 9px; font-weight: 650; }
  .duties-button:hover { border-color: #cdddcf; background: #f1f7ef; }
  .duties-button span { font-size: 14px; }
  .state-panel { padding: 30px; color: #87948a; font-size: 11px; text-align: center; }
  .notice { margin-bottom: 14px; padding: 11px 14px; border-radius: 9px; font-size: 11px; }
  .notice.error { color: #984f47; background: #fbefed; }
  .duties-dialog { width: min(650px, calc(100% - 30px)); max-height: 85vh; overflow-y: auto; padding: 0; border: 1px solid #dfe8df; border-radius: 16px; color: #34473b; box-shadow: 0 24px 80px #172d1d30; }
  .duties-dialog::backdrop { background: #14251c70; backdrop-filter: blur(3px); }
  .dialog-head { position: sticky; top: 0; display: flex; align-items: center; gap: 13px; padding: 20px; border-bottom: 1px solid #edf0ec; background: #fff; }
  .dialog-icon { display: grid; width: 47px; height: 47px; flex: 0 0 auto; place-items: center; border-radius: 13px; background: #edf5eb; font-size: 22px; }
  .dialog-head > div:nth-child(2) { min-width: 0; flex: 1; }
  .dialog-head h2 { margin: 5px 0 3px; font: 600 17px "Space Grotesk", sans-serif; }
  .dialog-head p { margin: 0; color: #87948a; font-size: 10px; }
  .dialog-close { width: 31px; height: 31px; border: 0; border-radius: 8px; color: #7c8b80; background: #f3f6f2; cursor: pointer; font-size: 20px; }
  .duties-copy { padding: 21px; color: #66766b; font-size: 12px; line-height: 1.8; }
  .dialog-actions { display: flex; justify-content: flex-end; gap: 9px; padding: 0 20px 20px; }
  .dialog-actions .primary-link { min-height: 36px; font-size: 10px; }
  .secondary-button { min-height: 36px; padding: 0 13px; border: 1px solid #e2e9e1; border-radius: 8px; color: #66766b; background: #fff; cursor: pointer; font-size: 10px; }
  .empty-state { padding: 34px; border: 1px solid #e4e9e3; border-radius: 15px; background: #fff; text-align: center; }
  .empty-icon { display: grid; width: 48px; height: 48px; margin: 0 auto 14px; place-items: center; border-radius: 14px; color: #4b7458; background: #edf5eb; font-size: 24px; }
  .empty-state h3 { margin: 0 0 7px; color: #405747; font: 600 16px "Space Grotesk", sans-serif; }
  .empty-state p { margin: 0 auto 14px; color: #8a968d; font-size: 11px; line-height: 1.6; }
  .empty-state .primary-link { margin-top: 2px; }
  .markdown-preview :global(h1), .markdown-preview :global(h2), .markdown-preview :global(h3) { margin: 12px 0 7px; color: #405747; font-weight: 650; }
  .markdown-preview :global(p) { margin: 7px 0; }
  .markdown-preview :global(ul), .markdown-preview :global(ol) { padding-left: 22px; }
  .markdown-preview :global(li) { margin: 4px 0; }
  .markdown-preview :global(pre) { overflow-x: auto; padding: 12px; border-radius: 8px; background: #1d3026; color: #eef5ed; }
  .markdown-preview :global(code) { padding: 2px 5px; border-radius: 4px; background: #edf2ec; }
  .markdown-preview :global(pre code) { padding: 0; color: inherit; background: transparent; }
  .markdown-preview :global(blockquote) { margin: 10px 0; padding: 7px 12px; border-left: 3px solid #9ab99d; color: #78887d; background: #f6f9f5; }
  @media (max-width: 760px) { .employee-grid { grid-template-columns: 1fr; } }
  @media (max-width: 560px) {
    .director-intro { align-items: flex-start; flex-wrap: wrap; }
    .director-link { margin-left: 75px; }
    .employee-footer { align-items: flex-start; }
    .page-heading { align-items: flex-start; flex-direction: column; }
    .heading-actions { width: 100%; justify-content: space-between; }
  }
</style>

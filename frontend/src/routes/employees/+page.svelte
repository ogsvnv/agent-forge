<script lang="ts">
  import { onMount } from "svelte";

  type Employee = {
    id: string;
    name: string;
    initials: string;
    role: string;
    duties: string;
    avatar_url: string;
    tasks_count: number;
  };

  const dutyIcons: Record<string, string> = {
    hr: "🧑‍🤝‍🧑",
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
  <meta name="description" content="Справочник AI-сотрудников, должности и зоны ответственности." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">HR / HUMAN RESOURCES</div>
    <h1>Сотрудники</h1>
    <p>Команда Agent Forge, должности, обязанности и личные задачи.</p>
  </div>
  <span class="environment-badge">{employees.length.toString().padStart(2, "0")} СОТРУДНИКОВ</span>
</section>

<section class="panel hr-intro">
  <div class="hr-avatar">HR</div>
  <div class="hr-copy">
    <span class="eyebrow">ОТДЕЛ КАДРОВ</span>
    <h2>HR управляет справочником команды</h2>
    <p>Здесь можно посмотреть профиль каждого сотрудника, его обязанности и задачи.</p>
  </div>
  <a class="hr-office-link" href="/office">Открыть офис <span>↗</span></a>
</section>

{#if loadError}
  <div class="notice error" role="alert">{loadError}</div>
{/if}

<section class="employee-section">
  <div class="section-heading">
    <div>
      <h2>Состав команды</h2>
      <p>Откройте профиль сотрудника или его должностные обязанности.</p>
    </div>
    <span class="employee-count">{employees.length.toString().padStart(2, "0")}</span>
  </div>

  {#if isLoading}
    <div class="panel state-panel">Загружаем сотрудников…</div>
  {:else if employees.length === 0}
    <div class="panel state-panel">В справочнике пока нет активных сотрудников.</div>
  {:else}
    <div class="employee-grid">
      {#each employees as employee (employee.id)}
        <article class="panel employee-card">
          <a class="employee-main" href={"/employees/" + employee.id}>
            {#if employee.avatar_url}
              <img class="employee-avatar" src={employee.avatar_url} alt={"Аватар " + employee.name} />
            {:else}
              <span class={"employee-avatar initials " + employee.id}>{employee.initials}</span>
            {/if}
            <span class="employee-identity">
              <strong>{employee.name}</strong>
              <small>{employee.role}</small>
            </span>
            <span class="open-profile" aria-hidden="true">↗</span>
          </a>

          <p class="employee-summary">
            {employee.duties || "Должностные обязанности пока не добавлены."}
          </p>

          <div class="employee-footer">
            <span class="task-count">Задач: <strong>{employee.tasks_count}</strong></span>
            <button type="button" class="duties-button" onclick={() => openDuties(employee)}>
              <span aria-hidden="true">{dutyIcons[employee.id] ?? "🧑‍💼"}</span>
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
      <div class="dialog-icon" aria-hidden="true">{dutyIcons[selectedEmployee.id] ?? "🧑‍💼"}</div>
      <div>
        <span class="eyebrow">ДОЛЖНОСТНЫЕ ОБЯЗАННОСТИ</span>
        <h2 id="duties-title">{selectedEmployee.name}</h2>
        <p>{selectedEmployee.role}</p>
      </div>
      <button class="dialog-close" type="button" aria-label="Закрыть" onclick={() => dutiesDialog?.close()}>×</button>
    </div>
    <div class="duties-copy">
      {selectedEmployee.duties || "Должностные обязанности пока не добавлены."}
    </div>
    <div class="dialog-actions">
      <a class="primary-link" href={"/employees/" + selectedEmployee.id}>Открыть профиль <span>→</span></a>
      <button class="secondary-button" type="button" onclick={() => dutiesDialog?.close()}>Закрыть</button>
    </div>
  {/if}
</dialog>

<style>
  .hr-intro { display: flex; align-items: center; gap: 17px; padding: 19px 21px; margin-bottom: 28px; }
  .hr-avatar { display: grid; width: 58px; height: 58px; flex: 0 0 auto; place-items: center; border-radius: 17px; color: #fff; background: #52765a; font: 700 16px "Space Grotesk", sans-serif; box-shadow: 0 5px 14px #244d3b20; }
  .hr-copy { min-width: 0; flex: 1; }
  .hr-copy h2 { margin: 5px 0; color: #344b3c; font: 600 16px "Space Grotesk", sans-serif; }
  .hr-copy p { margin: 0; color: #87948a; font-size: 11px; line-height: 1.6; }
  .hr-office-link { display: inline-flex; align-items: center; gap: 8px; color: #52765a; font-size: 11px; font-weight: 650; white-space: nowrap; }
  .hr-office-link:hover { color: #244d3b; }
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
  .employee-avatar.hr { background: #52765a; }
  .employee-avatar.project-manager { background: #6d8b75; }
  .employee-avatar.architect { background: #7668a3; }
  .employee-avatar.developer { background: #477b66; }
  .employee-avatar.reviewer { background: #a47b4d; }
  .employee-avatar.tester { background: #5d7fa5; }
  .employee-avatar.release { background: #907d65; }
  .employee-identity { display: grid; min-width: 0; flex: 1; gap: 5px; }
  .employee-identity strong { overflow: hidden; color: #3e5546; font: 600 14px "Space Grotesk", sans-serif; text-overflow: ellipsis; white-space: nowrap; }
  .employee-identity small { overflow: hidden; color: #87948a; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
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
  .duties-dialog { width: min(520px, calc(100% - 30px)); padding: 0; border: 1px solid #dfe8df; border-radius: 16px; color: #34473b; box-shadow: 0 24px 80px #172d1d30; }
  .duties-dialog::backdrop { background: #14251c70; backdrop-filter: blur(3px); }
  .dialog-head { display: flex; align-items: center; gap: 13px; padding: 20px; border-bottom: 1px solid #edf0ec; }
  .dialog-icon { display: grid; width: 47px; height: 47px; flex: 0 0 auto; place-items: center; border-radius: 13px; background: #edf5eb; font-size: 22px; }
  .dialog-head > div:nth-child(2) { min-width: 0; flex: 1; }
  .dialog-head h2 { margin: 5px 0 3px; font: 600 17px "Space Grotesk", sans-serif; }
  .dialog-head p { margin: 0; color: #87948a; font-size: 10px; }
  .dialog-close { width: 31px; height: 31px; border: 0; border-radius: 8px; color: #7c8b80; background: #f3f6f2; cursor: pointer; font-size: 20px; }
  .duties-copy { padding: 21px; color: #66766b; font-size: 12px; line-height: 1.8; white-space: pre-line; }
  .dialog-actions { display: flex; justify-content: flex-end; gap: 9px; padding: 0 20px 20px; }
  .dialog-actions .primary-link { min-height: 36px; font-size: 10px; }
  .secondary-button { min-height: 36px; padding: 0 13px; border: 1px solid #e2e9e1; border-radius: 8px; color: #66766b; background: #fff; cursor: pointer; font-size: 10px; }
  @media (max-width: 760px) { .employee-grid { grid-template-columns: 1fr; } }
  @media (max-width: 560px) {
    .hr-intro { align-items: flex-start; flex-wrap: wrap; }
    .hr-office-link { margin-left: 75px; }
    .employee-footer { align-items: flex-start; }
  }
</style>

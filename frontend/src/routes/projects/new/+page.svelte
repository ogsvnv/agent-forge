<svelte:head>
  <title>Новый проект — Agent Forge</title>
  <meta name="description" content="Выберите тип проекта Agent Forge." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / PROJECT MANAGEMENT</div>
    <h1>Новый проект</h1>
    <p>Выберите формат работы команды.</p>
  </div>
  <a class="back-link" href="/projects">← Все проекты</a>
</section>

<section class="type-grid" aria-label="Тип проекта">
  <a class="panel type-card" href="/projects/new/github">
    <div class="type-icon github-icon">GH</div>
    <span class="type-kicker">REPOSITORY-BASED</span>
    <h2>GitHub</h2>
    <p>Проект разработки с GitHub-репозиторием, основной веткой и стандартным процессом: планирование, реализация, ревью и проверка.</p>
    <span class="type-action">Создать GitHub-проект <strong>→</strong></span>
  </a>
  <a class="panel type-card" href="/projects/new/universal">
    <div class="type-icon universal-icon">◎</div>
    <span class="type-kicker">FLEXIBLE WORKSPACE</span>
    <h2>Универсальный</h2>
    <p>Исследования, аналитика, бизнес-задачи, игры и другие проекты. Опишите цель, ожидаемый результат, контекст и ограничения.</p>
    <span class="type-action">Создать универсальный проект <strong>→</strong></span>
  </a>
</section>

<style>
  .back-link { color: #54705d; font-size: 12px; font-weight: 650; white-space: nowrap; }
  .back-link:hover { color: #244d3b; }
  .type-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .type-card { display: flex; min-height: 255px; flex-direction: column; align-items: flex-start; padding: 24px; transition: transform .15s ease, border-color .15s ease, box-shadow .15s ease; }
  .type-card:hover { transform: translateY(-2px); border-color: #cdddcf; box-shadow: 0 9px 24px #253b2c10; }
  .type-icon { display: grid; width: 42px; height: 42px; margin-bottom: 20px; place-items: center; border-radius: 12px; font: 700 12px "Space Grotesk", sans-serif; }
  .github-icon { color: #315840; background: #e8f0e5; }
  .universal-icon { color: #496b82; background: #eaf1f5; font-size: 22px; }
  .type-kicker { color: #99a49b; font-size: 9px; font-weight: 750; letter-spacing: 1.2px; }
  .type-card h2 { margin: 8px 0; color: #344b3c; font: 600 20px "Space Grotesk", sans-serif; }
  .type-card p { margin: 0 0 22px; color: #87948a; font-size: 11px; line-height: 1.7; }
  .type-action { display: flex; width: 100%; align-items: center; justify-content: space-between; margin-top: auto; padding-top: 15px; border-top: 1px solid #edf0ec; color: #477456; font-size: 11px; font-weight: 700; }
  .type-action strong { font-size: 16px; }
  @media (max-width: 700px) { .type-grid { grid-template-columns: 1fr; } }
</style>

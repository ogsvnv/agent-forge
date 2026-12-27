<script lang="ts">
  import { onMount } from "svelte";

  type HealthResponse = {
    status: string;
    components: {
      database: boolean;
      redis: boolean;
    };
  };

  let health: HealthResponse | null = $state(null);
  let apiState = $state("Проверяем");
  let realtimeState = $state("Подключение");

  onMount(() => {
    let socket: WebSocket | null = null;
    let refreshTimer: ReturnType<typeof setInterval>;

    async function refreshHealth() {
      try {
        const response = await fetch("/api/v1/health/", { cache: "no-store" });
        const data = (await response.json()) as HealthResponse;
        health = data;
        apiState = response.ok ? "Работает" : "Есть проблемы";
      } catch {
        health = null;
        apiState = "Недоступен";
      }
    }

    refreshHealth();
    refreshTimer = setInterval(refreshHealth, 15000);

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(protocol + "//" + window.location.host + "/ws/health/");
    socket.addEventListener("open", () => (realtimeState = "Подключён"));
    socket.addEventListener("close", () => (realtimeState = "Отключён"));
    socket.addEventListener("error", () => (realtimeState = "Ошибка"));

    return () => {
      clearInterval(refreshTimer);
      socket?.close();
    };
  });
</script>

<section class="page-heading">
  <div>
    <div class="eyebrow">COMPANY OVERVIEW</div>
    <h1>Рабочее пространство</h1>
    <p>Инфраструктура и инструменты будущей AI-команды разработки.</p>
  </div>
  <a class="primary-link" href="/office">Открыть офис <span>↗</span></a>
</section>

<section class="hero">
  <div class="hero-copy">
    <div class="eyebrow">FROM TASK TO PRODUCT</div>
    <h2>Ваша AI-команда<br />готовится к работе.</h2>
    <p>
      Agent Forge объединит проекты, сотрудников и процессы разработки
      в одном рабочем пространстве.
    </p>
    <a class="primary-link" href="/office">Посмотреть план офиса <span>→</span></a>
  </div>
  <div class="hero-graphic" aria-hidden="true">
    <div class="hero-window"></div>
    <span class="hero-person">👩🏻‍💻</span>
    <span class="hero-plant">🪴</span>
  </div>
</section>

<div class="section-title">
  <h2>Состояние инфраструктуры</h2>
  <span>LIVE CHECK · ОБНОВЛЕНИЕ 15 СЕК.</span>
</div>

<div class="status-grid">
  <article class="panel status-card">
    <div class="status-card-head">
      <span>Django API</span>
      <span class={{ "status-state": true, ok: apiState === "Работает" }}>{apiState}</span>
    </div>
    <strong>{apiState === "Работает" ? "Online" : apiState}</strong>
  </article>
  <article class="panel status-card">
    <div class="status-card-head">
      <span>PostgreSQL</span>
      <span class={{ "status-state": true, ok: health?.components.database ?? false }}>
        {health ? (health.components.database ? "Доступна" : "Ошибка") : "Проверяем"}
      </span>
    </div>
    <strong>{health?.components.database ? "Connected" : "—"}</strong>
  </article>
  <article class="panel status-card">
    <div class="status-card-head">
      <span>Redis / WebSocket</span>
      <span class={{ "status-state": true, ok: Boolean(health?.components.redis && realtimeState === "Подключён") }}>
        {health?.components.redis ? realtimeState : "Недоступен"}
      </span>
    </div>
    <strong>{health?.components.redis ? "Connected" : "—"}</strong>
  </article>
</div>

<div class="section-title">
  <h2>Процесс разработки</h2>
  <span>ПЛАНИРУЕМАЯ КОМАНДА</span>
</div>

<section class="panel workflow-preview">
  <div class="eyebrow">STANDARD DELIVERY WORKFLOW</div>
  <div class="workflow-steps">
    <span class="workflow-step">01 · Architect</span>
    <span class="workflow-arrow">→</span>
    <span class="workflow-step">02 · Developer</span>
    <span class="workflow-arrow">→</span>
    <span class="workflow-step">03 · Reviewer</span>
    <span class="workflow-arrow">→</span>
    <span class="workflow-step">04 · QA Engineer</span>
    <span class="workflow-arrow">→</span>
    <span class="workflow-step">05 · Release Manager</span>
  </div>
</section>

<div class="bottom-grid">
  <section class="panel info-card">
    <h3>Следующий шаг</h3>
    <p>Создать модели проектов, AI-сотрудников и запусков, чтобы перейти от инфраструктурного прототипа к реальному workflow.</p>
  </section>
  <section class="panel info-card">
    <h3>Пока без DSH</h3>
    <p>DSH Runtime ещё не подключён. На этом этапе проверяются Django, PostgreSQL, Redis, Celery и веб-интерфейс.</p>
  </section>
</div>

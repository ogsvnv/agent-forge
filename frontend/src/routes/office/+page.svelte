<script lang="ts">
  import { goto } from "$app/navigation";
  import { onMount, tick } from "svelte";

  type AgentId = string;
  type AgentState = "working" | "review" | "idle";
  type Agent = {
    id: AgentId;
    name: string;
    initials: string;
    role: string;
    position_workflow_key: string | null;
    avatar_url: string;
    is_hired: boolean;
    is_on_vacation: boolean;
    state: AgentState;
    status: string;
    task: string;
    run_id: string | null;
    step_id: string | null;
  };
  type OfficeEvent = {
    id: string;
    agent: string;
    role: string;
    message: string;
    run_title: string;
    step_title: string;
    event_type: string;
    source: string;
    source_label: string;
    created_at: string;
  };
  type OfficeProject = { id: string; name: string };
  type OfficeSnapshot = {
    projects: OfficeProject[];
    selected_project: OfficeProject | null;
    agents: Agent[];
    events: OfficeEvent[];
    counts: { total: number; working: number; review: number; idle: number };
  };

  let projects = $state<OfficeProject[]>([]);
  let selectedProjectId = $state("");
  let agents = $state<Agent[]>([]);
  let events = $state<OfficeEvent[]>([]);
  let activeFilter: "all" | AgentState = $state("all");
  let selectedAgentId: AgentId | null = $state(null);
  let zoom = $state(1);
  let isConnected = $state(false);
  let isLoading = $state(true);
  let loadError = $state("");
  let chatMessagesElement: HTMLDivElement | undefined;

  const selectedProject: OfficeProject | undefined = $derived(
    projects.find((project) => project.id === selectedProjectId)
  );
  const selectedAgent: Agent | undefined = $derived(
    agents.find((agent) => agent.id === selectedAgentId)
  );
  const workingCount = $derived(agents.filter((agent) => agent.state === "working").length);
  const reviewCount = $derived(agents.filter((agent) => agent.state === "review").length);
  const idleCount = $derived(agents.filter((agent) => agent.state === "idle").length);
  const officeHeight = $derived(
    Math.max(600, 88 + Math.ceil(agents.length / 3) * 240 + 70)
  );

  function stationX(index: number): number {
    const rowStart = Math.floor(index / 3) * 3;
    const rowSize = Math.min(3, agents.length - rowStart);
    const rowWidth = rowSize * 260 + (rowSize - 1) * 58;
    return (1000 - rowWidth) / 2 + (index % 3) * 318;
  }

  function stationY(index: number): number {
    return 88 + Math.floor(index / 3) * 240;
  }

  function agentById(id: AgentId): Agent | undefined {
    return agents.find((agent) => agent.id === id);
  }

  async function refreshOffice(): Promise<void> {
    const keepChatAtBottom = chatMessagesElement
      ? chatMessagesElement.scrollHeight -
        chatMessagesElement.scrollTop -
        chatMessagesElement.clientHeight < 80
      : true;

    try {
      const query = selectedProjectId
        ? "?project_id=" + encodeURIComponent(selectedProjectId)
        : "";
      const response = await fetch("/api/v1/office/" + query, {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) {
        throw new Error("Не удалось загрузить состояние офиса (" + response.status + ").");
      }

      const snapshot: OfficeSnapshot = await response.json();
      projects = snapshot.projects ?? [];
      if (!selectedProjectId && snapshot.selected_project) {
        selectedProjectId = snapshot.selected_project.id;
      }
      agents = snapshot.agents;
      events = snapshot.events.reverse();
      if (!agents.some((agent) => agent.id === selectedAgentId)) {
        selectedAgentId = agents[0]?.id ?? null;
      }
      loadError = "";
      await tick();
      if (keepChatAtBottom && chatMessagesElement) {
        chatMessagesElement.scrollTop = chatMessagesElement.scrollHeight;
      }
    } catch (error) {
      loadError = error instanceof Error ? error.message : "Ошибка загрузки офиса.";
    } finally {
      isLoading = false;
    }
  }

  function changeProject(projectId: string): void {
    if (!projectId || projectId === selectedProjectId) {
      return;
    }
    selectedProjectId = projectId;
    activeFilter = "all";
    selectedAgentId = null;
    zoom = 1;
    void refreshOffice();
  }

  function selectAgent(id: AgentId): void {
    const agent = agentById(id);
    if (agent?.position_workflow_key === "project-manager") {
      void goto("/projects");
      return;
    }
    if (id === "director") {
      const hasHiredEmployees = agents.some((agent) => agent.is_hired);
      void goto(hasHiredEmployees ? "/employees/director" : "/employees");
      return;
    }
    selectedAgentId = id;
  }

  function isVisible(id: AgentId): boolean {
    const agent = agentById(id);
    return Boolean(agent) && (activeFilter === "all" || agent?.state === activeFilter);
  }

  function applyFilter(filter: "all" | AgentState): void {
    activeFilter = filter;
    const firstVisible = agents.find(
      (agent) => filter === "all" || agent.state === filter
    );
    selectedAgentId = firstVisible?.id ?? null;
  }

  function handleStationKeydown(event: KeyboardEvent, id: AgentId): void {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      selectAgent(id);
    }
  }

  function changeZoom(delta: number): void {
    zoom = Math.min(1.3, Math.max(0.8, Number((zoom + delta).toFixed(2))));
  }

  function resetZoom(): void {
    zoom = 1;
  }

  function formatEventTime(value: string): string {
    return new Date(value).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit"
    });
  }

  onMount(() => {
    let socket: WebSocket | undefined;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;

    function connect(): void {
      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(protocol + "://" + window.location.host + "/ws/office/");

      socket.onopen = () => {
        isConnected = true;
        void refreshOffice();
      };
      socket.onmessage = (message) => {
        try {
          const update = JSON.parse(message.data) as { type?: string };
          if (update.type === "office.changed") {
            void refreshOffice();
          }
        } catch {
          loadError = "Получено некорректное уведомление офиса.";
        }
      };
      socket.onclose = () => {
        isConnected = false;
        if (!stopped) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };
      socket.onerror = () => socket?.close();
    }

    void refreshOffice();
    connect();

    return () => {
      stopped = true;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
      }
      socket?.close();
    };
  });
</script>

<svelte:head>
  <title>{selectedProject ? selectedProject.name + " — Офис Agent Forge" : "Офис разработки — Agent Forge"}</title>
  <meta name="description" content="План офиса Agent Forge с текущими состояниями AI-сотрудников и workflow." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / OFFICE</div>
    <h1>Офис разработки</h1>
    <p>Рабочее пространство AI-команды: от архитектуры до подготовки релиза.</p>
  </div>
  <div class="office-heading-tools">
    {#if projects.length}
      <label class="project-switcher">
        <span>ПРОЕКТ</span>
        <select
          aria-label="Выбрать проект"
          value={selectedProjectId}
          onchange={(event) => changeProject(event.currentTarget.value)}
        >
          {#each projects as project (project.id)}
            <option value={project.id}>{project.name}</option>
          {/each}
        </select>
      </label>
    {/if}
    <span class="environment-badge live-badge" class:disconnected={!isConnected}><i></i> {isConnected ? "LIVE OFFICE" : "RECONNECTING"}</span>
  </div>
</section>

<section class="office-stats" aria-label="Состояние команды">
  <article class="panel stat-card">
    <span>Сотрудников</span><strong>{agents.length}</strong><small>Все рабочие места</small>
  </article>
  <article class="panel stat-card">
    <span>В работе</span><strong>{workingCount}</strong><small class="state-working">Выполняют задачи</small>
  </article>
  <article class="panel stat-card">
    <span>На ревью</span><strong>{reviewCount}</strong><small class="state-review">Проверка результата</small>
  </article>
  <article class="panel stat-card">
    <span>Свободны</span><strong>{idleCount}</strong><small class="state-idle">Ожидают задачу</small>
  </article>
</section>

<div class="office-layout">
  <section class="panel floor-panel" aria-labelledby="floor-title">
    <div class="panel-heading">
      <div>
        <h2 id="floor-title">{selectedProject?.name ?? "Офис разработки"}</h2>
      </div>
      <div class="map-tools" aria-label="Масштаб плана">
        <button type="button" aria-label="Уменьшить" disabled={zoom <= 0.8} onclick={() => changeZoom(-0.1)}>−</button>
        <span class="zoom-label">{Math.round(zoom * 100)}%</span>
        <button type="button" aria-label="Увеличить" disabled={zoom >= 1.3} onclick={() => changeZoom(0.1)}>+</button>
        <button type="button" class="reset-zoom" onclick={resetZoom}>Сброс</button>
      </div>
    </div>

    <div class="filterbar" aria-label="Фильтр сотрудников">
      <span class="filter-label">ПОКАЗАТЬ:</span>
      <button type="button" class:active={activeFilter === "all"} aria-pressed={activeFilter === "all"} onclick={() => applyFilter("all")}>Все · {agents.length}</button>
      <button type="button" class:active={activeFilter === "working"} aria-pressed={activeFilter === "working"} onclick={() => applyFilter("working")}>В работе · {workingCount}</button>
      <button type="button" class:active={activeFilter === "review"} aria-pressed={activeFilter === "review"} onclick={() => applyFilter("review")}>На ревью · {reviewCount}</button>
      <button type="button" class:active={activeFilter === "idle"} aria-pressed={activeFilter === "idle"} onclick={() => applyFilter("idle")}>Свободны · {idleCount}</button>
    </div>

    <div class="map-viewport" aria-label="Интерактивный план офиса сверху">
      <svg
        class="floor-svg"
        id="floor-svg"
        style={"transform: scale(" + zoom + ")"}
        viewBox={`0 0 1000 ${officeHeight}`}
        role="img"
        aria-label="Единое помещение офиса Agent Forge с рабочими местами и аватарами сотрудников"
      >
        <defs>
          <pattern id="floor-grid" width="28" height="28" patternUnits="userSpaceOnUse">
            <path d="M28 0H0V28" fill="none" stroke="#e9ede8" stroke-width=".8"/>
          </pattern>
        </defs>
        <rect
          x="18"
          y="18"
          width="964"
          height={officeHeight - 36}
          rx="18"
          fill="#f6f7f2"
          stroke="#d8dfd7"
          stroke-width="2"
        />
        <rect
          x="25"
          y="25"
          width="950"
          height={officeHeight - 50}
          rx="13"
          fill="url(#floor-grid)"
        />

        {#each agents as agent, index (agent.id)}
          <g
            class="station"
            class:state-working={agent.state === "working"}
            class:state-review={agent.state === "review"}
            class:state-idle={agent.state === "idle"}
            class:selected={selectedAgentId === agent.id}
            class:is-hidden={!isVisible(agent.id)}
            data-agent={agent.id}
            data-state={agent.state}
            transform={`translate(${stationX(index)} ${stationY(index)})`}
            tabindex="0"
            role="button"
            aria-label={`Рабочее место ${agent.role}: ${agent.name}, ${agent.status}`}
            aria-pressed={selectedAgentId === agent.id}
            onclick={() => selectAgent(agent.id)}
            onkeydown={(event) => handleStationKeydown(event, agent.id)}
          >
            <circle class="chair" cx="130" cy="132" r="34"/>
            {#if agent.avatar_url}
              <clipPath id={"avatar-clip-" + agent.id}>
                <circle cx="130" cy="132" r="29"/>
              </clipPath>
              <image
                href={agent.avatar_url}
                x="101"
                y="103"
                width="58"
                height="58"
                clip-path={"url(#avatar-clip-" + agent.id + ")"}
                preserveAspectRatio="xMidYMid slice"
              />
              <circle class="avatar-outline" cx="130" cy="132" r="29"/>
            {:else}
              <circle class="avatar-placeholder" cx="130" cy="132" r="29"/>
              <text class="avatar-initials" x="130" y="138">{agent.initials}</text>
            {/if}
            <circle class="station-dot" cx="158" cy="108" r="7"/>
            <text class="station-name" x="130" y="181">{agent.name}</text>
            <text class="station-role" x="130" y="201">{agent.role}</text>
            <text class="station-status" x="130" y="219">{agent.status}</text>
          </g>
        {/each}
      </svg>
    </div>

    <div class="map-footer">
      <div class="legend" aria-label="Обозначения статусов">
        <span><i class="legend-dot working"></i>В работе</span>
        <span><i class="legend-dot review"></i>На ревью</span>
        <span><i class="legend-dot idle"></i>Свободен</span>
      </div>
      <span class="map-hint">Нажмите на сотрудника на плане</span>
    </div>
  </section>

  <aside class="office-side">
    <section class="panel team-panel" aria-labelledby="team-title">
      <div class="panel-heading team-heading">
        <div><h2 id="team-title">Команда офиса</h2><p>Сотрудники и текущие роли</p></div>
        <span class="team-count">{agents.length.toString().padStart(2, "0")}</span>
      </div>

      <div class="team-list">
        {#each agents as agent (agent.id)}
          <button
            type="button"
            class="team-row"
            class:selected={selectedAgentId === agent.id}
            class:is-hidden={!isVisible(agent.id)}
            aria-pressed={selectedAgentId === agent.id}
            onclick={() => selectAgent(agent.id)}
          >
            {#if agent.avatar_url}
              <img class="team-avatar" src={agent.avatar_url} alt={"Аватар " + agent.name} />
            {:else}
              <span class="team-avatar">{agent.initials}</span>
            {/if}
            <span class="team-info"><strong>{agent.name}</strong><small>{agent.role}</small></span>
            <span class="status-label" class:review={agent.state === "review"} class:idle={agent.state === "idle"}>{agent.status}</span>
          </button>
        {/each}
      </div>

      <div class="details" aria-live="polite">
        <div class="details-kicker">КАРТОЧКА СОТРУДНИКА</div>
        {#if selectedAgent}
          <h3>{selectedAgent.name}</h3>
          <p class="details-role">{selectedAgent.role} · {selectedAgent.status}</p>
          <div class="details-task"><strong>Текущая задача</strong><p>{selectedAgent.task}</p></div>
        {:else}
          <h3>Нет сотрудников</h3>
          <p class="details-role">Для выбранного фильтра нет доступных мест.</p>
        {/if}
      </div>
    </section>

    <section class="panel chat-panel" aria-labelledby="chat-title">
      <div class="panel-heading chat-heading">
        <div>
          <h2 id="chat-title">Чат команды</h2>
          <p>Сообщения и отчёты сотрудников по рабочим задачам</p>
        </div>
        <span class="chat-live" class:disconnected={!isConnected}>
          <i></i>{isConnected ? "LIVE" : "OFFLINE"}
        </span>
      </div>

      <div
        class="chat-history"
        bind:this={chatMessagesElement}
        aria-live="polite"
        aria-relevant="additions text"
        aria-label="История сообщений сотрудников"
      >
        {#if isLoading && events.length === 0}
          <p class="empty-events">Загружаем историю команды…</p>
        {:else if events.length}
          {#each events as event (event.id)}
            <article
              class="chat-message"
              class:failed={event.event_type.includes("failed")}
              class:completed={event.event_type.includes("completed") || event.event_type.includes("succeeded")}
            >
              <div class="chat-message-meta">
                <div class="chat-author">
                  <strong>{event.agent}</strong>
                  <small>{event.role}</small>
                </div>
                <time datetime={event.created_at}>{formatEventTime(event.created_at)}</time>
              </div>
              <p>{event.message}</p>
              <div class="chat-context">
                <span>{event.run_title}</span>
                <span>{event.step_title}</span>
                <span class="source-badge">{event.source_label}</span>
              </div>
            </article>
          {/each}
        {:else}
          <p class="empty-events">
            Сообщений пока нет. Они появятся, когда сотрудники начнут выполнять задания.
          </p>
        {/if}
      </div>
    </section>
  </aside>
</div>

<div class="connection-notice" class:disconnected={!isConnected} aria-live="polite">
  {#if loadError}
    <strong>Не удалось обновить офис.</strong> {loadError}
  {:else if isLoading && agents.length === 0}
    <strong>Загрузка сотрудников и workflow…</strong>
  {:else if isConnected}
    <strong>Данные актуальны.</strong> Состояния сотрудников поступают из Django, уведомления — через WebSocket.
  {:else}
    <strong>Нет WebSocket-соединения.</strong> Офис повторит подключение автоматически.
  {/if}
</div>

<style>
  .office-heading-tools { display: flex; align-items: center; gap: 12px; }
  .project-switcher { display: grid; gap: 4px; min-width: 190px; color: #849187; font-size: 8px; font-weight: 750; letter-spacing: .8px; }
  .project-switcher select { max-width: 280px; min-height: 34px; padding: 6px 30px 6px 10px; border: 1px solid #dfe7df; border-radius: 8px; color: #405748; background: #fff; font: 600 11px "Space Grotesk", sans-serif; }
  .office-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
  .stat-card { display: grid; gap: 7px; min-height: 104px; padding: 15px 17px; }
  .stat-card > span, .stat-card small { color: #849187; font-size: 11px; }
  .stat-card strong { color: #2d4436; font: 600 23px "Space Grotesk", sans-serif; }
  .stat-card small::before { display: inline-block; width: 6px; height: 6px; margin: 0 6px 1px 0; border-radius: 50%; background: #9eaaa1; content: ""; }
  .stat-card small.state-working::before { background: #58a879; }
  .stat-card small.state-review::before { background: #d7a34e; }
  .stat-card small.state-idle::before { background: #aab4ad; }

  .office-layout { display: grid; grid-template-columns: minmax(0, 1.8fr) minmax(285px, .85fr); align-items: start; gap: 15px; }
  .floor-panel, .team-panel, .chat-panel { min-width: 0; overflow: hidden; }
  .panel-heading { display: flex; min-height: 77px; align-items: center; justify-content: space-between; gap: 12px; padding: 15px 18px; }
  .panel-heading h2 { margin: 0; color: #34473b; font: 600 14px "Space Grotesk", sans-serif; }
  .panel-heading p { margin: 5px 0 0; color: #97a198; font-size: 10px; }

  .map-tools { display: flex; flex: 0 0 auto; align-items: center; gap: 5px; }
  .map-tools button { min-width: 29px; height: 28px; padding: 0 7px; border: 1px solid #e5ebe4; border-radius: 7px; color: #647469; background: #fff; cursor: pointer; font-size: 14px; }
  .map-tools button:hover:not(:disabled) { border-color: #c9d9cc; background: #f3f8f2; }
  .map-tools button:disabled { cursor: not-allowed; opacity: .4; }
  .map-tools .reset-zoom { padding: 0 9px; font-size: 10px; }
  .zoom-label { width: 38px; color: #7f8c82; font-size: 9px; text-align: center; }

  .filterbar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 10px 17px; border-top: 1px solid #f1f3f0; border-bottom: 1px solid #f1f3f0; }
  .filter-label { margin-right: 3px; color: #9aa59d; font-size: 9px; letter-spacing: .5px; }
  .filterbar button { padding: 6px 9px; border: 1px solid transparent; border-radius: 7px; color: #79867d; background: transparent; cursor: pointer; font-size: 9px; }
  .filterbar button:hover { background: #f4f6f3; }
  .filterbar button.active { border-color: #dce9df; color: #28694c; background: #eff6f0; font-weight: 700; }

  .map-viewport { overflow: auto; padding: 11px; background: #fafbf9; }
  .floor-svg { display: block; width: 100%; min-width: 660px; height: auto; transform-origin: top center; transition: transform .18s ease; }
  .station { cursor: pointer; transition: opacity .18s ease; }
  .station:hover .avatar-outline,
  .station.selected .avatar-outline,
  .station:hover .avatar-placeholder,
  .station.selected .avatar-placeholder { stroke: #67a47e; stroke-width: 3.2; }
  .station.is-hidden, .team-row.is-hidden { opacity: .14; pointer-events: none; }
  .chair { fill: #dce5de; stroke: #c9d5cc; stroke-width: 1.2; }
  .avatar-placeholder { fill: #477d60; stroke: #fff; stroke-width: 2.5; }
  .avatar-outline { fill: none; stroke: #fff; stroke-width: 2.5; pointer-events: none; }
  .avatar-initials { fill: #fff; font-size: 16px; font-weight: 800; text-anchor: middle; }
  .station-name { fill: #34443a; font-size: 12px; font-weight: 750; text-anchor: middle; }
  .station-role { fill: #89958d; font-size: 9px; text-anchor: middle; }
  .station-status { fill: #89958d; font-size: 9px; font-weight: 650; text-anchor: middle; }
  .station-dot { stroke: #fff; stroke-width: 2.5; }
  .state-working .station-dot { fill: #58a879; }
  .state-review .station-dot { fill: #d7a34e; }
  .state-idle .station-dot { fill: #aab4ad; }

  .map-footer { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 17px; border-top: 1px solid #edf0ed; }
  .legend { display: flex; flex-wrap: wrap; gap: 13px; }
  .legend span { display: flex; align-items: center; gap: 6px; color: #7f8b83; font-size: 9px; }
  .legend-dot { width: 7px; height: 7px; border-radius: 50%; }
  .legend-dot.working { background: #58a879; }
  .legend-dot.review { background: #d7a34e; }
  .legend-dot.idle { background: #aab4ad; }
  .map-hint { color: #a0aaa2; font-size: 9px; }

  .office-side { display: grid; gap: 15px; }
  .team-heading { min-height: 69px; }
  .team-count { display: inline-grid; width: 29px; height: 27px; place-items: center; border-radius: 8px; color: #52765a; background: #edf5eb; font-size: 10px; font-weight: 700; }
  .team-list { padding: 0 10px 8px; }
  .team-row { display: flex; width: 100%; align-items: center; gap: 9px; padding: 9px 8px; border: 1px solid transparent; border-radius: 9px; background: transparent; cursor: pointer; text-align: left; }
  .team-row:hover, .team-row.selected { border-color: #e4ece3; background: #f7faf6; }
  .team-avatar { display: grid; width: 34px; height: 34px; flex: 0 0 auto; place-items: center; border-radius: 10px; color: #397052; background: #e7f0e9; font-size: 10px; font-weight: 800; object-fit: cover; }
  .team-row:nth-child(2) .team-avatar { color: #7565a9; background: #eeeaf8; }
  .team-row:nth-child(3) .team-avatar { color: #a6783b; background: #f8eee2; }
  .team-row:nth-child(4) .team-avatar { color: #5575a5; background: #e9eff8; }
  .team-row:nth-child(5) .team-avatar { color: #806c54; background: #f1eee9; }
  .team-info { display: grid; min-width: 0; flex: 1; gap: 4px; }
  .team-info strong { overflow: hidden; color: #44564a; font-size: 10px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
  .team-info small { overflow: hidden; color: #9aa49c; font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }
  .status-label { display: inline-flex; align-items: center; gap: 5px; color: #87938b; font-size: 8px; white-space: nowrap; }
  .status-label::before { width: 6px; height: 6px; border-radius: 50%; background: #60aa7c; content: ""; }
  .status-label.review::before { background: #d7a34e; }
  .status-label.idle::before { background: #aab4ad; }

  .details { margin: 5px 15px 15px; padding: 14px; border: 1px solid #e5ece5; border-radius: 10px; background: #f8faf7; }
  .details-kicker { color: #9aa69c; font-size: 8px; font-weight: 750; letter-spacing: 1.2px; }
  .details h3 { margin: 8px 0 4px; color: #344c3b; font: 600 14px "Space Grotesk", sans-serif; }
  .details-role { margin: 0; color: #89968d; font-size: 9px; }
  .details-task { margin-top: 13px; padding-top: 11px; border-top: 1px solid #e7ece6; }
  .details-task strong { color: #69796d; font-size: 9px; }
  .details-task p { margin: 5px 0 0; color: #859188; font-size: 10px; line-height: 1.6; }

  .chat-heading { min-height: 65px; }
  .chat-live { display: inline-flex; align-items: center; gap: 6px; color: #2d7955; font-size: 8px; font-weight: 750; letter-spacing: .8px; }
  .chat-live i { width: 6px; height: 6px; border-radius: 50%; background: #58a879; }
  .chat-live.disconnected { color: #9a7950; }
  .chat-live.disconnected i { background: #d7a34e; }
  .chat-history { display: grid; align-content: start; gap: 10px; max-height: 470px; overflow-y: auto; padding: 13px; background: #fafbf9; overscroll-behavior: contain; }
  .chat-message { min-width: 0; padding: 11px 12px; border: 1px solid #e5ebe4; border-radius: 11px; background: #fff; }
  .chat-message.completed { border-color: #dceadd; background: #fcfefb; }
  .chat-message.failed { border-color: #f0deda; background: #fffdfc; }
  .chat-message-meta { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
  .chat-author { display: grid; min-width: 0; gap: 3px; }
  .chat-author strong { overflow: hidden; color: #425748; font-size: 10px; font-weight: 700; text-overflow: ellipsis; white-space: nowrap; }
  .chat-author small { color: #9aa49c; font-size: 8px; }
  .chat-message time { flex: 0 0 auto; color: #a0aaa2; font-size: 8px; }
  .chat-message > p { margin: 9px 0; color: #66766b; font-size: 10px; line-height: 1.6; overflow-wrap: anywhere; }
  .chat-context { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
  .chat-context span { max-width: 100%; overflow: hidden; padding: 4px 6px; border-radius: 5px; color: #849187; background: #f2f5f1; font-size: 8px; text-overflow: ellipsis; white-space: nowrap; }
  .chat-context .source-badge { color: #52765a; background: #edf5eb; font-weight: 700; }

  .live-badge { color: #2d7955; background: #edf7ef; }
  .live-badge i { background: #58a879; }
  .live-badge.disconnected { color: #8a7652; background: #fbf7ec; }
  .live-badge.disconnected i { background: #d7a34e; }
  .connection-notice { margin-top: 15px; padding: 12px 15px; border: 1px solid #dcebdd; border-radius: 9px; color: #52765a; background: #f2f8f1; font-size: 11px; line-height: 1.55; }
  .connection-notice.disconnected { border-color: #eee4cb; color: #8a7652; background: #fbf7ec; }
  .empty-events { margin: 0; padding: 20px 8px; color: #98a39b; font-size: 10px; line-height: 1.6; text-align: center; }

  @media (max-width: 1120px) {
    .office-layout { grid-template-columns: minmax(0, 1.4fr) minmax(260px, .9fr); }
    .team-row { gap: 7px; padding-inline: 5px; }
    .status-label { font-size: 7px; }
  }
  @media (max-width: 900px) {
    .office-layout { grid-template-columns: 1fr; }
    .office-side { grid-template-columns: 1.2fr 1fr; align-items: start; }
    .floor-svg { min-width: 720px; }
  }
  @media (max-width: 640px) {
    .office-heading-tools { align-items: flex-end; flex-direction: column-reverse; gap: 8px; }
    .project-switcher { min-width: 150px; }
    .project-switcher select { max-width: 210px; }
    .office-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .stat-card { min-height: 88px; padding: 12px; }
    .panel-heading { align-items: flex-start; flex-direction: column; }
    .map-tools { align-self: flex-end; }
    .office-side { grid-template-columns: 1fr; }
    .chat-history { max-height: 400px; }
    .floor-svg { min-width: 660px; }
    .map-viewport { padding: 6px; }
    .map-hint { display: none; }
  }


  @media (min-width: 1200px) {
    .page-heading {
      margin-bottom: 30px;
    }

    .page-heading h1 {
      font-size: clamp(30px, 2.4vw, 40px);
    }

    .eyebrow {
      font-size: 11px;
    }

    .office-stats {
      gap: 18px;
      margin-bottom: 20px;
    }

    .stat-card {
      min-height: 120px;
      gap: 9px;
      padding: 19px 22px;
    }

    .stat-card > span,
    .stat-card small {
      font-size: 13px;
    }

    .stat-card strong {
      font-size: 29px;
    }

    .stat-card small::before {
      width: 7px;
      height: 7px;
    }

    .office-layout {
      grid-template-columns: minmax(0, 2.05fr) minmax(360px, .95fr);
      gap: 22px;
    }

    .panel-heading {
      min-height: 88px;
      padding: 18px 22px;
    }

    .panel-heading h2 {
      font-size: 17px;
    }

    .panel-heading p {
      font-size: 12px;
    }

    .map-tools {
      gap: 7px;
    }

    .map-tools button {
      min-width: 36px;
      height: 36px;
      font-size: 17px;
    }

    .map-tools .reset-zoom {
      font-size: 12px;
    }

    .zoom-label {
      width: 44px;
      font-size: 11px;
    }

    .filterbar {
      gap: 9px;
      padding: 13px 21px;
    }

    .filter-label {
      font-size: 10px;
    }

    .filterbar button {
      padding: 8px 12px;
      font-size: 11px;
    }

    .map-viewport {
      padding: 16px;
    }

    .floor-svg {
      min-width: 0;
    }

    .office-layout {
      grid-template-columns: minmax(0, 2.3fr) minmax(380px, 1fr);
      gap: 24px;
    }

    .stat-card {
      min-height: 128px;
      padding: 22px 24px;
    }

    .stat-card > span,
    .stat-card small {
      font-size: 14px;
    }

    .stat-card strong {
      font-size: 32px;
    }

    .panel-heading {
      min-height: 92px;
      padding: 20px 24px;
    }

    .filterbar button {
      padding: 9px 13px;
      font-size: 12px;
    }

    .team-avatar {
      width: 46px;
      height: 46px;
      font-size: 13px;
    }

    .team-info strong {
      font-size: 13px;
    }

    .team-info small {
      font-size: 11px;
    }

    .status-label {
      font-size: 10px;
    }

    .chat-history {
      max-height: 660px;
    }

    .chat-message > p {
      font-size: 13px;
    }

    .avatar-initials {
      font-size: 16px;
    }

    .station-name {
      font-size: 12px;
    }

    .station-role,
    .station-status {
      font-size: 9px;
    }

    .map-footer {
      gap: 14px;
      padding: 15px 21px;
    }

    .legend {
      gap: 17px;
    }

    .legend span,
    .map-hint {
      font-size: 11px;
    }

    .legend-dot {
      width: 9px;
      height: 9px;
    }

    .office-side {
      gap: 18px;
    }

    .team-heading {
      min-height: 80px;
    }

    .team-count {
      width: 34px;
      height: 32px;
      font-size: 12px;
    }

    .team-list {
      padding: 0 14px 11px;
    }

    .team-row {
      gap: 12px;
      padding: 12px 10px;
    }

    .team-avatar {
      width: 42px;
      height: 42px;
      border-radius: 12px;
      font-size: 12px;
    }

    .team-info {
      gap: 5px;
    }

    .team-info strong {
      font-size: 12px;
    }

    .team-info small {
      font-size: 10px;
    }

    .status-label {
      gap: 6px;
      font-size: 9px;
    }

    .status-label::before {
      width: 7px;
      height: 7px;
    }

    .details {
      margin: 7px 18px 18px;
      padding: 18px;
    }

    .details-kicker {
      font-size: 9px;
    }

    .details h3 {
      font-size: 17px;
    }

    .details-role {
      font-size: 11px;
    }

    .details-task {
      margin-top: 16px;
      padding-top: 14px;
    }

    .details-task strong {
      font-size: 11px;
    }

    .details-task p {
      font-size: 12px;
    }

    .chat-heading {
      min-height: 80px;
    }

    .chat-live {
      gap: 8px;
      font-size: 10px;
    }

    .chat-live i {
      width: 8px;
      height: 8px;
    }

    .chat-history {
      max-height: 620px;
      gap: 12px;
      padding: 17px;
    }

    .chat-message {
      padding: 14px 16px;
    }

    .chat-author {
      gap: 4px;
    }

    .chat-author strong {
      font-size: 12px;
    }

    .chat-author small,
    .chat-message time {
      font-size: 10px;
    }

    .chat-message > p {
      margin: 11px 0;
      font-size: 12px;
      line-height: 1.7;
    }

    .chat-context {
      gap: 7px;
    }

    .chat-context span {
      padding: 5px 8px;
      font-size: 9px;
    }

    .connection-notice {
      margin-top: 18px;
      padding: 15px 19px;
      font-size: 12px;
    }

    .empty-events {
      padding: 24px 10px;
      font-size: 12px;
    }
  }

</style>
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
  type OfficeSnapshot = {
    agents: Agent[];
    events: OfficeEvent[];
    counts: { total: number; working: number; review: number; idle: number };
  };

  let agents = $state<Agent[]>([]);
  let events = $state<OfficeEvent[]>([]);
  let activeFilter: "all" | AgentState = $state("all");
  let selectedAgentId: AgentId | null = $state(null);
  let zoom = $state(1);
  let isConnected = $state(false);
  let isLoading = $state(true);
  let loadError = $state("");
  let chatMessagesElement: HTMLDivElement | undefined;

  const selectedAgent: Agent | undefined = $derived(
    agents.find((agent) => agent.id === selectedAgentId)
  );
  const workingCount = $derived(agents.filter((agent) => agent.state === "working").length);
  const reviewCount = $derived(agents.filter((agent) => agent.state === "review").length);
  const idleCount = $derived(agents.filter((agent) => agent.state === "idle").length);

  function agentById(id: AgentId): Agent | undefined {
    return agents.find((agent) => agent.id === id);
  }

  function getAgentState(id: AgentId): AgentState {
    return agentById(id)?.state ?? "idle";
  }

  async function refreshOffice(): Promise<void> {
    const keepChatAtBottom = chatMessagesElement
      ? chatMessagesElement.scrollHeight -
        chatMessagesElement.scrollTop -
        chatMessagesElement.clientHeight < 80
      : true;

    try {
      const response = await fetch("/api/v1/office/", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      if (!response.ok) {
        throw new Error("Не удалось загрузить состояние офиса (" + response.status + ").");
      }

      const snapshot: OfficeSnapshot = await response.json();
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

  function selectAgent(id: AgentId): void {
    if (id === "project-manager") {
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
  <title>Офис разработки — Agent Forge</title>
  <meta name="description" content="План офиса Agent Forge с текущими состояниями AI-сотрудников и workflow." />
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / OFFICE</div>
    <h1>Офис разработки</h1>
    <p>Рабочее пространство AI-команды: от архитектуры до подготовки релиза.</p>
  </div>
  <span class="environment-badge live-badge" class:disconnected={!isConnected}><i></i> {isConnected ? "LIVE OFFICE" : "RECONNECTING"}</span>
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
        <h2 id="floor-title">План помещения</h2>
        <p>Выберите рабочее место, чтобы посмотреть задачу сотрудника.</p>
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
      <svg class="floor-svg" id="floor-svg" style={"transform: scale(" + zoom + ")"} viewBox="0 0 1000 600" role="img" aria-label="План офиса Agent Forge сверху: переговорная, зона фокусной работы, кухня и рабочие места">
              <defs>
                <pattern id="floor-grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" stroke="#e9ede8" stroke-width=".8"/></pattern>
                <filter id="desk-shadow" x="-20%" y="-25%" width="140%" height="160%"><feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#293d30" flood-opacity=".08"/></filter>
              </defs>
              <rect x="18" y="18" width="964" height="564" rx="18" fill="#f6f7f2" stroke="#d8dfd7" stroke-width="2"/>
              <rect x="25" y="25" width="950" height="550" rx="13" fill="url(#floor-grid)"/>

              <!-- Переговорная -->
              <rect x="42" y="43" width="223" height="183" rx="10" fill="#eef2ec" stroke="#d7dfd6" stroke-width="1.5"/>
              <text x="57" y="65" class="room-number">01 / MEETING</text>
              <text x="57" y="84" class="room-label">ПЕРЕГОВОРНАЯ</text>
              <rect x="91" y="111" width="124" height="68" rx="23" fill="#d8c8ad" stroke="#c6b597" stroke-width="1.5"/>
              <rect x="104" y="121" width="98" height="48" rx="16" fill="#e8dcc7"/>
              <circle cx="83" cy="119" r="10" fill="#d2ddd3" stroke="#bdcbbf"/>
              <circle cx="83" cy="169" r="10" fill="#d2ddd3" stroke="#bdcbbf"/>
              <circle cx="223" cy="119" r="10" fill="#d2ddd3" stroke="#bdcbbf"/>
              <circle cx="223" cy="169" r="10" fill="#d2ddd3" stroke="#bdcbbf"/>
              <rect x="139" y="95" width="27" height="10" rx="4" fill="#c8d7ca"/>
              <path d="M151 95v-13m-7 5 7-6 7 6" stroke="#8da997" fill="none" stroke-width="1.5"/>
              <g transform="translate(51 187)"><circle cx="9" cy="8" r="8" fill="#9eb69f"/><path d="M9 1 7-8M9 2 2-5M9 2 16-5" stroke="#6f9a7a" stroke-width="2"/><rect x="2" y="14" width="14" height="8" rx="2" fill="#c5ad8d"/></g>

              <!-- Комната фокуса -->
              <rect x="42" y="244" width="223" height="126" rx="10" fill="#f0f1ec" stroke="#d7dfd6" stroke-width="1.5"/>
              <text x="57" y="266" class="room-number">02 / FOCUS</text>
              <text x="57" y="285" class="room-label">ТИХАЯ ЗОНА</text>
              <rect x="60" y="301" width="84" height="49" rx="7" fill="#dce6dc" stroke="#c9d6ca"/>
              <rect x="157" y="301" width="84" height="49" rx="7" fill="#dce6dc" stroke="#c9d6ca"/>
              <rect x="71" y="310" width="62" height="25" rx="4" fill="#f8faf7" stroke="#cbd7cd"/>
              <rect x="168" y="310" width="62" height="25" rx="4" fill="#f8faf7" stroke="#cbd7cd"/>
              <circle cx="102" cy="343" r="5" fill="#a2b7a5"/><circle cx="199" cy="343" r="5" fill="#a2b7a5"/>
              <path d="M151 295v60" stroke="#d6ded5" stroke-dasharray="3 4"/>

              <!-- Кухня -->
              <rect x="42" y="388" width="223" height="165" rx="10" fill="#f1eee7" stroke="#ddd8cb" stroke-width="1.5"/>
              <text x="57" y="410" class="room-number">03 / BREAK AREA</text>
              <text x="57" y="429" class="room-label">КУХНЯ И ОТДЫХ</text>
              <rect x="60" y="448" width="185" height="26" rx="6" fill="#d7d0c2" stroke="#c7bead"/>
              <rect x="72" y="453" width="36" height="16" rx="3" fill="#ede8dd"/>
              <rect x="119" y="453" width="38" height="16" rx="3" fill="#ede8dd"/>
              <rect x="169" y="453" width="60" height="16" rx="3" fill="#c4d3c6"/>
              <circle cx="196" cy="461" r="5" fill="#8da995"/>
              <rect x="87" y="491" width="110" height="42" rx="12" fill="#d9c4aa" stroke="#c7b296"/>
              <rect x="98" y="498" width="88" height="28" rx="9" fill="#eadcc8"/>
              <rect x="70" y="492" width="12" height="31" rx="5" fill="#d4bd9e"/>
              <g transform="translate(218 510)"><circle cx="7" cy="0" r="7" fill="#9bb49a"/><path d="M7-3 1-14M7-3 14-15M7-3 20-7M7-3-3-9" stroke="#6e9b78" stroke-width="2"/><rect x="0" y="8" width="14" height="9" rx="3" fill="#c1a988"/></g>

              <!-- Основная инженерная зона -->
              <rect x="288" y="43" width="672" height="510" rx="10" fill="#f8f9f5" stroke="#d7dfd6" stroke-width="1.5"/>
              <text x="309" y="68" class="room-number">04 / ENGINEERING FLOOR</text>
              <text x="309" y="88" class="room-label">РАБОЧАЯ ЗОНА РАЗРАБОТКИ</text>
              <path d="M305 98H943" stroke="#e3e9e2" stroke-width="1" stroke-dasharray="3 5"/>
              <path d="M305 282H943" stroke="#e8ece6" stroke-width="1" stroke-dasharray="3 5"/>

              <!-- Растения и общий инвентарь -->
              <g transform="translate(914 112)"><ellipse cx="0" cy="0" rx="13" ry="9" fill="#9db79d"/><path d="M0 1-9-14M0 1 1-18M0 1 11-13M0 1 16-4M0 1-16-4" stroke="#6d9977" stroke-width="3" stroke-linecap="round"/><rect x="-8" y="10" width="16" height="12" rx="3" fill="#c5ad8c"/></g>
              <g transform="translate(916 482)"><ellipse cx="0" cy="0" rx="12" ry="8" fill="#a6bea2"/><path d="M0 1-11-12M0 1 1-16M0 1 12-12M0 1 15-2" stroke="#739b78" stroke-width="3" stroke-linecap="round"/><rect x="-8" y="9" width="16" height="11" rx="3" fill="#c5ad8c"/></g>
              <rect x="847" y="463" width="48" height="34" rx="8" fill="#ded4c3" stroke="#ccbea8"/>
              <rect x="854" y="470" width="34" height="20" rx="5" fill="#eee8dd"/>
              <text x="871" y="484" fill="#8f806c" font-size="7" text-anchor="middle">LOUNGE</text>

              <!-- Стол архитектора -->
              <g class="station" class:state-working={getAgentState("architect") === "working"} class:state-review={getAgentState("architect") === "review"} class:state-idle={getAgentState("architect") === "idle"} class:selected={selectedAgentId === "architect"} class:is-hidden={!isVisible("architect")} data-agent="architect" data-state={getAgentState("architect")} tabindex="0" role="button" aria-label={"Рабочее место архитектора: " + (agentById("architect")?.name ?? "architect")} aria-pressed={selectedAgentId === "architect"} onclick={() => selectAgent("architect")} onkeydown={(event) => handleStationKeydown(event, "architect")}>
                <rect class="desk-top" x="318" y="119" width="174" height="78" rx="9" filter="url(#desk-shadow)"/>
                <rect class="monitor" x="373" y="130" width="64" height="37" rx="4"/>
                <rect class="monitor-screen" x="378" y="135" width="54" height="26" rx="2"/>
                <path d="M383 143h17m-17 5h31m-31 5h23" stroke="#e7f0e8" stroke-width="2" stroke-linecap="round"/>
                <rect x="390" y="168" width="30" height="3" rx="1.5" fill="#c2cec4"/>
                <rect class="keyboard" x="377" y="177" width="56" height="8" rx="3"/>
                <circle class="chair" cx="405" cy="214" r="17"/>
                <circle class="avatar-ring" cx="405" cy="211" r="14"/>
                <circle class="avatar-face" cx="405" cy="207" r="5"/>
                <path class="avatar-body" d="M395 217q10-13 20 0v3h-20z"/>
                <text class="avatar-initials" x="405" y="232">{agentById("architect")?.initials ?? "AR"}</text>
                <circle class="station-dot" cx="480" cy="129" r="5"/>
                <text class="station-name" x="405" y="246">{agentById("architect")?.name ?? "Architect"}</text>
                <text class="station-role" x="405" y="260">{agentById("architect")?.role ?? "Архитектор"}</text>
              </g>

              <!-- Стол разработчика -->
              <g class="station" class:state-working={getAgentState("developer") === "working"} class:state-review={getAgentState("developer") === "review"} class:state-idle={getAgentState("developer") === "idle"} class:selected={selectedAgentId === "developer"} class:is-hidden={!isVisible("developer")} data-agent="developer" data-state={getAgentState("developer")} tabindex="0" role="button" aria-label={"Рабочее место разработчика: " + (agentById("developer")?.name ?? "developer")} aria-pressed={selectedAgentId === "developer"} onclick={() => selectAgent("developer")} onkeydown={(event) => handleStationKeydown(event, "developer")}>
                <rect class="desk-top" x="513" y="119" width="174" height="78" rx="9" filter="url(#desk-shadow)"/>
                <rect class="monitor" x="568" y="130" width="64" height="37" rx="4"/>
                <rect class="monitor-screen" x="573" y="135" width="54" height="26" rx="2"/>
                <path d="M578 142h15m-15 5h34m-34 5h25m-25 5h17" stroke="#e7f0e8" stroke-width="2" stroke-linecap="round"/>
                <rect x="585" y="168" width="30" height="3" rx="1.5" fill="#c2cec4"/>
                <rect class="keyboard" x="572" y="177" width="56" height="8" rx="3"/>
                <circle class="chair" cx="600" cy="214" r="17"/>
                <circle class="avatar-ring" cx="600" cy="211" r="14"/>
                <circle class="avatar-face" cx="600" cy="207" r="5"/>
                <path class="avatar-body" d="M590 217q10-13 20 0v3h-20z" fill="#7765a8"/>
                <text class="avatar-initials" x="600" y="232">{agentById("developer")?.initials ?? "DV"}</text>
                <circle class="station-dot" cx="675" cy="129" r="5"/>
                <text class="station-name" x="600" y="246">{agentById("developer")?.name ?? "Developer"}</text>
                <text class="station-role" x="600" y="260">{agentById("developer")?.role ?? "Python-разработчик"}</text>
              </g>

              <!-- Стол ревьюера -->
              <g class="station" class:state-working={getAgentState("reviewer") === "working"} class:state-review={getAgentState("reviewer") === "review"} class:state-idle={getAgentState("reviewer") === "idle"} class:selected={selectedAgentId === "reviewer"} class:is-hidden={!isVisible("reviewer")} data-agent="reviewer" data-state={getAgentState("reviewer")} tabindex="0" role="button" aria-label={"Рабочее место ревьюера: " + (agentById("reviewer")?.name ?? "reviewer")} aria-pressed={selectedAgentId === "reviewer"} onclick={() => selectAgent("reviewer")} onkeydown={(event) => handleStationKeydown(event, "reviewer")}>
                <rect class="desk-top" x="708" y="119" width="174" height="78" rx="9" filter="url(#desk-shadow)"/>
                <rect class="monitor" x="763" y="130" width="64" height="37" rx="4"/>
                <rect class="monitor-screen" x="768" y="135" width="54" height="26" rx="2" fill="#dfc89e"/>
                <path d="M773 142h32m-32 5h21m-21 5h34m-34 5h24" stroke="#fff4df" stroke-width="2" stroke-linecap="round"/>
                <rect x="780" y="168" width="30" height="3" rx="1.5" fill="#c2cec4"/>
                <rect class="keyboard" x="767" y="177" width="56" height="8" rx="3"/>
                <circle class="chair" cx="795" cy="214" r="17"/>
                <circle class="avatar-ring" cx="795" cy="211" r="14"/>
                <circle class="avatar-face" cx="795" cy="207" r="5"/>
                <path class="avatar-body" d="M785 217q10-13 20 0v3h-20z" fill="#ae844d"/>
                <text class="avatar-initials" x="795" y="232">{agentById("reviewer")?.initials ?? "RV"}</text>
                <circle class="station-dot" cx="870" cy="129" r="5"/>
                <text class="station-name" x="795" y="246">{agentById("reviewer")?.name ?? "Reviewer"}</text>
                <text class="station-role" x="795" y="260">{agentById("reviewer")?.role ?? "Code Reviewer"}</text>
              </g>

              <!-- Рабочее место директора -->
              <g class="station" class:state-working={getAgentState("director") === "working"} class:state-review={getAgentState("director") === "review"} class:state-idle={getAgentState("director") === "idle"} class:selected={selectedAgentId === "director"} class:is-hidden={!isVisible("director")} data-agent="director" data-state={getAgentState("director")} tabindex="0" role="button" aria-label="Открыть профиль директора или список сотрудников" aria-pressed={selectedAgentId === "director"} onclick={() => selectAgent("director")} onkeydown={(event) => handleStationKeydown(event, "director")}>
                <rect class="desk-top" x="300" y="316" width="96" height="78" rx="9" filter="url(#desk-shadow)"/>
                <rect class="monitor" x="323" y="327" width="50" height="32" rx="4"/>
                <rect class="monitor-screen" x="327" y="331" width="42" height="22" rx="2" fill="#c7d8c8"/>
                <path d="M332 338h30m-30 5h22" stroke="#edf5ed" stroke-width="2" stroke-linecap="round"/>
                <rect x="339" y="360" width="18" height="3" rx="1.5" fill="#c2cec4"/>
                <rect class="keyboard" x="327" y="370" width="42" height="7" rx="3"/>
                <circle class="chair" cx="348" cy="411" r="15"/>
                <circle class="avatar-ring" cx="348" cy="408" r="13"/>
                <circle class="avatar-face" cx="348" cy="404" r="5"/>
                <path class="avatar-body" d="M338 414q10-13 20 0v3h-20z" fill="#52765a"/>
                <text class="avatar-initials" x="348" y="429">{agentById("director")?.initials ?? "ДИ"}</text>
                <circle class="station-dot" cx="383" cy="326" r="5"/>
                <text class="station-name" x="348" y="443">{agentById("director")?.name ?? "Директор"}</text>
                <text class="station-role" x="348" y="457">{agentById("director")?.role ?? "Директор компании"}</text>
              </g>

              <!-- Стол тестировщика -->
              <g class="station" class:state-working={getAgentState("tester") === "working"} class:state-review={getAgentState("tester") === "review"} class:state-idle={getAgentState("tester") === "idle"} class:selected={selectedAgentId === "tester"} class:is-hidden={!isVisible("tester")} data-agent="tester" data-state={getAgentState("tester")} tabindex="0" role="button" aria-label={"Рабочее место тестировщика: " + (agentById("tester")?.name ?? "tester")} aria-pressed={selectedAgentId === "tester"} onclick={() => selectAgent("tester")} onkeydown={(event) => handleStationKeydown(event, "tester")}>
                <rect class="desk-top" x="410" y="316" width="174" height="78" rx="9" filter="url(#desk-shadow)"/>
                <rect class="monitor" x="465" y="327" width="64" height="37" rx="4"/>
                <rect class="monitor-screen" x="470" y="332" width="54" height="26" rx="2" fill="#b5c5df"/>
                <path d="M475 339h32m-32 5h25m-25 5h34m-34 5h18" stroke="#eff4fb" stroke-width="2" stroke-linecap="round"/>
                <rect x="482" y="365" width="30" height="3" rx="1.5" fill="#c2cec4"/>
                <rect class="keyboard" x="469" y="374" width="56" height="8" rx="3"/>
                <circle class="chair" cx="497" cy="411" r="17"/>
                <circle class="avatar-ring" cx="497" cy="408" r="14"/>
                <circle class="avatar-face" cx="497" cy="404" r="5"/>
                <path class="avatar-body" d="M487 414q10-13 20 0v3h-20z" fill="#5b7ea9"/>
                <text class="avatar-initials" x="497" y="429">{agentById("tester")?.initials ?? "QA"}</text>
                <circle class="station-dot" cx="572" cy="326" r="5"/>
                <text class="station-name" x="497" y="443">{agentById("tester")?.name ?? "QA Engineer"}</text>
                <text class="station-role" x="497" y="457">{agentById("tester")?.role ?? "Тестировщик"}</text>
              </g>

              <!-- Стол менеджера релизов -->
              <g class="station" class:state-working={getAgentState("release") === "working"} class:state-review={getAgentState("release") === "review"} class:state-idle={getAgentState("release") === "idle"} class:selected={selectedAgentId === "release"} class:is-hidden={!isVisible("release")} data-agent="release" data-state={getAgentState("release")} tabindex="0" role="button" aria-label={"Рабочее место координатора: " + (agentById("release")?.name ?? "release")} aria-pressed={selectedAgentId === "release"} onclick={() => selectAgent("release")} onkeydown={(event) => handleStationKeydown(event, "release")}>
                <rect class="desk-top" x="605" y="316" width="174" height="78" rx="9" filter="url(#desk-shadow)"/>
                <rect class="monitor" x="660" y="327" width="64" height="37" rx="4"/>
                <rect class="monitor-screen" x="665" y="332" width="54" height="26" rx="2" fill="#d8ded9"/>
                <path d="M670 339h42m-42 5h28m-28 5h36" stroke="#f8faf8" stroke-width="2" stroke-linecap="round"/>
                <rect x="672" y="365" width="40" height="3" rx="1.5" fill="#c2cec4"/>
                <rect class="keyboard" x="664" y="374" width="56" height="8" rx="3"/>
                <circle class="chair" cx="692" cy="411" r="17"/>
                <circle class="avatar-ring" cx="692" cy="408" r="14"/>
                <circle class="avatar-face" cx="692" cy="404" r="5"/>
                <path class="avatar-body" d="M682 414q10-13 20 0v3h-20z" fill="#927e64"/>
                <text class="avatar-initials" x="692" y="429">{agentById("release")?.initials ?? "RM"}</text>
                <circle class="station-dot" cx="767" cy="326" r="5"/>
                <text class="station-name" x="692" y="443">{agentById("release")?.name ?? "Release Manager"}</text>
                <text class="station-role" x="692" y="457">{agentById("release")?.role ?? "Координатор релизов"}</text>
              </g>

              <!-- Рабочее место Project Manager -->
              <g class="station" class:state-working={getAgentState("project-manager") === "working"} class:state-review={getAgentState("project-manager") === "review"} class:state-idle={getAgentState("project-manager") === "idle"} class:selected={selectedAgentId === "project-manager"} class:is-hidden={!isVisible("project-manager")} data-agent="project-manager" data-state={getAgentState("project-manager")} tabindex="0" role="button" aria-label="Открыть проекты Project Manager" aria-pressed={selectedAgentId === "project-manager"} onclick={() => selectAgent("project-manager")} onkeydown={(event) => handleStationKeydown(event, "project-manager")}>
                <rect class="desk-top" x="796" y="316" width="148" height="78" rx="9" filter="url(#desk-shadow)"/>
                <rect class="monitor" x="838" y="327" width="64" height="37" rx="4"/>
                <rect class="monitor-screen" x="843" y="332" width="54" height="26" rx="2" fill="#d8ded9"/>
                <path d="M848 339h42m-42 5h28m-28 5h36" stroke="#f8faf8" stroke-width="2" stroke-linecap="round"/>
                <rect x="847" y="365" width="46" height="3" rx="1.5" fill="#c2cec4"/>
                <rect class="keyboard" x="842" y="374" width="56" height="8" rx="3"/>
                <circle class="chair" cx="870" cy="411" r="17"/>
                <circle class="avatar-ring" cx="870" cy="408" r="14"/>
                <circle class="avatar-face" cx="870" cy="404" r="5"/>
                <path class="avatar-body" d="M860 414q10-13 20 0v3h-20z" fill="#52765a"/>
                <text class="avatar-initials" x="870" y="429">{agentById("project-manager")?.initials ?? "PM"}</text>
                <circle class="station-dot" cx="930" cy="326" r="5"/>
                <text class="station-name" x="870" y="443">{agentById("project-manager")?.name ?? "Project Manager"}</text>
                <text class="station-role" x="870" y="457">{agentById("project-manager")?.role ?? "Менеджер проектов"}</text>
              </g>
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
  .room-label { fill: #9aa59d; font-size: 10px; font-weight: 750; letter-spacing: 1.5px; }
  .room-number { fill: #b1bab3; font-size: 8px; font-weight: 700; letter-spacing: 1px; }
  .station { cursor: pointer; transition: opacity .18s ease; }
  .station:hover .desk-top, .station.selected .desk-top { stroke: #67a47e; stroke-width: 2.4; }
  .station.selected .avatar-ring { stroke: #27765a; stroke-width: 3; }
  .station.is-hidden, .team-row.is-hidden { opacity: .14; pointer-events: none; }
  .desk-top { fill: #fff; stroke: #dbe2dc; stroke-width: 1.4; }
  .monitor { fill: #e4ebe6; stroke: #cdd8d0; stroke-width: 1; }
  .monitor-screen { fill: #9eb9a6; }
  .keyboard { fill: #eff2ee; stroke: #dce2dc; stroke-width: .8; }
  .chair { fill: #dce5de; stroke: #c9d5cc; stroke-width: 1; }
  .avatar-ring { fill: #f5f7f4; stroke: #d6e0d8; stroke-width: 1.5; }
  .avatar-face { fill: #e3b996; }
  .avatar-body { fill: #477d60; }
  .avatar-initials { fill: #fff; font-size: 8px; font-weight: 800; text-anchor: middle; }
  .station-name { fill: #34443a; font-size: 10px; font-weight: 750; text-anchor: middle; }
  .station-role { fill: #89958d; font-size: 8px; text-anchor: middle; }
  .station-dot { stroke: #fff; stroke-width: 2; }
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
</style>
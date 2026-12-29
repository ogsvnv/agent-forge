import { a as head, f as escape_html, i as ensure_array_like, l as attr, n as attr_style, r as derived, t as attr_class } from "../../../chunks/server2.js";
import "../../../chunks/navigation.js";
import { t as tick } from "../../../chunks/index-server.js";
// src/routes/office/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let projects = [];
		let selectedProjectId = "";
		let agents = [];
		let events = [];
		let activeFilter = "all";
		let selectedAgentId = null;
		let zoom = 1;
		let isLoading = true;
		let loadError = "";
		const selectedProject = derived(() => projects.find((project) => project.id === selectedProjectId));
		const selectedAgent = derived(() => agents.find((agent) => agent.id === selectedAgentId));
		const workingCount = derived(() => agents.filter((agent) => agent.state === "working").length);
		const reviewCount = derived(() => agents.filter((agent) => agent.state === "review").length);
		const idleCount = derived(() => agents.filter((agent) => agent.state === "idle").length);
		const officeHeight = derived(() => Math.max(600, 88 + Math.ceil(agents.length / 3) * 240 + 70));
		function stationX(index) {
			const rowStart = Math.floor(index / 3) * 3;
			const rowSize = Math.min(3, agents.length - rowStart);
			return (1e3 - (rowSize * 260 + (rowSize - 1) * 58)) / 2 + index % 3 * 318;
		}
		function stationY(index) {
			return 88 + Math.floor(index / 3) * 240;
		}
		function agentById(id) {
			return agents.find((agent) => agent.id === id);
		}
		async function refreshOffice() {
			try {
				const query = selectedProjectId ? "?project_id=" + encodeURIComponent(selectedProjectId) : "";
				const response = await fetch("/api/v1/office/" + query, {
					headers: { Accept: "application/json" },
					cache: "no-store"
				});
				if (!response.ok) throw new Error("Не удалось загрузить состояние офиса (" + response.status + ").");
				const snapshot = await response.json();
				projects = snapshot.projects ?? [];
				if (!selectedProjectId && snapshot.selected_project) selectedProjectId = snapshot.selected_project.id;
				agents = snapshot.agents;
				events = snapshot.events.reverse();
				if (!agents.some((agent) => agent.id === selectedAgentId)) selectedAgentId = agents[0]?.id ?? null;
				loadError = "";
				await /* @__PURE__ */ tick();
			} catch (error) {
				loadError = error instanceof Error ? error.message : "Ошибка загрузки офиса.";
			} finally {
				isLoading = false;
			}
		}
		function changeProject(projectId) {
			if (!projectId || projectId === selectedProjectId) return;
			selectedProjectId = projectId;
			activeFilter = "all";
			selectedAgentId = null;
			zoom = 1;
			refreshOffice();
		}
		function isVisible(id) {
			const agent = agentById(id);
			return Boolean(agent) && (activeFilter === "all" || agent?.state === activeFilter);
		}
		function formatEventTime(value) {
			return new Date(value).toLocaleString("ru-RU", {
				day: "2-digit",
				month: "short",
				hour: "2-digit",
				minute: "2-digit"
			});
		}
		head("m1t5t5", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="План офиса Agent Forge с текущими состояниями AI-сотрудников и workflow."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>${escape_html(selectedProject() ? selectedProject().name + " — Офис Agent Forge" : "Офис разработки — Agent Forge")}</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading svelte-m1t5t5"><div><div class="eyebrow svelte-m1t5t5">AGENT FORGE / OFFICE</div> <h1 class="svelte-m1t5t5">Офис разработки</h1> <p>Рабочее пространство AI-команды: от архитектуры до подготовки релиза.</p></div> <div class="office-heading-tools svelte-m1t5t5">`);
		if (projects.length) {
			$$renderer.push(`<!--[0--><label class="project-switcher svelte-m1t5t5"><span>ПРОЕКТ</span> `);
			$$renderer.select({
				"aria-label": "Выбрать проект",
				value: selectedProjectId,
				onchange: (event) => changeProject(event.currentTarget.value),
				class: ""
			}, ($$renderer) => {
				$$renderer.push(`<!--[-->`);
				const each_array = ensure_array_like(projects);
				for (let $$index = 0, $$length = each_array.length; $$index < $$length; $$index++) {
					let project = each_array[$$index];
					$$renderer.option({ value: project.id }, ($$renderer) => {
						$$renderer.push(`${escape_html(project.name)}`);
					});
				}
				$$renderer.push(`<!--]-->`);
			}, "svelte-m1t5t5");
			$$renderer.push(`</label>`);
		} else $$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <span${attr_class("environment-badge live-badge svelte-m1t5t5", void 0, { "disconnected": true })}><i class="svelte-m1t5t5"></i> ${escape_html("RECONNECTING")}</span></div></section> <section class="office-stats svelte-m1t5t5" aria-label="Состояние команды"><article class="panel stat-card svelte-m1t5t5"><span class="svelte-m1t5t5">Сотрудников</span><strong class="svelte-m1t5t5">${escape_html(agents.length)}</strong><small class="svelte-m1t5t5">Все рабочие места</small></article> <article class="panel stat-card svelte-m1t5t5"><span class="svelte-m1t5t5">В работе</span><strong class="svelte-m1t5t5">${escape_html(workingCount())}</strong><small class="state-working svelte-m1t5t5">Выполняют задачи</small></article> <article class="panel stat-card svelte-m1t5t5"><span class="svelte-m1t5t5">На ревью</span><strong class="svelte-m1t5t5">${escape_html(reviewCount())}</strong><small class="state-review svelte-m1t5t5">Проверка результата</small></article> <article class="panel stat-card svelte-m1t5t5"><span class="svelte-m1t5t5">Свободны</span><strong class="svelte-m1t5t5">${escape_html(idleCount())}</strong><small class="state-idle svelte-m1t5t5">Ожидают задачу</small></article></section> <div class="office-layout svelte-m1t5t5"><section class="panel floor-panel svelte-m1t5t5" aria-labelledby="floor-title"><div class="panel-heading svelte-m1t5t5"><div><h2 id="floor-title" class="svelte-m1t5t5">${escape_html(selectedProject()?.name ?? "Офис разработки")}</h2></div> <div class="map-tools svelte-m1t5t5" aria-label="Масштаб плана"><button type="button" aria-label="Уменьшить"${attr("disabled", zoom <= .8, true)} class="svelte-m1t5t5">−</button> <span class="zoom-label svelte-m1t5t5">${escape_html(Math.round(zoom * 100))}%</span> <button type="button" aria-label="Увеличить"${attr("disabled", zoom >= 1.3, true)} class="svelte-m1t5t5">+</button> <button type="button" class="reset-zoom svelte-m1t5t5">Сброс</button></div></div> <div class="filterbar svelte-m1t5t5" aria-label="Фильтр сотрудников"><span class="filter-label svelte-m1t5t5">ПОКАЗАТЬ:</span> <button type="button"${attr("aria-pressed", activeFilter === "all")}${attr_class("svelte-m1t5t5", void 0, { "active": activeFilter === "all" })}>Все · ${escape_html(agents.length)}</button> <button type="button"${attr("aria-pressed", activeFilter === "working")}${attr_class("svelte-m1t5t5", void 0, { "active": activeFilter === "working" })}>В работе · ${escape_html(workingCount())}</button> <button type="button"${attr("aria-pressed", activeFilter === "review")}${attr_class("svelte-m1t5t5", void 0, { "active": activeFilter === "review" })}>На ревью · ${escape_html(reviewCount())}</button> <button type="button"${attr("aria-pressed", activeFilter === "idle")}${attr_class("svelte-m1t5t5", void 0, { "active": activeFilter === "idle" })}>Свободны · ${escape_html(idleCount())}</button></div> <div class="map-viewport svelte-m1t5t5" aria-label="Интерактивный план офиса сверху"><svg class="floor-svg svelte-m1t5t5" id="floor-svg"${attr_style("transform: scale(" + zoom + ")")}${attr("viewBox", `0 0 1000 ${officeHeight()}`)} role="img" aria-label="Единое помещение офиса Agent Forge с рабочими местами и аватарами сотрудников"><defs><pattern id="floor-grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" stroke="#e9ede8" stroke-width=".8"></path></pattern></defs><rect x="18" y="18" width="964"${attr("height", officeHeight() - 36)} rx="18" fill="#f6f7f2" stroke="#d8dfd7" stroke-width="2"></rect><rect x="25" y="25" width="950"${attr("height", officeHeight() - 50)} rx="13" fill="url(#floor-grid)"></rect><!--[-->`);
		const each_array_1 = ensure_array_like(agents);
		for (let index = 0, $$length = each_array_1.length; index < $$length; index++) {
			let agent = each_array_1[index];
			$$renderer.push(`<g${attr_class("station svelte-m1t5t5", void 0, {
				"state-working": agent.state === "working",
				"state-review": agent.state === "review",
				"state-idle": agent.state === "idle",
				"selected": selectedAgentId === agent.id,
				"is-hidden": !isVisible(agent.id)
			})}${attr("data-agent", agent.id)}${attr("data-state", agent.state)}${attr("transform", `translate(${stationX(index)} ${stationY(index)})`)} tabindex="0" role="button"${attr("aria-label", `Рабочее место ${agent.role}: ${agent.name}, ${agent.status}`)}${attr("aria-pressed", selectedAgentId === agent.id)}><circle class="chair svelte-m1t5t5" cx="130" cy="132" r="34"></circle>`);
			if (agent.avatar_url) $$renderer.push(`<!--[0--><clipPath${attr("id", "avatar-clip-" + agent.id)}><circle cx="130" cy="132" r="29"></circle></clipPath><image${attr("href", agent.avatar_url)} x="101" y="103" width="58" height="58"${attr("clip-path", "url(#avatar-clip-" + agent.id + ")")} preserveAspectRatio="xMidYMid slice"></image><circle class="avatar-outline svelte-m1t5t5" cx="130" cy="132" r="29"></circle>`);
			else $$renderer.push(`<!--[-1--><circle class="avatar-placeholder svelte-m1t5t5" cx="130" cy="132" r="29"></circle><text class="avatar-initials svelte-m1t5t5" x="130" y="138">${escape_html(agent.initials)}</text>`);
			$$renderer.push(`<!--]--><circle class="station-dot svelte-m1t5t5" cx="158" cy="108" r="7"></circle><text class="station-name svelte-m1t5t5" x="130" y="181">${escape_html(agent.name)}</text><text class="station-role svelte-m1t5t5" x="130" y="201">${escape_html(agent.role)}</text><text class="station-status svelte-m1t5t5" x="130" y="219">${escape_html(agent.status)}</text></g>`);
		}
		$$renderer.push(`<!--]--></svg></div> <div class="map-footer svelte-m1t5t5"><div class="legend svelte-m1t5t5" aria-label="Обозначения статусов"><span class="svelte-m1t5t5"><i class="legend-dot working svelte-m1t5t5"></i>В работе</span> <span class="svelte-m1t5t5"><i class="legend-dot review svelte-m1t5t5"></i>На ревью</span> <span class="svelte-m1t5t5"><i class="legend-dot idle svelte-m1t5t5"></i>Свободен</span></div> <span class="map-hint svelte-m1t5t5">Нажмите на сотрудника на плане</span></div></section> <aside class="office-side svelte-m1t5t5"><section class="panel team-panel svelte-m1t5t5" aria-labelledby="team-title"><div class="panel-heading team-heading svelte-m1t5t5"><div><h2 id="team-title" class="svelte-m1t5t5">Команда офиса</h2><p class="svelte-m1t5t5">Сотрудники и текущие роли</p></div> <span class="team-count svelte-m1t5t5">${escape_html(agents.length.toString().padStart(2, "0"))}</span></div> <div class="team-list svelte-m1t5t5"><!--[-->`);
		const each_array_2 = ensure_array_like(agents);
		for (let $$index_2 = 0, $$length = each_array_2.length; $$index_2 < $$length; $$index_2++) {
			let agent = each_array_2[$$index_2];
			$$renderer.push(`<button type="button"${attr_class("team-row svelte-m1t5t5", void 0, {
				"selected": selectedAgentId === agent.id,
				"is-hidden": !isVisible(agent.id)
			})}${attr("aria-pressed", selectedAgentId === agent.id)}>`);
			if (agent.avatar_url) $$renderer.push(`<!--[0--><img class="team-avatar svelte-m1t5t5"${attr("src", agent.avatar_url)}${attr("alt", "Аватар " + agent.name)}/>`);
			else $$renderer.push(`<!--[-1--><span class="team-avatar svelte-m1t5t5">${escape_html(agent.initials)}</span>`);
			$$renderer.push(`<!--]--> <span class="team-info svelte-m1t5t5"><strong class="svelte-m1t5t5">${escape_html(agent.name)}</strong><small class="svelte-m1t5t5">${escape_html(agent.role)}</small></span> <span${attr_class("status-label svelte-m1t5t5", void 0, {
				"review": agent.state === "review",
				"idle": agent.state === "idle"
			})}>${escape_html(agent.status)}</span></button>`);
		}
		$$renderer.push(`<!--]--></div> <div class="details svelte-m1t5t5" aria-live="polite"><div class="details-kicker svelte-m1t5t5">КАРТОЧКА СОТРУДНИКА</div> `);
		if (selectedAgent()) $$renderer.push(`<!--[0--><h3 class="svelte-m1t5t5">${escape_html(selectedAgent().name)}</h3> <p class="details-role svelte-m1t5t5">${escape_html(selectedAgent().role)} · ${escape_html(selectedAgent().status)}</p> <div class="details-task svelte-m1t5t5"><strong class="svelte-m1t5t5">Текущая задача</strong><p class="svelte-m1t5t5">${escape_html(selectedAgent().task)}</p></div>`);
		else $$renderer.push(`<!--[-1--><h3 class="svelte-m1t5t5">Нет сотрудников</h3> <p class="details-role svelte-m1t5t5">Для выбранного фильтра нет доступных мест.</p>`);
		$$renderer.push(`<!--]--></div></section> <section class="panel chat-panel svelte-m1t5t5" aria-labelledby="chat-title"><div class="panel-heading chat-heading svelte-m1t5t5"><div><h2 id="chat-title" class="svelte-m1t5t5">Чат команды</h2> <p class="svelte-m1t5t5">Сообщения и отчёты сотрудников по рабочим задачам</p></div> <span${attr_class("chat-live svelte-m1t5t5", void 0, { "disconnected": true })}><i class="svelte-m1t5t5"></i>${escape_html("OFFLINE")}</span></div> <div class="chat-history svelte-m1t5t5" aria-live="polite" aria-relevant="additions text" aria-label="История сообщений сотрудников">`);
		if (isLoading && events.length === 0) $$renderer.push(`<!--[0--><p class="empty-events svelte-m1t5t5">Загружаем историю команды…</p>`);
		else if (events.length) {
			$$renderer.push(`<!--[1--><!--[-->`);
			const each_array_3 = ensure_array_like(events);
			for (let $$index_3 = 0, $$length = each_array_3.length; $$index_3 < $$length; $$index_3++) {
				let event = each_array_3[$$index_3];
				$$renderer.push(`<article${attr_class("chat-message svelte-m1t5t5", void 0, {
					"failed": event.event_type.includes("failed"),
					"completed": event.event_type.includes("completed") || event.event_type.includes("succeeded")
				})}><div class="chat-message-meta svelte-m1t5t5"><div class="chat-author svelte-m1t5t5"><strong class="svelte-m1t5t5">${escape_html(event.agent)}</strong> <small class="svelte-m1t5t5">${escape_html(event.role)}</small></div> <time${attr("datetime", event.created_at)} class="svelte-m1t5t5">${escape_html(formatEventTime(event.created_at))}</time></div> <p class="svelte-m1t5t5">${escape_html(event.message)}</p> <div class="chat-context svelte-m1t5t5"><span class="svelte-m1t5t5">${escape_html(event.run_title)}</span> <span class="svelte-m1t5t5">${escape_html(event.step_title)}</span> <span class="source-badge svelte-m1t5t5">${escape_html(event.source_label)}</span></div></article>`);
			}
			$$renderer.push(`<!--]-->`);
		} else $$renderer.push(`<!--[-1--><p class="empty-events svelte-m1t5t5">Сообщений пока нет. Они появятся, когда сотрудники начнут выполнять задания.</p>`);
		$$renderer.push(`<!--]--></div></section></aside></div> <div${attr_class("connection-notice svelte-m1t5t5", void 0, { "disconnected": true })} aria-live="polite">`);
		if (loadError) $$renderer.push(`<!--[0--><strong>Не удалось обновить офис.</strong> ${escape_html(loadError)}`);
		else if (isLoading && agents.length === 0) $$renderer.push(`<!--[1--><strong>Загрузка сотрудников и workflow…</strong>`);
		else $$renderer.push(`<!--[-1--><strong>Нет WebSocket-соединения.</strong> Офис повторит подключение автоматически.`);
		$$renderer.push(`<!--]--></div>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
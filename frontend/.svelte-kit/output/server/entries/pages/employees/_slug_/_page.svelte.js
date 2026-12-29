import { a as head, f as escape_html, i as ensure_array_like, l as attr, r as derived, s as html, t as attr_class, u as clsx } from "../../../../chunks/server2.js";
import "../../../../chunks/navigation.js";
import "../../../../chunks/index-server.js";
import { t as page } from "../../../../chunks/state.js";
import { t as renderMarkdown } from "../../../../chunks/markdown.js";
// src/routes/employees/[slug]/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let employee = null;
		let taskTitle = "";
		let taskDescription = "";
		let loadError = "";
		let notice = "";
		let isLoading = true;
		let isDismissing = false;
		let isUpdatingVacation = false;
		let isEditing = false;
		derived(() => page.params.slug ?? "");
		const activeCount = derived(() => employee?.tasks.filter((task) => task.status === "in_progress").length ?? 0);
		const pendingCount = derived(() => employee?.tasks.filter((task) => task.status === "pending").length ?? 0);
		const completedCount = derived(() => employee?.tasks.filter((task) => task.status === "completed").length ?? 0);
		function csrfToken() {
			const value = document.cookie.split("; ").find((item) => item.startsWith("csrftoken="))?.split("=")[1];
			return value ? decodeURIComponent(value) : "";
		}
		function formatDate(value) {
			return new Date(value).toLocaleString("ru-RU", {
				day: "2-digit",
				month: "short",
				year: "numeric",
				hour: "2-digit",
				minute: "2-digit"
			});
		}
		async function loadEmployee(slug) {
			try {
				const response = await fetch("/api/v1/agents/" + slug + "/", {
					headers: { Accept: "application/json" },
					cache: "no-store"
				});
				const payload = await response.json();
				if (!response.ok || !payload.agent) throw new Error(payload.detail || "Не удалось загрузить профиль сотрудника.");
				employee = payload.agent;
				loadError = "";
			} catch (error) {
				loadError = error instanceof Error ? error.message : "Ошибка загрузки профиля.";
			} finally {
				isLoading = false;
			}
		}
		async function updateTaskStatus(task, status) {
			if (!employee || task.status === status) return;
			loadError = "";
			notice = "";
			try {
				const response = await fetch("/api/v1/agents/" + employee.id + "/tasks/" + task.id + "/", {
					method: "PATCH",
					headers: {
						Accept: "application/json",
						"Content-Type": "application/json",
						"X-CSRFToken": csrfToken()
					},
					body: JSON.stringify({ status })
				});
				const payload = await response.json();
				if (!response.ok) throw new Error(payload.detail || "Не удалось изменить статус задачи.");
				await loadEmployee(employee.id);
				notice = "Статус задачи обновлён.";
			} catch (error) {
				loadError = error instanceof Error ? error.message : "Ошибка обновления задачи.";
			}
		}
		head("ty1q0", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Профиль AI-сотрудника и список его задач."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>${escape_html(employee ? employee.name + " — Сотрудники" : "Профиль сотрудника — Agent Forge")}</title>`);
			});
		});
		if (isLoading) $$renderer.push(`<!--[0--><div class="panel state-panel svelte-ty1q0">Загружаем профиль сотрудника…</div>`);
		else if (loadError && !employee) $$renderer.push(`<!--[1--><div class="panel state-panel error svelte-ty1q0"><p class="svelte-ty1q0">${escape_html(loadError)}</p> <a href="/employees" class="svelte-ty1q0">← К списку сотрудников</a></div>`);
		else if (employee) {
			$$renderer.push(`<!--[2--><section class="page-heading svelte-ty1q0"><div><div class="eyebrow">EMPLOYEE PROFILE / COMPANY</div> <h1>${escape_html(employee.name)}</h1> <p>${escape_html(employee.role)}</p></div> <div class="profile-actions svelte-ty1q0"><button class="edit-button svelte-ty1q0" type="button"${attr("disabled", isEditing, true)}>✎ Редактировать</button> <button${attr_class(clsx(employee.is_on_vacation ? "vacation-button vacation-active" : "vacation-button"), "svelte-ty1q0")} type="button"${attr("disabled", isUpdatingVacation, true)}>${escape_html(employee.is_on_vacation ? "Вернуться из отпуска" : "🌴 В отпуск")}</button> `);
			if (employee.is_hired) $$renderer.push(`<!--[0--><button class="dismiss-button svelte-ty1q0" type="button"${attr("disabled", isDismissing, true)}>${escape_html("Уволить")}</button>`);
			else $$renderer.push("<!--[-1-->");
			$$renderer.push(`<!--]--> <a class="back-link svelte-ty1q0" href="/employees">← Все сотрудники</a></div></section> `);
			if (loadError) $$renderer.push(`<!--[0--><div class="notice error svelte-ty1q0" role="alert">${escape_html(loadError)}</div>`);
			else $$renderer.push("<!--[-1-->");
			$$renderer.push(`<!--]--> `);
			if (notice) $$renderer.push(`<!--[0--><div class="notice success svelte-ty1q0" role="status">${escape_html(notice)}</div>`);
			else $$renderer.push("<!--[-1-->");
			$$renderer.push(`<!--]--> `);
			$$renderer.push(`<!--[-1--><section class="panel employee-overview svelte-ty1q0"><div class="employee-identity svelte-ty1q0">`);
			if (employee.avatar_url) $$renderer.push(`<!--[0--><img class="employee-avatar svelte-ty1q0"${attr("src", employee.avatar_url)}${attr("alt", "Аватар " + employee.name)}/>`);
			else $$renderer.push(`<!--[-1--><span class="employee-avatar initials svelte-ty1q0">${escape_html(employee.id === "director" ? "👑" : employee.initials)}</span>`);
			$$renderer.push(`<!--]--> <div><span class="eyebrow">СОТРУДНИК AGENT FORGE</span> <h2 class="svelte-ty1q0">${escape_html(employee.name)}</h2> <p class="svelte-ty1q0">${escape_html(employee.role)}</p></div></div> <div class="duties-block svelte-ty1q0"><span class="section-kicker svelte-ty1q0">ДОЛЖНОСТНЫЕ ОБЯЗАННОСТИ</span> <p class="svelte-ty1q0">${escape_html(employee.duties || "Должностные обязанности отдельно не указаны.")}</p></div> <div class="instructions-block svelte-ty1q0"><div class="instructions-heading svelte-ty1q0"><span class="section-kicker svelte-ty1q0">ИНСТРУКЦИЯ AGENTS.md</span> <span class="markdown-label svelte-ty1q0">MARKDOWN</span></div> `);
			if (employee.instructions) $$renderer.push(`<!--[0--><article class="markdown-preview svelte-ty1q0">${html(renderMarkdown(employee.instructions))}</article>`);
			else $$renderer.push(`<!--[-1--><p class="no-instructions svelte-ty1q0">Для этого сотрудника пока не добавлена персональная инструкция.</p>`);
			$$renderer.push(`<!--]--></div></section>`);
			$$renderer.push(`<!--]--> <section class="task-stats svelte-ty1q0" aria-label="Статистика задач сотрудника"><article class="panel stat-card svelte-ty1q0"><span class="svelte-ty1q0">Всего задач</span><strong class="svelte-ty1q0">${escape_html(employee.tasks.length)}</strong></article> <article class="panel stat-card svelte-ty1q0"><span class="svelte-ty1q0">В плане</span><strong class="svelte-ty1q0">${escape_html(pendingCount())}</strong></article> <article class="panel stat-card svelte-ty1q0"><span class="svelte-ty1q0">Выполняется</span><strong class="svelte-ty1q0">${escape_html(activeCount())}</strong></article> <article class="panel stat-card svelte-ty1q0"><span class="svelte-ty1q0">Выполнено</span><strong class="svelte-ty1q0">${escape_html(completedCount())}</strong></article></section> <section class="panel create-task-panel svelte-ty1q0"><div class="section-heading svelte-ty1q0"><div><h2 class="svelte-ty1q0">Добавить задачу</h2> <p class="svelte-ty1q0">Новая задача появится в личном списке сотрудника со статусом «В плане».</p></div></div> <form class="task-form svelte-ty1q0"><label class="svelte-ty1q0">Название задачи <input${attr("value", taskTitle)} maxlength="160" placeholder="Например, подготовить технический план" required="" class="svelte-ty1q0"/></label> <label class="svelte-ty1q0">Описание <textarea maxlength="5000" rows="3" placeholder="Дополнительные детали и ожидаемый результат" class="svelte-ty1q0">`);
			const $$body_2 = escape_html(taskDescription);
			if ($$body_2) $$renderer.push(`${$$body_2}`);
			$$renderer.push(`</textarea></label> <div class="form-footer svelte-ty1q0"><small class="svelte-ty1q0">Задачи сохраняются в профиле сотрудника.</small> <button class="primary-link svelte-ty1q0" type="submit"${attr("disabled", !taskTitle.trim(), true)}>${escape_html("+ Добавить задачу")}</button></div></form></section> <section class="tasks-section svelte-ty1q0"><div class="section-heading svelte-ty1q0"><div><h2 class="svelte-ty1q0">Задачи сотрудника</h2> <p class="svelte-ty1q0">Меняйте статус по мере выполнения работы.</p></div> <span class="task-total svelte-ty1q0">${escape_html(employee.tasks.length.toString().padStart(2, "0"))}</span></div> `);
			if (employee.tasks.length === 0) $$renderer.push(`<!--[0--><div class="panel empty-state svelte-ty1q0"><span aria-hidden="true" class="svelte-ty1q0">☷</span> <h3 class="svelte-ty1q0">Задач пока нет</h3> <p class="svelte-ty1q0">Добавьте первую задачу в форму выше.</p></div>`);
			else {
				$$renderer.push(`<!--[-1--><div class="task-list svelte-ty1q0"><!--[-->`);
				const each_array_1 = ensure_array_like(employee.tasks);
				for (let $$index_1 = 0, $$length = each_array_1.length; $$index_1 < $$length; $$index_1++) {
					let task = each_array_1[$$index_1];
					$$renderer.push(`<article${attr_class("panel task-card " + task.status, "svelte-ty1q0")}><div class="task-marker svelte-ty1q0" aria-hidden="true">${escape_html(task.status === "completed" ? "✓" : task.status === "in_progress" ? "↗" : "○")}</div> <div class="task-content svelte-ty1q0"><div class="task-title-row svelte-ty1q0"><h3 class="svelte-ty1q0">${escape_html(task.title)}</h3> <span${attr_class("task-status " + task.status, "svelte-ty1q0")}>${escape_html(task.status_label)}</span></div> `);
					if (task.description) $$renderer.push(`<!--[0--><p class="svelte-ty1q0">${escape_html(task.description)}</p>`);
					else $$renderer.push("<!--[-1-->");
					$$renderer.push(`<!--]--> <small class="svelte-ty1q0">Добавлена ${escape_html(formatDate(task.created_at))}</small></div> <div class="task-actions svelte-ty1q0"><label class="svelte-ty1q0"><span class="visually-hidden svelte-ty1q0">Статус задачи ${escape_html(task.title)}</span> `);
					$$renderer.select({
						value: task.status,
						onchange: (event) => updateTaskStatus(task, event.currentTarget.value),
						class: ""
					}, ($$renderer) => {
						$$renderer.option({ value: "pending" }, ($$renderer) => {
							$$renderer.push(`В плане`);
						});
						$$renderer.option({ value: "in_progress" }, ($$renderer) => {
							$$renderer.push(`Выполняется`);
						});
						$$renderer.option({ value: "completed" }, ($$renderer) => {
							$$renderer.push(`Выполнена`);
						});
					}, "svelte-ty1q0");
					$$renderer.push(`</label> <button type="button" class="delete-task svelte-ty1q0"${attr("aria-label", "Удалить задачу " + task.title)}>Удалить</button></div></article>`);
				}
				$$renderer.push(`<!--]--></div>`);
			}
			$$renderer.push(`<!--]--></section>`);
		} else $$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]-->`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
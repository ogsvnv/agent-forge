import { a as head, f as escape_html, i as ensure_array_like, l as attr, r as derived } from "../../../chunks/server2.js";
import "../../../chunks/index-server.js";
// src/routes/tasks/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let tasks = [];
		let positions = [];
		let projects = [];
		let isLoading = true;
		let loadError = "";
		let notice = "";
		let filterStatus = "all";
		let title = "";
		let description = "";
		let projectId = "";
		let positionId = "";
		let executorId = "";
		let actionTaskId = null;
		const filteredTasks = derived(() => tasks);
		const pendingCount = derived(() => tasks.filter((task) => task.status === "pending").length);
		const activeCount = derived(() => tasks.filter((task) => task.status === "in_progress").length);
		const completedCount = derived(() => tasks.filter((task) => task.status === "completed").length);
		const availableEmployees = derived(() => positions.find((position) => String(position.id) === positionId)?.employees ?? []);
		function workflowIsActive(task) {
			return [
				"queued",
				"running",
				"review",
				"waiting"
			].includes(task.workflow_step?.status ?? "");
		}
		function csrfToken() {
			const value = document.cookie.split("; ").find((item) => item.startsWith("csrftoken="))?.split("=")[1];
			return value ? decodeURIComponent(value) : "";
		}
		function formatDate(value) {
			return new Date(value).toLocaleDateString("ru-RU", {
				day: "2-digit",
				month: "short",
				year: "numeric"
			});
		}
		async function loadTaskOptions(selectedProjectId) {
			const query = selectedProjectId ? "?project_id=" + encodeURIComponent(selectedProjectId) : "";
			const response = await fetch("/api/v1/tasks/options/" + query, {
				headers: { Accept: "application/json" },
				cache: "no-store"
			});
			const payload = await response.json();
			if (!response.ok) throw new Error(payload.detail || "Не удалось загрузить данные для назначения.");
			positions = payload.positions ?? [];
			projects = payload.projects ?? [];
		}
		async function loadData() {
			try {
				const [tasksResponse] = await Promise.all([fetch("/api/v1/tasks/", {
					headers: { Accept: "application/json" },
					cache: "no-store"
				}), loadTaskOptions(projectId)]);
				const tasksPayload = await tasksResponse.json();
				if (!tasksResponse.ok) throw new Error(tasksPayload.detail || "Не удалось загрузить задачи.");
				tasks = tasksPayload.tasks ?? [];
				loadError = "";
			} catch (error) {
				loadError = error instanceof Error ? error.message : "Ошибка загрузки задач.";
			} finally {
				isLoading = false;
			}
		}
		async function changeProject() {
			executorId = "";
			loadError = "";
			try {
				await loadTaskOptions(projectId);
				if (!availableEmployees().length) executorId = "";
			} catch (error) {
				loadError = error instanceof Error ? error.message : "Ошибка загрузки команды проекта.";
			}
		}
		function changePosition() {
			executorId = "";
		}
		async function updateStatus(task, status) {
			if (task.workflow_step || task.status === status || actionTaskId !== null) return;
			actionTaskId = task.id;
			loadError = "";
			notice = "";
			try {
				const response = await fetch("/api/v1/tasks/" + task.id + "/", {
					method: "PATCH",
					headers: {
						Accept: "application/json",
						"Content-Type": "application/json",
						"X-CSRFToken": csrfToken()
					},
					body: JSON.stringify({ status })
				});
				const payload = await response.json().catch(() => null);
				if (!response.ok) throw new Error(payload?.detail || "Не удалось изменить статус задачи.");
				await loadData();
				notice = "Статус задачи обновлён.";
			} catch (error) {
				loadError = error instanceof Error ? error.message : "Ошибка обновления статуса.";
			} finally {
				actionTaskId = null;
			}
		}
		head("1pluywh", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Общий список задач, проектов и назначенных AI-исполнителей."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Задачи — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading svelte-1pluywh"><div><div class="eyebrow">AGENT FORGE / TASK MANAGEMENT</div> <h1>Задачи</h1> <p>Планируйте работу и назначайте исполнителей по должностям.</p></div> <button class="primary-link create-button svelte-1pluywh" type="button">＋ Новая задача</button></section> `);
		if (loadError) $$renderer.push(`<!--[0--><div class="notice error svelte-1pluywh" role="alert">${escape_html(loadError)}</div>`);
		else $$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> `);
		if (notice) $$renderer.push(`<!--[0--><div class="notice success svelte-1pluywh" role="status">${escape_html(notice)}</div>`);
		else $$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <section class="summary-grid svelte-1pluywh" aria-label="Сводка задач"><article class="panel summary-card svelte-1pluywh"><span class="svelte-1pluywh">Всего задач</span> <strong class="svelte-1pluywh">${escape_html(tasks.length)}</strong></article> <article class="panel summary-card svelte-1pluywh"><span class="svelte-1pluywh">В плане</span> <strong class="svelte-1pluywh">${escape_html(pendingCount())}</strong></article> <article class="panel summary-card svelte-1pluywh"><span class="svelte-1pluywh">В работе</span> <strong class="svelte-1pluywh">${escape_html(activeCount())}</strong></article> <article class="panel summary-card svelte-1pluywh"><span class="svelte-1pluywh">Выполнено</span> <strong class="svelte-1pluywh">${escape_html(completedCount())}</strong></article></section> <section class="task-section svelte-1pluywh"><div class="section-heading svelte-1pluywh"><div><h2 class="svelte-1pluywh">Список задач</h2> <p class="svelte-1pluywh">Исполнитель закрепляется за задачей вместе с выбранной должностью.</p></div> <label class="filter-label svelte-1pluywh"><span>Статус</span> `);
		$$renderer.select({
			value: filterStatus,
			"aria-label": "Фильтр задач по статусу",
			class: ""
		}, ($$renderer) => {
			$$renderer.option({ value: "all" }, ($$renderer) => {
				$$renderer.push(`Все задачи`);
			});
			$$renderer.option({ value: "pending" }, ($$renderer) => {
				$$renderer.push(`В плане`);
			});
			$$renderer.option({ value: "in_progress" }, ($$renderer) => {
				$$renderer.push(`В работе`);
			});
			$$renderer.option({ value: "completed" }, ($$renderer) => {
				$$renderer.push(`Выполнена`);
			});
			$$renderer.option({ value: "blocked" }, ($$renderer) => {
				$$renderer.push(`Заблокирована`);
			});
		}, "svelte-1pluywh");
		$$renderer.push(`</label></div> `);
		if (isLoading) $$renderer.push(`<!--[0--><div class="panel state-panel svelte-1pluywh">Загружаем задачи…</div>`);
		else if (tasks.length === 0) $$renderer.push(`<!--[1--><div class="panel empty-state svelte-1pluywh"><div class="empty-icon svelte-1pluywh">☷</div> <h3 class="svelte-1pluywh">Задач пока нет</h3> <p class="svelte-1pluywh">Создайте задачу, выберите должность и назначьте сотрудника, который будет её выполнять.</p> <button class="primary-link svelte-1pluywh" type="button">Создать задачу</button></div>`);
		else if (filteredTasks().length === 0) $$renderer.push(`<!--[2--><div class="panel state-panel svelte-1pluywh">Нет задач с выбранным статусом.</div>`);
		else {
			$$renderer.push(`<!--[-1--><div class="panel table-panel svelte-1pluywh"><div class="table-scroll svelte-1pluywh"><table class="tasks-table svelte-1pluywh"><thead><tr><th class="svelte-1pluywh">Задача</th><th class="svelte-1pluywh">Проект</th><th class="svelte-1pluywh">Должность</th><th class="svelte-1pluywh">Исполнитель</th><th class="svelte-1pluywh">Статус</th><th class="svelte-1pluywh">Создана</th><th class="svelte-1pluywh"><span class="sr-only svelte-1pluywh">Действия</span></th></tr></thead><tbody class="svelte-1pluywh"><!--[-->`);
			const each_array = ensure_array_like(filteredTasks());
			for (let $$index = 0, $$length = each_array.length; $$index < $$length; $$index++) {
				let task = each_array[$$index];
				$$renderer.push(`<tr class="svelte-1pluywh"><td class="task-title-cell svelte-1pluywh"><strong class="svelte-1pluywh">${escape_html(task.title)}</strong> `);
				if (task.description) $$renderer.push(`<!--[0--><small class="svelte-1pluywh">${escape_html(task.description)}</small>`);
				else $$renderer.push("<!--[-1-->");
				$$renderer.push(`<!--]--> `);
				if (task.workflow_step?.last_message) $$renderer.push(`<!--[0--><small class="workflow-message svelte-1pluywh">${escape_html(task.workflow_step.last_message)}</small>`);
				else $$renderer.push("<!--[-1-->");
				$$renderer.push(`<!--]--></td><td class="svelte-1pluywh">${escape_html(task.project?.name ?? "Без проекта")}</td><td class="svelte-1pluywh">${escape_html(task.position.name)}</td><td class="executor-cell svelte-1pluywh">${escape_html(task.executor.name)}</td><td class="svelte-1pluywh">`);
				$$renderer.select({
					class: "status-select " + task.status,
					"aria-label": "Статус задачи: " + task.title,
					value: task.status,
					disabled: task.workflow_step !== null || actionTaskId === task.id,
					title: task.workflow_step ? "Статус обновляется по событиям DSH" : "",
					onchange: (event) => void updateStatus(task, event.currentTarget.value)
				}, ($$renderer) => {
					$$renderer.option({ value: "pending" }, ($$renderer) => {
						$$renderer.push(`В плане`);
					});
					$$renderer.option({ value: "in_progress" }, ($$renderer) => {
						$$renderer.push(`В работе`);
					});
					$$renderer.option({ value: "completed" }, ($$renderer) => {
						$$renderer.push(`Выполнена`);
					});
					$$renderer.option({ value: "blocked" }, ($$renderer) => {
						$$renderer.push(`Заблокирована`);
					});
				}, "svelte-1pluywh");
				$$renderer.push(`</td><td class="date-cell svelte-1pluywh">${escape_html(formatDate(task.created_at))}</td><td class="svelte-1pluywh"><div class="row-actions svelte-1pluywh"><button type="button"${attr("aria-label", "Изменить задачу " + task.title)}${attr("title", task.workflow_step ? "Задача передана DSH и не редактируется" : "")}${attr("disabled", task.workflow_step !== null, true)} class="svelte-1pluywh">Изменить</button> <button class="delete-button svelte-1pluywh" type="button"${attr("aria-label", "Удалить задачу " + task.title)}${attr("disabled", workflowIsActive(task) || actionTaskId === task.id, true)}>×</button></div></td></tr>`);
			}
			$$renderer.push(`<!--]--></tbody></table></div></div>`);
		}
		$$renderer.push(`<!--]--></section> <dialog class="task-dialog svelte-1pluywh"><form class="task-form svelte-1pluywh"><div class="dialog-heading svelte-1pluywh"><div><span class="eyebrow">TASK MANAGEMENT</span> <h2 class="svelte-1pluywh">${escape_html("Новая задача")}</h2> <p class="svelte-1pluywh">Для каждой задачи обязательно выберите должность и исполнителя.</p></div> <button class="dialog-close svelte-1pluywh" type="button" aria-label="Закрыть">×</button></div> <label class="svelte-1pluywh">Название задачи <span class="svelte-1pluywh">*</span> <input${attr("value", title)} maxlength="160" required="" autofocus="" placeholder="Например, подготовить техническое задание" class="svelte-1pluywh"/></label> <label class="svelte-1pluywh">Описание <textarea rows="4" maxlength="5000" placeholder="Что необходимо сделать и какой результат ожидается?" class="svelte-1pluywh">`);
		const $$body = escape_html(description);
		if ($$body) $$renderer.push(`${$$body}`);
		$$renderer.push(`</textarea></label> <label class="svelte-1pluywh">Проект `);
		$$renderer.select({
			value: projectId,
			onchange: () => void changeProject(),
			class: ""
		}, ($$renderer) => {
			$$renderer.option({ value: "" }, ($$renderer) => {
				$$renderer.push(`Без привязки к проекту`);
			});
			$$renderer.push(`<!--[-->`);
			const each_array_1 = ensure_array_like(projects);
			for (let $$index_1 = 0, $$length = each_array_1.length; $$index_1 < $$length; $$index_1++) {
				let project = each_array_1[$$index_1];
				$$renderer.option({ value: project.id }, ($$renderer) => {
					$$renderer.push(`${escape_html(project.name)}`);
				});
			}
			$$renderer.push(`<!--]-->`);
		}, "svelte-1pluywh");
		$$renderer.push(`</label> <div class="assignment-grid svelte-1pluywh"><label class="svelte-1pluywh">Должность <span class="svelte-1pluywh">*</span> `);
		$$renderer.select({
			value: positionId,
			onchange: changePosition,
			required: true,
			class: ""
		}, ($$renderer) => {
			$$renderer.option({
				value: "",
				disabled: true
			}, ($$renderer) => {
				$$renderer.push(`Выберите должность`);
			});
			$$renderer.push(`<!--[-->`);
			const each_array_2 = ensure_array_like(positions);
			for (let $$index_2 = 0, $$length = each_array_2.length; $$index_2 < $$length; $$index_2++) {
				let position = each_array_2[$$index_2];
				$$renderer.option({ value: String(position.id) }, ($$renderer) => {
					$$renderer.push(`${escape_html(position.name)}`);
				});
			}
			$$renderer.push(`<!--]-->`);
		}, "svelte-1pluywh");
		$$renderer.push(`</label> <label class="svelte-1pluywh">Исполнитель <span class="svelte-1pluywh">*</span> `);
		$$renderer.select({
			value: executorId,
			required: true,
			disabled: true,
			class: ""
		}, ($$renderer) => {
			$$renderer.option({
				value: "",
				disabled: true
			}, ($$renderer) => {
				$$renderer.push(`Выберите сотрудника`);
			});
			$$renderer.push(`<!--[-->`);
			const each_array_3 = ensure_array_like(availableEmployees());
			for (let $$index_3 = 0, $$length = each_array_3.length; $$index_3 < $$length; $$index_3++) {
				let employee = each_array_3[$$index_3];
				$$renderer.option({
					value: employee.id,
					disabled: employee.is_on_vacation && executorId !== employee.id
				}, ($$renderer) => {
					$$renderer.push(`${escape_html(employee.name)}${escape_html(employee.is_on_vacation ? " (в отпуске)" : "")}`);
				});
			}
			$$renderer.push(`<!--]-->`);
		}, "svelte-1pluywh");
		$$renderer.push(`</label></div> `);
		if (positions.length === 0) $$renderer.push(`<!--[0--><p class="form-hint warning svelte-1pluywh">Нет доступных сотрудников. Сначала наймите сотрудника и назначьте ему должность.</p>`);
		else $$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <div class="dialog-actions svelte-1pluywh"><button class="secondary-button svelte-1pluywh" type="button">Отмена</button> <button class="primary-link svelte-1pluywh" type="submit"${attr("disabled", true, true)}>${escape_html("Создать задачу")}</button></div></form></dialog>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
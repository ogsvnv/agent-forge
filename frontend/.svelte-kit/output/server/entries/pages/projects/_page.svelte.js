import { a as head, f as escape_html, r as derived } from "../../../chunks/server2.js";
import "../../../chunks/index-server.js";
// src/routes/projects/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let projects = [];
		const activeCount = derived(() => projects.filter((project) => project.status === "active").length);
		head("rqn88j", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Проекты под управлением Project Manager Agent Forge."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Проекты — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading"><div><div class="eyebrow">AGENT FORGE / PROJECT MANAGEMENT</div> <h1>Проекты</h1> <p>Project Manager координирует задачи и работу AI-команды.</p></div> <div class="heading-actions svelte-rqn88j"><a class="back-link svelte-rqn88j" href="/office">← Вернуться в офис</a> <a class="primary-link" href="/projects/new">+ Новый проект</a></div></section> <section class="summary-grid svelte-rqn88j" aria-label="Сводка проектов"><article class="panel summary-card svelte-rqn88j"><span class="svelte-rqn88j">Всего проектов</span> <strong class="svelte-rqn88j">${escape_html(projects.length)}</strong></article> <article class="panel summary-card svelte-rqn88j"><span class="svelte-rqn88j">В работе</span> <strong class="svelte-rqn88j">${escape_html(activeCount())}</strong></article></section> <section class="projects-section svelte-rqn88j"><div class="section-heading svelte-rqn88j"><div><h2 class="svelte-rqn88j">Портфель проектов</h2> <p class="svelte-rqn88j">Выберите проект, чтобы открыть его состояние.</p></div> <span class="count svelte-rqn88j">${escape_html(projects.length.toString().padStart(2, "0"))}</span></div> `);
		$$renderer.push(`<!--[0--><div class="panel state-panel svelte-rqn88j">Загружаем проекты…</div>`);
		$$renderer.push(`<!--]--></section>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
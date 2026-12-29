import { a as head, f as escape_html } from "../../../chunks/server2.js";
import "../../../chunks/index-server.js";
// src/routes/employees/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let employees = [];
		head("1hfo2i2", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Состав AI-команды, инструкции сотрудников и управление задачами."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Сотрудники — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading svelte-1hfo2i2"><div><div class="eyebrow">COMPANY / EMPLOYEE DIRECTORY</div> <h1>Сотрудники</h1> <p>Состав AI-команды, должности, инструкции и личные задачи.</p></div> <div class="heading-actions svelte-1hfo2i2"><span class="environment-badge">${escape_html(employees.length.toString().padStart(2, "0"))} СОТРУДНИКОВ</span> <a class="primary-link svelte-1hfo2i2" href="/employees/new">＋ Нанять</a></div></section> <section class="panel director-intro svelte-1hfo2i2"><div class="director-avatar svelte-1hfo2i2">👑</div> <div class="director-copy svelte-1hfo2i2"><span class="eyebrow">РУКОВОДСТВО КОМПАНИИ</span> <h2 class="svelte-1hfo2i2">Директор</h2> <p class="svelte-1hfo2i2">Управляет командой и принимает решения о найме новых сотрудников.</p></div> <a class="director-link svelte-1hfo2i2" href="/employees/director">Профиль директора <span>↗</span></a></section> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <section class="employee-section svelte-1hfo2i2"><div class="section-heading svelte-1hfo2i2"><div><h2 class="svelte-1hfo2i2">Состав команды</h2> <p class="svelte-1hfo2i2">Откройте профиль сотрудника или посмотрите его инструкции.</p></div> <span class="employee-count svelte-1hfo2i2">${escape_html(employees.length.toString().padStart(2, "0"))}</span></div> `);
		$$renderer.push(`<!--[0--><div class="panel state-panel svelte-1hfo2i2">Загружаем сотрудников…</div>`);
		$$renderer.push(`<!--]--></section> <dialog class="duties-dialog svelte-1hfo2i2" aria-labelledby="duties-title">`);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--></dialog>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
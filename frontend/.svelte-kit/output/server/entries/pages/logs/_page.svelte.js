import { a as head, f as escape_html } from "../../../chunks/server2.js";
import "../../../chunks/index-server.js";
// src/routes/logs/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let entries = [];
		head("1lsf4ps", $$renderer, ($$renderer) => {
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Журнал действий — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading"><div><div class="eyebrow">SYSTEM ADMINISTRATION / AUDIT TRAIL</div> <h1>Журнал действий</h1> <p>История входов в систему и изменений, выполненных пользователями.</p></div> <span class="environment-badge">${escape_html(entries.length)} ЗАПИСЕЙ</span></section> <section class="panel log-panel svelte-1lsf4ps">`);
		$$renderer.push(`<!--[0--><div class="empty-state svelte-1lsf4ps">Загружаем журнал…</div>`);
		$$renderer.push(`<!--]--></section>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
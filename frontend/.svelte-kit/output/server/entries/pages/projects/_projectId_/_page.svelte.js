import { a as head, f as escape_html, r as derived } from "../../../../chunks/server2.js";
import "../../../../chunks/index-server.js";
import { t as page } from "../../../../chunks/state.js";
// src/routes/projects/[projectId]/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let agents = [];
		derived(() => page.params.projectId ?? "");
		const hiredAgents = derived(() => agents.filter((agent) => agent.is_hired));
		derived(() => hiredAgents().filter((agent) => void 0));
		head("1n2426w", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Состояние проекта в Agent Forge."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>${escape_html("Проект — Agent Forge")}</title>`);
			});
		});
		$$renderer.push(`<!--[0--><div class="panel state-panel svelte-1n2426w">Загружаем проект…</div>`);
		$$renderer.push(`<!--]-->`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
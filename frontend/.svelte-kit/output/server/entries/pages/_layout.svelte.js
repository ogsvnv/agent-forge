import { a as head } from "../../chunks/server2.js";
import "../../chunks/navigation.js";
import "../../chunks/state.js";
import "../../chunks/index-server.js";
// src/routes/+layout.svelte
function _layout($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let { children } = $$props;
		head("12qhfyh", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Agent Forge — рабочее пространство команды AI-разработчиков."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Agent Forge — From Task to Product</title>`);
			});
		});
		$$renderer.push(`<!--[0--><div class="auth-loading">Проверка доступа к Agent Forge…</div>`);
		$$renderer.push(`<!--]-->`);
	});
}
export { _layout as default };

//# sourceMappingURL=_layout.svelte.js.map
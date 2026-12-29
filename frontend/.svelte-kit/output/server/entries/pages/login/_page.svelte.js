import { a as head, f as escape_html, l as attr } from "../../../chunks/server2.js";
// src/routes/login/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let username = "";
		let password = "";
		let isSubmitting = false;
		head("1x05zx6", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="robots" content="noindex,nofollow"/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Вход — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<div class="auth-page svelte-1x05zx6"><section class="auth-card svelte-1x05zx6"><a class="auth-brand svelte-1x05zx6" href="/">AF <span class="svelte-1x05zx6">AGENT FORGE</span></a> <div class="eyebrow">WELCOME BACK</div> <h1 class="svelte-1x05zx6">Вход в систему</h1> <p class="auth-description svelte-1x05zx6">Войдите, чтобы продолжить работу с проектами и AI-командой.</p> <form class="svelte-1x05zx6"><label class="svelte-1x05zx6">Логин <input${attr("value", username)} name="username" autocomplete="username" required="" autofocus="" class="svelte-1x05zx6"/></label> <label class="svelte-1x05zx6">Пароль <input${attr("value", password)} name="password" type="password" autocomplete="current-password" required="" class="svelte-1x05zx6"/></label> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <button class="primary-link auth-submit svelte-1x05zx6" type="submit"${attr("disabled", isSubmitting, true)}>${escape_html("Войти")}</button></form> <div class="auth-footnote svelte-1x05zx6">Доступ к системе предоставляется администратором.</div></section></div>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
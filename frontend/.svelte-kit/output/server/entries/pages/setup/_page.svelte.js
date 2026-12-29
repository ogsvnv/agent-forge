import { a as head, f as escape_html, l as attr } from "../../../chunks/server2.js";
// src/routes/setup/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let username = "";
		let email = "";
		let password = "";
		let confirmation = "";
		let isSubmitting = false;
		head("g40i6i", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="robots" content="noindex,nofollow"/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Первичная настройка — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<div class="auth-page svelte-g40i6i"><section class="auth-card svelte-g40i6i"><a class="auth-brand svelte-g40i6i" href="/">AF <span class="svelte-g40i6i">AGENT FORGE</span></a> <div class="eyebrow">INITIAL SETUP</div> <h1 class="svelte-g40i6i">Создание администратора</h1> <p class="auth-description svelte-g40i6i">Это первичная настройка системы. Первая учётная запись получит полные права администратора. После создания администратора эта форма будет закрыта.</p> <form class="svelte-g40i6i"><label class="svelte-g40i6i">Логин <input${attr("value", username)} name="username" autocomplete="username" required="" minlength="3" class="svelte-g40i6i"/></label> <label class="svelte-g40i6i">Электронная почта <input${attr("value", email)} name="email" type="email" autocomplete="email" class="svelte-g40i6i"/></label> <label class="svelte-g40i6i">Пароль <input${attr("value", password)} name="new-password" type="password" autocomplete="new-password" required="" minlength="8" class="svelte-g40i6i"/></label> <label class="svelte-g40i6i">Повторите пароль <input${attr("value", confirmation)} name="password-confirmation" type="password" autocomplete="new-password" required="" minlength="8" class="svelte-g40i6i"/></label> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <button class="primary-link auth-submit svelte-g40i6i" type="submit"${attr("disabled", isSubmitting, true)}>${escape_html("Создать администратора")}</button></form> <div class="auth-footnote svelte-g40i6i">После настройки вход в систему будет доступен только по созданным учётным записям.</div></section></div>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
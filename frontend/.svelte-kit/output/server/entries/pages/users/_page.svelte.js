import { a as head, f as escape_html, l as attr } from "../../../chunks/server2.js";
import "../../../chunks/index-server.js";
// src/routes/users/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let users = [];
		let username = "";
		let email = "";
		let password = "";
		let makeAdmin = false;
		let isSubmitting = false;
		head("9fk07v", $$renderer, ($$renderer) => {
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Пользователи — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading"><div><div class="eyebrow">SYSTEM ADMINISTRATION</div> <h1>Пользователи</h1> <p>Учётные записи сотрудников, права доступа и состояние аккаунтов.</p></div> <span class="environment-badge">${escape_html(users.length)} УЧЁТНЫХ ЗАПИСЕЙ</span></section> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <section class="panel create-panel svelte-9fk07v"><div class="section-heading svelte-9fk07v"><div><h2 class="svelte-9fk07v">Добавить пользователя</h2><p class="svelte-9fk07v">Обычная учётная запись создаётся без прав администратора.</p></div></div> <form class="user-form svelte-9fk07v"><label class="svelte-9fk07v">Логин<input${attr("value", username)} autocomplete="off" required="" minlength="3" class="svelte-9fk07v"/></label> <label class="svelte-9fk07v">Электронная почта<input${attr("value", email)} type="email" class="svelte-9fk07v"/></label> <label class="svelte-9fk07v">Временный пароль<input${attr("value", password)} type="password" autocomplete="new-password" required="" minlength="8" class="svelte-9fk07v"/></label> <label class="checkbox-label svelte-9fk07v"><input${attr("checked", makeAdmin, true)} type="checkbox" class="svelte-9fk07v"/> Назначить администратором</label> <button class="primary-link svelte-9fk07v" type="submit"${attr("disabled", isSubmitting, true)}>${escape_html("Создать пользователя")}</button></form></section> <section class="panel users-panel svelte-9fk07v"><div class="section-heading svelte-9fk07v"><div><h2 class="svelte-9fk07v">Все пользователи</h2><p class="svelte-9fk07v">Администратор может менять права и блокировать доступ.</p></div></div> `);
		$$renderer.push(`<!--[0--><div class="empty-state svelte-9fk07v">Загрузка пользователей…</div>`);
		$$renderer.push(`<!--]--></section>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
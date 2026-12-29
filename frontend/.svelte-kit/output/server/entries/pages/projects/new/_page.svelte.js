import { a as head, f as escape_html, l as attr, r as derived } from "../../../../chunks/server2.js";
import "../../../../chunks/navigation.js";
import "../../../../chunks/index-server.js";
// src/routes/projects/new/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let name = "";
		let description = "";
		let repositoryUrl = "";
		let defaultBranch = "main";
		let sshPrivateKey = "";
		let githubToken = "";
		let agents = [];
		let isLoadingAgents = true;
		derived(() => agents.filter((agent) => agent.is_hired));
		head("1ytgd2c", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Создание проекта под управлением Project Manager Agent Forge."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Новый проект — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading"><div><div class="eyebrow">AGENT FORGE / PROJECT MANAGEMENT</div> <h1>Новый проект</h1> <p>Укажите основные сведения о проекте. Его работа будет организована по восьми стандартным этапам.</p></div> <a class="back-link svelte-1ytgd2c" href="/projects">← Все проекты</a></section> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <section class="panel form-panel svelte-1ytgd2c"><div class="form-heading svelte-1ytgd2c"><h2 class="svelte-1ytgd2c">Основная информация</h2> <p class="svelte-1ytgd2c">Поля со звёздочкой обязательны для заполнения.</p></div> <form class="project-form svelte-1ytgd2c"><label class="field-wide svelte-1ytgd2c">Название проекта <span class="svelte-1ytgd2c">*</span> <input${attr("value", name)} name="name" maxlength="160" placeholder="Например, Agent Forge" required="" autofocus="" class="svelte-1ytgd2c"/></label> <label class="field-wide svelte-1ytgd2c">Описание и цели <textarea name="description" rows="5" placeholder="Что необходимо разработать? Какой результат ожидается?" class="svelte-1ytgd2c">`);
		const $$body = escape_html(description);
		if ($$body) $$renderer.push(`${$$body}`);
		$$renderer.push(`</textarea></label> <label class="field-wide svelte-1ytgd2c">GitHub Repository <input${attr("value", repositoryUrl)} name="repository_url" maxlength="500" placeholder="https://github.com/owner/repository или git@github.com:owner/repository.git" class="svelte-1ytgd2c"/> <small class="svelte-1ytgd2c">Необязательно. Если оставить пустым, Project Manager создаст приватный репозиторий с README.md.</small></label> <label class="svelte-1ytgd2c">Основная ветка <input${attr("value", defaultBranch)} name="default_branch" maxlength="255" placeholder="main" class="svelte-1ytgd2c"/></label> <label class="field-wide svelte-1ytgd2c">SSH-ключ для GitHub (приватный) <textarea name="github_ssh_private_key" rows="5" autocomplete="off" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----
...
-----END OPENSSH PRIVATE KEY-----" class="svelte-1ytgd2c">`);
		const $$body_1 = escape_html(sshPrivateKey);
		if ($$body_1) $$renderer.push(`${$$body_1}`);
		$$renderer.push(`</textarea> <small class="svelte-1ytgd2c">Необязательно. Ключ хранится только для этого проекта и не возвращается в интерфейсе.</small></label> <label class="svelte-1ytgd2c">GitHub-токен <input${attr("value", githubToken)} name="github_token" type="password" maxlength="255" autocomplete="off" placeholder="ghp_…" class="svelte-1ytgd2c"/> <small class="svelte-1ytgd2c">Для gh CLI и создания PR. Хранится только для этого проекта.</small></label> <fieldset class="team-selection field-wide svelte-1ytgd2c"><legend class="svelte-1ytgd2c">Команда проекта</legend> <p class="svelte-1ytgd2c">Выберите сотрудников, которые будут работать над этим проектом. Одного сотрудника можно включать в команды разных проектов.</p> `);
		$$renderer.push(`<!--[0--><small class="svelte-1ytgd2c">Загружаем сотрудников…</small>`);
		$$renderer.push(`<!--]--></fieldset> <div class="workflow-note field-wide svelte-1ytgd2c"><span class="note-icon svelte-1ytgd2c">✓</span> <div><strong class="svelte-1ytgd2c">Проект будет передан в workflow</strong> <p class="svelte-1ytgd2c">Для запуска этапов в команду нужно включить сотрудников с соответствующими должностями. Если нужной должности нет, workflow будет ожидать назначения сотрудника.</p></div></div> <div class="form-actions field-wide svelte-1ytgd2c"><a class="cancel-link svelte-1ytgd2c" href="/projects">Отмена</a> <button class="primary-link svelte-1ytgd2c" type="submit"${attr("disabled", isLoadingAgents, true)}>${escape_html("Создать проект →")}</button></div></form></section>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
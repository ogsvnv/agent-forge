import { a as head, f as escape_html, i as ensure_array_like, l as attr, s as html } from "../../../../chunks/server2.js";
import "../../../../chunks/navigation.js";
import "../../../../chunks/index-server.js";
import { t as renderMarkdown } from "../../../../chunks/markdown.js";
// src/routes/employees/new/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		const NEW_POSITION = "__new__";
		let positions = [];
		let selectedPositionId = "";
		let name = "";
		let role = "";
		let instructions = "# Цель сотрудника\n\nОпиши назначение и ожидаемый результат работы.\n\n## Обязанности\n\n- Основные направления работы\n- Зона ответственности\n\n## Правила работы\n\n- Изучай контекст проекта перед изменениями\n- Проверяй результат своей работы";
		function changePosition(event) {
			selectedPositionId = event.currentTarget.value;
			role = selectedPositionId === NEW_POSITION ? "" : positions.find((position) => String(position.id) === selectedPositionId)?.name ?? "";
		}
		head("1429x8z", $$renderer, ($$renderer) => {
			$$renderer.push(`<meta name="description" content="Добавление сотрудника и настройка его инструкции AGENTS.md."/>`);
			$$renderer.title(($$renderer) => {
				$$renderer.push(`<title>Нанять сотрудника — Agent Forge</title>`);
			});
		});
		$$renderer.push(`<section class="page-heading svelte-1429x8z"><div><div class="eyebrow">DIRECTOR / HIRING</div> <h1>Нанять сотрудника</h1> <p>Создайте профиль и задайте инструкции, по которым сотрудник будет работать.</p></div> <a class="back-link svelte-1429x8z" href="/employees">← Все сотрудники</a></section> `);
		$$renderer.push("<!--[-1-->");
		$$renderer.push(`<!--]--> <form class="hire-form svelte-1429x8z"><section class="panel identity-panel svelte-1429x8z"><div class="section-heading svelte-1429x8z"><div><h2 class="svelte-1429x8z">Профиль сотрудника</h2><p class="svelte-1429x8z">Основные сведения и изображение сотрудника.</p></div></div> <div class="identity-fields svelte-1429x8z"><div class="avatar-field svelte-1429x8z"><span class="field-label svelte-1429x8z">Аватар</span> `);
		$$renderer.push(`<!--[-1--><div class="avatar-placeholder svelte-1429x8z" aria-hidden="true">👤</div>`);
		$$renderer.push(`<!--]--> <label class="file-picker svelte-1429x8z"><span>Выбрать изображение</span> <input type="file" accept="image/png,image/jpeg,image/webp" class="svelte-1429x8z"/></label> <small class="svelte-1429x8z">PNG, JPEG или WEBP · не более 2 МБ</small></div> <div class="text-fields svelte-1429x8z"><label class="svelte-1429x8z">Имя сотрудника <input${attr("value", name)} maxlength="80" autocomplete="off" placeholder="Например, Алексей" required="" class="svelte-1429x8z"/></label> <label class="svelte-1429x8z">Должность `);
		$$renderer.select({
			value: selectedPositionId,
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
			const each_array = ensure_array_like(positions);
			for (let $$index = 0, $$length = each_array.length; $$index < $$length; $$index++) {
				let position = each_array[$$index];
				$$renderer.option({ value: String(position.id) }, ($$renderer) => {
					$$renderer.push(`${escape_html(position.name)}`);
				});
			}
			$$renderer.push(`<!--]-->`);
			$$renderer.option({ value: NEW_POSITION }, ($$renderer) => {
				$$renderer.push(`＋ Добавить новую должность`);
			});
		}, "svelte-1429x8z");
		$$renderer.push(` `);
		if (selectedPositionId === NEW_POSITION) $$renderer.push(`<!--[0--><input${attr("value", role)} maxlength="100" autocomplete="off" placeholder="Например, DevOps-инженер" required="" class="svelte-1429x8z"/>`);
		else $$renderer.push(`<!--[-1--><small class="svelte-1429x8z">Выберите должность из справочника или добавьте новую.</small>`);
		$$renderer.push(`<!--]--></label></div></div></section> <section class="panel instructions-panel svelte-1429x8z"><div class="section-heading svelte-1429x8z"><div><h2 class="svelte-1429x8z">Инструкция сотрудника</h2> <p class="svelte-1429x8z">Текст будет сохранён как персональная инструкция в формате AGENTS.md.</p></div> <span class="markdown-badge svelte-1429x8z">MARKDOWN</span></div> <div class="editor-grid svelte-1429x8z"><label class="editor-column svelte-1429x8z"><span class="field-label svelte-1429x8z">Редактор Markdown</span> <textarea maxlength="50000" spellcheck="false" aria-label="Текст инструкции AGENTS.md" class="svelte-1429x8z">`);
		const $$body = escape_html(instructions);
		if ($$body) $$renderer.push(`${$$body}`);
		$$renderer.push(`</textarea></label> <div class="editor-column svelte-1429x8z"><span class="field-label svelte-1429x8z">Предпросмотр</span> <article class="markdown-preview svelte-1429x8z">`);
		instructions.trim();
		$$renderer.push(`<!--[0-->${html(renderMarkdown(instructions))}`);
		$$renderer.push(`<!--]--></article></div></div> <div class="markdown-hint svelte-1429x8z">Поддерживаются заголовки, списки, выделение текста, цитаты и блоки кода.</div></section> <div class="form-footer svelte-1429x8z"><a class="cancel-link svelte-1429x8z" href="/employees">Отмена</a> <button class="primary-link svelte-1429x8z" type="submit"${attr("disabled", !name.trim(), true)}>${escape_html("Сохранить сотрудника")}</button></div></form>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
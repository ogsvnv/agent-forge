import { f as escape_html, t as attr_class, u as clsx } from "../../chunks/server2.js";
import "../../chunks/index-server.js";
// src/routes/+page.svelte
function _page($$renderer, $$props) {
	$$renderer.component(($$renderer) => {
		let apiState = "Проверяем";
		$$renderer.push(`<section class="page-heading"><div><div class="eyebrow">COMPANY OVERVIEW</div> <h1>Рабочее пространство</h1> <p>Инфраструктура и инструменты будущей AI-команды разработки.</p></div> <a class="primary-link" href="/office">Открыть офис <span>↗</span></a></section> <section class="hero"><div class="hero-copy"><div class="eyebrow">FROM TASK TO PRODUCT</div> <h2>Ваша AI-команда<br/>готовится к работе.</h2> <p>Agent Forge объединит проекты, сотрудников и процессы разработки
      в одном рабочем пространстве.</p> <a class="primary-link" href="/office">Посмотреть план офиса <span>→</span></a></div> <div class="hero-graphic" aria-hidden="true"><div class="hero-window"></div> <span class="hero-person">👩🏻‍💻</span> <span class="hero-plant">🪴</span></div></section> <div class="section-title"><h2>Состояние инфраструктуры</h2> <span>LIVE CHECK · ОБНОВЛЕНИЕ 15 СЕК.</span></div> <div class="status-grid"><article class="panel status-card"><div class="status-card-head"><span>Django API</span> <span${attr_class(clsx({
			"status-state": true,
			ok: false
		}))}>${escape_html(apiState)}</span></div> <strong>${escape_html(apiState)}</strong></article> <article class="panel status-card"><div class="status-card-head"><span>PostgreSQL</span> <span${attr_class(clsx({
			"status-state": true,
			ok: false
		}))}>${escape_html("Проверяем")}</span></div> <strong>${escape_html("—")}</strong></article> <article class="panel status-card"><div class="status-card-head"><span>Redis / WebSocket</span> <span${attr_class(clsx({
			"status-state": true,
			ok: Boolean(void 0)
		}))}>${escape_html("Недоступен")}</span></div> <strong>${escape_html("—")}</strong></article></div> <div class="section-title"><h2>Процесс разработки</h2> <span>ПЛАНИРУЕМАЯ КОМАНДА</span></div> <section class="panel workflow-preview"><div class="eyebrow">STANDARD DELIVERY WORKFLOW</div> <div class="workflow-steps"><span class="workflow-step">01 · Architect</span> <span class="workflow-arrow">→</span> <span class="workflow-step">02 · Developer</span> <span class="workflow-arrow">→</span> <span class="workflow-step">03 · Reviewer</span> <span class="workflow-arrow">→</span> <span class="workflow-step">04 · QA Engineer</span> <span class="workflow-arrow">→</span> <span class="workflow-step">05 · Release Manager</span></div></section> <div class="bottom-grid"><section class="panel info-card"><h3>Следующий шаг</h3> <p>Создать модели проектов, AI-сотрудников и запусков, чтобы перейти от инфраструктурного прототипа к реальному workflow.</p></section> <section class="panel info-card"><h3>Пока без DSH</h3> <p>DSH Runtime ещё не подключён. На этом этапе проверяются Django, PostgreSQL, Redis, Celery и веб-интерфейс.</p></section></div>`);
	});
}
export { _page as default };

//# sourceMappingURL=_page.svelte.js.map
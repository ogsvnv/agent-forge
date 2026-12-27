<script lang="ts">
  const staff = [
    { name: "Mira Chen", role: "Architect", face: "👩🏻‍💻", state: "busy", status: "Планирует" },
    { name: "Alex Morgan", role: "Developer", face: "👨🏽‍💻", state: "busy", status: "Разработка" },
    { name: "Sam Rivera", role: "Reviewer", face: "🧑🏼‍💻", state: "review", status: "Ревью" },
    { name: "Nika Petrov", role: "QA Engineer", face: "👩🏼‍🔬", state: "busy", status: "Тестирование" },
    { name: "Jordan Lee", role: "Release Manager", face: "👨🏻‍💼", state: "idle", status: "Свободен" }
  ];
</script>

<section class="page-heading">
  <div>
    <div class="eyebrow">AGENT FORGE / OFFICE</div>
    <h1>Офис разработки</h1>
    <p>План помещения и рабочие места AI-команды.</p>
  </div>
  <span class="environment-badge"><i></i> DEMO FLOORPLAN</span>
</section>

<div class="floorplan" aria-label="План офиса сверху">
  <section class="room room-wide">
    <div class="room-label">01 / ENGINEERING · OPEN SPACE</div>
    <div class="desk-grid">
      {#each staff.slice(0, 4) as person}
        <article class={{ "office-desk": true, busy: person.state === "busy", review: person.state === "review" }}>
          <span class="person" aria-hidden="true">{person.face}</span>
          <span class="monitor" aria-hidden="true"></span>
          <strong>{person.name}</strong>
          <small>{person.role} · {person.status}</small>
        </article>
      {/each}
    </div>
    <div class="office-plants" aria-hidden="true"><span>🪴</span><span>🌿</span><span>🪴</span></div>
  </section>

  <section class="room lounge">
    <div class="room-label">02 / LOUNGE</div>
    <div class="sofa">Зона отдыха</div>
    <div class="office-plants" aria-hidden="true"><span>🌱</span><span>🪴</span></div>
  </section>

  <section class="room">
    <div class="room-label">03 / MEETING ROOM</div>
    <div class="meeting-table">Переговорная</div>
    <div class="office-plants" aria-hidden="true"><span>🪴</span><span>🌿</span></div>
  </section>

  <section class="room">
    <div class="room-label">04 / RELEASE DESK</div>
    <div class="desk-grid">
      {#each staff.slice(4) as person}
        <article class={{ "office-desk": true, idle: person.state === "idle" }}>
          <span class="person" aria-hidden="true">{person.face}</span>
          <span class="monitor" aria-hidden="true"></span>
          <strong>{person.name}</strong>
          <small>{person.role} · {person.status}</small>
        </article>
      {/each}
    </div>
    <div class="office-plants" aria-hidden="true"><span>🪴</span></div>
  </section>
</div>

<div class="demo-notice">
  <strong>Демонстрационный план.</strong>
  Состав команды и статусы пока примерные. После появления моделей workflow
  рабочие места будут отображать реальные состояния запусков и событий DSH.
</div>

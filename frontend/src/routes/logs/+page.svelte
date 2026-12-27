<script lang="ts">
  import { onMount } from "svelte";

  type AuditEntry = {
    id: number;
    actor: string;
    action: string;
    target_type: string;
    target_id: string;
    message: string;
    ip_address: string | null;
    created_at: string;
  };

  let entries = $state<AuditEntry[]>([]);
  let isLoading = $state(true);
  let error = $state("");

  onMount(async () => {
    try {
      const response = await fetch("/api/v1/audit/?limit=200", {
        headers: { Accept: "application/json" },
        cache: "no-store"
      });
      const payload = (await response.json()) as { entries?: AuditEntry[]; detail?: string };
      if (!response.ok) throw new Error(payload.detail || "Не удалось загрузить журнал.");
      entries = payload.entries ?? [];
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка загрузки журнала.";
    } finally {
      isLoading = false;
    }
  });

  function formatDate(value: string): string {
    return new Date(value).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "long",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit"
    });
  }
</script>

<svelte:head>
  <title>Журнал действий — Agent Forge</title>
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">SYSTEM ADMINISTRATION / AUDIT TRAIL</div>
    <h1>Журнал действий</h1>
    <p>История входов в систему и изменений, выполненных пользователями.</p>
  </div>
  <span class="environment-badge">{entries.length} ЗАПИСЕЙ</span>
</section>

<section class="panel log-panel">
  {#if isLoading}
    <div class="empty-state">Загружаем журнал…</div>
  {:else if error}
    <div class="empty-state error">{error}</div>
  {:else if entries.length === 0}
    <div class="empty-state">Записей пока нет. События появятся после входа и первых изменений.</div>
  {:else}
    <div class="table-wrap">
      <table>
        <thead><tr><th>Дата и время</th><th>Пользователь</th><th>Действие</th><th>Описание</th><th>IP-адрес</th></tr></thead>
        <tbody>
          {#each entries as entry (entry.id)}
            <tr>
              <td>{formatDate(entry.created_at)}</td>
              <td><strong>{entry.actor}</strong></td>
              <td><span class="action-badge">{entry.action}</span></td>
              <td class="message-cell">{entry.message || entry.target_id}</td>
              <td>{entry.ip_address || "—"}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <div class="table-footer">Показаны последние {entries.length} записей (максимум 200).</div>
  {/if}
</section>

<style>
  .log-panel { overflow: hidden; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 10px; text-align: left; }
  th { padding: 13px 15px; border-bottom: 1px solid #e9eee8; color: #9aa59d; font-size: 9px; font-weight: 700; white-space: nowrap; }
  td { padding: 13px 15px; border-bottom: 1px solid #f0f2ef; color: #79877e; vertical-align: middle; white-space: nowrap; }
  td strong { color: #425748; font-size: 10px; }
  .action-badge { display: inline-block; padding: 5px 8px; border-radius: 20px; color: #4d7457; background: #edf7ed; font-size: 9px; }
  .message-cell { max-width: 340px; overflow: hidden; text-overflow: ellipsis; }
  .table-footer { padding: 12px 15px; color: #9aa59d; font-size: 9px; }
  .empty-state { padding: 34px 14px; color: #98a39b; font-size: 11px; text-align: center; }
  .empty-state.error { color: #a15e55; }
</style>

<script lang="ts">
  import { onMount } from "svelte";

  type User = {
    id: number;
    username: string;
    email: string;
    first_name: string;
    last_name: string;
    is_active: boolean;
    is_admin: boolean;
    date_joined: string;
    last_login: string | null;
  };

  let users = $state<User[]>([]);
  let username = $state("");
  let email = $state("");
  let password = $state("");
  let makeAdmin = $state(false);
  let error = $state("");
  let notice = $state("");
  let isLoading = $state(true);
  let isSubmitting = $state(false);

  function csrfToken(): string {
    const value = document.cookie
      .split("; ")
      .find((item) => item.startsWith("csrftoken="))
      ?.split("=")[1];
    return value ? decodeURIComponent(value) : "";
  }

  async function apiRequest(url: string, method = "GET", body?: Record<string, unknown>): Promise<Response> {
    return fetch(url, {
      method,
      headers: {
        Accept: "application/json",
        ...(body ? { "Content-Type": "application/json" } : {}),
        ...(method !== "GET" ? { "X-CSRFToken": csrfToken() } : {})
      },
      body: body ? JSON.stringify(body) : undefined
    });
  }

  async function loadUsers(): Promise<void> {
    try {
      const response = await apiRequest("/api/v1/users/");
      const payload = (await response.json()) as { users?: User[]; detail?: string };
      if (!response.ok) throw new Error(payload.detail || "Не удалось загрузить пользователей.");
      users = payload.users ?? [];
      error = "";
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка загрузки пользователей.";
    } finally {
      isLoading = false;
    }
  }

  async function createUser(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    error = "";
    notice = "";
    isSubmitting = true;
    try {
      const response = await apiRequest("/api/v1/users/", "POST", {
        username,
        email,
        password,
        is_admin: makeAdmin
      });
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) throw new Error(payload.detail || "Не удалось создать пользователя.");
      username = "";
      email = "";
      password = "";
      makeAdmin = false;
      notice = "Пользователь создан.";
      await loadUsers();
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка создания пользователя.";
    } finally {
      isSubmitting = false;
    }
  }

  async function updateUser(user: User, changes: Record<string, unknown>): Promise<void> {
    error = "";
    notice = "";
    try {
      const response = await apiRequest("/api/v1/users/" + user.id + "/", "PATCH", changes);
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) throw new Error(payload.detail || "Не удалось изменить пользователя.");
      notice = "Изменения сохранены.";
      await loadUsers();
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка изменения пользователя.";
    }
  }

  function formatDate(value: string | null): string {
    return value
      ? new Date(value).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" })
      : "Ещё не входил";
  }

  onMount(() => {
    void loadUsers();
  });
</script>

<svelte:head>
  <title>Пользователи — Agent Forge</title>
</svelte:head>

<section class="page-heading">
  <div>
    <div class="eyebrow">SYSTEM ADMINISTRATION</div>
    <h1>Пользователи</h1>
    <p>Учётные записи сотрудников, права доступа и состояние аккаунтов.</p>
  </div>
  <span class="environment-badge">{users.length} УЧЁТНЫХ ЗАПИСЕЙ</span>
</section>

{#if error}<div class="notice error" role="alert">{error}</div>{/if}
{#if notice}<div class="notice success" role="status">{notice}</div>{/if}

<section class="panel create-panel">
  <div class="section-heading">
    <div><h2>Добавить пользователя</h2><p>Обычная учётная запись создаётся без прав администратора.</p></div>
  </div>
  <form class="user-form" onsubmit={createUser}>
    <label>Логин<input bind:value={username} autocomplete="off" required minlength="3" /></label>
    <label>Электронная почта<input bind:value={email} type="email" /></label>
    <label>Временный пароль<input bind:value={password} type="password" autocomplete="new-password" required minlength="8" /></label>
    <label class="checkbox-label"><input bind:checked={makeAdmin} type="checkbox" /> Назначить администратором</label>
    <button class="primary-link" type="submit" disabled={isSubmitting}>{isSubmitting ? "Создаём…" : "Создать пользователя"}</button>
  </form>
</section>

<section class="panel users-panel">
  <div class="section-heading"><div><h2>Все пользователи</h2><p>Администратор может менять права и блокировать доступ.</p></div></div>
  {#if isLoading}
    <div class="empty-state">Загрузка пользователей…</div>
  {:else if users.length === 0}
    <div class="empty-state">Пользователей пока нет.</div>
  {:else}
    <div class="table-wrap">
      <table>
        <thead><tr><th>Пользователь</th><th>Роль</th><th>Статус</th><th>Последний вход</th><th>Действия</th></tr></thead>
        <tbody>
          {#each users as user (user.id)}
            <tr>
              <td><strong>{user.username}</strong><small>{user.email || "Почта не указана"}</small></td>
              <td><span class:admin-role={user.is_admin} class="role-badge">{user.is_admin ? "Администратор" : "Пользователь"}</span></td>
              <td><span class:inactive={!user.is_active} class="state-badge">{user.is_active ? "Активен" : "Заблокирован"}</span></td>
              <td>{formatDate(user.last_login)}</td>
              <td>
                <div class="row-actions">
                  <button type="button" onclick={() => updateUser(user, { is_admin: !user.is_admin })}>
                    {user.is_admin ? "Снять права" : "Сделать админом"}
                  </button>
                  <button type="button" class="danger-action" onclick={() => updateUser(user, { is_active: !user.is_active })}>
                    {user.is_active ? "Заблокировать" : "Разблокировать"}
                  </button>
                </div>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</section>

<style>
  .notice { margin-bottom: 12px; padding: 11px 14px; border-radius: 9px; font-size: 11px; }
  .notice.error { color: #984f47; background: #fbefed; }
  .notice.success { color: #426d4d; background: #edf7ed; }
  .create-panel, .users-panel { margin-bottom: 16px; padding: 20px; }
  .section-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 15px; }
  .section-heading h2 { margin: 0 0 5px; color: #34473b; font: 600 15px "Space Grotesk", sans-serif; }
  .section-heading p { margin: 0; color: #97a198; font-size: 10px; }
  .user-form { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 13px; align-items: end; }
  label { display: grid; gap: 6px; color: #68786d; font-size: 10px; font-weight: 650; }
  input:not([type="checkbox"]) { width: 100%; min-height: 39px; padding: 0 10px; border: 1px solid #e0e7df; border-radius: 7px; background: #fbfcfa; color: #35483b; font: inherit; }
  .checkbox-label { display: flex; grid-column: span 2; align-items: center; gap: 8px; min-height: 39px; }
  .user-form button { min-height: 39px; border: 0; cursor: pointer; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 10px; text-align: left; }
  th { padding: 10px; border-bottom: 1px solid #e9eee8; color: #9aa59d; font-size: 9px; font-weight: 700; white-space: nowrap; }
  td { padding: 12px 10px; border-bottom: 1px solid #f0f2ef; color: #79877e; vertical-align: middle; }
  td strong, td small { display: block; }
  td strong { color: #425748; font-size: 11px; }
  td small { margin-top: 4px; color: #a1aaa3; font-size: 9px; }
  .role-badge, .state-badge { display: inline-block; padding: 5px 8px; border-radius: 20px; color: #607469; background: #f0f3ef; font-size: 9px; white-space: nowrap; }
  .role-badge.admin-role { color: #3e704d; background: #edf7ed; }
  .state-badge { color: #3e704d; background: #edf7ed; }
  .state-badge.inactive { color: #9a5e53; background: #fbefed; }
  .row-actions { display: flex; flex-wrap: wrap; gap: 6px; }
  .row-actions button { padding: 6px 8px; border: 1px solid #e2e9e1; border-radius: 6px; color: #52765a; background: #fff; cursor: pointer; font-size: 9px; white-space: nowrap; }
  .row-actions button:hover { background: #f4f8f2; }
  .row-actions button.danger-action { color: #a15e55; border-color: #f0e0dd; }
  .empty-state { padding: 26px 10px; color: #98a39b; font-size: 11px; text-align: center; }
  @media (max-width: 900px) { .user-form { grid-template-columns: repeat(2, minmax(0, 1fr)); } .user-form button { width: 100%; } }
  @media (max-width: 560px) { .user-form { grid-template-columns: 1fr; } .checkbox-label { grid-column: auto; } }
</style>

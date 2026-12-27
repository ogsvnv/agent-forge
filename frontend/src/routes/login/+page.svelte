<script lang="ts">
  let username = $state("");
  let password = $state("");
  let error = $state("");
  let isSubmitting = $state(false);

  function csrfToken(): string {
    const value = document.cookie
      .split("; ")
      .find((item) => item.startsWith("csrftoken="))
      ?.split("=")[1];
    return value ? decodeURIComponent(value) : "";
  }

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    error = "";
    isSubmitting = true;

    try {
      const response = await fetch("/api/v1/auth/login/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ username, password })
      });
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail || "Не удалось войти.");
      }

      const next = new URLSearchParams(window.location.search).get("next");
      const destination = next?.startsWith("/") && !next.startsWith("//") ? next : "/";
      window.location.assign(destination);
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка авторизации.";
    } finally {
      isSubmitting = false;
    }
  }
</script>

<svelte:head>
  <title>Вход — Agent Forge</title>
  <meta name="robots" content="noindex,nofollow" />
</svelte:head>

<div class="auth-page">
  <section class="auth-card">
    <a class="auth-brand" href="/">AF <span>AGENT FORGE</span></a>
    <div class="eyebrow">WELCOME BACK</div>
    <h1>Вход в систему</h1>
    <p class="auth-description">Войдите, чтобы продолжить работу с проектами и AI-командой.</p>

    <form onsubmit={submit}>
      <label>
        Логин
        <input bind:value={username} name="username" autocomplete="username" required autofocus />
      </label>
      <label>
        Пароль
        <input bind:value={password} name="password" type="password" autocomplete="current-password" required />
      </label>
      {#if error}<div class="form-error" role="alert">{error}</div>{/if}
      <button class="primary-link auth-submit" type="submit" disabled={isSubmitting}>
        {isSubmitting ? "Входим…" : "Войти"}
      </button>
    </form>

    <div class="auth-footnote">Доступ к системе предоставляется администратором.</div>
  </section>
</div>

<style>
  .auth-page { display: grid; min-height: 100vh; place-items: center; padding: 24px; background: #f3f5f1; }
  .auth-card { width: min(100%, 420px); padding: 36px; border: 1px solid #e4e9e3; border-radius: 18px; background: #fff; box-shadow: 0 16px 50px #253b2c0d; }
  .auth-brand { display: flex; align-items: center; gap: 10px; margin-bottom: 38px; color: #244d3b; font: 800 20px "Space Grotesk", sans-serif; }
  .auth-brand span { font-size: 11px; letter-spacing: 1.3px; }
  h1 { margin: 9px 0; color: #253b2e; font: 600 27px "Space Grotesk", sans-serif; }
  .auth-description { margin: 0 0 24px; color: #849087; font-size: 12px; line-height: 1.6; }
  form { display: grid; gap: 16px; }
  label { display: grid; gap: 7px; color: #55665b; font-size: 11px; font-weight: 650; }
  input { width: 100%; min-height: 43px; padding: 0 12px; border: 1px solid #dfe6df; border-radius: 8px; color: #2d4234; background: #fbfcfa; font: inherit; outline: none; }
  input:focus { border-color: #83a88a; box-shadow: 0 0 0 3px #83a88a20; }
  .auth-submit { width: 100%; margin-top: 4px; border: 0; cursor: pointer; }
  .auth-submit:disabled { cursor: wait; opacity: .65; }
  .form-error { padding: 10px 12px; border-radius: 8px; color: #984f47; background: #fbefed; font-size: 11px; }
  .auth-footnote { margin-top: 22px; padding-top: 16px; border-top: 1px solid #edf0ec; color: #9aa59d; font-size: 10px; }
  @media (max-width: 480px) { .auth-card { padding: 27px 22px; } }
</style>

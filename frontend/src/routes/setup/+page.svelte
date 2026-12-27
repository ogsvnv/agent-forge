<script lang="ts">
  let username = $state("");
  let email = $state("");
  let password = $state("");
  let confirmation = $state("");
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
    if (password !== confirmation) {
      error = "Пароли не совпадают.";
      return;
    }

    isSubmitting = true;
    try {
      const response = await fetch("/api/v1/auth/setup/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ username, email, password })
      });
      const payload = (await response.json()) as { detail?: string };
      if (!response.ok) {
        throw new Error(payload.detail || "Не удалось создать администратора.");
      }
      window.location.assign("/");
    } catch (caught) {
      error = caught instanceof Error ? caught.message : "Ошибка первоначальной настройки.";
    } finally {
      isSubmitting = false;
    }
  }
</script>

<svelte:head>
  <title>Первичная настройка — Agent Forge</title>
  <meta name="robots" content="noindex,nofollow" />
</svelte:head>

<div class="auth-page">
  <section class="auth-card">
    <a class="auth-brand" href="/">AF <span>AGENT FORGE</span></a>
    <div class="eyebrow">INITIAL SETUP</div>
    <h1>Создание администратора</h1>
    <p class="auth-description">Это первичная настройка системы. Первая учётная запись получит полные права администратора. После создания администратора эта форма будет закрыта.</p>

    <form onsubmit={submit}>
      <label>
        Логин
        <input bind:value={username} name="username" autocomplete="username" required minlength="3" />
      </label>
      <label>
        Электронная почта
        <input bind:value={email} name="email" type="email" autocomplete="email" />
      </label>
      <label>
        Пароль
        <input bind:value={password} name="new-password" type="password" autocomplete="new-password" required minlength="8" />
      </label>
      <label>
        Повторите пароль
        <input bind:value={confirmation} name="password-confirmation" type="password" autocomplete="new-password" required minlength="8" />
      </label>
      {#if error}<div class="form-error" role="alert">{error}</div>{/if}
      <button class="primary-link auth-submit" type="submit" disabled={isSubmitting}>
        {isSubmitting ? "Создаём…" : "Создать администратора"}
      </button>
    </form>

    <div class="auth-footnote">После настройки вход в систему будет доступен только по созданным учётным записям.</div>
  </section>
</div>

<style>
  .auth-page { display: grid; min-height: 100vh; place-items: center; padding: 24px; background: #f3f5f1; }
  .auth-card { width: min(100%, 460px); padding: 36px; border: 1px solid #e4e9e3; border-radius: 18px; background: #fff; box-shadow: 0 16px 50px #253b2c0d; }
  .auth-brand { display: flex; align-items: center; gap: 10px; margin-bottom: 34px; color: #244d3b; font: 800 20px "Space Grotesk", sans-serif; }
  .auth-brand span { font-size: 11px; letter-spacing: 1.3px; }
  h1 { margin: 9px 0; color: #253b2e; font: 600 26px "Space Grotesk", sans-serif; }
  .auth-description { margin: 0 0 22px; color: #849087; font-size: 12px; line-height: 1.65; }
  form { display: grid; gap: 14px; }
  label { display: grid; gap: 7px; color: #55665b; font-size: 11px; font-weight: 650; }
  input { width: 100%; min-height: 42px; padding: 0 12px; border: 1px solid #dfe6df; border-radius: 8px; color: #2d4234; background: #fbfcfa; font: inherit; outline: none; }
  input:focus { border-color: #83a88a; box-shadow: 0 0 0 3px #83a88a20; }
  .auth-submit { width: 100%; margin-top: 4px; border: 0; cursor: pointer; }
  .auth-submit:disabled { cursor: wait; opacity: .65; }
  .form-error { padding: 10px 12px; border-radius: 8px; color: #984f47; background: #fbefed; font-size: 11px; }
  .auth-footnote { margin-top: 20px; padding-top: 15px; border-top: 1px solid #edf0ec; color: #9aa59d; font-size: 10px; line-height: 1.5; }
  @media (max-width: 480px) { .auth-card { padding: 27px 22px; } }
</style>

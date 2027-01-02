<script lang="ts">
  import { goto } from "$app/navigation";
  import { page } from "$app/state";
  import { onMount } from "svelte";
  import type { Snippet } from "svelte";
  import "../app.css";

  type LayoutProps = { children: Snippet };

  type User = {
    id: number;
    username: string;
    email: string;
    first_name: string;
    last_name: string;
    is_admin: boolean;
  };

  type SessionState = {
    authenticated: boolean;
    setup_required: boolean;
    user: User | null;
  };

  let { children }: LayoutProps = $props();
  let auth = $state<SessionState | null>(null);
  let checking = $state(true);

  const navigation = [
    { href: "/", label: "Обзор", icon: "⌂" },
    { href: "/office", label: "Офис", icon: "▦" },
    { href: "/projects", label: "Проекты", icon: "◫" },
    { href: "/tasks", label: "Задачи", icon: "☷" },
    { href: "/employees", label: "Сотрудники", icon: "♧" }
  ];

  function isAuthPage(pathname: string): boolean {
    return pathname === "/login" || pathname === "/setup";
  }

  function isActive(href: string, pathname: string): boolean {
    return pathname === href ||
      (href === "/projects" && pathname.startsWith("/projects/")) ||
      (href === "/tasks" && pathname.startsWith("/tasks/")) ||
      (href === "/employees" && pathname.startsWith("/employees/"));
  }

  async function signOut(): Promise<void> {
    const csrf = document.cookie
      .split("; ")
      .find((item) => item.startsWith("csrftoken="))
      ?.split("=")[1];

    await fetch("/api/v1/auth/logout/", {
      method: "POST",
      headers: csrf ? { "X-CSRFToken": decodeURIComponent(csrf) } : {}
    });
    window.location.assign("/login");
  }

  onMount(async () => {
    try {
      const response = await fetch("/api/v1/auth/session/", {
        cache: "no-store",
        credentials: "same-origin"
      });
      if (!response.ok) {
        throw new Error("Не удалось проверить сессию.");
      }
      auth = (await response.json()) as SessionState;
    } catch {
      auth = { authenticated: false, setup_required: false, user: null };
    } finally {
      checking = false;
    }
  });

  $effect(() => {
    if (checking || !auth) return;

    const pathname = page.url.pathname;
    if (!auth.authenticated) {
      if (auth.setup_required && pathname !== "/setup") {
        void goto("/setup");
      } else if (!auth.setup_required && pathname !== "/login") {
        const next = pathname + page.url.search;
        void goto("/login?next=" + encodeURIComponent(next));
      }
      return;
    }

    if (isAuthPage(pathname)) {
      void goto("/");
      return;
    }

    if (!auth.user?.is_admin && (pathname === "/users" || pathname === "/logs")) {
      void goto("/");
    }
  });
</script>

<svelte:head>
  <title>Agent Forge — From Task to Product</title>
  <meta
    name="description"
    content="Agent Forge — рабочее пространство команды AI-разработчиков."
  />
</svelte:head>

{#if checking || !auth || (!auth.authenticated && !isAuthPage(page.url.pathname)) || (auth.authenticated && isAuthPage(page.url.pathname))}
  <div class="auth-loading">Проверка доступа к Agent Forge…</div>
{:else if !auth.authenticated}
  {@render children()}
{:else}
  <div class="app-shell">
    <aside class="sidebar">
      <a class="brand" href="/" aria-label="Agent Forge — главная">
        <span class="brand-mark">AF</span>
        <span class="brand-copy">
          <strong>AGENT FORGE</strong>
          <small>ENGINEERING COMPANY</small>
        </span>
      </a>

      <div class="nav-caption">WORKSPACE</div>
      <nav aria-label="Основная навигация">
        {#each navigation as item}
          <a class:active={isActive(item.href, page.url.pathname)} href={item.href}>
            <span class="nav-icon">{item.icon}</span>
            <span>{item.label}</span>
          </a>
        {/each}
      </nav>

      {#if auth.user?.is_admin}
        <div class="nav-caption admin-caption">ADMINISTRATION</div>
        <nav aria-label="Управление системой">
          <a class:active={page.url.pathname === "/users"} href="/users">
            <span class="nav-icon">♙</span>
            <span>Пользователи</span>
          </a>
          <a class:active={page.url.pathname === "/logs"} href="/logs">
            <span class="nav-icon">≡</span>
            <span>Журнал действий</span>
          </a>
        </nav>
      {/if}

      <div class="sidebar-bottom">
        <span class="pulse-dot"></span>
        <div>
          <strong>Prototype environment</strong>
          <small>Infrastructure preview</small>
        </div>
      </div>
    </aside>

    <div class="main-column">
      <header class="topbar">
        <div>
          <span class="topbar-overline">AGENT FORGE / WORKSPACE</span>
          <strong>AI Engineering Company</strong>
        </div>
        <div class="topbar-account">
          <span class="account-name">{auth.user?.username}</span>
          {#if auth.user?.is_admin}<span class="account-role">ADMIN</span>{/if}
          <button class="logout-button" type="button" onclick={signOut}>Выйти</button>
        </div>
      </header>

      <main class="page-content" class:office-page={page.url.pathname === "/office"}>
        {@render children()}
      </main>
    </div>
  </div>
{/if}

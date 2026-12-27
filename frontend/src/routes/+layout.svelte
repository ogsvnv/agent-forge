<script lang="ts">
  import { page } from "$app/state";
  import "../app.css";
  import type { LayoutProps } from "./$types";

  let { children }: LayoutProps = $props();

  const navigation = [
    { href: "/", label: "Обзор", icon: "⌂" },
    { href: "/office", label: "Офис", icon: "▦" },
    { href: "/projects", label: "Проекты", icon: "◫" },
    { href: "#tasks", label: "Задачи", icon: "↗" },
    { href: "#team", label: "Команда", icon: "♧" }
  ];
</script>

<svelte:head>
  <title>Agent Forge — From Task to Product</title>
  <meta
    name="description"
    content="Agent Forge — рабочее пространство команды AI-разработчиков."
  />
</svelte:head>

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
        <a class={{ active: page.url.pathname === item.href || (item.href === "/projects" && page.url.pathname.startsWith("/projects/")) }} href={item.href}>
          <span class="nav-icon">{item.icon}</span>
          <span>{item.label}</span>
        </a>
      {/each}
    </nav>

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
      <span class="environment-badge"><i></i> SERVER PROTOTYPE</span>
    </header>

    <main class="page-content">
      {@render children()}
    </main>
  </div>
</div>

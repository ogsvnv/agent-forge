

export const index = 9;
let component_cache;
export const component = async () => component_cache ??= (await import('../entries/pages/projects/_page.svelte.js')).default;
export const imports = ["_app/immutable/nodes/9.BZ05d-o3.js","_app/immutable/chunks/CQ7zc1Bw.js"];
export const stylesheets = ["_app/immutable/assets/9.CBr3PpZu.css"];
export const fonts = [];

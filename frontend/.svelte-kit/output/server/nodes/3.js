

export const index = 3;
let component_cache;
export const component = async () => component_cache ??= (await import('../entries/pages/employees/_page.svelte.js')).default;
export const imports = ["_app/immutable/nodes/3.CDh1lqOV.js","_app/immutable/chunks/CQ7zc1Bw.js","_app/immutable/chunks/DUrCnAyg.js"];
export const stylesheets = ["_app/immutable/assets/3.CrqR_HRo.css"];
export const fonts = [];

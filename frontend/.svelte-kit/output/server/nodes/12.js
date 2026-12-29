

export const index = 12;
let component_cache;
export const component = async () => component_cache ??= (await import('../entries/pages/setup/_page.svelte.js')).default;
export const imports = ["_app/immutable/nodes/12.BJTbyEnQ.js","_app/immutable/chunks/CQ7zc1Bw.js"];
export const stylesheets = ["_app/immutable/assets/12.BkUagfwT.css"];
export const fonts = [];



export const index = 7;
let component_cache;
export const component = async () => component_cache ??= (await import('../entries/pages/logs/_page.svelte.js')).default;
export const imports = ["_app/immutable/nodes/7.DvGiBzMc.js","_app/immutable/chunks/CQ7zc1Bw.js"];
export const stylesheets = ["_app/immutable/assets/7.CqOWM9sR.css"];
export const fonts = [];

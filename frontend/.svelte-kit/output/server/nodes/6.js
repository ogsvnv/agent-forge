

export const index = 6;
let component_cache;
export const component = async () => component_cache ??= (await import('../entries/pages/login/_page.svelte.js')).default;
export const imports = ["_app/immutable/nodes/6.gDClBV-c.js","_app/immutable/chunks/CQ7zc1Bw.js"];
export const stylesheets = ["_app/immutable/assets/6.D2_wrI7I.css"];
export const fonts = [];

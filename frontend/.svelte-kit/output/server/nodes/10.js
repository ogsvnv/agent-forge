

export const index = 10;
let component_cache;
export const component = async () => component_cache ??= (await import('../entries/pages/projects/_projectId_/_page.svelte.js')).default;
export const imports = ["_app/immutable/nodes/10.BW4wh2Wg.js","_app/immutable/chunks/CQ7zc1Bw.js","_app/immutable/chunks/BBN_aNtg.js","_app/immutable/entry/payload.DSmR2FwN.js","_app/immutable/chunks/CsEWvzkf.js"];
export const stylesheets = ["_app/immutable/assets/10.REJ1gMl0.css"];
export const fonts = [];

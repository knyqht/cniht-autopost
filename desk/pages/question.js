// What build.mjs asked GitHub and the page asks again is the same question when it differs only in the time it was asked
export const question = url => { const [path, q] = url.split("?"), p = new URLSearchParams(q); if (p.has("created")) p.set("created", "day"); p.sort(); return path + "?" + p; };

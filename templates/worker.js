{% load static %}
const CACHE = "terekaonline-cash-v3";
const assets = [
    "/cash/", "{% static 'src/cash.js' %}", "{% static 'src/style.css' %}",
    "{% static 'src/cash.webmanifest' %}", "{% static 'src/terekaonline.svg' %}",
    "{% static 'src/terekaonline-192.png' %}", "{% static 'src/terekaonline-512.png' %}",
    "{% static 'src/lucide/chevron-down.svg' %}",
];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c=>c.addAll(assets))));
self.addEventListener("activate", e => e.waitUntil(Promise.all([
    caches.delete("dotsales-cash-v1"), caches.delete("dotsales-cash-v2"), self.clients.claim(),
])));
self.addEventListener("fetch", e => {
    const url=new URL(e.request.url);
    if (e.request.method==="GET" && assets.some(asset=>new URL(asset,self.location.origin).href===url.href)) {
        e.respondWith(caches.open(CACHE).then(async c=>(await c.match(e.request)) || fetch(e.request)));
    }
});

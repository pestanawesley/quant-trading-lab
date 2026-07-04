/* Service Worker DESATIVADO de propósito (estava causando "versão velha grudada").
   Este worker se autodestrói: limpa todos os caches e se desregistra.
   Sem cache = o painel sempre carrega a versão mais nova direto do servidor. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    try {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
      await self.registration.unregister();
      const cs = await self.clients.matchAll({ type: 'window' });
      cs.forEach((c) => c.navigate(c.url));
    } catch (e) {}
  })());
});
/* sem 'fetch' handler: todas as requisições vão direto pra rede (sempre fresco) */

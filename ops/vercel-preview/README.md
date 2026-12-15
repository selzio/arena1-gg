# ARENA1 Demo Viewer: Vercel Preview only

Prototype for Almost Lost, Blood Run and 6plus with a read-only public package catalog. No automatic Workshop preparation. Do not promote to production or change the domain yet.

Copy the deployed viewer public directory to a staging directory outside the repo. In staging, apply viewer.patch to viewer.mjs using patch -p1, and copy offline-catalog.mjs beside it. Add an offline-catalog.json containing manifest, maps and players. Each resource descriptor has src (HTTPS public Blob URL), dst (in-game /baseq3 filename), and size (bytes). Keep personal demos, credentials and local configs out of the output. The demo file selection stays local in the browser.

Stage the result under static/demo-viewer in Vercel Build Output v3. Route /demo-viewer/ to its index before the SPA fallback; keep preview protected and unindexed. The existing live Python service is unchanged. Only Preview is linked to the test Blob store.

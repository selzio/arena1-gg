# ARENA1: faster images and quiet tool pages

- Demo Viewer and Respawn Lab use a flat charcoal backdrop, without downloading the wall or running dust and lamp effects. Their app interfaces and footer stay in place.
- Small displays get 900-pixel cover variants. The homepage preloads the appropriate cover rather than waiting for its application bundle.
- Tournament tape uses two small crops with the existing clip shapes, not the whole homepage cover.
- The same four playable-map images are delivered as 720-pixel WebP previews on both championship pages. The original images remain available.
- The responsive homepage release bundle changes only the static image properties, mirrored in `src/pages/FfaHome.tsx`.

Deploy with `python3 apply.py <arena-static-root> <viewer-index.html> <committed public directory>`. Add `--rollback` to reverse the link and markup changes without deleting versioned assets.

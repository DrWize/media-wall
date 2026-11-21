# Media Wall Platform working guide

Read README.md and TODO.md first. This is independent of the production esp32-nowplaying checkout.

- Use Docker for primary development, testing and distribution; target native Proxmox LXC with systemd for eventual production. Debian/Proxmox OS updates are outside scope. Maintain the separate HA companion. HACS distributes the companion, not the engine.
- Reuse the engine and shared renderer; keep provider matching/artwork fallback logic in one backend.
- Media is the core onboarding journey. Weather/Plants are bonuses after media success.
- Setup UI/help/validation/errors are English only. Existing viewer localization is separate.
- One HA connection initially; multiple organizational homes/rooms. Weather places and display clock timezone are independent.
- Track reuse in docs/reuse-manifest.json and implementation/evidence in TODO.md.

## Boundaries

- Do not edit/deploy/control production esp32-nowplaying or Home Assistant as part of this repository's work.
- Use isolated preview/test data under .local and synthetic fixtures. Live deployment is a separate task with a named target.
- Never import private config, tokens, sessions, .storage, credentials, caches or built installers into tracked files.
- Preserve display-only access, CSRF/revocation, server-side provider credentials and unrelated settings.
- Distinguish inherited code, implemented features, regression checks, browser evidence and hardware acceptance.
- Stage explicit files. Remote/public publication requires a user request.

## Verification

Run appropriate Python/JavaScript checks. Keep generated output ignored. Do not depend on mounted HA shares, another project's environment or production services. Baseline evidence is in docs/verification.md.

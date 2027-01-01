# Media Wall navigation priorities

| Section | Submenu | Route |
| --- | --- | --- |
| Media preview | Live preview | `/` |
| Media preview | Simulation | `/?mode=simulation` |
| Media preview | Recently played | `/recently-played` |
| Manage | Home defaults | `/setup?tab=base` |
| Manage | Connections | `/setup?tab=connections` |
| Manage | Homes & rooms | `/setup?tab=organize` |
| Manage | Displays | `/setup?tab=displays` |
| Maintenance | Backups & updates | `/maintenance` |
| Maintenance | Advanced settings | `/admin` |

Each section opens its first submenu item. A bare `/setup` link resumes saved progress. During first-run setup or a display draft, Media preview and Advanced settings are gated by the existing setup rules. Backup and restore require the host worker. Sign-in at `/login` and paired displays at `/wall/<display-id>` have their own access flows.

## Prioritized checklist

1. Keep three section links on the top row and show the active section’s bookmarks in the second row.
2. Use the Manage submenu for setup tab navigation. Preserve onboarding prerequisites, draft resume and cancellation, sign-out controls, and display-only access.
3. Verify the menu from each destination in isolated Docker. Add a room, change a display’s player assignment, and confirm both changes after reload. Verify maintenance with and without the worker. Track backup and restore results separately from navigation.
4. Verify the same journey on `192.168.1.97` after a separately authorized deployment. Live restore is a separate acceptance action.

## Local verification

- Chromium on a loopback-only Docker preview checked all section links from every submenu page. It verified active states, keyboard navigation at 390 px, direct links, reload, history, first-run gating, draft resume and cancellation, and display-only page and API access.
- Prior Docker checks covered room and player persistence, maintenance without a worker, and browser-based full backup and restore with a worker.
- The Linux Docker suite ran 333 Python tests with two fixture-dependent skips. All 19 JavaScript suites passed. Deployment and browser acceptance on `.97` are pending.

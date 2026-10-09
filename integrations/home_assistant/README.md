# Home Assistant companion

Status: specification only. No installable integration is included yet.

Target a HACS-compatible custom integration with UI configuration, authenticated VM access and a shared-renderer dashboard card. Runtime packaging will be custom_components/media_wall with manifest/version, config flow, reconfiguration, English setup strings, redacted diagnostics and unload support.

First milestone: connect a VM, validate a display-scoped pairing grant, access only that display's state/artwork via HA-authenticated handlers and render one media card. No Admin/provider tokens in browser configuration. Plain iframe embedding is incompatible with inherited frame headers and cross-site cookies.

See [architecture](../../docs/architecture.md), [onboarding](../../docs/onboarding.md) and [TODO](../../TODO.md). HACS packaging/public repository creation has not been performed.

Official references:
- https://hacs.xyz/docs/publish/integration/
- https://hacs.xyz/docs/publish/start/
- https://developers.home-assistant.io/docs/config_entries_index/

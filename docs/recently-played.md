# Recently played

The administrator can enable history under **Media preview → Recently played**. It starts disabled on fresh and upgraded installations. Only successful live polls of configured players can record entries. Simulation and setup probes do not collect history. Disabling collection keeps existing entries available until expiry or clear.

The first playing observation creates an entry for a movie, episode or music track. The entry identifies the player and playback source, and uses the title with episode or artist/album metadata to distinguish media. Repeated polls update the last observation without adding cards. A pause keeps the same entry while the player stays in the live snapshot. An observed stop or source/item change ends it. After a polling gap of up to two minutes, including a quick service restart, playback of the same item resumes the entry. The page shows the first observed playback time using the browser timezone.

The history database lives under the installation's private data directory. It retains up to 250 entries for 30 days, with up to 25 MiB of thumbnails inside the database. The app uses already-resolved poster or album art and shows a placeholder when it has no suitable image. It stores no artwork URLs or provider credentials. Administrators can disable collection or clear all entries and thumbnails. A currently playing item can appear again on the next successful poll if collection remains enabled.

Display access links and the Home Assistant companion have no history access. Backups of the full data directory can contain history and artwork. Keep them private. Clearing current history leaves previous backup snapshots intact.

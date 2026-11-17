# Local onboarding testing

URL: http://127.0.0.1:8081/login

The test uses the new account screen and four permanent tabs: Base setup, Connections, Homes & rooms and Displays. Create your own administrator and enter provider credentials by hand. It starts with no imported credentials, players or displays. The original test data is retained separately; this test uses .local/onboarding-wizard/data.

The private .local/manual-testing/credentials.txt remains available for the requested existing HA/TMDB/Plex/MQTT values. It is ignored, restricted to the current Windows user and excluded from releases. No values are copied into application settings automatically.

## Run

```powershell
.\.venv\Scripts\python.exe -m service.app --config config/vm-web.example.yaml --data .local/onboarding-wizard/data --web-host 127.0.0.1 --web-port 8081
```

Normal mode waits for a configured media display before starting media reads. Plant reads wait for the Plants module. MQTT is used only for explicitly configured ESP32 panels. Use --preview-only to keep all background workers stopped while testing only setup/sample previews; live draft preview still reads selected providers on request.

1. Choose home defaults in Base setup, then connect HA in Connections, discover players and select them. Test optional TMDB/Plex/MQTT or skip.
2. Review suggested rooms in Homes & rooms, add homes/rooms and confirm any TV/speaker association.
3. In Displays, create a Browser/tablet display, select players, try live/sample preview and Finish.
4. Open the generated display link; try Add another display, then optional Weather/Plants.
5. Test Save and exit, logout, refresh and restart persistence. After login, a completed installation resumes System settings with all four tabs available.
6. Revisit Base setup, Connections and Homes & rooms and apply Save changes. Edit a saved display using Save display; verify its access link and identity remain unchanged and no duplicate is created.

The initial HA companion and optional Windows installer have separate packaging instructions; browser displays remain the first acceptance target. Physical ESP32 acceptance is not implied by Web/API checks. No production service or HA configuration is modified by this project's implementation.

For another fresh account test, choose a new ignored data directory. To reset only the administrator, stop this local instance and run the same command with --reset-admin; connections/displays are retained. Restart normally and create an account again.

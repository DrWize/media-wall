# Shared logo contributions

The private Media Wall source repository hosts the reviewed library in `service/shared-logos`. Approved assets ship in Docker images and native source bundles with the corresponding application release. Updating the application refreshes the library. The engine needs no GitHub access and makes no library download requests at runtime.

To propose a logo, open a pull request with only the proposed asset and its entry in `service/shared-logos/index.json`. Supply the exact app or channel identity, the file, the authoritative source, the attribution text, and the terms that permit redistribution with the application. Use a lowercase filename with hyphens and a single `.png` or `.jpg` suffix. The maintainer checks the identity, rights and dark-background preview before merging. The source check validates that the bundled inventory matches its static image files and that each image meets the upload size and pixel limits.

The initial inventory is empty until assets have passed that review. Private uploads and household playback data stay in the instance's data directory. A logo saved through the admin UI is a private override. Sharing it always requires an explicit contribution and review.

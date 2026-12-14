# Siccora Launcher – Plugin and design catalog

This repository holds the plugin and design catalog of the [Siccora Launcher](https://github.com/sicco0803/siccora-launcher):
the signed list (`catalog.json`) the launcher shows under **Settings → Plugins → Discover** and **Settings → Appearance → Discover**, and a copy of every
published file (see *Releases*).

## Submit a plugin

1. Build your plugin (see the launcher's plugin documentation) and create the file in the launcher:
   **Settings → Plugins → developer mode → Create plugin file …**
2. Attach the `.scplugin` file to a **public GitHub release** of your own repository.
3. [Open a submission](../../issues/new?template=submit-plugin.yml) and paste the download link.

The automatic check answers in the issue within a few minutes. If something fails, fix it and edit the issue –
the check runs again. After the check has passed, Siccora Studio adds the plugin to the catalog.
New versions are submitted the same way; only the account that first submitted a plugin ID can publish
updates for it.

## Submit a design

Make your design in the [design tool](https://launcher.siccora.com/designer/) and click **Export design → Share it with everyone →
Submit design**. You don't need a GitHub account. Designs written by hand: [submit a file](https://launcher.siccora.com/designer/submit.html).
Everything else is in the [guide](https://launcher.siccora.com/guides/designs/).

A design can't run programs and can't load anything from the internet. The check makes sure of that and
draws pictures of the design in the launcher. Siccora Studio looks at those pictures before a design is added.

## What is checked for plugins

- the same checks the launcher runs on every install: file types, size limits, the manifest and permissions,
  no code loaded from the internet, no programs hidden in text
- a virus scan (ClamAV)
- a trial run in a browser without network access, recording errors and connection attempts
- version numbers only go up, and a plugin ID belongs to the account that first submitted it

The exact file that passed the check is copied into this repository's releases, so it cannot be swapped later.
Badges in the launcher: **Automatically checked** – passed all of the above; **Reviewed by Siccora** – also
looked at by Siccora Studio; **Official** – developed and signed by Siccora Studio.

No automatic check can prove that code is harmless. In the launcher every plugin also runs isolated and may only
do what the user confirms when installing it.

## Files

| File | Purpose |
|---|---|
| `catalog.json` | signed list read by the launcher – do not edit by hand |
| `catalog-src.json` | working list; changes by the owner are signed automatically |
| `checker/` | the check code (copied from the launcher source) |

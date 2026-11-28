# PyPotter for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Add PyPotter to HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=JustBeanie&repository=pypotter-home-assistant&category=integration)
[![Set up PyPotter in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pypotter)
[![cortisol: low](https://img.shields.io/badge/cortisol-low-6B8F71?style=flat&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0iI2ZmZiIgZD0iTTQgMjFjLS42LTYgMi4yLTExLjYgOS0xNC41IDMtMS4zIDUuOC0xLjYgNy0xLjUuNCA0LjgtMS4yIDkuNi01IDEyLjQtMi43IDItNiAyLjYtOC42IDIuMUw0IDIxem0yLjItMi4zYzIuNi0zLjggNi02LjcgMTAuMy04LjgtNC42IDEuMy04LjQgNC4zLTEwLjMgOC44eiIvPjwvc3ZnPg%3D%3D)](CHILL.md)

Cast spells, train gestures, and watch physical wand casts from your Home Assistant dashboard. The [PyPotter web GUI](https://github.com/JustBeanie/PyPotter) and the cards share the same training data and history.

## Before installing

- Use Home Assistant Core 2026.11 or later with the [MQTT integration](https://www.home-assistant.io/integrations/mqtt/) configured.
- Run PyPotter with the [companion backend changes](https://github.com/JustBeanie/PyPotter/pull/59). This backend provides the authenticated `GET /api/v1/instance` endpoint. Enable MQTT on PyPotter and point it at the same broker. Set a generated ASCII secret as `PYPOTTER_API_TOKEN` on PyPotter. Leave `PYPOTTER_EDGE_MODE=on` to keep the web GUI accessible.
- Give Home Assistant the HTTPS URL of your PyPotter server. HTTP is supported on loopback when both processes share that address. For a separate host, use a trusted certificate and put PyPotter behind a private HTTPS reverse proxy. In the supplied Compose setup, PyPotter is published on the Docker host's loopback for use by a proxy on that host.

## Install

1. Open the **Add PyPotter to HACS** badge (Home Assistant 2026.11 opens it in Marketplace), or add `JustBeanie/pypotter-home-assistant` under **Settings → Marketplace → Add from link** with category **Integration**. Download **PyPotter** and restart Home Assistant.
2. Open the **Set up PyPotter in Home Assistant** badge, or go to **Settings → Devices & services → Add integration → PyPotter**. Enter the backend URL and the PyPotter API token.
3. Under **Settings → Dashboards → Resources**, add `/pypotter/pypotter-cards.js` as a **JavaScript module**. The Resources menu is available to administrators with Advanced Mode enabled. Reload the dashboard after adding the resource.
4. Edit the dashboard, search for **PyPotter** in the card picker, and add **cast spell**, **training**, or **cast history**. Pick the PyPotter instance in the card editor. The bundled cards use the active Home Assistant theme.

For a manual install, copy this repository's `custom_components/pypotter` directory into the same path under your Home Assistant config directory, restart Home Assistant, and begin at step 2.

## Use physical wand casts

Run the existing camera script on your camera host with `PYPOTTER_API_TOKEN` set in the environment or PyPotter's `.env` file.

```bash
python PyPotter.py <camera-index-or-stream-url> --pypotter-url https://your-pypotter-host
```

The camera sends the finished gesture trace to PyPotter for classification. Successful casts appear as **IR camera** in history. The legacy camera command remains available for installations using direct Home Assistant REST calls.

## Automate a spell

In the automation editor, choose the PyPotter **Spell cast** entity as a target for **Event received**, then select a spell type. Newly trained spells are available after the integration refreshes. The training card updates the spell list as soon as a save succeeds.

This sample sends a Home Assistant notification. Use your own **Spell cast** entity ID in the target.

```yaml
alias: PyPotter demo spell
triggers:
  - trigger: event.received
    target:
      entity_id: event.pypotter_spell_cast
    options:
      event_type:
        - incendio
actions:
  - action: persistent_notification.create
    data:
      title: PyPotter
      message: Incendio was cast.
mode: queued
```

Existing MQTT discovery devices and automations can keep running. When moving an automation to **Event received**, replace its existing spell trigger and verify one action per cast. Leave PyPotter's optional legacy REST calls disabled for the new setup if MQTT handles those same actions.

## Connections and permissions

History requires read access to the **Spell cast** entity. Casting requires control access. Training requires a Home Assistant administrator. The cards authenticate with Home Assistant and use the PyPotter token stored in the integration.

If MQTT is offline, the backend can still save successful casts. History catches up when the API is reachable. Automations are driven by live casts and do not replay the saved history. To change the PyPotter URL or token, use **Reconfigure** on the paired integration. Use a unique MQTT client ID and topic prefix for each instance.

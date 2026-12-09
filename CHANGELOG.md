# Changelog

## 0.130.7 (2026-12-09)

- Fix: a wrong password was accepted in the setup form and when Home Assistant asked for the passwords again. It is now refused with the error on the form.
- Fix: when Casambi refuses the login while the integration is running, Home Assistant asks for the passwords again. Before, the integration logged in again with the refused password every 30 seconds.
- Fix: a connection error during a reconnect no longer ends the reconnecting; the lights came back only after a restart of Home Assistant.
- Fix: a reconnect that is under way is stopped when the integration is unloaded or reloaded.
- Security: the session ids aiocasambi logs after a login and when a websocket opens are replaced in the debug log too. If you have posted a debug log made with 0.130.5 or 0.130.6, change your Casambi passwords.
- Security: a password with a space, comma, quote or brace in it is replaced as a whole in the debug log while the setup form checks it. Before, only its first word was.

## 0.130.6 (2026-12-08)

- New: when Casambi refuses the login, Home Assistant asks for the passwords again (reauthentication) instead of leaving the integration broken.
- Changed: only one Casambi entry can be set up. The integration never supported a second one; adding it is now refused.
- Changed: the API key and both passwords are password fields in the setup form.
- Fix: reloading and removing the integration work without a restart of Home Assistant. Each entry keeps its own connection and closes it when it is unloaded; the "restart required" repair is gone.
- Fix: a failed setup is reported to Home Assistant, which tries again later when Casambi cannot be reached.
- Fix: a dropped websocket starts a reconnect, and no reconnect is started after the integration is unloaded.
- Fix: unloading closes the websocket connections. aiocasambi only marked them as stopped and connected again after the network timeout, so every reload left one more connection behind.
- Fix: a websocket that was started before the start-up timeout expired is stopped.
- Security: credentials are also replaced in tracebacks in the log, not only in the message line.

## 0.130.5 (2026-12-02)

- Security: the API key, e-mail address, passwords and session ids are no longer written to the debug log. The integration logged the setup form and the whole YAML configuration of Home Assistant, and aiocasambi logs its request headers and login data. A log filter now replaces them with `**REDACTED**`, in the integration's own log lines and in those of aiocasambi. If you have posted a debug log before, change your Casambi passwords and API key.
- Fix: setup failed on a Home Assistant that has `async-timeout` 5 or none at all (`'Timeout' object does not support the context manager protocol`, or the module was missing). The integration now uses `asyncio.timeout`.
- Fix: after a failed reconnect no new attempt was made (the retry was scheduled as a coroutine that never ran, and an error left aiocasambi's reconnect switched off).
- Fix: a unit that can only be switched on and off no longer makes Home Assistant reject the light (colour mode `ONOFF`).
- Fix: when Casambi does not answer during start-up, Home Assistant now tries again by itself instead of asking for a restart.
- Fix: each setup flow keeps its own data.
- Removed: the code for setting the lights up from YAML. It could not work any more and the integration has been set up from the UI for a long time.
- Maintenance: tests that run the integration in Home Assistant, and a workflow that runs them.

## 0.130.4 (2026-11-29)

- Manifest: category `lighting.lighting_systems` added, so Home Assistant files the integration under Lighting.

## 0.130.3 (2026-11-29)

- HACS: validation workflow added; brand assets (icon and logo) included in the integration, so Home Assistant and HACS show the Casambi logo.
- Repository description and topics set for inclusion in the HACS default list.

## 0.130.2 (2026-11-28)

- Fix: setup-flow help links moved to description placeholders (required by current hassfest).
- Fix: `CONFIG_SCHEMA` declared (config entry only).
- Fix: controllers no longer share one mutable default entity list.
- Maintenance: code cleaned up with ruff; GitHub workflows updated (current action versions, CodeQL v3).

## 0.130.1 (2026-11-28)

- Fix: periodic polling of the network state never ran (the coroutine was handed to an executor job and never awaited), so light states could go stale when a websocket update was missed.
- Fix: removed the `via_device` reference to a network device that is never created; Home Assistant warns about it and will stop accepting it in 2027.8.

## 0.130.0 (2026-11-27)

First release of the maintained fork (based on hellqvio86/home_assistant_casambi 0.129).

- Fix: works again on Home Assistant 2026.3 and later (colour temperature in kelvin instead of the removed mired attributes).
- Fix: coordinator is created in the event loop, not in an executor job.
- Fix: no `BRIGHTNESS` colour mode next to `COLOR_TEMP`/`RGB`/`RGBW`.
- Fix: switching on with a colour temperature from off also switches the light on / sets brightness first.

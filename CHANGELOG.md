# Changelog

## 0.130.0 (2026-11-27)

First release of the maintained fork (based on hellqvio86/home_assistant_casambi 0.129).

- Fix: works again on Home Assistant 2026.3 and later (colour temperature in kelvin instead of the removed mired attributes).
- Fix: coordinator is created in the event loop, not in an executor job.
- Fix: no `BRIGHTNESS` colour mode next to `COLOR_TEMP`/`RGB`/`RGBW`.
- Fix: switching on with a colour temperature from off also switches the light on / sets brightness first.

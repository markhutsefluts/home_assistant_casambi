# Casambi Cloud for Home Assistant (maintained fork)

![GitHub release (latest by date)](https://img.shields.io/github/v/release/markhutsefluts/home_assistant_casambi)
![GitHub](https://img.shields.io/github/license/markhutsefluts/home_assistant_casambi)

This is a maintained fork of [hellqvio86/home_assistant_casambi](https://github.com/hellqvio86/home_assistant_casambi),
which was archived in November 2026. The original stopped loading on Home Assistant 2026.3 and later
(`cannot import name 'ATTR_COLOR_TEMP' from 'homeassistant.components.light'`). This fork fixes that and
keeps the same domain (`casambi`), so existing installations keep their entities and automations.

## What changed compared to the original

- **Home Assistant 2026.3+**: colour temperature uses kelvin (`ATTR_COLOR_TEMP_KELVIN`, `min/max_color_temp_kelvin`) instead of the removed mired attributes.
- **Startup fix**: the coordinator is created in the event loop instead of an executor job (it is async).
- **Colour modes**: `BRIGHTNESS` is no longer reported next to `COLOR_TEMP`/`RGB`/`RGBW`, which Home Assistant no longer allows.
- **Colour temperature from off**: a light that is off is switched on (or set to the requested brightness) before the colour temperature is sent, so scenes with a colour temperature work.

See [CHANGELOG.md](CHANGELOG.md).

## Your own Casambi API key is required

This integration talks to the official [Casambi Cloud API](https://developer.casambi.com/). **Every user needs their own API key.**
No key, e-mail address or password is included in this repository; you enter them yourself in the setup flow
(Settings → Devices & services → Add integration → Casambi):

1. your Casambi Cloud **API key**,
2. the **e-mail address** of your Casambi site account,
3. the **site (user) password** and the **network password**.

They are stored only in your own Home Assistant (config entry). Casambi currently hands out API keys only in limited numbers;
request one from Casambi support (support@casambi.com). If you cannot get a key, use the Bluetooth integration
[lkempf/casambi-bt-hass](https://github.com/lkempf/casambi-bt-hass) instead.

## Known limitation

The Casambi gateway can drop commands when many lights are switched at exactly the same time (for example a scene
with ten or more lights). If that happens, switch the lights one after another with a short delay (2–3 s) in a script.

## Switching from the original

1. HACS (Marketplace) → remove *Casambi* (hellqvio86), keep the integration entry.
2. HACS → custom repositories → add `https://github.com/markhutsefluts/home_assistant_casambi` (type: Integration) → download.
3. Restart Home Assistant. Your existing configuration and entities are reused.

## Not supported devices

| OEM   | Fixture Model  | Comment                                                                                                                                                                                                                 |
| ----- | -------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| OLIGO | GRACE PL HA TW | Integration do not support two dimmers, hardware is needed in order to develop support for controls': [{'name': 'dimmer0', 'type': 'Dimmer', 'value': 0.0}, {'name': 'dimmer1', 'type': 'Dimmer', 'value': 0.0}         |
| OLIGO | CURVED         | Support for light with two dimmers (up and down light) is currently limited. Both dimmers are controlled simultaneously with one light entity in Home Assistant, no separate control implemented as of today (see #54). |

## Supported devices

### Lights

#### Supported modes

These modes are implemented:

-   on/off
-   brightness
-   color temperature
-   rgb
-   rgbw

### Distribution/Vertical

Distribution/Vertical is supported by using **casambi.light_turn_on** service, see screenshot below:
![Screenshot](/misc/docs/images/screenshot_casambi_turn_on_light_service.png)

## Usage

### Prerequisite

-   [Home Assistant](https://www.home-assistant.io/)
-   Request developer api key from Casambi: https://developer.casambi.com/
-   Setup a site: https://support.casambi.com/support/solutions/articles/12000041325-how-to-create-a-site
-   Running Casambi app with gateway enabled: https://support.casambi.com/support/solutions/articles/12000017046-how-to-enable-a-gateway-for-a-network-

### Installation

#### Installation via HACS (recommended)

1. Setup HACS https://hacs.xyz/
2. HACS -> custom repositories -> add `https://github.com/markhutsefluts/home_assistant_casambi` (Integration) -> Casambi Cloud -> Download
3. Restart home assistant (you have installed a custom plugin).
4. Go to Settings -> "Devices & Services" -> Add integration -> Casambi
5. Follow the setup flow.

#### "Manual" Installation

Just place the directory "casambi" in to your 'custom_components' folder.

### Troubleshot

#### Enable logging in your configuration.yml

Set logging to debug mode for integration and [aiocasambi](https://github.com/hellqvio86/aiocasambi) (library that the integration uses):

```
logger:
  default: info
  logs:
    homeassistant.components.casambi: debug
    custom_components.casambi: debug
    aiocasambi: debug
```

Since 0.130.5 the API key, e-mail address, passwords and session ids are replaced by `**REDACTED**` in these log lines. Still read a log before you post it: names of your networks and lights are in it. A debug log made with an older version contains your credentials, so don't share one, and change your passwords and API key if you did.

## Other Casambi projects

-   https://github.com/hellqvio86/aiocasambi - The Asynchronous I/O Casambi library that this project uses
-   https://github.com/hellqvio86/casambi - Casambi python library
-   https://github.com/awahlig/homebridge-casambi Homebridge plugin for Casambi
-   https://github.com/lkempf/casambi-bt-hass Home Assistant integration for Casambi with Bluetooth support

## Authors

-   **Olof Hellqvist** - _Initial work_ (original project)
-   **Mark Vermeulen** - _Maintained fork, Home Assistant 2026 fixes_

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details

## Disclaimer

This custom component is neither affiliated with nor endorsed by Casambi.

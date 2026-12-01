# Oldy

A 1960s teal transistor radio for Android that plays South Africa's FM stations over the internet. It runs in landscape only.

## How it works

- **Tuning knob (big):** turn it with your finger like a real knob. The red needle moves across the 88–108 MC dial. A light tick plays every 0.1 MHz, and a firmer click plays when you land on a station. If you stop slightly off a station, AFC pulls it in.
- **Volume knob (small):** turn it all the way left to switch the radio **OFF** (you'll feel a heavy click).
- **Between stations** you hear real FM hiss, and the station fades in as you tune onto it.
- **Settings are on the back.** Hold the *SOLID STATE* badge and the radio turns around. On the back you'll find:
  - **Station region** selector: Johannesburg, Pretoria, Cape Town, Durban, Gqeberha, East London, Bloemfontein, Polokwane.
  - **Backdrop** selector: Studio, Morning, Sunset, Night, Bushveld, Beach, Lounge, or *My Photo* from your gallery.
  - **Graphic equaliser:** 7 faders (60 Hz – 15 kHz, ±12 dB).
  - **Toggle switches:** Transistor sound, Poor signal, Vibration, Dial labels.
  - Tap the case to turn the radio back round.

## Stations

Frequencies come from published transmitter lists for each city, using the main transmitter. Streams are found at runtime through the free, open [Radio Browser](https://www.radio-browser.info) directory and cached on the phone. A station with no stream online plays only static, like a station that's off air.

## Graphics

Every part of the radio, the backdrops and the service panel was modelled and rendered in Blender (Cycles), so what you see is a rendered photograph and nothing is drawn by the app. The knob's knurling repeats evenly around it, which lets the knob turn without the lighting turning with it. The rendering scripts live in `tools/`.

## Build

GitHub Actions builds the APK on every push to `main` (the *Build APK* workflow). Download it from the run's artifacts or from the **latest** release.

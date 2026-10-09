# Native Weather digits

`wall-digits.ttf` is a subset of Roboto Light, for the light clock and temperature
on openHASP. It includes digits, separators, degrees and AM/PM. Other labels use
the embedded native font. The font is uploaded to internal storage and loaded by
openHASP at 64/56px for the clock and 72px for temperature.

Source: https://github.com/googlefonts/roboto-2/blob/38062f4b4a0be4346d07a928408da21602545e9e/src/hinted/Roboto-Light.ttf

Apache 2.0 license: `LICENSE-Roboto.txt`. Original font names/copyright are retained.
Subset with fontTools (`Subsetter.populate(text="0123456789:AMPamp .-°−")`).

The digit-only subset uses an em-height line box (hhea and OS/2 ascent 1800,
descent 248, line gap zero). All included glyphs fit these bounds. This prevents
openHASP's ellipsis mode from truncating a clock with the original whole-font
line metrics.

SHA-256: `42e420f1b2fffaa37c75e033e99707908c2589992369d70b9636ec0359e42d73`.

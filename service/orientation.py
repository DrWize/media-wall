"""Native panel orientations; inverted layouts keep the same logical dimensions."""

ORIENTATION_NAMES = ('portrait', 'landscape', 'portrait_inverted', 'landscape_inverted')
PANEL_ORIENTATION_BUTTONS = {21: 'portrait', 22: 'landscape',
                             24: 'portrait_inverted', 25: 'landscape_inverted'}


def add_inverted_profiles(profiles):
    for name in ('portrait', 'landscape'):
        base = profiles[name]
        profiles.setdefault(name + '_inverted',
                            {**base, 'rotate': (base['rotate'] + 2) % 4})

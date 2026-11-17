"""Small, flat palette for RGB565 native controls; artwork is untouched."""

BACKGROUND = '#000000'
CONTROL = '#212421'
TEXT = '#ffffff'
MUTED = '#bdbebd'
WARNING = '#e7c363'
STATUS_COLORS = {'ok': '#84d794', 'warning': WARNING, 'unavailable': MUTED}


def style_pages(pages):
    for item in pages:
        if item.get('page') == 4 and item.get('id') not in (6,7,8,9,60,63,64,65):
            continue
        if item.get('obj') == 'img':
            continue
        if 'bg_color' in item:
            item['bg_color'] = BACKGROUND
            if item.get('bg_opa', 255):
                item['bg_opa'] = 255
        if item.get('obj') == 'label':
            old = item.get('text_color', TEXT)
            item['text_color'] = TEXT if old == TEXT else WARNING if old == '#f1d7ac' else MUTED
        if item.get('obj') == 'btn':
            item.update(bg_color=CONTROL, bg_grad_color=CONTROL, bg_grad_dir=0,
                        bg_opa=255, text_color=TEXT, border_width=0, radius=6)
            if item.get('enabled') is False:
                # openHASP selector 4 is the disabled state. Override its theme
                # so current-page tabs keep the shared dark/teal appearance.
                item.update(bg_color4=CONTROL, bg_grad_color4=CONTROL, bg_grad_dir4=0,
                            bg_opa4=255, text_color4='#94d4be',
                            border_color4='#94d4be', border_width4=1)
    return pages

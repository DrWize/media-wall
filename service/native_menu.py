"""Shared left-side timed navigation on native display pages."""
from service.native_style import style_pages
from service.display_menu import native_tabs


def rail_width(width):
    return min(188, max(160, width // 3))


def menu_objects(page, width, height, watercan=False, weather=False):
    plant = page == 3
    weather_page = page == 4
    objects = [{'page': page, 'id': 9, 'obj': 'obj', 'x': 0, 'y': 0,
                'w': rail_width(width), 'h': height, 'bg_color': '#000000', 'click': 1,
                'border_width': 0, 'radius': 0, 'hidden': True}]
    choices = native_tabs(page, watercan, weather)
    controls = ((64, 'Settings'),) if weather_page else ((61, 'Previous'), (62, 'Next'), (64, 'Settings')) if plant else (
        (12, 'Next source'), (13, 'Auto: on'), (14, 'Settings'))
    for index, (object_id, text, enabled) in enumerate(choices + [(i, text, True) for i, text in controls]):
        objects.append({'page': page, 'id': object_id, 'obj': 'btn',
                        'x': 12, 'y': 20 + index*60, 'w': rail_width(width)-24,
                        'h': 50, 'text': text, 'text_font': 18, 'hidden': True,
                        'enabled': enabled})
    return style_pages(objects)

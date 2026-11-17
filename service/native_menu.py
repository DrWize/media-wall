"""Shared left-side timed navigation on native display pages."""
from service.native_style import style_pages
from service.display_menu import native_tabs
from service.menu_assets import GEAR_PATH


def rail_width(width):
    return min(188, max(160, width // 3))


def menu_objects(page, width, height, watercan=False, weather=False):
    plant = page == 3
    weather_page = page == 4
    edge = min(96, max(48, width // 10))
    objects = [{'page': page, 'id': object_id, 'obj': 'obj',
                'x': x, 'y': 0, 'w': edge, 'h': height, 'bg_opa': 0,
                'border_width': 0, 'radius': 0, 'click': 1,
                'tag': 'media-wall-edge', 'hidden': False}
               for object_id, x in ((200, 0), (201, width-edge))]
    objects += [{'page': page, 'id': 9, 'obj': 'obj', 'x': 0, 'y': 0,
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
    objects.extend([
        {'page': page, 'id': 6, 'obj': 'btn', 'x': 12, 'y': height-70,
         'w': rail_width(width)-24, 'h': 50, 'text': 'Close', 'text_font': 18, 'hidden': True},
        {'page': page, 'id': 7, 'obj': 'btn', 'x': 12, 'y': height-60,
         'w': 48, 'h': 48, 'text': '...', 'text_font': 24, 'hidden': True},
        {'page': page, 'id': 8, 'obj': 'img', 'x': 12, 'y': height-60,
         'w': 48, 'h': 48, 'src': 'S:' + GEAR_PATH, 'click': 1, 'hidden': True}
    ])
    return style_pages(objects)

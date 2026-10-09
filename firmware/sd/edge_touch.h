#pragma once

// Only the transparent Media Wall edge targets use this guard. Other native
// controls keep openHASP's normal event handling.
static bool edgeTouchAllowed(lv_obj_t* obj, lv_event_t event)
{
    const char* tag = my_obj_get_tag(obj);
    if(!tag || strcmp(tag, "\"media-wall-edge\"") != 0) return true;
    static lv_obj_t* pressed = nullptr;
    static lv_point_t origin;
    static bool cancelled = false;
    if(event == LV_EVENT_DELETE) {
        if(pressed == obj) pressed = nullptr;
        return true;
    }
    lv_indev_t* input = lv_indev_get_act();
    lv_point_t point;
    if(input) lv_indev_get_point(input, &point);
    if(event == LV_EVENT_PRESSED) {
        pressed = obj;
        cancelled = !input;
        if(input) origin = point;
        return true;
    }
    if(pressed != obj) return true;
    if(input) {
        const int dx = point.x-origin.x, dy = point.y-origin.y;
        if(dx*dx + dy*dy > 25) cancelled = true;
    }
    if(event == LV_EVENT_PRESS_LOST || event == LV_EVENT_GESTURE ||
       event == LV_EVENT_LONG_PRESSED || event == LV_EVENT_LONG_PRESSED_REPEAT) cancelled = true;
    return !cancelled;
}

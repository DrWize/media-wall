"""Native full-screen weather and independent idle rotation."""
from service.settings import display_feature_enabled
import json
import time
import textwrap
from datetime import datetime
from service.native_style import style_pages
from service.native_menu import menu_objects
from service.weather import STOCKHOLM
from service.weather_view import present, fmt
from service.weather_assets import WeatherAssets
from service.display_menu import timings


def label(object_id, x, y, width, height, font, text=''):
    return {'page':4,'id':object_id,'obj':'label','x':x,'y':y,'w':width,'h':height,'text':text,
            'text_font':font,'text_color':'#ffffff','mode':'dots','click':0}

def geometry(width,height):
    portrait=height>width
    return dict(portrait=portrait,left=18, current_w=width-36 if portrait else int(width*.39)-30,
                fx=18 if portrait else int(width*.39)+10, fw=width-36 if portrait else int(width*.61)-28,
                hourly_y=285 if portrait else 134,daily_y=420 if portrait else 266,
                daily_h=36 if portrait else 33, details_y=624 if portrait else 246)

def detail_objects(width, height, count=6):
    """Six reusable slots, compacted when the UV pair is hidden."""
    g=geometry(width,height); columns=3 if g['portrait'] and count==6 else 2
    cw=g['current_w']; gap=6; w=(cw-gap*(columns-1))//columns
    objects=[]
    for i in range(6):
        x=18+(i%columns)*(w+gap); y=g['details_y']+(i//columns)*60
        # Inactive slots stay within the canvas and are hidden at render time.
        if i>=count: y=g['details_y']
        objects += [{'page':4,'id':160+i,'obj':'obj','x':x,'y':y,'w':w,'h':58,'bg_color':'#243b51','bg_opa':150,'border_width':0,'radius':6,'click':0},
                    label(170+i,x+6,y+2,w-12,24,10),label(180+i,x+6,y+26,w-12,30,10),
                    label(190+i,x+6,y+44,w-12,12,10),
                    {'page':4,'id':210+i,'obj':'img','x':x+w-28,'y':y+26,'w':24,'h':24,'click':0,'hidden':True}]
    return objects


def make_pages(width,height,watercan=True):
    g=geometry(width,height); cw=g['current_w']; fx=g['fx']; fw=g['fw']
    pages=[{'page':4,'id':0,'bg_color':'#435366'},
           {'page':4,'id':3,'obj':'obj','x':0,'y':0,'w':width,'h':height,'bg_opa':0,'border_width':0,'click':1},
           label(10,18,4,width-36,78 if g['portrait'] else 64,64 if g['portrait'] else 56),
           label(1,18,84 if g['portrait'] else 68,width-36,24,20,'Solna'),
           label(11,18,110 if g['portrait'] else 88,width-36,22 if g['portrait'] else 20,14 if g['portrait'] else 12),
           label(2,18,height-53,width-36,20,12),
           label(12,18,138 if g['portrait'] else 102,cw-110,88,72),
           label(15,18,223 if g['portrait'] else 183,cw,26,20),label(16,18,250 if g['portrait'] else 214,cw,24,14),
           {'page':4,'id':40,'obj':'img','x':18+cw-112,'y':140 if g['portrait'] else 106,'w':112,'h':112,'click':0,'hidden':True},
           label(17,fx,g['hourly_y']-25,fw,25,16),label(18,fx,g['daily_y']-25,fw,25,16)]
    for i in range(6):
        x=fx+i*fw//6; w=fw//6-3
        pages += [label(50+i,x,g['hourly_y'],w,22,14),
                  {'page':4,'id':70+i,'obj':'img','x':x+(w-40)//2,'y':g['hourly_y']+21,'w':40,'h':40,'click':0,'hidden':True},
                  label(80+i,x,g['hourly_y']+60,w,22,18),label(90+i,x,g['hourly_y']+83,w,20,12)]
    for i in range(5):
        y=g['daily_y']+i*g['daily_h']
        pages += [label(20+i,fx,y,60,27,16),
                  {'page':4,'id':100+i,'obj':'img','x':fx+62,'y':y,'w':24,'h':24,'click':0,'hidden':True},
                  label(110+i,fx+90,y,42,27,16),label(120+i,fx+fw-107,y,42,27,16),
                  label(130+i,fx+fw-64,y,64,27,12),
                  {'page':4,'id':140+i,'obj':'obj','x':fx+134,'y':y+12,'w':max(12,fw-248),'h':5,'bg_color':'#98d9f0','radius':2,'border_width':0,'click':0}]
    pages += detail_objects(width,height)
    pages += [label(30,18,height-30,width-36,25,12)] + menu_objects(4,width,height,watercan=watercan,weather=True)
    for item in pages:
        if item.get('id') in (1, 10, 11):
            item['align'] = 'center'
        if item.get('id') in (10, 12):
            item['text_font'] = 'wall-digits_' + str(item['text_font'])
    return style_pages(pages)

def weather_text(snapshot, now=None, settings=None, location=''):
    v=present(snapshot,settings,location,now); w=v['words']; today=v['today']
    text={1:v['location'],10:v['clock'],11:v['date'],2:v['status'],12:fmt(snapshot.get('temperature'),'°'),15:v['condition'],
          16:f"{fmt(today.get('temperature'),'°')} / {fmt(today.get('templow'),'°')}"+(f"   {w['feels']} {fmt(snapshot.get('apparent_temperature'),'°')}" if snapshot.get('apparent_temperature') is not None else ''),
          17:w['hourly'],18:w['daily'],30:f"{w['updated']} {v['updated']}"}
    for i in range(6):
        row=v['hourly'][i] if i<len(v['hourly']) else {}
        text.update({50+i:row.get('label','—'),80+i:fmt(row.get('temperature'),'°'),90+i:fmt(row.get('precipitation_probability'),'%')})
    for i in range(5):
        row=v['daily'][i] if i<len(v['daily']) else {}
        text.update({20+i:row.get('label','—'),110+i:fmt(row.get('templow'),'°'),120+i:fmt(row.get('temperature'),'°'),130+i:row.get('precipitation_display','—')})
    for i in range(6):
        card=v['details'][i] if i<len(v['details']) else dict(title='',value='',note='')
        title=card['title']
        if i>=2 and ' ' in title:
            title='\n'.join(title.rsplit(' ',1))
        text[170+i]=title
        text[180+i]=card['value'] if card.get('numeric') else '\n'.join(textwrap.wrap(card['value'],18))
        text[190+i]=card['note']
    return {key:value.replace('—','--') for key,value in text.items()}


class IdlePages:
    def __init__(self, owner, state, clock=time.monotonic):
        self.owner, self.state, self.clock = owner, state, clock
        self.views, self.values, self.assets = {}, {}, {}

    def view(self, display):
        return self.views.setdefault(display['name'], {'weather': False, 'automatic': False, 'deadline': 0, 'media_available': False})

    def active(self, display):
        return self.view(display)['weather']

    def page(self, display):
        return 4 if self.active(display) else 3 if self.owner.watercan_panel.active(display) else 1

    def duration(self, display):
        key = 'weather_display_seconds' if self.active(display) else 'watercan_display_seconds'
        return timings(self.owner.config)[key]

    def select(self, display, page, profile):
        view = self.view(display)
        plant = self.owner.watercan_panel
        operation = plant.view(display).get('operation')
        if plant.active(display) and page != 3 and operation:
            self.owner.live_state.operations.finish(operation, 'panel:'+display.get('id', display['name']), 'cancelled')
        plant.view(display)['active'] = page == 3
        view['weather'] = page == 4
        # A manual visit must distinguish existing from newly resumed playback.
        if page != 1:
            view['media_available'] = self.owner.display_source(display) is not None
        view['deadline'] = self.clock()+self.duration(display)
        if page == 3:
            plant.begin(display)
        if page == 4:
            self.render(display, profile)
        self.owner.command(display, 'page', page)
        if page == 3:
            plant.render(display, profile)
        view['deadline'] = self.clock()+self.duration(display)
        if not self.owner.overlay.get(display['name']) and self.owner.config.get('display_menu', {}).get('gear_visibility') == 'always':
            self.owner.show_overlay(display, False, reset_timer=False)

    def navigate(self, display, direction, profile):
        pages = ([1] if self.owner.display_source(display) is not None else [])
        if display_feature_enabled(display, 'plants'): pages.append(3)
        if display_feature_enabled(display, 'weather'): pages.append(4)
        if not pages: return
        current = self.page(display)
        index = pages.index(current) if current in pages else (-1 if direction > 0 else 0)
        destination = pages[(index+direction) % len(pages)]
        self.select(display, destination, profile)
        if destination == 1:
            self.owner.render(display, self.owner.display_source(display), profile)
        self.owner.show_overlay(display, False)

    def tick(self, display, source, profile):
        plants_enabled = display_feature_enabled(display, 'plants')
        weather_enabled = display_feature_enabled(display, 'weather')
        if not (plants_enabled or weather_enabled):
            return
        view = self.view(display)
        if source is not None:
            newly_available = not view['media_available']
            view['media_available'] = True
            controls = self.owner.overlay.get(display['name']) and self.owner.overlay_mode.get(display['name']) == 'controls'
            if view['automatic'] or newly_available or (self.page(display) != 1 and self.clock() >= view['deadline'] and not controls):
                view['automatic'] = False
                self.select(display, 1, profile)
                self.owner.show_overlay(display, False)
            return
        if self.owner.stale:
            return  # A failed HA poll is not evidence that playback ended.
        view['media_available'] = False
        if not view['automatic']:
            view['automatic'] = True
            self.select(display, 3 if plants_enabled else 4, profile)
            self.owner.show_overlay(display, False)
        elif plants_enabled and weather_enabled and self.clock() >= view['deadline'] and not self.owner.overlay.get(display['name']):
            self.select(display, 3 if self.active(display) else 4, profile)

    def event(self, display, topic):
        weather_enabled = display_feature_enabled(display, 'weather')
        plants_enabled = display_feature_enabled(display, 'plants')
        if not (weather_enabled or plants_enabled):
            return False
        event = topic.rsplit('/', 1)[-1]
        profile = self.owner.current_profiles.get(display['name'])
        if not profile:
            return False
        if event in tuple(f'p{page}b{key}' for page in (1,3,4) for key in (200,201)):
            if self.owner.overlay.get(display['name']) and self.owner.overlay_mode.get(display['name']) == 'controls':
                self.owner.show_overlay(display, True, page=self.page(display), mode='info')
            else:
                self.navigate(display, -1 if event.endswith('b200') else 1, profile)
            return True
        if event == 'p1b18' and plants_enabled:
            self.select(display,3,profile)
            self.owner.show_overlay(display,True,page=3)
        elif event=='p1b65' and weather_enabled:
            self.select(display,4,profile)
            self.owner.show_overlay(display,True,page=4)
        elif event in ('p3b63', 'p4b63') and plants_enabled and weather_enabled:
            self.select(display, 4 if event == 'p3b63' else 3, profile)
            self.owner.show_overlay(display, True, page=self.page(display))
        elif event == 'p3b60' or (event == 'p4b60' and weather_enabled):
            source = self.owner.display_source(display)
            self.select(display, 1 if source else 3 if display_feature_enabled(display, 'plants') else 4, profile)
            if source:
                self.owner.render(display, source, profile)
            self.owner.show_overlay(display, True, page=self.page(display))
        elif event == 'p4b64' and weather_enabled:
            self.owner.show_overlay(display, True, page=2)
        elif event.startswith('p4b') and weather_enabled:
            self.owner.show_overlay(display, True, page=4)
        else:
            return False
        self.view(display)['deadline'] = self.clock()+self.duration(display)
        return True

    def render(self, display, profile):
        if not self.active(display):
            return
        snapshot=self.state.snapshot(display['idle_weather_entity'])
        settings={**self.owner.config.get('weather',{}), 'clock_timezone': display.get('clock_timezone', 'Europe/Stockholm')}
        if display.get('weather_timezone'):
            settings['forecast_timezone'] = display['weather_timezone']
        v=present(snapshot,settings,display.get('weather_location_name',''))
        text=weather_text(snapshot,settings=settings,location=display.get('weather_location_name',''))
        desired={(key,'text'):value for key,value in text.items()}
        desired[(0,'bg_color')]=v['color']
        icons={40:v['icon']+'-112'}
        icons.update({70+i:(v['hourly'][i]['icon'] if i<len(v['hourly']) else 'unknown')+'-40' for i in range(6)})
        icons.update({100+i:(v['daily'][i]['icon'] if i<len(v['daily']) else 'unknown')+'-24' for i in range(5)})
        cards=v['details']
        for obj in detail_objects(profile['width'],profile['height'],len(cards)):
            key=obj['id']; slot=key%10
            visible=slot<len(cards)
            for prop in ('x','y','w','h'):
                desired[(key,prop)]=obj[prop]
            desired[(key,'hidden')]=not visible
            if 190<=key<196:
                desired[(key,'hidden')]=not visible or not cards[slot]['note']
            if 180<=key<186 and visible:
                card=cards[slot]
                desired[(key,'text_font')]=14 if card['numeric'] else 10
                desired[(key,'h')]=18 if card['numeric'] else 30
                desired[(key,'w')]=obj['w']-(26 if card['icon'] else 0)
            if 210<=key<216:
                desired[(key,'hidden')]=True
                if visible and cards[slot]['icon']:
                    icons[key]=cards[slot]['icon']+'-24'
        assets=self.assets.setdefault(display['name'],WeatherAssets(display['url']))
        paths=assets.request(icons.values())
        for key,name in icons.items():
            desired[(key,'hidden')]=name not in paths
            if name in paths: desired[(key,'src')]='S:'+paths[name]
        g=geometry(profile['width'],profile['height']); rows=v['daily']
        lows=[r['templow'] for r in rows if r.get('templow') is not None]; highs=[r['temperature'] for r in rows if r.get('temperature') is not None]
        low=min(lows) if lows else 0; high=max(highs) if highs else low+1; span=max(high-low,1); total=max(12,g['fw']-248)
        for i in range(5):
            row=rows[i] if i<len(rows) else {}; valid=row.get('templow') is not None and row.get('temperature') is not None
            desired[(140+i,'hidden')]=not valid
            if valid:
                desired[(140+i,'x')]=g['fx']+134+int((row['templow']-low)/span*total)
                desired[(140+i,'w')]=max(3,int(max(0,row['temperature']-row['templow'])/span*total))
        cache=self.values.setdefault(display['name'],{})
        changed={}
        for (key,prop),value in desired.items():
            if cache.get((key,prop))!=value: changed.setdefault(key,{'page':4,'id':key})[prop]=value
        updates=list(changed.values())
        for index in range(0,len(updates),4):
            self.owner.command(display,'json',json.dumps(updates[index:index+4],ensure_ascii=False))
        cache.update(desired)

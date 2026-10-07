"""Native full-screen weather and independent idle rotation."""
import json
import time
from datetime import datetime
from service.native_style import style_pages
from service.native_menu import menu_objects
from service.weather import STOCKHOLM
from service.weather_view import present, fmt
from service.weather_assets import WeatherAssets


def label(object_id, x, y, width, height, font, text=''):
    return {'page':4,'id':object_id,'obj':'label','x':x,'y':y,'w':width,'h':height,'text':text,
            'text_font':font,'text_color':'#ffffff','mode':'dots','click':0}

def geometry(width,height):
    portrait=height>width
    return dict(portrait=portrait,left=18, current_w=width-36 if portrait else int(width*.39)-30,
                fx=18 if portrait else int(width*.39)+10, fw=width-36 if portrait else int(width*.61)-28,
                hourly_y=235 if portrait else 94,daily_y=365 if portrait else 230,
                daily_h=48 if portrait else 38, details_y=624 if portrait else 246)

def make_pages(width,height,watercan=True):
    g=geometry(width,height); cw=g['current_w']; fx=g['fx']; fw=g['fw']
    pages=[{'page':4,'id':0,'bg_color':'#435366'},
           {'page':4,'id':3,'obj':'obj','x':0,'y':0,'w':width,'h':height,'bg_opa':0,'border_width':0,'click':1},
           label(1,18,12,width-210,36,24,'Solna'),label(10,width-155,12,137,30,20),
           label(11,width-155,40,137,24,14),label(2,18,height-53,width-36,20,12),
           label(12,18,76,cw-110,65,48),label(15,18,144,cw,30,20),label(16,18,178,cw,24,16),
           {'page':4,'id':40,'obj':'img','x':18+cw-112,'y':65,'w':112,'h':112,'click':0,'hidden':True},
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
    for i in range(5):
        if g['portrait']:
            columns=3 if i<3 else 2
            col=i if i<3 else i-3
            row=0 if i<3 else 1
            x=18+col*(cw//columns+2); w=cw//columns-6
        else:
            col=0 if i==0 else (i-1)%2
            row=0 if i==0 else 1+(i-1)//2
            x=18+col*(cw//2+2); w=cw if i==0 else cw//2-6
        y=g['details_y']+row*55
        pages += [{'page':4,'id':160+i,'obj':'obj','x':x,'y':y,'w':w,'h':50,'bg_color':'#243b51','bg_opa':150,'border_width':0,'radius':6,'click':0},
                  label(170+i,x+7,y+3,w-14,20,12),label(180+i,x+7,y+23,w-14,24,16)]
    pages += [label(30,18,height-30,width-36,25,12)] + menu_objects(4,width,height,watercan=watercan,weather=True)
    return style_pages(pages)

def weather_text(snapshot, now=None, settings=None, location=''):
    v=present(snapshot,settings,location,now); w=v['words']; today=v['today']
    text={1:v['location'],10:v['clock'],11:v['date'],2:v['status'],12:fmt(snapshot.get('temperature'),'°'),15:v['condition'],
          16:f"{fmt(today.get('temperature'),'°')} / {fmt(today.get('templow'),'°')}"+(f"   {w['feels']} {fmt(snapshot.get('apparent_temperature'),'°')}" if snapshot.get('apparent_temperature') is not None else ''),
          17:w['hourly'],18:w['daily'],30:f"{w['updated']} {v['updated']} · Met.no / HA · amCharts CC BY 4.0"}
    for i in range(6):
        row=v['hourly'][i] if i<len(v['hourly']) else {}
        text.update({50+i:row.get('label','—'),80+i:fmt(row.get('temperature'),'°'),90+i:fmt(row.get('precipitation_probability'),'%')})
    for i in range(5):
        row=v['daily'][i] if i<len(v['daily']) else {}
        text.update({20+i:row.get('label','—'),110+i:fmt(row.get('templow'),'°'),120+i:fmt(row.get('temperature'),'°'),130+i:fmt(row.get('precipitation'),' mm',1)})
    details=[(w['wind'],fmt(snapshot.get('wind_speed'),'',1)+' / '+fmt(snapshot.get('wind_gust_speed'),' m/s',1)),
             (w['humidity'],fmt(snapshot.get('humidity'),'%')),(w['uv'],fmt(snapshot.get('uv_index'),'',1)),(w['rain_today'],fmt(v['today'].get('precipitation'),' mm',1)),(w['rain_tomorrow'],fmt(v['tomorrow'].get('precipitation'),' mm',1))]
    text.update({170+i:row[0] for i,row in enumerate(details)}); text.update({180+i:row[1] for i,row in enumerate(details)})
    return {key:value.replace('—','--') for key,value in text.items()}


class IdlePages:
    INTERVAL = 30

    def __init__(self, owner, state, clock=time.monotonic):
        self.owner, self.state, self.clock = owner, state, clock
        self.views, self.values, self.assets = {}, {}, {}

    def view(self, display):
        return self.views.setdefault(display['name'], {'weather': False, 'automatic': False, 'deadline': 0})

    def active(self, display):
        return self.view(display)['weather']

    def page(self, display):
        return 4 if self.active(display) else 3 if self.owner.watercan_panel.active(display) else 1

    def select(self, display, page, profile):
        view = self.view(display)
        plant = self.owner.watercan_panel
        operation = plant.view(display).get('operation')
        if plant.active(display) and page != 3 and operation:
            self.owner.live_state.operations.finish(operation, 'panel:'+display.get('id', display['name']), 'cancelled')
        plant.view(display)['active'] = page == 3
        view['weather'] = page == 4
        view['deadline'] = self.clock()+self.INTERVAL
        if page == 3:
            plant.begin(display)
        if page == 4:
            self.render(display, profile)
        self.owner.command(display, 'page', page)
        if page == 3:
            plant.render(display, profile)
        view['deadline'] = self.clock()+self.INTERVAL

    def tick(self, display, source, profile):
        plants_enabled = 'watercan' in display.get('modules', [])
        weather_enabled = bool(display.get('idle_weather_entity'))
        if not (plants_enabled or weather_enabled):
            return
        view = self.view(display)
        if source is not None:
            if view['automatic']:
                view['automatic'] = False
                self.select(display, 1, profile)
                self.owner.show_overlay(display, False)
            return
        if self.owner.stale:
            return  # A failed HA poll is not evidence that playback ended.
        if not view['automatic']:
            view['automatic'] = True
            self.select(display, 3 if plants_enabled else 4, profile)
            self.owner.show_overlay(display, False)
        elif plants_enabled and weather_enabled and self.clock() >= view['deadline'] and not self.owner.overlay.get(display['name']):
            self.select(display, 3 if self.active(display) else 4, profile)

    def event(self, display, topic):
        weather_enabled = bool(display.get('idle_weather_entity'))
        plants_enabled = 'watercan' in display.get('modules', [])
        if not (weather_enabled or plants_enabled):
            return False
        event = topic.rsplit('/', 1)[-1]
        profile = self.owner.current_profiles.get(display['name'])
        if not profile:
            return False
        if event=='p1b65' and weather_enabled:
            self.select(display,4,profile)
            self.owner.show_overlay(display,True,page=4)
        elif event in ('p3b63', 'p4b63') and plants_enabled and weather_enabled:
            self.select(display, 4 if event == 'p3b63' else 3, profile)
            self.owner.show_overlay(display, True, page=self.page(display))
        elif event == 'p3b60' or (event == 'p4b60' and weather_enabled):
            source = self.owner.display_source(display)
            self.select(display, 1 if source else 3 if 'watercan' in display.get('modules', []) else 4, profile)
            if source:
                self.owner.render(display, source, profile)
            self.owner.show_overlay(display, True, page=self.page(display))
        elif event == 'p4b64' and weather_enabled:
            self.owner.show_overlay(display, True, page=2)
        elif event.startswith('p4b') and weather_enabled:
            self.owner.show_overlay(display, True, page=4)
        else:
            return False
        self.view(display)['deadline'] = self.clock()+self.INTERVAL
        return True

    def render(self, display, profile):
        if not self.active(display):
            return
        snapshot=self.state.snapshot(display['idle_weather_entity'])
        settings=self.owner.config.get('weather',{})
        v=present(snapshot,settings,display.get('weather_location_name',''))
        text=weather_text(snapshot,settings=settings,location=display.get('weather_location_name',''))
        desired={(key,'text'):value for key,value in text.items()}
        desired[(0,'bg_color')]=v['color']
        icons={40:v['icon']+'-112'}
        icons.update({70+i:(v['hourly'][i]['icon'] if i<len(v['hourly']) else 'unknown')+'-40' for i in range(6)})
        icons.update({100+i:(v['daily'][i]['icon'] if i<len(v['daily']) else 'unknown')+'-24' for i in range(5)})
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

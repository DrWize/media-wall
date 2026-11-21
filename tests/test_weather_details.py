"""Synthetic precipitation/UV coverage, including DST and native reflow."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import json
import unittest
from unittest.mock import Mock, patch

from service.weather import snow_days
from service.weather_view import present
from service.idle_pages import IdlePages, detail_objects, weather_text


def hours(date='2026-11-19', zone='Europe/Stockholm'):
    local=datetime.fromisoformat(date).replace(tzinfo=ZoneInfo(zone))
    start=local.astimezone(timezone.utc)
    end=(local+timedelta(days=1)).astimezone(timezone.utc)
    return [dict(datetime=(start+timedelta(hours=i)).isoformat(), condition='snowy', precipitation=0.1)
            for i in range(int((end-start).total_seconds()/3600)+1)]


def snapshot(uv=(3,0), hourly=None):
    return dict(condition='sunny', temperature=30, hourly=hours() if hourly is None else hourly,
                daily=[dict(datetime='2026-11-18T11:00:00Z',condition='rainy',precipitation=0,uv_index=uv[0]),
                       dict(datetime='2026-11-19T11:00:00Z',condition='snowy',precipitation=2.4,uv_index=uv[1])])


NOW=datetime.fromisoformat('2026-11-18T10:00:00Z')


class WeatherDetailTests(unittest.TestCase):
    def test_snow_estimate_requires_full_local_day_with_dst(self):
        for date,count in [('2026-11-19',24),('2026-03-29',23),('2026-10-25',25)]:
            result=snow_days(hours(date),'Europe/Stockholm')[date]
            self.assertTrue(result['complete'])
            self.assertEqual(result['snow_cm'],count/10)
        # Calendar boundaries use forecast timezone, not the display clock.
        for zone in ['Pacific/Honolulu','Pacific/Kiritimati','Asia/Kolkata']:
            self.assertEqual(snow_days(hours(zone=zone),zone)['2026-11-19']['snow_cm'],2.4)

    def test_partial_coarse_duplicate_or_invalid_hours_never_become_day_totals(self):
        original=hours()
        candidates=[original[1:],original[:-1],original[:12]+original[13:],original+[original[5]],original[::3]]
        for value in [None,-1,True,float('nan')]:
            candidate=hours();candidate[8]['precipitation']=value;candidates.append(candidate)
        candidate=hours();candidate[8]['condition']='unknown';candidates.append(candidate)
        for rows in candidates:
            result=snow_days(rows,'Europe/Stockholm')['2026-11-19']
            self.assertFalse(result['complete'])
            self.assertIsNone(result['snow_cm'])

    def test_mixed_day_only_counts_snow_and_retains_total(self):
        rows=hours()
        for r in rows[:12]: r.update(condition='rainy',precipitation=0.2)
        rows[12].update(condition='snowy-rainy',precipitation=0.3)
        rows[13].update(condition='hail',precipitation=0.4)
        data=snapshot(hourly=rows);data['daily'][1].update(condition='rainy',precipitation=4.1)
        for lang,title,total in [('en','Estimated snow tomorrow','Total: 4.1 mm'),('sv','Uppskattad nysnö imorgon','Totalt: 4.1 mm')]:
            card=present(data,{'language':lang},now=NOW)['details'][-1]
            self.assertEqual((card['title'],card['value'],card['icon'],card['note']),(title,'≈1.0 cm','snowy-6',total))
        self.assertEqual(data['daily'][1]['precipitation'],4.1)

    def test_dry_missing_and_snow_without_coverage_are_distinct(self):
        for lang,dry,missing,snow_missing in [('en','No precipitation expected','Unavailable','Snow estimate unavailable'),('sv','Ingen nederbörd väntas','Ej tillgängligt','Snöprognos saknas')]:
            data=snapshot(hourly=[])
            cards=present(data,{'language':lang},now=NOW)['details']
            self.assertEqual(cards[-2]['value'],dry);self.assertIsNone(cards[-2]['icon'])
            self.assertEqual(cards[-1]['value'],snow_missing);self.assertIsNone(cards[-1]['icon'])
            data['daily'][0]['precipitation']=None
            self.assertEqual(present(data,{'language':lang},now=NOW)['details'][-2]['value'],missing)

    def test_uv_threshold_missing_and_independent_date_selection(self):
        for uv,count in [((2.9,0),4),((0,3),6),((3,0),6),((None,0),6),((None,None),6),((-1,0),6)]:
            view=present(snapshot(uv),{'language':'en'},now=NOW)
            self.assertEqual(len(view['details']),count)
            if count==6:
                self.assertEqual(view['details'][2]['title'],'UV today')
                self.assertEqual(view['details'][3]['title'],'UV tomorrow')
        data=snapshot((3,0));data['uv_index']=12
        view=present(data,{'language':'en'},now=NOW)
        self.assertEqual(view['details'][2]['value'],'3.0')
        self.assertEqual(view['details'][3]['value'],'0.0')
        view=present(data,{'language':'en'},now=datetime.fromisoformat('2026-11-18T23:01:00Z'))
        self.assertEqual(view['details'][2]['value'],'0.0')
        self.assertEqual(view['details'][3]['value'],'Unavailable')

    def test_detail_geometry_and_native_live_hide_show_updates(self):
        for width,height in [(480,800),(800,480)]:
            for count in (4,6):
                objects={o['id']:o for o in detail_objects(width,height,count)}
                for slot in range(count):
                    card=objects[160+slot]
                    for key in (170+slot,180+slot,190+slot,210+slot):
                        obj=objects[key]
                        self.assertGreaterEqual(obj['x'],card['x'])
                        self.assertGreaterEqual(obj['y'],card['y'])
                        self.assertLessEqual(obj['x']+obj['w'],card['x']+card['w'])
                        self.assertLessEqual(obj['y']+obj['h'],card['y']+card['h'])
                    self.assertLessEqual(card['y']+card['h'],height-53)
        owner=Mock();owner.config={'weather':{'language':'en'}}
        state=Mock();data=snapshot();state.snapshot.return_value=data
        display={'name':'test','url':'http://unused','idle_weather_entity':'weather.synthetic'}
        idle=IdlePages(owner,state);idle.view(display)['weather']=True
        assets=Mock();assets.request.side_effect=lambda names:{n:'/poster/'+n+'.png' for n in names};idle.assets['test']=assets
        # Freeze presentation only; real native update and asset selection paths run.
        with patch('service.idle_pages.present',side_effect=lambda snapshot,settings=None,location='',now=None:present(snapshot,settings,location,NOW)):
            idle.render(display,{'width':800,'height':480})
            self.assertFalse(idle.values['test'][(215,'hidden')])
            data['daily'][0]['uv_index']=0
            idle.render(display,{'width':800,'height':480})
            for key in (164,165,174,175,184,185,194,195,214,215):
                self.assertTrue(idle.values['test'][(key,'hidden')])
            self.assertEqual(idle.values['test'][(183,'text')],'≈2.4 cm')
            data['daily'][0]['uv_index']=3
            idle.render(display,{'width':800,'height':480})
            self.assertFalse(idle.values['test'][(165,'hidden')])
            self.assertFalse(idle.values['test'][(215,'hidden')])
            self.assertTrue(all(len(json.loads(call.args[2]))<=4 for call in owner.command.call_args_list))

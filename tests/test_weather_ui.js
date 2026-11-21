'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const ctx=vm.createContext({Intl,Date});vm.runInContext(fs.readFileSync('service/weather.js','utf8')+';globalThis.weather=WeatherUI;',ctx);const ui=ctx.weather;
const payload={data:{temperature:0,condition:'partlycloudy',sun:{above_horizon:true,next_setting:'2026-10-07T16:00:00Z',next_rising:'2026-10-08T05:00:00Z'},hourly:Array.from({length:12},(_,i)=>({datetime:`2026-10-07T${String(12+i).padStart(2,'0')}:00:00Z`,condition:'rainy',precipitation_probability:0})),daily:Array.from({length:6},(_,i)=>({datetime:`2026-10-${String(7+i).padStart(2,'0')}T10:00:00Z`,condition:'cloudy'}))},settings:{language:'sv',clock_format:'24h'},location:'Solna'};
let model=ui.model(payload,new Date('2026-10-07T12:00:00Z'));assert.equal(model.hourly.length,6);assert.equal(model.hourly[0].label,'15:00');assert.equal(model.daily.length,5);assert.equal(model.daily[0].label,'Idag');assert.equal(ui.value(0,' mm',1),'0.0 mm');assert.equal(ui.value(null,' mm'),'—');
model=ui.model(payload,new Date('2026-10-07T16:01:00Z'));assert.equal(model.theme,'night');assert.equal(model.icon,'cloudy-night-3');
for(const [stamp,expected] of [['2026-03-29T00:30:00Z','01:30'],['2026-03-29T01:30:00Z','03:30'],['2026-10-25T00:30:00Z','02:30'],['2026-10-25T01:30:00Z','02:30']])assert.equal(ui.model(payload,new Date(stamp)).clock,expected);
payload.settings={language:'en',clock_format:'12h'};model=ui.model(payload,new Date('2026-10-07T22:05:00Z'));assert.match(model.clock,/12:05 am/i);assert.equal(model.daily[0].label,'Today');model=ui.model(payload,new Date('2026-10-07T10:05:00Z'));assert.match(model.clock,/12:05 pm/i);
for(const c of [...Object.keys(ui.conditions),'unavailable','unrecognized'])for(const day of [true,false])for(const category of ['static','animated'])assert.ok(fs.existsSync(`service/weather_icons/${category}/${ui.icon(c,day)}.svg`));
console.log('Weather UI checks passed: cached windows/dates, languages, noon/midnight, DST, units, missing/zero and all condition icons.');

const rainPayload={data:{daily:[{datetime:'2026-10-24T22:30:00Z',condition:'rainy',precipitation:0},{datetime:'2026-10-25T23:30:00Z',condition:'rainy',precipitation:7.3},{datetime:'2026-10-26T23:30:00Z',condition:'rainy',precipitation:2.1}],hourly:[{datetime:'2026-10-25T01:30:00Z',condition:'rainy',precipitation:99}]},settings:{language:'en'}};
model=ui.model(rainPayload,new Date('2026-10-25T00:30:00Z'));assert.equal(ui.value(model.today.precipitation,' mm',1),'0.0 mm');assert.equal(ui.value(model.tomorrow.precipitation,' mm',1),'7.3 mm');assert.equal(model.w.rain_today,'Rain today');assert.equal(model.w.rain_tomorrow,'Rain tomorrow');
model=ui.model(rainPayload,new Date('2026-10-25T23:01:00Z'));assert.equal(model.today.precipitation,7.3);assert.equal(model.tomorrow.precipitation,2.1);
rainPayload.data.daily.shift();model=ui.model(rainPayload,new Date('2026-10-25T00:30:00Z'));assert.equal(ui.value(model.today.precipitation,' mm',1),'—');assert.equal(model.tomorrow.precipitation,7.3);rainPayload.data.daily[0].precipitation=null;model=ui.model(rainPayload,new Date('2026-10-25T00:30:00Z'));assert.equal(ui.value(model.tomorrow.precipitation,' mm',1),'—');

// Editing the location must redraw even when cached readings and clock are identical.
(async()=>{
 class Node{constructor(){this.children=[];this.dataset={};this.textContent='';this.classList={add(){}};this.attrs={};}append(...nodes){this.children.push(...nodes);}replaceChildren(...nodes){this.children=nodes;}setAttribute(k,v){this.attrs[k]=v;}getAttribute(k){return this.attrs[k];}}
 class FixedDate extends Date{constructor(...args){super(...(args.length?args:['2026-10-07T22:05:00Z']));}static now(){return new Date('2026-10-07T22:05:00Z').getTime();}}
 let renderPayload=JSON.parse(JSON.stringify(payload)),failed=false;
 ctx.Date=FixedDate;ctx.document={createElement:()=>new Node(),createElementNS:()=>new Node()};
 ctx.fetch=async()=>({ok:!failed,json:async()=>JSON.parse(JSON.stringify(renderPayload))});
 const root=new Node(),view=ui.create(root);await view.update('/weather',true);
 const clock=root.children[0].children[1].children[0].textContent;
 renderPayload.location='Stockholm Solna neighbourhood';await view.update('/weather',true);
 assert.equal(root.children[0].children[0].children[0].textContent,renderPayload.location);
 assert.equal(root.children[0].children[1].children[0].textContent,clock);
 const text=node=>node.textContent+node.children.map(text).join(' ');
 assert.ok(!text(root).includes('amCharts')&&!text(root).includes('Met.no'));
 failed=true;await view.update('/weather',true);
 assert.match(text(root.children.at(-1)),/Updated.*Showing older weather data/);
 assert.equal(root.children[0].children[1].children[0].textContent,clock);
 assert.equal(root.children[0].children[0].children[1].className,'weather-date');
 assert.equal(root.children[0].children[2].className,'weather-current');
 assert.ok(!text(root.children[0].children[2]).includes('Humidity'));
 assert.equal(root.children[3].children.length,6);
 assert.match(text(root.children[3].children[1]),/Humidity/);
 failed=false;renderPayload.settings.language='en';
 renderPayload.data.daily=[{datetime:'2026-10-08T10:00:00Z',condition:'snowy',precipitation:0},{datetime:'2026-10-09T10:00:00Z',condition:'hail',precipitation:7.3}];
 await view.update('/weather',true);
 assert.match(text(root.children[3].children[4]),/Precipitation today.*No precipitation expected/);
 assert.match(text(root.children[3].children[5]),/Hail tomorrow.*7.3 mm/);
 renderPayload.data.daily[0].condition='snowy-rainy';renderPayload.data.daily[0].precipitation=2;await view.update('/weather',true);
 assert.match(text(root.children[3].children[4]),/Sleet today/);
 failed=true;await view.update('/weather',true);
 assert.match(text(root.children[3].children[4]),/Sleet today/);
 // UV visibility must remove DOM cards and close gaps; condition changes remove old icons.
 failed=false;renderPayload.data.daily[0].uv_index=0;renderPayload.data.daily[1].uv_index=2.9;
 await view.update('/weather',true);assert.equal(root.children[3].children.length,4);
 renderPayload.data.daily[1].uv_index=3;await view.update('/weather',true);assert.equal(root.children[3].children.length,6);
 assert.match(text(root.children[3].children[2]),/UV today.*0.0/);
 assert.match(text(root.children[3].children[3]),/UV tomorrow.*3.0/);
 renderPayload.data.daily[0].condition='snowy';renderPayload.data.snow_by_date={'2026-10-08':{complete:true,snow_expected:true,snow_cm:2.4,mixed:true}};
 await view.update('/weather',true);assert.match(text(root.children[3].children[4]),/Estimated snow today.*≈2.4 cm.*Total: 2.0 mm/);
 assert.equal(root.children[3].children[4].children[0].children[0].src,'/weather-icons/animated/snowy-6.svg');
 renderPayload.data.snow_by_date={};await view.update('/weather',true);
 assert.match(text(root.children[3].children[4]),/Snow estimate unavailable/);
 assert.equal(root.children[3].children[4].children[0].children.length,1);
 console.log('Weather rendering passed: location/date, centered clock, current summary, conditional detail cards and outage retention.');
})().catch(error=>{console.error(error);process.exitCode=1;});
const remote=JSON.parse(JSON.stringify(payload));remote.settings={language:'en',clock_format:'24h',clock_timezone:'Europe/Stockholm',forecast_timezone:'Pacific/Honolulu'};
const independent=ui.model(remote,new Date('2026-10-07T12:00:00Z'));
assert.equal(independent.clock,'14:00');assert.equal(independent.hourly[0].label,'03:00');
remote.settings.clock_timezone='Pacific/Honolulu';assert.equal(ui.model(remote,new Date('2026-10-07T12:00:00Z')).clock,'02:00');

// Each calendar day owns its label; current temperature/condition must not infer precipitation type.
for(const [condition,en,sv] of [['rainy','Rain','Regn'],['pouring','Rain','Regn'],['lightning-rainy','Rain','Regn'],['snowy','Snow','Snö'],['snowy-rainy','Sleet','Snöblandat'],['hail','Hail','Hagel'],['cloudy','Precipitation','Nederbörd'],['lightning','Precipitation','Nederbörd'],['unknown','Precipitation','Nederbörd'],['custom','Precipitation','Nederbörd']]){
 for(const [language,name] of [['en',en],['sv',sv]]){
  const p={data:{condition:'sunny',temperature:30,daily:[{datetime:'2026-10-24T22:30:00Z',condition,precipitation:0},{datetime:'2026-10-25T23:30:00Z',condition:'hail',precipitation:7.3}]},settings:{language}};
  const m=ui.model(p,new Date('2026-10-25T00:30:00Z'));
  assert.equal(m.w.rain_today,name+(language==='en'?' today':' idag'));
  assert.equal(m.w.rain_tomorrow,language==='en'?'Hail tomorrow':'Hagel imorgon');
  assert.equal(ui.value(m.today.precipitation,' mm',1),'0.0 mm');
  assert.equal(ui.value(m.tomorrow.precipitation,' mm',1),'7.3 mm');
  const next=ui.model(p,new Date('2026-10-25T23:01:00Z'));
  assert.equal(next.w.rain_today,language==='en'?'Hail today':'Hagel idag');
  assert.equal(next.w.rain_tomorrow,language==='en'?'Precipitation tomorrow':'Nederbörd imorgon');
  assert.equal(m.w.rain_today,name+(language==='en'?' today':' idag'),'Models must not share mutable labels');
 }
}
assert.equal(ui.model({data:{},settings:{language:'en'}}).w.rain_today,'Precipitation today');
console.log('Daily precipitation labels passed: both languages, all conditions, independent days, missing data and DST rollover.');

// Provider summary data is computed by the backend, never by assuming daily rain is all snow.
for(const language of ['en','sv']){
 const p={settings:{language,forecast_timezone:'Pacific/Kiritimati',clock_timezone:'Europe/Stockholm'},data:{uv_index:12,daily:[{datetime:'2026-11-18T00:00:00Z',condition:'rainy',precipitation:0,uv_index:0},{datetime:'2026-11-19T00:00:00Z',condition:'snowy',precipitation:4,uv_index:3}],snow_by_date:{'2026-11-19':{complete:true,snow_expected:true,snow_cm:2,mixed:true}}}};
 const m=ui.model(p,new Date('2026-11-18T00:00:00Z'));
 assert.equal(m.tomorrow.datetime,'2026-11-19T00:00:00Z');
 assert.equal(m.details.length,6);
 assert.equal(m.details[2].value,'0.0');assert.equal(m.details[3].value,'3.0');
 assert.equal(m.details[4].value,language==='sv'?'Ingen nederbörd väntas':'No precipitation expected');
 assert.equal(m.details[4].icon,null);
 assert.equal(m.details[5].title,language==='sv'?'Uppskattad nysnö imorgon':'Estimated snow tomorrow');
 assert.equal(m.details[5].value,'≈2.0 cm');assert.equal(m.details[5].note,language==='sv'?'Totalt: 4.0 mm':'Total: 4.0 mm');
 assert.equal(m.daily[1].precipitation_display,'≈2.0 cm');
 p.data.daily[1].uv_index=2.9;assert.equal(ui.model(p,new Date('2026-11-18T00:00:00Z')).details.length,4);
 p.data.daily[0].uv_index=null;assert.equal(ui.model(p,new Date('2026-11-18T00:00:00Z')).details[2].value,language==='sv'?'Ej tillgängligt':'Unavailable');
 p.data.snow_by_date['2026-11-19'].complete=false;
 assert.equal(ui.model(p,new Date('2026-11-18T00:00:00Z')).details.at(-1).value,language==='sv'?'Snöprognos saknas':'Snow estimate unavailable');
}
console.log('Snow/UV details passed: bilingual estimates, dry/missing states, mixed totals, exact UV threshold and +14 timezone.');

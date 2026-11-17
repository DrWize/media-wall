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
 assert.equal(root.children[3].children.length,5);
 assert.match(text(root.children[3].children[1]),/Humidity/);
 console.log('Weather rendering passed: location/date, centered clock, current summary, five detail cards and outage retention.');
})().catch(error=>{console.error(error);process.exitCode=1;});
const remote=JSON.parse(JSON.stringify(payload));remote.settings={language:'en',clock_format:'24h',clock_timezone:'Europe/Stockholm',forecast_timezone:'Pacific/Honolulu'};
const independent=ui.model(remote,new Date('2026-10-07T12:00:00Z'));
assert.equal(independent.clock,'14:00');assert.equal(independent.hourly[0].label,'03:00');
remote.settings.clock_timezone='Pacific/Honolulu';assert.equal(ui.model(remote,new Date('2026-10-07T12:00:00Z')).clock,'02:00');

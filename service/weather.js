'use strict';
const WeatherUI=(()=>{
const conditions={sunny:['Soligt','Sunny','day'],'clear-night':['Klart','Clear','night'],partlycloudy:['Växlande molnighet','Partly cloudy','cloudy-day-3'],cloudy:['Molnigt','Cloudy','cloudy'],rainy:['Regn','Rain','rainy-4'],pouring:['Kraftigt regn','Heavy rain','rainy-6'],lightning:['Åska','Thunderstorm','thunder'],'lightning-rainy':['Åska och regn','Thunderstorm with rain','storm-rain'],snowy:['Snö','Snow','snowy-6'],'snowy-rainy':['Snöblandat regn','Sleet','sleet'],fog:['Dimma','Fog','fog'],hail:['Hagel','Hail','hail'],windy:['Blåsigt','Windy','wind'],'windy-variant':['Blåsigt och molnigt','Windy and cloudy','wind-cloud'],exceptional:['Ovanligt väder','Exceptional weather','unknown'],unknown:['Ej tillgängligt','Unavailable','unknown']};
const words={sv:{hourly:'Kommande timmar',daily:'5-dygnsprognos',today:'Idag',feels:'Känns som',wind:'Vind / byar',humidity:'Luftfuktighet',uv:'UV-index',rain_today:'Regn idag',rain_tomorrow:'Regn imorgon',updated:'Uppdaterad',stale:'Visar äldre väderdata',connecting:'Ansluter till Home Assistant',partial:'Delar av prognosen saknas'},en:{hourly:'Next hours',daily:'5-day forecast',today:'Today',feels:'Feels like',wind:'Wind / gusts',humidity:'Humidity',uv:'UV index',rain_today:'Rain today',rain_tomorrow:'Rain tomorrow',updated:'Updated',stale:'Showing older weather data',connecting:'Connecting to Home Assistant',partial:'Some forecast sections unavailable'}};
const numeric=v=>typeof v==='number'&&Number.isFinite(v);
const value=(v,u='',digits=0)=>numeric(v)?(Math.sign(v)*Math.floor(Math.abs(v)*10**digits+.5)/10**digits).toFixed(digits)+u:'—';
function day(sun,now,timezone='Europe/Stockholm'){let state=sun?.above_horizon??(Number(new Intl.DateTimeFormat('en-GB',{timeZone:timezone,hour:'numeric',hourCycle:'h23'}).format(now))>=6&&Number(new Intl.DateTimeFormat('en-GB',{timeZone:timezone,hour:'numeric',hourCycle:'h23'}).format(now))<18);for(const [stamp,next] of [[sun?.next_rising,true],[sun?.next_setting,false]].filter(x=>x[0]).sort((a,b)=>new Date(a[0])-new Date(b[0])))if(new Date(stamp)<=now)state=next;return state;}
function icon(condition,daytime){let name=(conditions[condition]||conditions.unknown)[2];if(condition==='partlycloudy'&&!daytime)name='cloudy-night-3';if(condition==='sunny'&&!daytime)name='night';if(condition==='clear-night'&&daytime)name='day';return name;}
function precipitationLabel(condition,language,tomorrow=false){
 const kind=({rainy:'rain',pouring:'rain','lightning-rainy':'rain',snowy:'snow','snowy-rainy':'sleet',hail:'hail'})[condition]||'precipitation';
 const names={sv:{rain:'Regn',snow:'Snö',sleet:'Snöblandat',hail:'Hagel',precipitation:'Nederbörd'},en:{rain:'Rain',snow:'Snow',sleet:'Sleet',hail:'Hail',precipitation:'Precipitation'}};
 const when=language==='sv'?(tomorrow?'imorgon':'idag'):(tomorrow?'tomorrow':'today');
 return names[language][kind]+' '+when;
}
const detailWords={en:{unavailable:'Unavailable',dry:'No precipitation expected',snow_missing:'Snow estimate unavailable',snow:'Estimated snow',today:'today',tomorrow:'tomorrow',total:'Total'},sv:{unavailable:'Ej tillgängligt',dry:'Ingen nederbörd väntas',snow_missing:'Snöprognos saknas',snow:'Uppskattad nysnö',today:'idag',tomorrow:'imorgon',total:'Totalt'}};
function precipitationDetail(row,snow,language,tomorrow=false){
 const w=detailWords[language],when=w[tomorrow?'tomorrow':'today'],amount=numeric(row.precipitation)&&row.precipitation>=0?row.precipitation:null,condition=row.condition;
 const result={title:precipitationLabel(condition,language,tomorrow),value:w.unavailable,icon:null,note:'',numeric:false};
 if(amount===0&&!snow.snow_expected){result.title=precipitationLabel(null,language,tomorrow);result.value=w.dry;}
 else if(condition==='snowy'||snow.snow_expected){
  result.title=w.snow+' '+when;result.value=w.snow_missing;
  if(snow.complete&&numeric(snow.snow_cm)&&snow.snow_cm>0){
   Object.assign(result,{value:'≈'+value(snow.snow_cm,' cm',1),icon:'snowy-6',numeric:true});
   if(snow.mixed&&amount!==null)result.note=w.total+': '+value(amount,' mm',1);
  }
 }else if(amount!==null){result.value=value(amount,' mm',1);result.numeric=true;if(['rainy','pouring','lightning-rainy','snowy-rainy','hail'].includes(condition))result.icon=icon(condition,true);}
 return result;
}
function detailCards(data,today,tomorrow,dates,language){
 const w=words[language],d=detailWords[language];
 const cards=[{title:w.wind,value:value(data.wind_speed,'',1)+' / '+value(data.wind_gust_speed,' m/s',1),icon:null,note:'',numeric:true},{title:w.humidity,value:value(data.humidity,'%'),icon:null,note:'',numeric:true}];
 const uv=[today,tomorrow].map(r=>numeric(r.uv_index)&&r.uv_index>=0?r.uv_index:null);
 if(!uv.every(v=>v!==null&&v<3))uv.forEach((v,i)=>cards.push({title:'UV '+d[i?'tomorrow':'today'],value:v===null?d.unavailable:value(v,'',1),icon:v===null?null:'day',note:'',numeric:v!==null}));
 [today,tomorrow].forEach((r,i)=>cards.push(precipitationDetail(r,data.snow_by_date?.[dates[i]]||{},language,Boolean(i))));
 return cards;
}
function model(payload,now=new Date()){
 const data=payload.data,settings=payload.settings||{},language=settings.language||'sv',locale=language==='sv'?'sv-SE':'en-GB',w={...words[language]};
 const forecastZone=settings.forecast_timezone||data.timezone||'Europe/Stockholm',clockZone=settings.clock_timezone||'Europe/Stockholm';
 const clockTime=date=>new Intl.DateTimeFormat(locale,{timeZone:clockZone,hour:'2-digit',minute:'2-digit',hourCycle:settings.clock_format==='12h'?'h12':'h23'}).format(date);
 const time=date=>new Intl.DateTimeFormat(locale,{timeZone:forecastZone,hour:'2-digit',minute:'2-digit',hourCycle:settings.clock_format==='12h'?'h12':'h23'}).format(date);
 const dateKey=date=>new Intl.DateTimeFormat('sv-SE',{timeZone:forecastZone,year:'numeric',month:'2-digit',day:'2-digit'}).format(date);
 const todayKey=dateKey(now),nextDate=new Date(todayKey+'T12:00:00Z');nextDate.setUTCDate(nextDate.getUTCDate()+1);const tomorrowKey=nextDate.toISOString().slice(0,10),daytime=day(forecastZone===clockZone?data.sun:null,now,forecastZone);let condition=data.condition||'unknown';if(condition==='sunny'&&!daytime)condition='clear-night';else if(condition==='clear-night'&&daytime)condition='sunny';
 const hourly=(data.hourly||[]).filter(r=>new Date(r.datetime)>now).slice(0,6).map(r=>({...r,label:time(new Date(r.datetime)),icon:icon(r.condition,day(forecastZone===clockZone?data.sun:null,new Date(r.datetime),forecastZone))}));
 const daily=(data.daily||[]).filter(r=>dateKey(new Date(r.datetime))>=todayKey).slice(0,5).map(r=>({...r,label:dateKey(new Date(r.datetime))===todayKey?w.today:new Intl.DateTimeFormat(locale,{timeZone:forecastZone,weekday:'short'}).format(new Date(r.datetime)),icon:icon(r.condition,true)}));
 const today=daily.find(r=>dateKey(new Date(r.datetime))===todayKey)||{},tomorrow=daily.find(r=>dateKey(new Date(r.datetime))===tomorrowKey)||{};
 w.rain_today=precipitationLabel(today.condition,language);w.rain_tomorrow=precipitationLabel(tomorrow.condition,language,true);
 const theme=!daytime?'night':['rainy','pouring','lightning','lightning-rainy'].includes(condition)?'rain':['snowy','snowy-rainy','hail'].includes(condition)?'snow':condition==='sunny'?'sun':'cloud';
 const details=detailCards(data,today,tomorrow,[todayKey,tomorrowKey],language);
 for(const r of daily){const detail=precipitationDetail(r,data.snow_by_date?.[dateKey(new Date(r.datetime))]||{},language);r.precipitation_display=detail.numeric?detail.value:r.precipitation===0?value(0,' mm',1):'—';r.precipitation_description=detail.title+': '+detail.value;}
 return {data,w,language,hourly,daily,details,theme,icon:icon(condition,daytime),condition:(conditions[condition]||conditions.unknown)[language==='sv'?0:1],clock:clockTime(now),date:new Intl.DateTimeFormat(locale,{timeZone:clockZone,weekday:'long',day:'numeric',month:'long'}).format(now),today,tomorrow,updated:data.source_updated_at?time(new Date(data.source_updated_at)):'—',status:data.connecting?w.connecting:data.stale?w.stale:Object.values(data.failures||{}).some(Boolean)?w.partial:''};
}
function create(root){
 let payload=null,request=false,nextFetch=0,failed=false,paintKey='';
 const motion=globalThis.matchMedia?.('(prefers-reduced-motion: reduce)');
 const node=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
 const image=(name,description)=>{const n=node('img','weather-icon');n.alt=description||'';n.src='/weather-icons/'+(motion?.matches?'static':'animated')+'/'+name+'.svg';n.onerror=()=>{n.onerror=null;n.src='/weather-icons/static/unknown.svg';};return n;};
 function paint(){if(!payload)return;const m=model(payload),d=m.data,w=m.w;const key=JSON.stringify([m,payload.location,Boolean(motion?.matches),failed]);if(key===paintKey)return;paintKey=key;root.dataset.theme=m.theme;root.lang=m.language;
 const header=node('header','weather-header'),place=node('h1','',payload.location||d.friendly_name||'Home'),clock=node('div','weather-clock'),context=node('div','weather-context');clock.append(node('strong','',m.clock));context.append(place,node('span','weather-date',m.date));header.append(context,clock);
 const hero=node('section','weather-current');hero.append(node('div','weather-temperature',value(d.temperature,'°')),image(m.icon,m.condition),node('h2','weather-condition',m.condition),node('p','weather-highlow',value(m.today.temperature,'°')+' / '+value(m.today.templow,'°')+(numeric(d.apparent_temperature)?' · '+w.feels+' '+value(d.apparent_temperature,'°'):'')));
 header.append(hero);
 const hours=node('section','weather-hours'),hourList=node('div','weather-hour-list');hours.append(node('h2','',w.hourly),hourList);for(let i=0;i<6;i++){const r=m.hourly[i]||{},cell=node('article','weather-hour');cell.append(node('span','',r.label||'—'),image(r.icon||'unknown'),node('strong','',value(r.temperature,'°')),node('small','',value(r.precipitation_probability,'%')));hourList.append(cell);}
 const forecast=node('section','weather-daily'),list=node('div','weather-day-list');forecast.append(node('h2','',w.daily),list);const lows=m.daily.filter(r=>numeric(r.templow)).map(r=>r.templow),highs=m.daily.filter(r=>numeric(r.temperature)).map(r=>r.temperature),low=lows.length?Math.min(...lows):0,high=highs.length?Math.max(...highs):low+1;
 for(let i=0;i<5;i++){const r=m.daily[i]||{},row=node('article','weather-day'),bar=node('meter','weather-range');bar.min=low;bar.max=Math.max(high,low+1);bar.value=numeric(r.temperature)?r.temperature:low;bar.low=numeric(r.templow)?r.templow:low;bar.high=bar.max;bar.optimum=bar.max;bar.setAttribute('aria-label',value(r.templow,'°')+' – '+value(r.temperature,'°'));bar.hidden=!numeric(r.templow)||!numeric(r.temperature);
 // Native progress dimensions provide a true low/high range without inline styles.
 const range=document.createElementNS('http://www.w3.org/2000/svg','svg');range.classList.add('weather-range-svg');range.setAttribute('viewBox','0 0 100 8');range.setAttribute('preserveAspectRatio','none');range.setAttribute('aria-label',bar.getAttribute('aria-label'));const rect=document.createElementNS('http://www.w3.org/2000/svg','rect');rect.setAttribute('x',numeric(r.templow)?String((r.templow-low)/(Math.max(high-low,1))*100):'0');rect.setAttribute('y','1');rect.setAttribute('width',numeric(r.temperature)&&numeric(r.templow)?String(Math.max(2,(r.temperature-r.templow)/Math.max(high-low,1)*100)):'0');rect.setAttribute('height','6');rect.setAttribute('rx','3');range.append(rect);
 row.append(node('span','',r.label||'—'),image(r.icon||'unknown'),node('span','',value(r.templow,'°')),range,node('strong','',value(r.temperature,'°')),node('small','',r.precipitation_display||'—'));list.append(row);}
 const details=node('section','weather-details');for(const item of m.details){
 const card=node('article','weather-detail'+(item.numeric?'':' weather-detail-message'));card.setAttribute('aria-label',item.title+': '+item.value+(item.note?' · '+item.note:''));
 const heading=node('div','weather-detail-heading');if(item.icon)heading.append(image(item.icon));heading.append(node('span','',item.title));
 card.append(heading,node('strong','',item.value));if(item.note)card.append(node('small','weather-detail-note',item.note));details.append(card);
 }
 const footer=node('footer','weather-footer');footer.append(node('span','',[w.updated+' '+m.updated,failed?w.stale:m.status].filter(Boolean).join(' · ')));root.replaceChildren(header,hours,forecast,details,footer);
 }
 async function update(url,force=false){if(request||(!force&&Date.now()<nextFetch))return;request=true;try{const response=await fetch(url);if(!response.ok)throw new Error('Weather unavailable');payload=await response.json();failed=false;nextFetch=Date.now()+15000;paint();}catch{failed=true;nextFetch=Date.now()+15000;if(!payload)root.textContent='Weather unavailable';else paint();}finally{request=false;}}
 motion?.addEventListener?.('change',()=>{paintKey='';paint();});return {update,paint};
}
return {create,model,day,icon,value,conditions};
})();

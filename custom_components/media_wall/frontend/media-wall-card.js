import './display-menu.js';
import './renderer.js';

const base=new URL('.',import.meta.url);
class MediaWallCard extends HTMLElement {
  static getConfigElement(){return document.createElement('media-wall-card-editor');}
  static getStubConfig(){return {entry_id:''};}
  constructor(){super();this.attachShadow({mode:'open'});this.generation=0;}
  setConfig(config){
    this.stop();this.config={entry_id:config.entry_id};this.start();
  }
  set hass(hass){this._hass=hass;this.start();}
  connectedCallback(){this.start();}
  disconnectedCallback(){this.stop();}
  getCardSize(){return 6;}
  stop(){this.generation++;this.renderer?.dispose();this.renderer=null;if(this.imageURL)URL.revokeObjectURL(this.imageURL);this.imageURL=null;}
  async start(){
    if(!this.isConnected||!this.config||!this._hass||this.renderer||this.loading)return;
    if(!this.config.entry_id){this.shadowRoot.textContent='Choose a paired Media Wall display in the card editor.';return;}
    this.loading=true;const generation=this.generation;
    try{
      const response=await fetch(new URL('template.html',base));
      if(!response.ok)throw Error('Media Wall card files unavailable.');
      const template=await response.text();
      if(generation!==this.generation||!this.isConnected)return;
      this.shadowRoot.innerHTML=`<link rel="stylesheet" href="${new URL('wall.css',base)}"><link rel="stylesheet" href="${new URL('display-menu.css',base)}"><style>:host{display:block;background:#08090b;color:white;font-family:system-ui}main{width:100%;height:70vh;min-height:320px}:host [hidden]{display:none!important}</style>`+template;
      this.shadowRoot.querySelector('#screen-gear img').src=new URL('display-gear.svg',base);
      this.renderer=globalThis.MediaWallRenderer.mount(this.shadowRoot,{
        displayId:this.config.entry_id,fullscreen:false,
        fetch:async url=>{
          const query=new URL(url,'http://local').searchParams;
          try{
            const data=await this._hass.callWS({type:'media_wall/request',entry_id:this.config.entry_id,operation:'state',selected:query.get('selected')||'',next:query.get('next')==='1'});
            return {ok:true,status:200,json:async()=>data};
          }catch(error){return {ok:false,status:error.code==='invalid_auth'?403:503,json:async()=>({})};}
        },
        artwork:async source=>{
          const data=await this._hass.callWS({type:'media_wall/request',entry_id:this.config.entry_id,operation:'artwork',source:source.id});
          if(generation!==this.generation)throw Error('Card closed');
          const bytes=Uint8Array.from(atob(data.content),c=>c.charCodeAt(0));
          const imageURL=URL.createObjectURL(new Blob([bytes],{type:'image/png'}));
          if(this.imageURL)URL.revokeObjectURL(this.imageURL);this.imageURL=imageURL;return imageURL;
        }
      });
    }catch(error){if(generation===this.generation)this.shadowRoot.textContent=error.message;}
    finally{this.loading=false;if(generation!==this.generation)this.start();}
  }
}
class MediaWallCardEditor extends HTMLElement {
  constructor(){super();this.attachShadow({mode:'open'});this.version=0;}
  setConfig(config){this.config=config;this.render();}
  set hass(hass){this._hass=hass;this.render();}
  connectedCallback(){this.render();}
  disconnectedCallback(){this.version++;}
  async render(){
    if(!this.isConnected||!this.config||!this._hass)return;
    const version=++this.version;
    try{
      const displays=await this._hass.callWS({type:'media_wall/list'});
      if(version!==this.version||!this.isConnected)return;
      this.shadowRoot.replaceChildren();
      const label=document.createElement('label');label.textContent='Media Wall display';
      const select=document.createElement('select');select.style.cssText='display:block;width:100%;padding:12px;margin-top:8px;font:inherit';
      const empty=document.createElement('option');empty.value='';empty.textContent=displays.length?'Choose a paired display':'Pair a display in Settings → Devices & services first';select.append(empty);
      for(const display of displays){const option=document.createElement('option');option.value=display.entry_id;option.textContent=display.name;select.append(option);}
      select.value=this.config.entry_id||'';label.append(select);this.shadowRoot.append(label);
      select.onchange=()=>{this.config={...this.config,entry_id:select.value};this.dispatchEvent(new CustomEvent('config-changed',{bubbles:true,composed:true,detail:{config:this.config}}));};
    }catch{if(version===this.version)this.shadowRoot.textContent='Paired displays unavailable. Check the Media Wall integration.';}
  }
}
customElements.define('media-wall-card-editor',MediaWallCardEditor);
customElements.define('media-wall-card',MediaWallCard);
globalThis.customCards??=[];
globalThis.customCards.push({type:'media-wall-card',name:'Media Wall',description:'Media from a paired display through Home Assistant authentication.'});

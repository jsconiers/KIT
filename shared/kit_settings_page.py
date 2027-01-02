"""kit_settings_page: how the `kit-settings ui` page looks and behaves in the browser (HTML, CSS, and script).

kit_settings_ui serves it and enforces every rule (session, CSRF, the allowlist, validation); this module only
renders. It opens on a start page (1.8.47): what needs you, your last save and an Undo for it, a card for each area,
and the settings people change most. The list on the left has the groups in kit_settings.GROUPS, each split into the
sections kit_settings_guide.TOPICS names, then Who sees what, Models, and Permissions (shown, never changed here),
then Snapshots and Review loop. The search box ("/" jumps to it) takes everyday words as well as names; there are
filters beside it, and a theme button (as the computer is, light, or dark). Each setting has a plain-English label, a
line of help, its default when yours differs, the settings that go with it, the raw key and source, a badge when it's
changed from its default, not set, or read-only, and a control that suits its type (a switch for on/off, a button for
each weekday or channel, two clocks for hours, a list for fixed choices, a number box with its range, else text). Changes are held on the page, each checked against the
server as you type, until you press Review & save in the bar at the bottom: that shows every change's diff, and
Confirm saves them all in one step (a configuration snapshot first). Nothing is sent anywhere else: no external
script, style, font, or image, and everything inline carries the page's nonce, so the Content-Security-Policy holds.
"""
import datetime as dt
import html
import json
import re

import kit_settings as ks
import kit_settings_guide as kg

e = html.escape

CSS = """
:root{--bg:#F7F6F3;--card:#FFFFFF;--fg:#1B2430;--muted:#56616E;--line:#DDD9D1;--panel:#EFEDE7;--accent:#1D4E89;--accent-fg:#FFFFFF;
--warn:#7A4E00;--warn-bg:#FFF1D2;--ok:#1E6B3D;--ok-bg:#E3F3E8;--bad:#A8071A;--bad-bg:#FDECEE;--chg:#1D4E89;--chg-bg:#E3ECF7;--focus:#D98E04;
--shadow:0 1px 2px rgba(27,36,48,.06),0 2px 8px rgba(27,36,48,.05);color-scheme:light}
:root[data-theme=dark]{--bg:#12161B;--card:#1A2027;--fg:#E8ECF0;--muted:#A8B3BE;--line:#323C46;--panel:#222A32;--accent:#8CBBF0;
--accent-fg:#0C1520;--warn:#F2C46B;--warn-bg:#3A2E12;--ok:#7BD49C;--ok-bg:#16331F;--bad:#FF9AA4;--bad-bg:#3A1A1E;--chg:#A5CBF7;
--chg-bg:#1D3550;--focus:#F2C46B;--shadow:none;color-scheme:dark}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#12161B;--card:#1A2027;--fg:#E8ECF0;--muted:#A8B3BE;--line:#323C46;
--panel:#222A32;--accent:#8CBBF0;--accent-fg:#0C1520;--warn:#F2C46B;--warn-bg:#3A2E12;--ok:#7BD49C;--ok-bg:#16331F;--bad:#FF9AA4;
--bad-bg:#3A1A1E;--chg:#A5CBF7;--chg-bg:#1D3550;--focus:#F2C46B;--shadow:none;color-scheme:dark}}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{scroll-padding-top:5.5rem;scroll-padding-bottom:7rem}
body{font:16px/1.5 system-ui,-apple-system,"Segoe UI",Arial,sans-serif;margin:0;color:var(--fg);background:var(--bg)}
a{color:var(--accent)}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.note{color:var(--muted)}
code,.kkey,pre{font-family:ui-monospace,Menlo,Consolas,monospace}
button{font:inherit;min-height:2.4rem;padding:.35rem .85rem;border:1px solid var(--line);border-radius:9px;background:var(--card);color:var(--fg);cursor:pointer}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);color:var(--accent-fg);border-color:var(--accent)}
button.link{border:0;background:none;color:var(--accent);padding:.1rem .2rem;min-height:0;text-decoration:underline;text-align:left}
button:disabled{opacity:.55;cursor:not-allowed}
input,select{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:9px;padding:.4rem .6rem;min-height:2.4rem}
.kico{width:1.25rem;height:1.25rem;flex:none;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.ktop{position:sticky;top:0;z-index:3;display:flex;flex-wrap:wrap;gap:.6rem 1rem;align-items:center;padding:.75rem 1.4rem;
background:var(--card);border-bottom:1px solid var(--line)}
.ktop h1{margin:0;font-size:1.25rem;letter-spacing:-.01em}
.ktop .ksearch{flex:1 1 20rem;display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
.ktop label{display:inline-flex;align-items:center;gap:.4rem}
input[type=checkbox]{min-height:0;width:1.1rem;height:1.1rem;accent-color:var(--accent)}
.ktop #kq{flex:1 1 16rem;min-width:11rem;background:var(--bg)}
.klayout{display:grid;grid-template-columns:16.5rem minmax(0,1fr);min-height:calc(100vh - 4rem)}
#knav{position:sticky;top:4.2rem;align-self:start;padding:1rem .8rem;max-height:calc(100vh - 4.4rem);overflow:auto}
#knav ul{list-style:none;margin:0;padding:0}
#knav li{margin:0 0 .1rem}
#knav button{width:100%;text-align:left;display:flex;align-items:center;gap:.65rem;border:0;background:none;padding:.45rem .7rem}
#knav button:hover{background:var(--panel)}
#knav button[aria-current=true]{background:var(--chg-bg);color:var(--chg);font-weight:600}
#knav .kt{flex:1}
#knav .kn{color:var(--muted);font-size:.82rem;font-variant-numeric:tabular-nums}
#knav .kpn,.kbadge,#knav .kns{font-size:.74rem;font-weight:600;padding:.08rem .5rem;border-radius:999px;white-space:nowrap}
#knav .kpn{background:var(--chg);color:var(--accent-fg)}
#knav .kns{background:var(--warn-bg);color:var(--warn)}
#knav .kh{color:var(--muted);font-size:.78rem;font-weight:600;padding:.9rem .7rem .25rem}
main{padding:1.4rem 1.8rem 8rem;max-width:66rem}
main h2{margin:0 0 .15rem;font-size:1.6rem;letter-spacing:-.015em;line-height:1.25}
main h2:focus{outline:none}
main h3{font-size:1.1rem;margin:1.6rem 0 .6rem}
.kgroup-help{margin:0 0 1rem;max-width:44rem}
.kgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:.9rem}
.kcard{background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);padding:1rem 1.1rem}
button.kcard{display:flex;flex-direction:column;gap:.3rem;align-items:flex-start;text-align:left;height:100%}
button.kcard:hover{border-color:var(--accent)}
button.kcard .kico{color:var(--accent);width:1.5rem;height:1.5rem;margin-bottom:.2rem}
button.kcard strong{font-size:1.05rem}
button.kcard .note{font-size:.92rem}
button.kcard .kn{font-size:.84rem;color:var(--muted);margin-top:auto;padding-top:.3rem}
.kneeds{display:grid;gap:.6rem;margin:0;padding:0;list-style:none}
.kneeds li{display:flex;flex-wrap:wrap;gap:.4rem .9rem;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:.7rem 1rem}
.kneeds li>span{flex:1 1 18rem}
.kneeds .kdot{flex:none;width:.7rem;height:.7rem;border-radius:50%;background:var(--ok)}
.kneeds .kdot.w{background:var(--warn)}
.ksched th[scope=row]{min-width:12rem}.ksched td:nth-child(2){min-width:19rem;width:60%}
.kline{display:block;width:100%;height:auto;background:var(--panel);border-radius:6px}
thead .kline{background:none}.kline text{font-size:15px;fill:var(--muted)}
.kline line{stroke:var(--line);stroke-width:1}.kline line.kev{stroke:var(--accent);stroke-width:3;stroke-dasharray:2 6}
.kline circle{fill:var(--accent)}.kline circle.kc{fill:var(--card);stroke:var(--warn);stroke-width:3}.kline .kq{fill:var(--muted);opacity:.22}
.ktime{display:flex;gap:.4rem;margin:.15rem 0}
.kdesks{list-style:none;padding:0;margin:0 0 1.2rem;display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:.8rem}
.kdesk{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:.8rem 1rem}
.kdesk h4{margin:0 0 .45rem;display:flex;justify-content:space-between;gap:.6rem;align-items:flex-start}
.kdesk dl{display:grid;grid-template-columns:auto 1fr;gap:.15rem .8rem;margin:0;font-size:.92rem}
.kdesk dt{color:var(--muted)}
.kdesk dd{margin:0}
.klook{border:1px solid var(--line);border-radius:12px;background:var(--card);padding:.7rem 1rem;margin:.8rem 0}
.klook h4{margin:0 0 .4rem}
.klook li{margin:.2rem 0}
.klook .kadd,.klook .kcut{margin-left:1.2rem}
.klook .kcut{color:var(--muted)}
.kchips{display:flex;flex-wrap:wrap;gap:.45rem;margin:0 0 1rem}
.kchips button{border-radius:999px;font-size:.9rem;min-height:2.2rem;padding:.2rem .85rem}
details.ksub{border:1px solid var(--line);border-radius:14px;margin:0 0 .9rem;background:var(--card);box-shadow:var(--shadow)}
details.ksub>summary{cursor:pointer;padding:.8rem 1.1rem;font-weight:600;font-size:1.05rem;display:flex;flex-wrap:wrap;gap:.2rem .7rem;align-items:baseline;border-radius:14px}
details.ksub>summary::before{content:"";width:.5rem;height:.5rem;border-right:2px solid var(--muted);border-bottom:2px solid var(--muted);transform:rotate(-45deg);align-self:center;transition:transform .15s}
details.ksub[open]>summary::before{transform:rotate(45deg)}
details.ksub>summary::-webkit-details-marker{display:none}
details.ksub>summary .ksub-n{color:var(--muted);font-weight:400;font-size:.86rem}
details.ksub>summary .ksub-about{color:var(--muted);font-weight:400;font-size:.93rem;flex:1 1 14rem}
details.ksub>summary .ksub-src{color:var(--muted);font-weight:400;font-size:.8rem}
.kitem{display:grid;grid-template-columns:minmax(0,1fr) minmax(13rem,21rem);gap:.4rem 1.6rem;padding:.95rem 1.1rem;border-top:1px solid var(--line)}
.kitem.kpending{background:var(--chg-bg)}
.kitem.kbad{background:var(--bad-bg)}
.kitem.kfocus{outline:3px solid var(--focus);outline-offset:-3px}
.khead{display:flex;flex-wrap:wrap;gap:.3rem .55rem;align-items:baseline}
.klabel{font-weight:600}
.kkey{color:var(--muted);font-size:.76rem;overflow-wrap:anywhere}
.khelp{margin:.1rem 0 .15rem;font-size:.95rem;max-width:40rem}
.knote,.kmeta{margin:.2rem 0 0;color:var(--muted);font-size:.86rem}
.kmeta button.link{font-size:.86rem;margin-right:.35rem}
.kbadge.changed{background:var(--chg-bg);color:var(--chg)}
.kbadge.notset{background:var(--warn-bg);color:var(--warn)}
.kbadge.ro{background:var(--panel);color:var(--muted)}
.kbadge.on{background:var(--ok-bg);color:var(--ok)}
.kctl{display:flex;flex-direction:column;gap:.4rem;align-items:stretch}
.kctl .kin{width:100%}
.kctl .kswitch input.kin{width:3rem;flex:none}
.kctl .krow{display:flex;gap:.4rem;flex-wrap:wrap;align-items:center}
.kctl .kval{font-size:.86rem;overflow-wrap:anywhere;background:var(--panel);padding:.35rem .6rem;border-radius:8px}
.kerr{color:var(--bad);font-size:.88rem;min-height:0}
.kerr:empty{display:none}
.kswitch{display:inline-flex;align-items:center;gap:.6rem;cursor:pointer;min-height:2.4rem}
.kswitch input{appearance:none;-webkit-appearance:none;width:3rem;height:1.7rem;min-height:0;border-radius:999px;background:var(--muted);
position:relative;border:0;padding:0;cursor:pointer;transition:background .15s}
.kswitch input::after{content:"";position:absolute;top:.2rem;left:.2rem;width:1.3rem;height:1.3rem;border-radius:50%;background:#fff;transition:left .15s}
.kswitch input:checked{background:var(--accent)}
.kswitch input:checked::after{left:1.5rem}
.kpills{display:flex;flex-wrap:wrap;gap:.35rem;border:0;margin:0;padding:0}
.kpills label{position:relative;cursor:pointer}
.kpills input{position:absolute;opacity:0;width:100%;height:100%;min-height:0;margin:0;cursor:pointer}
.kpills span{display:inline-block;min-width:2.7rem;text-align:center;padding:.35rem .7rem;border:1px solid var(--line);border-radius:999px;background:var(--card);font-size:.92rem}
.kpills input:checked+span{background:var(--accent);color:var(--accent-fg);border-color:var(--accent)}
.kpills input:focus-visible+span{outline:3px solid var(--focus);outline-offset:2px}
.khours{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;border:0;margin:0;padding:0}
.khours input[type=time]{width:8rem}
.ksmall{font-size:.86rem;padding:.15rem .6rem;min-height:2rem}
#kbar{position:fixed;left:0;right:0;bottom:0;z-index:4;background:var(--card);border-top:2px solid var(--accent);padding:.75rem 1.4rem;
box-shadow:0 -4px 18px rgba(0,0,0,.14)}
#kbar .kbar-row{display:flex;gap:.8rem;align-items:center;flex-wrap:wrap}
#kbar-n{font-weight:600}
#kreview{max-height:55vh;overflow:auto;margin-top:.6rem}
.kdiffitem{margin:.5rem 0}
pre.kdiff{white-space:pre-wrap;font-size:.82rem;line-height:1.4;background:var(--bg);border:1px solid var(--line);padding:.55rem .7rem;margin:.3rem 0;border-radius:9px}
.kmsg{font-size:.95rem;margin:.3rem 0}
.kmsg.bad{color:var(--bad)}
.kwiz{background:var(--card);border:1px solid var(--line);padding:1rem 1.2rem;border-radius:14px;margin:0 0 1rem}
.kwiz summary{font-weight:600;cursor:pointer}
.kwiz .kq{font-size:1.1rem;margin:.4rem 0}
.kwiz .kin{width:100%;max-width:46rem}
.kwiz .kbar{width:100%;max-width:46rem;accent-color:var(--accent)}
.kwiz button{margin:.5rem .4rem 0 0}
.kprio{color:var(--warn);font-weight:600}
.kreview,table.ksnaps,table.kplain{border-collapse:collapse;width:100%}
.kscroll{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);margin:0 0 1rem}
.kso-form{display:grid;gap:.45rem;max-width:44rem}.kso-f{display:grid;grid-template-columns:16rem 1fr;gap:.5rem;align-items:center}.kso-f input,.kso-f select{width:100%}.kreview ul{margin:0;padding-left:1.1rem}
.kreview th,.kreview td,table.ksnaps th,table.ksnaps td,table.kplain th,table.kplain td{text-align:left;vertical-align:top;padding:.6rem .9rem;border-top:1px solid var(--line)}
table.kplain thead th,table.ksnaps thead th{border-top:0;color:var(--muted);font-weight:600;font-size:.88rem}
table.kplain th[scope=row]{font-weight:600}
.kscore{font-weight:600}.kscore.ok{color:var(--ok)}.kscore.warn{color:var(--warn)}.kscore.bad{color:var(--bad)}
.klinks a{margin-right:.6rem}
.kjob{background:var(--panel);padding:.5rem .8rem;margin:.6rem 0;border-radius:9px}
.krules{columns:2 20rem;font-size:.84rem;margin:.4rem 0;padding-left:1.2rem;overflow-wrap:anywhere}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@media (max-width:900px){.kitem{grid-template-columns:1fr}}
@media (max-width:860px){.klayout{grid-template-columns:minmax(0,1fr)}.ktop{padding:.6rem 1rem}
#knav{position:static;max-height:none;padding:.6rem .8rem;overflow-x:auto;border-bottom:1px solid var(--line);background:var(--card)}
#knav ul{display:flex;gap:.3rem;width:max-content}#knav .kh,#knav .kn{display:none}#knav button{white-space:nowrap}main{padding:1.1rem 1rem 8rem}
.kso-f{grid-template-columns:1fr}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

GONE = "No answer. This page has probably stopped: run kit-settings ui again."

JS = (r"""
(function(){var csrf=document.querySelector('meta[name=kit-csrf]').content;
function post(path,body){return fetch(path,{method:'POST',credentials:'same-origin',
headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body||{})})
.then(function(r){return r.json().then(function(j){j.status=r.status;return j;});}).catch(function(){return {ok:false,gone:true,error:'%GONE%'};});}
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
function el(t,cls,txt){var x=document.createElement(t);if(cls)x.className=cls;if(txt!=null)x.textContent=txt;return x;}
var pending={},invalid={},timers={};
var bar=$('#kbar'),barN=$('#kbar-n'),rvw=$('#kreview'),saveBtn=$('#kbar-review');
function val(inp){if(inp.type==='checkbox')return inp.checked?inp.getAttribute('data-on'):inp.getAttribute('data-off');return inp.value;}
function setVal(inp,v){if(inp.type==='checkbox')inp.checked=(v===inp.getAttribute('data-on'));else inp.value=v;sync(inp);}
function sync(inp){var it=inp.closest('.kitem');if(!it)return;var set=inp.value.split(/\s+/);
$$('[data-pill]',it).forEach(function(c){c.checked=set.indexOf(c.value)>=0;});
var h=$$('[data-hour]',it);if(h.length){var m=/^(\d\d:\d\d)-(\d\d:\d\d)$/.exec(inp.value);h[0].value=m?m[1]:'';h[1].value=m?m[2]:'';}}
function item(x){return x.closest('.kitem');}
function counts(){$$('#knav button[data-group]').forEach(function(b){var p=$('#p-'+b.getAttribute('data-panel'));if(!p)return;
var vis=$$('.kitem:not([hidden])',p).length,pend=$$('.kitem.kpending',p).length,c=$('.kn',b),pb=$('.kpn',b);
if(c)c.textContent=vis;if(pb){pb.textContent=pend?pend+' new':'';pb.hidden=!pend;}});}
function refreshBar(){var n=Object.keys(pending).length,bad=Object.keys(invalid).length;
bar.hidden=n===0;barN.textContent=n+' unsaved change'+(n===1?'':'s')+(bad?' ('+bad+' to fix first)':'');
saveBtn.disabled=bad>0;if(n===0){rvw.hidden=true;rvw.textContent='';}
$$('.kitem[data-id]').forEach(function(it){it.classList.toggle('kpending',!!pending[it.getAttribute('data-id')]);});counts();}
function check(it){var id=it.getAttribute('data-id'),inp=$('.kin',it),err=$('.kerr',it),v=val(inp);
clearTimeout(timers[id]);var undo=$('button[data-act=undo]',it);
if(v===it.getAttribute('data-orig')){delete pending[id];delete invalid[id];err.textContent='';it.classList.remove('kbad');
if(undo)undo.hidden=true;refreshBar();return;}
if(undo)undo.hidden=false;
pending[id]={id:id,value:v,expect:it.getAttribute('data-expect')};refreshBar();
timers[id]=setTimeout(function(){post('/api/preview',{id:id,value:v,expect:it.getAttribute('data-expect')}).then(function(j){
if(!pending[id]||pending[id].value!==v)return;
if(j.ok){delete invalid[id];err.textContent='';it.classList.remove('kbad');}
else{invalid[id]=1;err.textContent=j.error||'Not allowed';it.classList.add('kbad');}refreshBar();});},350);}
function isCard(t){return t.classList&&t.classList.contains('kin')&&item(t)&&!t.closest('#kwiz');}
document.addEventListener('input',function(ev){if(isCard(ev.target))check(item(ev.target));});
document.addEventListener('change',function(ev){var t=ev.target,it=item(t);if(isCard(t))check(it);
else if(it&&t.hasAttribute('data-pill')){$('.kin',it).value=$$('[data-pill]:checked',it).map(function(c){return c.value;}).join(' ');check(it);}
else if(it&&t.hasAttribute('data-hour')){hours(it);}});
function hours(it){var h=$$('[data-hour]',it),a=h[0].value,b=h[1].value;if(!!a!==!!b)return;$('.kin',it).value=a?a+'-'+b:'';check(it);}
document.addEventListener('focusout',function(ev){var t=ev.target,it=t.hasAttribute&&t.hasAttribute('data-hour')&&item(t),to=ev.relatedTarget;if(!it)return;
if(to&&it.contains(to)&&(to.hasAttribute('data-hour')||to.getAttribute('data-act')))return;var h=$$('[data-hour]',it);
if(!h[0].value!==!h[1].value){invalid[it.getAttribute('data-id')]=1;$('.kerr',it).textContent='Fill in both times, or press None.';it.classList.add('kbad');refreshBar();}});
document.addEventListener('input',function(ev){var t=ev.target;if(!t.hasAttribute||!t.hasAttribute('data-was'))return;
var b=$('button',t.parentNode);b.hidden=!t.value||t.value===t.getAttribute('data-was');b.removeAttribute('data-sure');b.textContent='Change';});
window.addEventListener('beforeunload',function(ev){if(Object.keys(pending).length){ev.preventDefault();ev.returnValue='';}});
var q=$('#kq'),show=$('#kshow'),oc=$('#kchanged'),found=$('#kfound'),nav=$('#knav');
function open(name,push){if(!$('#p-'+name))name=nav.getAttribute('data-first');
$$('.kpanel').forEach(function(p){p.hidden=p.id!=='p-'+name;});
$$('#knav button[data-panel]').forEach(function(b){b.setAttribute('aria-current',b.getAttribute('data-panel')===name?'true':'false');});
if(push&&history.replaceState)history.replaceState(null,'','#'+name);}
function searching(){return !!(q.value.trim()||show.value||oc.checked);}
var STOP=%STOP%;
function stem(w){w=w.toLowerCase().replace(/^'+|'+$/g,'');var ends=['ings','ing','ies','es','s','ed'];for(var i=0;i<ends.length;i++){var n=ends[i];
if(w.length-n.length>=3&&w.slice(-n.length)===n)return w.slice(0,-n.length)+(n==='ies'?'y':'');}return w.slice(-1)==='e'&&w.length>4?w.slice(0,-1):w;}
function asks(t){var out=[];(t.toLowerCase().match(/[a-z0-9_']+/g)||[]).forEach(function(w){if(STOP.indexOf(w)<0){w=stem(w);if(out.indexOf(w)<0)out.push(w);}});return out;}
function hits(it,ws){var a=' '+it.getAttribute('data-words')+' ';return ws.filter(function(w){return a.indexOf(' '+w+' ')>=0;}).length;}
function filter(){var t=q.value.trim().toLowerCase(),s=show.value,only=oc.checked,any=searching(),ws=asks(t),best=0,all=$$('.kitem[data-search]');
if(ws.length)all.forEach(function(it){best=Math.max(best,hits(it,ws));});
all.forEach(function(it){var ed=it.getAttribute('data-editable')==='1';
var ok=(!t||it.getAttribute('data-search').indexOf(t)>=0||(best>0&&hits(it,ws)===best))&&
(!s||(s==='editable'?ed:s==='readonly'?!ed:it.getAttribute('data-status')===s))&&
(!only||it.getAttribute('data-changed')==='1'||it.classList.contains('kpending'));it.hidden=!ok;});
$$('details.ksub').forEach(function(d){var n=$$('.kitem:not([hidden])',d).length;d.hidden=n===0;var c=$('.ksub-n',d);
if(c)c.textContent=n+(n===1?' setting':' settings');if(any&&n)d.open=true;});
$$('.kchips').forEach(function(c){c.hidden=any;});
if(any){$$('.kpanel').forEach(function(p){p.hidden=!p.hasAttribute('data-group')||!$$('.kitem:not([hidden])',p).length;});
var m=$$('.kpanel[data-group] .kitem:not([hidden])').length;found.textContent=m?m+' matching':'Nothing matches: try other words';}
else{found.textContent='';open((location.hash||'').slice(1),false);}counts();}
function goTo(key){q.value='';show.value='';oc.checked=false;filter();var it=$('.kitem[data-key="'+key+'"]');if(!it)return;
open(it.getAttribute('data-group'),true);var d=it.closest('details');if(d)d.open=true;it.scrollIntoView({block:'center'});
it.classList.add('kfocus');setTimeout(function(){it.classList.remove('kfocus');},1800);var f=$('input:not([type=hidden]),select,button',it);if(f)f.focus({preventScroll:true});}
q.addEventListener('input',filter);show.addEventListener('change',filter);oc.addEventListener('change',filter);
document.addEventListener('click',function(ev){var b=ev.target.closest('button[data-panel]');if(!b)return;
q.value='';show.value='';oc.checked=false;var name=b.getAttribute('data-panel');filter();open(name,true);
var h=$('#p-'+name+' h2');if(h){h.setAttribute('tabindex','-1');h.focus();}});
document.addEventListener('keydown',function(ev){var a=document.activeElement;
if(ev.key==='/'&&!(a&&(a.tagName==='INPUT'||a.tagName==='TEXTAREA'||a.tagName==='SELECT'))){ev.preventDefault();q.focus();}
if(ev.key==='Escape'&&a===q&&q.value){q.value='';filter();}});
function diffs(box,items,title){box.textContent='';box.appendChild(el('h3',null,title));items.forEach(function(x){
var d=el('div','kdiffitem');d.appendChild(el('strong',null,x.label));d.appendChild(document.createTextNode(' '));
if(x.source)d.appendChild(el('span','kkey',x.source));
if(x.ok)d.appendChild(el('pre','kdiff',x.diff));else d.appendChild(el('div','kmsg bad',x.error));box.appendChild(d);});}
function changes(){return Object.keys(pending).map(function(k){return pending[k];});}
document.addEventListener('click',function(ev){var b=ev.target.closest('button[data-act]');if(!b)return;
var act=b.getAttribute('data-act');
if(act.indexOf('rv-')===0){if(typeof review==='function')review(b,act);return;}
if(act.indexOf('sq-')===0){if(typeof setupq==='function')setupq(b,act);return;}
if(act.indexOf('so-')===0){if(typeof sopage==='function')sopage(b,act);return;}
if(act==='stop'){if(Object.keys(pending).length&&!window.confirm('You have unsaved changes. Stop anyway?'))return;
post('/api/stop').then(function(){document.body.textContent='Stopped. You can close this tab.';});return;}
if(act==='go'){goTo(b.getAttribute('data-key'));return;}
if(act==='topic'){var d=$('#'+b.getAttribute('data-topic'));d.open=true;d.scrollIntoView({block:'start'});$('summary',d).focus({preventScroll:true});return;}
if(act==='all'){var p=b.closest('.kpanel'),subs=$$('details.ksub',p),shut=subs.some(function(x){return !x.open;});
subs.forEach(function(x){x.open=shut;});b.textContent=shut?'Close all':'Open all';return;}
if(act==='nohours'){var ni=$('.kin',item(b));setVal(ni,'');check(item(b));return;}
if(act==='theme'){var now=document.documentElement.getAttribute('data-theme')||'',next=now===''?'light':now==='light'?'dark':'';
document.documentElement.setAttribute('data-theme',next);b.querySelector('span').textContent='Theme: '+(next||'automatic');post('/api/theme',{theme:next});return;}
if(act==='undo-last'){var ub=$('#kundo-box');if(!b.hasAttribute('data-sure')){b.setAttribute('data-sure','1');b.textContent='Yes, put it back';return;}
b.disabled=true;post('/api/undo',{confirm:true}).then(function(j){ub.textContent='';ub.appendChild(el('div','kmsg'+(j.ok?'':' bad'),j.message||j.error));
if(j.ok)setTimeout(function(){location.reload();},1500);else b.disabled=false;});return;}
if(act==='profile-off'){if(!b.hasAttribute('data-sure')){b.setAttribute('data-sure','1');b.textContent='Yes, switch back';return;}
b.disabled=true;post('/api/profile/off',{confirm:true}).then(function(j){var pb=$('#kundo-box');pb.textContent='';
pb.appendChild(el('div','kmsg'+(j.ok?'':' bad'),j.message||j.error));if(j.ok)setTimeout(function(){location.reload();},1500);else b.disabled=false;});return;}
if(act==='retime'){var ti=$('input',b.parentNode),sb=$('#ksched-box'),sure=b.hasAttribute('data-sure');b.disabled=true;
post('/api/schedule',{job:ti.getAttribute('data-job'),from:ti.getAttribute('data-was'),to:ti.value,confirm:sure}).then(function(j){b.disabled=false;
sb.textContent='';sb.appendChild(el('div','kmsg'+(j.ok?'':' bad'),j.message||j.error));if(!j.ok)return;
if(!sure){b.setAttribute('data-sure','1');b.textContent='Yes, change it';b.focus();return;}
setTimeout(function(){location.hash='schedule';location.reload();},1500);});return;}
if(act==='reset'||act==='undo'){var it=item(b),inp=$('.kin',it);
setVal(inp,it.getAttribute(act==='reset'?'data-default':'data-orig'));check(it);inp.focus();return;}
if(act==='discard'){$$('.kitem[data-id]').forEach(function(it){if(pending[it.getAttribute('data-id')]){
setVal($('.kin',it),it.getAttribute('data-orig'));$('.kerr',it).textContent='';it.classList.remove('kbad');
var u=$('button[data-act=undo]',it);if(u)u.hidden=true;}});pending={};invalid={};refreshBar();filter();return;}
if(act==='batch-preview'){post('/api/batch/preview',{changes:changes()}).then(function(j){rvw.hidden=false;
if(!j.items){rvw.textContent='';rvw.appendChild(el('div','kmsg bad',j.error||'Refused'));return;}
diffs(rvw,j.items,'Review '+j.items.length+' change'+(j.items.length===1?'':'s'));
rvw.appendChild(el('p','note',j.message||''));
if(j.ok){var c=el('button','primary','Confirm and save all');c.type='button';c.setAttribute('data-act','batch-apply');rvw.appendChild(c);
rvw.appendChild(document.createTextNode(' '));
var k=el('button',null,'See what it does first');k.type='button';k.setAttribute('data-act','batch-look');rvw.appendChild(k);
rvw.appendChild(document.createTextNode(' '));}
var x=el('button',null,'Keep editing');x.type='button';x.setAttribute('data-act','batch-close');rvw.appendChild(x);
var h=$('h3',rvw);h.setAttribute('tabindex','-1');h.focus();});return;}
if(act==='batch-look'){b.disabled=true;post('/api/batch/look',{changes:changes()}).then(function(j){b.disabled=false;var o=$('#klook');if(o)o.remove();
o=el('div','klook');o.id='klook';o.appendChild(el('h4',null,'With this change'));
if(!j.ok){o.appendChild(el('div','kmsg bad',j.error||'Refused'));}else{var u=el('ul');(j.lines||[]).forEach(function(t){
var add=/^  \+ /.test(t),cut=/^  - /.test(t);var li=el('li',add?'kadd':(cut?'kcut':null),add?'Added: '+t.slice(4):(cut?'Gone: '+t.slice(4):t));u.appendChild(li);});o.appendChild(u);}
rvw.appendChild(o);o.setAttribute('tabindex','-1');o.focus();});return;}
if(act==='batch-close'){rvw.hidden=true;rvw.textContent='';return;}
if(act==='batch-apply'){b.disabled=true;post('/api/batch/apply',{changes:changes()}).then(function(j){
if(j.gone){b.disabled=false;rvw.appendChild(el('div','kmsg bad',j.error));return;}rvw.textContent='';rvw.hidden=false;
rvw.appendChild(el('div','kmsg'+(j.ok?'':' bad'),j.message||j.error||'Refused'));
(j.results||[]).forEach(function(r){rvw.appendChild(el('div','kmsg'+(r.ok?'':' bad'),r.label+': '+(r.ok?'saved':r.error)));});
if(j.ok){pending={};invalid={};setTimeout(function(){location.reload();},1600);}});return;}
var sbox=$('#ksnap-box'),sid=b.getAttribute('data-snap');
function sayS(t,bad){sbox.appendChild(el('div','kmsg'+(bad?' bad':''),t));}
if(act==='snap-take'){post('/api/snapshots/take',{note:$('#ksnap-note').value}).then(function(j){sbox.textContent='';
sayS(j.message||j.error,!j.ok);if(j.ok&&j['new'])setTimeout(function(){location.hash='snapshots';location.reload();},1200);});return;}
if(act==='snap-diff'){post('/api/snapshots/diff',{id:sid}).then(function(j){sbox.textContent='';
sbox.appendChild(el('h3',null,'Snapshot '+sid+' compared with now'));
if(!j.ok){sayS(j.error,true);return;}sbox.appendChild(el('pre','kdiff',j.diff||'No differences.'));
sbox.scrollIntoView({block:'nearest'});});return;}
if(act==='snap-restore'){post('/api/snapshots/restore-preview',{id:sid}).then(function(j){sbox.textContent='';
sbox.appendChild(el('h3',null,'Restore snapshot '+sid+'?'));if(!j.ok){sayS(j.error,true);return;}
sbox.appendChild(el('pre','kdiff',j.diff||'Nothing would change.'));sbox.appendChild(el('p','note',j.message));
if(j.changes){var c=el('button','primary','Confirm and restore');c.type='button';c.setAttribute('data-act','snap-go');
c.setAttribute('data-snap',sid);sbox.appendChild(c);}sbox.scrollIntoView({block:'nearest'});});return;}
if(act==='snap-go'){b.disabled=true;post('/api/snapshots/restore',{id:sid,confirm:true}).then(function(j){
sayS(j.message||j.error,!j.ok);if(j.ok)setTimeout(function(){location.hash='snapshots';location.reload();},2200);else b.disabled=false;});return;}
});
window.addEventListener('hashchange',function(){if(!searching())open(location.hash.slice(1),false);});
var h0=(location.hash||'').slice(1);if(h0==='kwiz'){h0='setup';if(history.replaceState)history.replaceState(null,'','#setup');}
$$('.kin').forEach(sync);open(h0,false);refreshBar();filter();
})();
""").replace("%GONE%", GONE).replace("%STOP%", json.dumps(sorted(kg.STOP)))

SHOW_FILTERS = [("", "All settings"), ("not set", "Not set"), ("editable", "Editable here"), ("readonly", "Read-only")]


def _is_number(v):
    """Empty or a plain number: what a number box can show. A documented default like "300 s" gets a text box."""
    try:
        return v == "" or float(v) == float(v)
    except ValueError:
        return False


DAYS = (("1", "Mon"), ("2", "Tue"), ("3", "Wed"), ("4", "Thu"), ("5", "Fri"), ("6", "Sat"), ("7", "Sun"))
CHANNEL_NAMES = {"local": "This computer", "imessage": "Text", "outlook-drafts": "Outlook draft",
                 "outlook-review": "Outlook, open to review", "sms": "Text (Windows)"}


def pills(uid, choices, cur):
    """Buttons to turn on and off, for a setting that takes several words; the value itself is in a hidden box."""
    have = cur.split()
    return (f'<fieldset class="kpills" aria-labelledby="{uid}-l">' + "".join(
        f'<label><input type="checkbox" data-pill value="{e(v)}"{" checked" if v in have else ""}><span>{e(t)}</span></label>'
        for v, t in choices) + f'</fieldset><input class="kin" id="{uid}" type="hidden" value="{e(cur)}">')


def control(s, p, uid):
    """The input for one editable setting, by its type."""
    t = s["type"]
    kind = t[0]
    cur = "" if (s["status"] == "not set" and s["kind"] == "setup") else s["raw"]
    label = f'aria-labelledby="{uid}-l"'
    if kind == "onoff" and cur in ("on", "off", ""):
        return (f'<label class="kswitch"><input class="kin" id="{uid}" type="checkbox" role="switch" data-on="on" '
                f'data-off="off"{" checked" if cur == "on" else ""} {label}><span class="note">on</span></label>'), \
            ("on" if cur == "on" else "off") if cur else "off"
    if kind == "days":
        return pills(uid, DAYS, cur), cur
    if kind == "channels" and set(cur.split()) <= set(CHANNEL_NAMES):
        return pills(uid, [(c, CHANNEL_NAMES[c]) for c in ks.CHANNELS if c in CHANNEL_NAMES], cur), cur
    if kind == "hours" and (not cur or re.fullmatch(r"\d\d:\d\d-\d\d:\d\d", cur)):
        return (f'<fieldset class="khours" aria-labelledby="{uid}-l"><label class="vh" for="{uid}-a">From</label>'
                f'<input type="time" id="{uid}-a" data-hour><span>to</span><label class="vh" for="{uid}-b">To</label>'
                f'<input type="time" id="{uid}-b" data-hour><button type="button" class="ksmall" data-act="nohours">None</button>'
                f'</fieldset><input class="kin" id="{uid}" type="hidden" value="{e(cur)}">'), cur
    opts = p.get("options")
    if opts:
        allopts = ([cur] if cur and cur not in opts else []) + ([""] if not cur else []) + opts
        o = "".join(f'<option value="{e(x)}"{" selected" if x == cur else ""}>{e(x) if x else "(not set)"}</option>'
                    for x in allopts)
        return f'<select class="kin" id="{uid}" {label}>{o}</select>', cur
    if kind in ("int", "float") and _is_number(cur):
        step = "1" if kind == "int" else "any"
        return (f'<input class="kin" id="{uid}" type="number" inputmode="decimal" min="{t[1]}" max="{t[2]}" '
                f'step="{step}" value="{e(cur)}" {label} aria-describedby="{uid}-h">'
                f'<span class="kkey">{t[1]} to {t[2]}{", or empty" if len(t) > 3 and t[3] else ""}</span>'), cur
    ph = {"days": "e.g. 6 7", "waits": "e.g. 30 90", "ladder": "e.g. 14,28,42", "modes": "e.g. morning weekly",
          "email": "you@company.com",
          "phone_or_email": "+15551234567", "setup_path": "`~/Documents/Library`", "date": "02-Oct-2026",
          "channels": "e.g. local outlook-drafts", "path": "~/folder", "window": "minutes, or off"}.get(kind, "")
    return (f'<input class="kin" id="{uid}" type="text" value="{e(cur)}" autocomplete="off" spellcheck="false" '
            f'placeholder="{e(ph)}" {label} aria-describedby="{uid}-h">'), cur


def card(s, n, keys=(), labels=None, beside=()):
    """One setting's card. BESIDE is what's already in the same section, so it isn't pointed to."""
    uid = f"k{n}"
    p = ks.public(s) if s["editable"] else None
    where = s["source"] + (f":{s['line']}" if s["line"] else " (not in the file; shows the default)")
    key = s["name"] if s["kind"] == "config" else (s["section"] + " · " if s["section"] else "") + s["name"]
    badges = ""
    if s["status"] == "not set":
        badges += '<span class="kbadge notset">not set</span>'
    elif s["status"] == "set" and s["kind"] in ("config", "setup"):
        badges += '<span class="kbadge changed" title="Different from the shipped default">changed</span>'
    if not s["editable"]:
        badges += '<span class="kbadge ro">read-only</span>'
    stems = " ".join(dict.fromkeys(kg.stem(w) for w in kg.tokens(" ".join(
        [s["label"], s["name"], s["name"].replace("_", " "), s["section"], s["source"].rsplit("/", 1)[-1], s["help"], kg.words(s)]))))
    search = " ".join([s["label"], s["name"], s["section"], s["source"], s["help"], s["value"][:300]]).lower()
    head = (f'<div><div class="khead"><span class="klabel" id="{uid}-l">{e(s["label"])}</span>{badges}</div>'
            + (f'<p class="khelp" id="{uid}-h">{e(s["help"])}</p>' if s["help"] else f'<span id="{uid}-h"></span>')
            + f'<div class="kkey">{e(key)} · {e(where)}</div>')
    meta = []
    if s["kind"] == "config":
        dv = (p or {}).get("default")
        if p and dv is not None and s["status"] == "set":
            meta.append(f"Normally {e(dv[:60]) or 'empty'}.")
        goes = [k for k in kg.related(s["name"], keys, s["help"]) if k not in beside or k in s["help"]]
        if goes:
            meta.append("See also: " + "".join(f'<button type="button" class="link" data-act="go" data-key="{e(k)}">'
                                               f'{e((labels or {}).get(k, k))}</button>' for k in goes))
    if meta:
        head += f'<div class="kmeta">{" ".join(meta)}</div>'
    changed = "1" if s["status"] == "set" and s["kind"] in ("config", "setup") else "0"
    common = (f'data-search="{e(search)}" data-status="{e(s["status"])}" data-changed="{changed}" '
              f'data-editable="{1 if s["editable"] else 0}" data-group="{e(s["group"])}" data-words="{e(stems)}"'
              + (f' data-key="{e(s["name"])}"' if s["kind"] == "config" else ""))
    if not s["editable"]:
        v = s["value"]
        shown = (e(v[:300]) + "…") if len(v) > 300 else (e(v) if v else "<em>(empty)</em>")
        note = f'<p class="knote">{e(s["note"])}</p>' if s["note"] else ""
        return (f'<div class="kitem" {common}>{head}{note}</div>'
                f'<div class="kctl"><code class="kval" title="{e(v[:2000])}">{shown}</code></div></div>')
    ctl, orig = control(s, p, uid)
    reset = ""
    if p.get("can_reset"):
        dv = p["default"]
        reset = (f'<button type="button" class="ksmall" data-act="reset" '
                 f'title="Reset to the shipped default">Reset to default{": " + e(dv[:40]) if dv else " (empty)"}</button>')
    return (f'<div class="kitem" data-id="{e(s["id"])}" data-expect="{e(p["expect"])}" data-orig="{e(orig)}" '
            f'data-default="{e(p.get("default") or "")}" {common}>{head}</div>'
            f'<div class="kctl">{ctl}<div class="kerr" role="alert"></div><div class="krow">{reset}'
            f'<button type="button" class="ksmall" data-act="undo" hidden>Undo</button></div></div></div>')


def sub_title(src, items):
    if src == ks.CONFIG_REL:
        return "Run settings", src
    if items and items[0]["kind"] == "json":
        return items[0]["source"].split("/")[-1] + " (read-only)", src
    name = src.split("/")[-1]
    said = {"oneonone": "one-to-one", "timeoff": "time off", "poc": "proof of concept", "pocs": "proof of concept"}.get(name[:-3])
    return (said or name[:-3].replace("-", " ")).capitalize() + " setup", src


ICONS = {
    "desks": "M4 5h16v5H4zM4 14h7v5H4zM13 14h7v5h-7z",
    "schedule": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7v5l3 2",
    "start": "M4 11l8-7 8 7M6 9.5V20h12V9.5M10 20v-6h4v6", "setup": "M9 9a3 3 0 1 1 4 2.8c-.8.4-1 1-1 2.2M12 17.5v.01M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18",
    "delivery": "M4 12l16-8-6 16-3-6-7-2zM11 14l9-10", "briefs": "M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5",
    "todos": "M4 6l1.5 1.5L8 5M4 13l1.5 1.5L8 12M4 19.5l1.5 1L8 18.5M12 6.5h8M12 13.5h8M12 19.5h8",
    "connectors": "M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4", "budget": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M15 9c-.6-1-1.7-1.5-3-1.5-1.7 0-3 .8-3 2.2 0 3 6 1.5 6 4.6 0 1.400-1.300 2.2-3 2.2-1.300 0-2.400-.5-3-1.5M12 6v12",
    "documents": "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6", "agents": "M9 11a3.5 3.5 0 1 0 0-7a3.5 3.5 0 0 0 0 7M3 20c0-3.5 2.5-6 6-6s6 2.5 6 6M16 4.5a3.5 3.5 0 0 1 0 6.5M17.5 14.300c2.2.8 3.5 3 3.5 5.7",
    "privacy": "M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6zM9 12l2 2 4-4", "advanced": "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4",
    "sees": "M2 12c2.5-4.5 6-7 10-7s7.5 2.5 10 7c-2.5 4.5-6 7-10 7s-7.5-2.5-10-7M12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6",
    "models": "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4", "rules": "M8 14a4 4 0 1 1 3.6-5.8L21 8v3h-2v2h-3v-2h-4.400A4 4 0 0 1 8 14M8 10v.01",
    "snapshots": "M4 12a8 8 0 1 0 2.5-5.8M4 4v4h4M12 8v4l3 2", "review": "M4 12a8 8 0 0 1 14-5l2 2M20 5v4h-4M20 12a8 8 0 0 1-14 5l-2-2M4 19v-4h4",
    "second": "M4 5h11v8H8l-4 3zM18 9h2v11l-4-3h-6v-1"}


def icon(name):
    return f'<svg class="kico" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="{ICONS[name]}"/></svg>'


def nav_button(panel, label, n="", extra="", group=False):
    return (f'<li><button type="button" data-panel="{panel}"' + (f' data-group="{panel}"' if group else "")
            + f' aria-controls="p-{panel}">{icon(panel)}<span class="kt">{e(label)}</span>{extra}'
            + (f'<span class="kn">{n}</span>' if n != "" else "") + "</button></li>")


def group_panels(items):
    """(nav buttons, panels) for the groups: the run settings by topic, then each setup file and JSON config."""
    navs, panels = [], []
    n = 0
    labels = {s["name"]: s["label"] for s in items if s["kind"] == "config"}
    for gid, glabel, ghelp in ks.GROUPS:
        rows = [s for s in items if s["group"] == gid]
        if not rows:
            continue
        notset = sum(1 for s in rows if s["status"] == "not set" and s["editable"])
        navs.append(nav_button(gid, glabel, len(rows), '<span class="kpn" hidden></span>' + (
            f'<span class="kns" title="{notset} not set">{notset}</span>' if notset else ""), True))
        subs = {}
        for s in rows:
            subs.setdefault(s["source"], []).append(s)
        order = sorted(subs, key=lambda k: (0 if k == ks.CONFIG_REL else 2 if subs[k][0]["kind"] in ("json", "info")
                                            else 1, k))
        rank = {k: i for i, k in enumerate(ks.META)}
        parts = []                                  # (title, about, path, settings)
        for src in order:
            its = subs[src]
            title, path = sub_title(src, its)
            if src == ks.CONFIG_REL:      # the table's order: related settings together, the main one first
                its = sorted(its, key=lambda s: rank.get(s["name"], len(rank)))
                by = {s["name"]: s for s in its}
                parts += [(t or title, about, path if not t else "", [by[k] for k in keys])
                          for t, about, keys in kg.topics(gid, list(by))]
            else:
                parts.append((title, "", path, its))
        body = ""
        for i, (title, about, path, its) in enumerate(parts):
            cards = ""
            for s in its:
                n += 1
                cards += card(s, n, labels, labels, {x["name"] for x in its})
            wants = any(s["status"] == "not set" and s["editable"] and s["kind"] == "config" for s in its)
            opened = " open" if i == 0 or len(parts) <= 2 or wants else ""
            body += (f'<details class="ksub" id="t-{gid}-{i}"{opened}><summary>{e(title)} '
                     f'<span class="ksub-n">{len(its)} setting{"s" if len(its) != 1 else ""}</span>'
                     + (f'<span class="ksub-about">{e(about)}</span>' if about else "")
                     + (f'<span class="ksub-src">{e(path)}</span>' if path else "") + f"</summary>{cards}</details>")
        chips = "" if len(parts) < 3 else (
            '<div class="kchips" role="group" aria-label="Sections on this page">' + "".join(
                f'<button type="button" data-act="topic" data-topic="t-{gid}-{i}">{e(t)}</button>'
                for i, (t, _a, _p, _s) in enumerate(parts))
            + '<button type="button" data-act="all">Open all</button></div>')
        panels.append(f'<section class="kpanel" id="p-{gid}" data-group="{gid}" aria-labelledby="h-{gid}" hidden>'
                      f'<h2 id="h-{gid}">{e(glabel)}</h2><p class="note kgroup-help">{e(ghelp)}</p>{chips}{body}</section>')
    return navs, panels


OFTEN = ("DELIVERY_PERSONAL", "DELIVERY_WORK", "QUIET_HOURS", "REST_DAY", "SKIP_DAYS", "TEXTBACK", "AUDIO_BRIEF",
         "COST_BUDGET_MONTHLY", "SECOND_OPINION", "UPKEEP")


WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def days_said(days):
    if len(days) == 7:
        return "every day"
    if days == [1, 2, 3, 4, 5]:
        return "Mon to Fri"
    return ", ".join(WEEKDAYS[d - 1] for d in days)


def _minutes(t):
    return int(t[:2]) * 60 + int(t[3:])


def schedule_panel(jobs, items):
    """Every run of Kit's on a 24-hour line (1.8.48): quiet hours shaded, runs that start together marked, times changed here."""
    import kit_schedule
    unread, jobs = jobs is None, jobs or []
    by = {s["name"]: s["value"] for s in items if s["kind"] == "config"}
    quiet = re.fullmatch(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", (by.get("QUIET_HOURS") or "").strip())
    shade = ""
    if quiet:
        a, b = (int(quiet.group(i)) * 60 + int(quiet.group(i + 1)) for i in (1, 3))
        for x, w in ([(a, b - a)] if a < b else [(a, 1440 - a), (0, b)]):
            shade += f'<rect class="kq" x="{x / 2:g}" y="0" width="{w / 2:g}" height="34"/>'
    grid = "".join(f'<line x1="{h * 30}" y1="0" x2="{h * 30}" y2="34"/>' for h in range(0, 25, 3))
    clash = kit_schedule.clashes(jobs)
    together = {(n, at) for _d, at, names in clash for n in names}
    near = lambda n, at: any(n == x and abs(_minutes(at) - _minutes(t)) < 5 for x, t in together)  # noqa: E731
    rows = ""
    for i, j in enumerate(jobs):
        dots = "".join(f'<circle cx="{_minutes(t["at"]) / 2:g}" cy="17" r="{7 if near(j["name"], t["at"]) else 5.5}"'
                       + (' class="kc"' if near(j["name"], t["at"]) else "") + "/>" for t in j["times"])
        if j["every"]:
            dots = '<line class="kev" x1="0" y1="17" x2="720" y2="17"/>'
        said = j["unread"] if j.get("unread") else f"every {j['every']} minutes" if j["every"] else "; ".join(f"{t['at']} {days_said(t['days'])}" for t in j["times"][:6]) \
            + (f"; and {len(j['times']) - 6} more" if len(j["times"]) > 6 else "") or "when something else starts it"
        edit = ""
        if j["editable"] and len(j["times"]) <= 4:
            edit = "".join(f'<span class="ktime"><label class="vh" for="kt-{i}-{n}">{e(j["name"])}, {e(days_said(t["days"]))}, starts at</label>'
                           f'<input type="time" id="kt-{i}-{n}" value="{t["at"]}" data-was="{t["at"]}" data-job="{e(j["id"])}">'
                           '<button type="button" class="ksmall" data-act="retime" hidden>Change</button></span>' for n, t in enumerate(j["times"]))
        rows += (f'<tr><th scope="row">{e(j["name"])}<div class="note">{e(said)}</div></th><td><svg class="kline" viewBox="0 0 720 34" '
                 f'aria-hidden="true">{shade}{grid}{dots}</svg></td><td>{edit}</td></tr>')
    hours = "".join(f'<text x="{h * 30}" y="15" text-anchor="{"start" if h == 0 else "end" if h == 24 else "middle"}">{h:02d}</text>' for h in range(0, 25, 3))
    rest = (by.get("REST_DAY") or "").strip()
    notes = []
    if quiet:
        notes.append(f"Shaded: quiet hours, {e(by['QUIET_HOURS'])}. A run still starts; its text waits.")
    if rest and rest.lower() not in ("off", "none"):
        notes.append(f"On your rest day ({e(rest)}) texts and briefs wait until it ends; backups and checks still run.")
    seen = {}
    for d, at, names in clash:
        seen.setdefault((at, tuple(names)), []).append(d)
    notes += [f"Together at {at} ({e(days_said(ds))}): {e(' and '.join(names))}. Two runs of the brief take turns; anything else runs beside them."
              for (at, names), ds in list(seen.items())[:6]]
    body = (f'<div class="kscroll"><table class="kplain ksched"><thead><tr><th scope="col">Run</th><th scope="col"><span class="vh">The day</span>'
            f'<svg class="kline" viewBox="0 0 720 20" aria-hidden="true">{hours}</svg></th><th scope="col">Starts at</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>") if jobs else \
        f'<p class="note">{"The schedule couldn&#x27;t be read just now." if unread else "No scheduled runs were found on this computer."}</p>'
    if jobs and not any(j["editable"] for j in jobs):
        body += '<p class="note">These are shown only: change a time in Task Scheduler, under Kit.</p>'
    return ('<section class="kpanel" id="p-schedule" aria-labelledby="h-schedule" hidden><h2 id="h-schedule">Schedule</h2>'
            '<p class="note kgroup-help">When each of Kit\'s runs starts. Changing a time here changes only that; what runs and on which '
            'days stay as they are.</p>' + ("<ul>" + "".join(f"<li>{n}</li>" for n in notes) + "</ul>" if notes else "")
            + f'<div id="ksched-box" aria-live="polite"></div>{body}</section>')


def first_part(what):
    """A changelog line's first sentence, or its title when that's long."""
    s = re.split(r"(?<=[a-z0-9)])\. (?=[A-Z])", what)[0].rstrip(".") + "."
    return s if len(s) <= 240 else re.split(r": ", s)[0].rstrip(".") + "."


def new_list(news, items):
    by = {s["name"]: s["label"] for s in items if s["kind"] == "config"}
    out = ""
    for version, _day, rows in news[:2]:
        out += f"<h3>New in {e(version)}</h3><ul class=\"kneeds\">" + "".join(
            f'<li><span>{e(first_part(what))}</span>'
            + "".join(f'<button type="button" data-act="go" data-key="{k}">{e(by[k])}</button>' for k in keys[:3] if k in by) + "</li>"
            for what, keys in rows[:8]) + "</ul>"
    return out


def start_panel(items, wiz_left, problems, last, snaps, news=(), profile=None):
    """The page's front: what needs you, your last change and how to undo it, the areas, and the settings people change."""
    need = []
    if wiz_left:
        need.append(("w", f"{wiz_left} setup question{'s' if wiz_left != 1 else ''} not answered yet: some of Kit's agents are waiting "
                     "on them.", '<button type="button" data-panel="setup">Answer them</button>'))
    for x in problems[:4]:
        need.append(("w", e(x), ""))
    if len(problems) > 4:
        need.append(("w", f"{len(problems) - 4} more like that: run <code>kit-schema check</code>.", ""))
    if last:
        when = last["at"][:16].replace("T", " at ")
        what = ", ".join(last["labels"][:3]) + (f", and {len(last['labels']) - 3} more" if len(last["labels"]) > 3 else "")
        need.append(("", f"Last saved here: {e(what)} ({e(when)})." + (f" {e(last['why'][0].upper() + last['why'][1:])}, so use Snapshots to "
                                                                      "go back." if last["why"] else ""),
                     "" if last["why"] else '<button type="button" data-act="undo-last">Undo it</button>'))
    on = (profile or {}).get("on")
    if on:
        need.append(("w", f"The {e(on['name'])} profile is on: {len(on['was'])} setting{'s' if len(on['was']) != 1 else ''} changed"
                     + (f", until {e(on['until'])}" if on.get("until") else "") + ".",
                     '<button type="button" data-act="profile-off">Switch back</button>'))
    if not any(k == "w" for k, _t, _b in need):
        need.insert(0, ("", "Nothing needs you: every setting is one Kit understands.", ""))
    rows = "".join(f'<li><i class="kdot{" w" if k else ""}" aria-hidden="true"></i><span>{t}</span>{b}</li>' for k, t, b in need)
    cards = ""
    for gid, glabel, ghelp in ks.GROUPS:
        mine = [s for s in items if s["group"] == gid]
        if mine:
            ch = sum(1 for s in mine if s["status"] == "set" and s["kind"] in ("config", "setup"))
            cards += (f'<button type="button" class="kcard" data-panel="{gid}">{icon(gid)}<strong>{e(glabel)}</strong>'
                      f'<span class="note">{e(ghelp)}</span><span class="kn">{len(mine)} settings, {ch} yours</span></button>')
    by = {s["name"]: s["label"] for s in items if s["kind"] == "config"}
    often = "".join(f'<button type="button" data-act="go" data-key="{k}">{e(by[k])}</button>' for k in OFTEN if k in by)
    return ('<section class="kpanel" id="p-start" aria-labelledby="h-start" hidden><h2 id="h-start">How Kit is set up</h2>'
            '<p class="note kgroup-help">Look for a setting in your own words (“fewer texts at night”), or start from an area. '
            'Nothing is saved until you review it.</p>'
            f'<h3 id="kneeds-h">Right now</h3><ul class="kneeds" aria-labelledby="kneeds-h">{rows}</ul><div id="kundo-box" aria-live="polite"></div>'
            f'<h3>Areas</h3><div class="kgrid">{cards}</div><h3>Often changed</h3><div class="kchips">{often}</div>'
            f'{new_list(news, items)}</section>')


def sees_panel(items):
    by = {s["name"]: s["label"] for s in items if s["kind"] == "config"}
    rows = ""
    for place, on, gets, keys in kg.places(items):
        go = "".join(f'<button type="button" class="link" data-act="go" data-key="{k}">{e(by[k])}</button><br>' for k in keys if k in by)
        rows += (f'<tr><th scope="row">{e(place)}</th><td><span class="kbadge {"on" if on else "ro"}">{"on" if on else "off"}</span></td>'
                 f"<td>{e(gets)}</td><td>{go}</td></tr>")
    return ('<section class="kpanel" id="p-sees" aria-labelledby="h-sees" hidden><h2 id="h-sees">Who sees what</h2>'
            '<p class="note kgroup-help">Every place Kit\'s output goes, and what it gets there. To see today\'s brief as each one '
            'gets it, run <code>kit-audience preview</code>.</p><div class="kscroll"><table class="kplain"><thead><tr><th scope="col">Place</th>'
            '<th scope="col">Now</th><th scope="col">What it gets</th><th scope="col">Decided by</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div></section>")


AUDIENCE = {"work": "Work", "mixed": "Its [work] lines go to work; the rest only to you", "personal": "Only you", "church": "Only you (church)",
            "care": "Only you (care)", "kit": "Only you (about Kit itself)", "private": "Only you"}


def desks_panel(rows, items):
    """A card for each thing that puts a section in the brief: on or off, who sees it, when it last spoke. Counts and dates only."""
    by = {s["name"]: s["label"] for s in items if s["kind"] == "config"}

    def day(t):
        try:
            return f"{dt.datetime.fromisoformat(t):%a %d-%b}"
        except ValueError:
            return ""

    def one(r):
        facts = [("In the brief", (f'{r["lines"]} line{"s" if r["lines"] != 1 else ""} on {day(r["said"])}' if r["said"] else "nothing to say lately")
                  if r["on"] else "left out"), ("Who sees it", AUDIENCE.get(r["audience"], AUDIENCE["private"]))]
        if r["used"]:
            facts.append(("Records last changed", day(r["used"])))
        if r.get("trouble"):
            facts.append(("Last run", "it failed" if r["trouble"] == "failed" else "it ran out of time"))
        if r["why"] and r["on"]:
            facts.append(("Waiting", r["why"]))
        go = f'<button type="button" class="link" data-act="go" data-key="{e(r["switch"])}">{e(by[r["switch"]])}</button>' if r["switch"] in by else ""
        return (f'<li class="kdesk"><h4>{e(r["about"])} <span class="kbadge {"on" if r["on"] else "ro"}">{"on" if r["on"] else "off"}</span></h4><dl>'
                + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in facts) + (f"<dt>Setting</dt><dd>{go}</dd>" if go else "") + "</dl></li>")
    parts = ""
    for title, part in (("Your own", [r for r in rows if r["yours"]]), ("Kit's, morning", [r for r in rows if not r["yours"] and "morning" in r["runs"]]),
                        ("Kit's, weekly review only", [r for r in rows if not r["yours"] and r["runs"] == ["weekly"]])):
        if part:
            parts += f'<h3>{e(title)}: {sum(r["on"] for r in part)} of {len(part)} on</h3><ul class="kdesks">{"".join(map(one, part))}</ul>'
    return ('<section class="kpanel" id="p-desks" aria-labelledby="h-desks" hidden><h2 id="h-desks">Desks</h2>'
            '<p class="note kgroup-help">Everything that can put a section in the brief. Only counts and dates are shown here, never what a desk holds. '
            'Your own desks are files in <code>.install/brief.d</code>; one that isn\'t marked executable is off.</p>'
            + (parts or '<p class="note">The desks couldn\'t be read.</p>') + "</section>")


def models_panel(rows, problem):
    def table(kind, title):
        got = "".join(f'<tr><th scope="row">{e(n)}</th><td>{e(m)}</td><td>{e(p)}</td><td class="note">{e(str(why))}</td></tr>'
                      for k, n, m, p, why in rows if k == kind)
        return (f'<h3>{title}</h3><div class="kscroll"><table class="kplain"><thead><tr><th scope="col">Name</th><th scope="col">Model</th>'
                f'<th scope="col">Profile</th><th scope="col">Set by</th></tr></thead><tbody>{got}</tbody></table></div>') if got else ""
    return ('<section class="kpanel" id="p-models" aria-labelledby="h-models" hidden><h2 id="h-models">Models</h2>'
            '<p class="note kgroup-help">The model each scheduled run and each of Kit\'s agents uses. They\'re set in models.json, by '
            'profile; <code>kit-models apply</code> puts a change in place. This page only shows them.</p>'
            + (f'<p class="kmsg bad">{e(problem)}</p>' if problem else table("run", "Scheduled runs") + table("agent", "Agents"))
            + "</section>")


def rules_panel(rules, problem):
    about = {"allow": "Run without asking", "ask": "Asked about each time", "deny": "Never run"}
    parts = "".join(f'<details class="ksub"><summary>{about[k]} <span class="ksub-n">{len(v)} rule{"s" if len(v) != 1 else ""}</span></summary>'
                    f'<ul class="krules">{"".join(f"<li><code>{e(x)}</code></li>" for x in sorted(v))}</ul></details>'
                    for k, v in rules.items() if v)
    return ('<section class="kpanel" id="p-rules" aria-labelledby="h-rules" hidden><h2 id="h-rules">Permissions</h2>'
            '<p class="note kgroup-help">Claude Code\'s own rules for what may run on this computer, yours and Kit\'s. They\'re shown here '
            'and never changed here: Kit\'s installer proposes a change, and you approve it.</p>'
            + (f'<p class="kmsg bad">{e(problem)}</p>' if problem else "") + parts + "</section>")


def snapshots_panel(rows):
    if rows:
        trs = "".join(
            f'<tr><td><code>{e(r["id"])}</code></td><td>{e(r["created"][:16].replace("T", " "))}</td>'
            f'<td>{e(r["note"]) or "<span class=note>(no note)</span>"}</td><td>{r["files"]}</td>'
            f'<td><button type="button" class="ksmall" data-act="snap-diff" data-snap="{e(r["id"])}">Compare with now</button> '
            f'<button type="button" class="ksmall" data-act="snap-restore" data-snap="{e(r["id"])}">Restore…</button></td></tr>'
            for r in rows)
        table = (f'<div class="kscroll"><table class="ksnaps"><thead><tr><th scope="col">Snapshot</th><th scope="col">Taken</th>'
                 f'<th scope="col">Note</th><th scope="col">Files</th><th scope="col">Actions</th></tr></thead>'
                 f'<tbody>{trs}</tbody></table></div>')
    else:
        table = '<p class="note">No snapshots yet. The first save here takes one.</p>'
    return ('<section class="kpanel" id="p-snapshots" aria-labelledby="h-snapshots" hidden>'
            '<h2 id="h-snapshots">Snapshots</h2><p class="note kgroup-help">A copy of Kit\'s configuration (the run '
            'settings, setup files, JSON configs, and Kit\'s permission rules), taken before every save here and '
            'before each install or update. Credentials are never in one. Restore shows the change first and takes a '
            'snapshot of the current state, so it can be undone. Kit\'s permission rules are restored only with '
            '<code>kit-config restore ID --include-permissions</code> in a terminal.</p>'
            '<p><label for="ksnap-note">Note </label><input id="ksnap-note" type="text" maxlength="200" '
            'placeholder="what this is before"> <button type="button" data-act="snap-take">Take a snapshot now</button></p>'
            f'{table}<div id="ksnap-box" aria-live="polite"></div></section>')


def render(items, wizard, review_html, snaps, csrf, nonce, idle_text, extra_css="", extra_js="", second_html="", more=None):
    """The whole page. MORE: {"theme", "problems", "last", "models", "rules"} from kit_settings_ui, each optional."""
    more = more or {}
    c = ks.counts(items)
    navs, panels = group_panels(items)
    wiz_left = sum(1 for s in items if s["kind"] == "setup" and s["status"] == "not set")
    theme = more.get("theme") or ""
    opts = "".join(f'<option value="{e(v)}">{e(t)}</option>' for v, t in SHOW_FILTERS)
    nav = ('<nav id="knav" aria-label="Settings sections" data-first="' + ("setup" if 'id="kwiz" open' in wizard else "start") + '"><ul>' + nav_button("start", "Start")
           + (nav_button("setup", "Setup questions", wiz_left) if wiz_left else nav_button("setup", "Setup questions"))
           + '<li class="kh">Settings</li>' + "".join(navs) + '<li class="kh">At a glance</li>'
           + nav_button("desks", "Desks") + nav_button("schedule", "Schedule") + nav_button("sees", "Who sees what") + nav_button("models", "Models") + nav_button("rules", "Permissions")
           + '<li class="kh">Tools</li>' + nav_button("snapshots", "Snapshots", len(snaps)) + nav_button("review", "Review loop")
           + (nav_button("second", "Second opinion") if second_html else "") + "</ul></nav>")
    top = (f'<header class="ktop"><h1>Kit settings</h1>'
           f'<div class="ksearch" role="search"><label for="kq" class="vh">Search settings</label>'
           f'<input id="kq" type="search" placeholder="Search {len(items)} settings in your own words (press /)" autocomplete="off">'
           f'<label for="kshow" class="vh">Show</label><select id="kshow">{opts}</select>'
           f'<label><input id="kchanged" type="checkbox"> Only changed</label>'
           f'<span id="kfound" class="note" aria-live="polite"></span></div>'
           f'<button type="button" data-act="theme"><span>Theme: {theme or "automatic"}</span></button>'
           f'<button type="button" data-act="stop">Stop</button></header>')
    setup = (f'<section class="kpanel" id="p-setup" aria-labelledby="h-setup" hidden><h2 id="h-setup">Setup questions</h2>'
             f'<p class="note kgroup-help">The setup fields still not set, one at a time, the ones that hold Kit\'s '
             f'agents back most first. Preview shows the change before it\'s saved.</p>{wizard}</section>')
    review = f'<section class="kpanel" id="p-review" aria-labelledby="krev-h" hidden>{review_html}</section>'
    if second_html:
        review += f'<section class="kpanel" id="p-second" aria-labelledby="kso-h" hidden>{second_html}</section>'
    glance = desks_panel(more.get("desks") or [], items) + schedule_panel(more.get("schedule", []), items) + sees_panel(items) + models_panel(*more.get("models", ([], "Not looked up"))) \
        + rules_panel(*more.get("rules", ({}, "Not looked up")))
    foot = (f'<p class="note">{c["set"]} changed from the shipped default, {c["not set"]} not set. This page is on this computer only, '
            f'and stops after {idle_text} idle.</p>')
    barhtml = ('<div id="kbar" role="region" aria-label="Unsaved changes" hidden><div class="kbar-row">'
               '<span id="kbar-n" aria-live="polite"></span>'
               '<button type="button" class="primary" id="kbar-review" data-act="batch-preview">Review &amp; save</button>'
               '<button type="button" data-act="discard">Discard all</button>'
               '<span class="note">Nothing is saved until you confirm. A snapshot is taken first.</span></div>'
               '<div id="kreview" aria-live="polite" hidden></div></div>')
    return (f'<!doctype html><html lang="en" data-theme="{e(theme)}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<meta name="color-scheme" content="light dark">'
            f'<meta name="kit-csrf" content="{e(csrf)}"><title>Kit settings</title>'
            f'<style nonce="{nonce}">{CSS}{extra_css}</style></head><body>{top}'
            f'<div class="klayout">{nav}<main id="kmain">{start_panel(items, wiz_left, more.get("problems") or [], more.get("last"), snaps, more.get("new") or [], more.get("profile"))}{setup}'
            f'{"".join(panels)}{glance}{snapshots_panel(snaps)}{review}{foot}</main></div>'
            f'{barhtml}<script nonce="{nonce}">{extra_js}{JS}</script></body></html>')

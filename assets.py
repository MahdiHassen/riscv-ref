"""Stylesheet and search script for riscv-ref pages (shared look with arm-ref)."""

CSS = r"""
:root{--bg:#fbfbfa;--fg:#1d1d1f;--muted:#6b6b70;--line:#dcdcde;--soft:#f0f0f2;--acc:#2f5fd0;--fix:#e9eefb;--res:#f4f4f5;--hit:#fff3c4;
--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"DejaVu Sans Mono","Liberation Mono",monospace;
--sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
@media (prefers-color-scheme:dark){:root{--bg:#121316;--fg:#e6e6e9;--muted:#9a9aa2;--line:#2c2e34;--soft:#1b1d22;--acc:#8fb0ff;--fix:#1d2740;--res:#1a1b1f;--hit:#3a3412}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 var(--sans)}
a{color:var(--acc);text-decoration:none}a:hover{text-decoration:underline}
code,.mono,pre{font-family:var(--mono);font-size:13px}
header{position:sticky;top:0;z-index:10;background:var(--bg);border-bottom:1px solid var(--line)}
.bar{max-width:1200px;margin:0 auto;padding:8px 16px;display:flex;gap:12px;align-items:center}
.brand{font:700 15px var(--mono);color:var(--fg);white-space:nowrap}
.sbox{position:relative;flex:1;max-width:640px}
#q{width:100%;font:14px var(--mono);padding:7px 10px;border:1px solid var(--line);border-radius:6px;background:var(--soft);color:var(--fg);outline:none}
#q:focus{border-color:var(--acc)}
#res{position:absolute;left:0;right:0;top:100%;margin-top:4px;background:var(--bg);border:1px solid var(--line);border-radius:6px;max-height:70vh;overflow:auto;display:none;box-shadow:0 10px 30px rgba(0,0,0,.18)}
#res a{display:flex;gap:10px;align-items:baseline;padding:5px 10px;color:var(--fg);text-decoration:none;border-bottom:1px solid var(--soft)}
#res a.sel{background:var(--hit)}
#res .k{font:700 10px var(--mono);text-transform:uppercase;color:var(--muted);width:34px;flex:none}
#res .n{font:600 13px var(--mono);white-space:nowrap}
#res .s{color:var(--muted);font:12px var(--mono);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#res .t{font-size:11px;color:var(--muted);padding:4px 10px}
nav.links a{margin-left:10px;white-space:nowrap}
main{max-width:1200px;margin:0 auto;padding:16px}
h1{font:700 22px var(--mono);margin:6px 0 4px}h2{font:700 16px var(--sans);margin:26px 0 8px;border-bottom:1px solid var(--line);padding-bottom:4px}
h3{font:600 14px var(--mono);margin:18px 0 6px}
.sub{color:var(--muted);font-size:13px}
.pill{display:inline-block;font:12px var(--mono);padding:1px 7px;border:1px solid var(--line);border-radius:999px;margin:2px 4px 2px 0;background:var(--soft)}
table{border-collapse:collapse}
.kv td,.kv th{padding:3px 12px 3px 0;text-align:left;vertical-align:top}.kv th{color:var(--muted);font-weight:500}
.tbl{width:100%}.tbl th,.tbl td{border-bottom:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top}.tbl th{font-weight:600;color:var(--muted);font-size:12px}
.enc{border-collapse:collapse;font:12px var(--mono);table-layout:fixed;width:100%;max-width:1100px;margin:6px 0}
.encw{overflow-x:auto;-webkit-overflow-scrolling:touch}.enc{min-width:700px}
.enc td{border:1px solid var(--line);text-align:center;padding:2px 0;overflow:hidden;white-space:nowrap}
.enc tr.bn td{border:0;color:var(--muted);font-size:10px}
.enc td.fx{background:var(--fix);font-weight:700}
.enc td.sb{color:var(--muted)}
.enc td.nm{font-weight:600}
.enc td.rs{background:var(--res);color:var(--muted)}
.enc td a{color:inherit;display:block}
.syntax{font:13px var(--mono);background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:6px 10px;margin:6px 0;overflow-x:auto;white-space:pre}
.cols{columns:4 220px;column-gap:20px;font:12.5px/1.6 var(--mono)}.cols a{display:block;break-inside:avoid;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cols .op{color:var(--muted);font-size:11px}
:target{background:var(--hit)}
details>summary{cursor:pointer}
.card{border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:12px 0}
.prose{max-width:900px}.prose p{margin:6px 0}.prose ul,.prose ol{margin:4px 0 8px;padding-left:22px}
.adw{font-variant:small-caps;letter-spacing:.02em}
.note{border-left:3px solid var(--line);padding:2px 10px;margin:8px 0;color:var(--muted)}
.xt td{border:1px solid var(--line);padding:3px 6px}
.lead{font-size:15px;margin:8px 0 4px}
td .prose p:first-child{margin-top:0}
footer{max-width:1200px;margin:30px auto;padding:12px 16px;border-top:1px solid var(--line);color:var(--muted);font-size:12px}
.dec input{font:16px var(--mono);padding:8px 10px;width:220px;border:1px solid var(--line);border-radius:6px;background:var(--soft);color:var(--fg)}
.kbd{font:11px var(--mono);border:1px solid var(--line);border-radius:4px;padding:0 5px;color:var(--muted)}
@media (max-width:700px){.brand{display:none}.cols{columns:2 150px}nav.links{display:none}}
"""

SEARCH_JS = r"""
// Instant search over search-index.js (prefix, then substring, then fuzzy subsequence). "/" focuses; arrows + Enter.
(function(){
  var R=document.documentElement.getAttribute('data-root')||'';
  var q=document.getElementById('q'),box=document.getElementById('res');if(!q||!window.ARMREF_INDEX)return;
  var E=window.ARMREF_INDEX.e, K=window.ARMREF_INDEX.k, N=E.length, low=new Array(N), sec=new Array(N);
  for(var i=0;i<N;i++){low[i]=E[i][1].toLowerCase();sec[i]=(E[i][2]||'').toLowerCase();}
  var sel=0,cur=[];
  function fuzzy(s,p){var j=0,gaps=0,last=-1;for(var i=0;i<s.length&&j<p.length;i++){if(s.charCodeAt(i)===p.charCodeAt(j)){if(last>=0)gaps+=i-last-1;last=i;j++;}}return j===p.length?gaps:-1;}
  function search(p){
    p=p.trim().toLowerCase();if(!p)return[];
    var t0=performance.now(),out=[],seen=new Uint8Array(N),i,s;
    for(i=0;i<N;i++){s=low[i];if(s===p){out.push([0,i]);seen[i]=1;}}
    for(i=0;i<N;i++){if(seen[i])continue;s=low[i];if(s.lastIndexOf(p,0)===0){out.push([1+s.length/1000,i]);seen[i]=1;}}
    if(out.length<200)for(i=0;i<N;i++){if(seen[i])continue;s=low[i];var k=s.indexOf(p);if(k>=0){out.push([2+k/100+s.length/1000,i]);seen[i]=1;}else if(sec[i].indexOf(p)>=0){out.push([3+sec[i].length/10000,i]);seen[i]=1;}}
    if(out.length<40&&p.length>1)for(i=0;i<N;i++){if(seen[i])continue;var g=fuzzy(low[i],p);if(g>=0&&g<12){out.push([4+g/10+low[i].length/1000,i]);seen[i]=1;}}
    out.sort(function(a,b){return a[0]-b[0]||E[a[1]][0]-E[b[1]][0];});
    window.__armSearchMs=performance.now()-t0;
    return out.slice(0,60);
  }
  function render(){
    var r=search(q.value);cur=r;sel=0;
    if(!q.value.trim()){box.style.display='none';return;}
    var h=r.length?'':'<div class="t">no matches</div>';
    for(var i=0;i<r.length;i++){var e=E[r[i][1]];
      h+='<a href="'+R+e[3]+'"'+(i===0?' class="sel"':'')+'><span class="k">'+K[e[0]]+'</span><span class="n">'+esc(e[1])+'</span><span class="s">'+esc(e[2]||'')+'</span></a>';}
    box.innerHTML=h;box.style.display='block';
  }
  function esc(s){return s.replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function move(d){var a=box.querySelectorAll('a');if(!a.length)return;a[sel]&&a[sel].classList.remove('sel');sel=(sel+d+a.length)%a.length;a[sel].classList.add('sel');a[sel].scrollIntoView({block:'nearest'});}
  q.addEventListener('input',render);
  q.addEventListener('keydown',function(ev){
    if(ev.key==='ArrowDown'){ev.preventDefault();move(1);}
    else if(ev.key==='ArrowUp'){ev.preventDefault();move(-1);}
    else if(ev.key==='Enter'){var a=box.querySelectorAll('a')[sel];if(a){ev.preventDefault();location.href=a.getAttribute('href');}}
    else if(ev.key==='Escape'){q.value='';render();q.blur();}
  });
  document.addEventListener('keydown',function(ev){
    var t=ev.target.tagName;if(ev.key==='/'&&t!=='INPUT'&&t!=='TEXTAREA'){ev.preventDefault();q.focus();q.select();}
  });
  document.addEventListener('click',function(ev){if(!box.contains(ev.target)&&ev.target!==q)box.style.display='none';});
  q.addEventListener('focus',function(){if(q.value.trim())render();});
  window.armSearch=search;
})();
"""

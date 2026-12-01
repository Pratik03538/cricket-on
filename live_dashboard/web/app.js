const grid=document.querySelector("#grid"),search=document.querySelector("#search");
let all=[],format="all",ws,apiMode="UNKNOWN",modelLoaded=false,providerStatus="UNKNOWN",providerNote="",lastRenderSignature=null;
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function pct(v){if(v===null||v===undefined||v==="")return null;const n=Number(v);return Number.isFinite(n)?Math.max(0,Math.min(100,n)):null}
function teamScore(m,side){
 const name=String(m[side==="team1"?"team_a":"team_b"]||"").trim().toLowerCase();
 const current=String(m.current_batting_team||"").trim().toLowerCase();
 const mapped=m.team_scores&&m.team_scores[side];
 if(mapped&&mapped.runs!==undefined&&mapped.runs!==null)return String(mapped.runs)+"/"+String(mapped.wickets??0);
 if(m.current_batting_slot===side&&m.score)return String(m.score);
 if(current&&current===name&&m.score)return String(m.score);
 if(m.team_scores&&Object.prototype.hasOwnProperty.call(m.team_scores,side))return "—";
 const legacy=m[side==="team1"?"score1":"score2"];
 if(legacy&&legacy.runs!==undefined)return String(legacy.runs)+"/"+String(legacy.wickets??0);
 return "—";
}
function teamOvers(m,side){
 const name=String(m[side==="team1"?"team_a":"team_b"]||"").trim().toLowerCase();
 const current=String(m.current_batting_team||"").trim().toLowerCase();
 const mapped=m.team_scores&&m.team_scores[side];
 if(mapped&&mapped.overs!==undefined&&mapped.overs!==null&&mapped.overs!=="")return "OVER "+String(mapped.overs);
 if(m.current_batting_slot===side&&m.over)return "OVER "+String(m.over);
 const legacy=m[side==="team1"?"score1":"score2"];
 if(legacy&&legacy.overs)return "OVER "+String(legacy.overs);
 if(current&&current===name&&m.over)return "OVER "+String(m.over);
 if(m.team_scores&&Object.prototype.hasOwnProperty.call(m.team_scores,side))return "";
 return "";
}

function scorecardTable(title,rows){
 if(!Array.isArray(rows)||!rows.length)return "";
 const records=rows.filter(r=>r&&typeof r==="object"&&!Array.isArray(r));
 if(!records.length)return "";
 const keys=[...new Set(records.flatMap(r=>Object.keys(r)))].filter(k=>records.some(r=>r[k]===null||["string","number","boolean"].includes(typeof r[k]))).slice(0,10);
 if(!keys.length)return "";
 return '<div class="live-score-table"><div class="live-score-table-title">'+esc(title)+'</div><div class="live-score-table-scroll"><table><thead><tr>'+keys.map(k=>'<th>'+esc(k.replace(/_/g," "))+'</th>').join("")+'</tr></thead><tbody>'+records.map(r=>'<tr>'+keys.map(k=>'<td>'+esc(r[k]===null||r[k]===undefined?"—":r[k])+'</td>').join("")+'</tr>').join("")+'</tbody></table></div></div>';
}
function scorecardHtml(sc){
 if(!sc||typeof sc!=="object")return "";
 const blocks=[1,2].map(n=>{
  const inn=sc["inns"+n];
  if(!inn||typeof inn!=="object")return "";
  const team=(sc.innings_teams&&sc.innings_teams[String(n)])||("INNINGS "+n);
  const extras=inn.extras&&typeof inn.extras==="object"?Object.entries(inn.extras).map(([k,v])=>esc(k.toUpperCase())+" "+esc(v)).join(" · "):"";
  return '<section class="live-innings"><div class="live-innings-heading"><b>'+esc(team)+'</b><strong>'+esc(inn.runs??"—")+'/'+esc(inn.wkts??"—")+'</strong></div>'+scorecardTable("BATTING",inn.batting)+scorecardTable("BOWLING",inn.bowling)+(extras?'<div class="live-extras">EXTRAS · '+extras+'</div>':"")+'</section>';
 }).join("");
 if(!blocks)return "";
 return '<section class="live-scorecard"><div class="scorecard-heading">LIVE SCORECARD · WEBSOCKET DATA</div><div class="live-scorecard-meta">'+esc(sc.event_status||"LATEST SCORECARD RECEIVED")+'</div><div class="live-scorecard-grid">'+blocks+'</div></section>';
}
function card(m,i){
 const a=pct(m.win_a),b=pct(m.win_b),prob=a!==null&&b!==null;
 const stamp=m.updated_at?new Date(m.updated_at*1000).toLocaleTimeString():"";
 const widgetUrl=esc(m.widget_url||("https://widget.decimalcricket.net/?id="+encodeURIComponent(m.id||"")));
 const pageUrl=esc(m.scoreboard_url||("https://www.intelligentcricket.com/games/scoreboard-demo?id="+encodeURIComponent(m.id||"")+"&page=1"));
 const lastEvent=Number(m.last_score_update_at||m.last_event_at||0);
 const feedText=m.feed_connected?"LIVE · "+Math.max(0,Math.floor(Date.now()/1000-lastEvent))+"s AGO":(m.stream_connected?"SOCKET CONNECTED · WAITING":"FIXTURE ONLY");
 return '<article class="card" style="animation-delay:'+Math.min(i,12)*35+'ms"><div class="cardHead"><span class="format">'+esc(m.format_label||(m.overs?m.overs+" OVER":"QUANTUM"))+'</span><span class="live feed-state" data-event-at="'+lastEvent+'" data-has-event="'+(m.feed_connected?"1":"0")+'" data-stream="'+(m.stream_connected?"1":"0")+'">'+feedText+'</span></div><div class="teams"><div class="team-side"><div class="team">'+esc(m.team_a)+'</div><div class="score">'+esc(teamScore(m,"team1"))+'</div><div class="over">'+esc(teamOvers(m,"team1"))+'</div></div><div class="vs">VS</div><div class="team-side"><div class="team">'+esc(m.team_b)+'</div><div class="score">'+esc(teamScore(m,"team2"))+'</div><div class="over">'+esc(teamOvers(m,"team2"))+'</div></div></div><div class="meta"><span>'+(m.current_batting_team?"BATTING "+esc(m.current_batting_team):esc(m.status||"MATCH IN PROGRESS"))+'</span><span>'+(m.target?"TARGET "+esc(m.target):esc(m.last_ball||"LAST BALL —"))+'</span></div><div class="probLabel"><span>WIN PROBABILITY</span><b>'+(prob?a.toFixed(1)+'% / '+b.toFixed(1)+'%':'MODEL NOT CONNECTED')+'</b></div><div class="bar"><div class="barA" style="width:'+(prob?a:50)+'%"></div><div class="barB" style="width:'+(prob?b:50)+'%"></div></div><div class="probFoot"><span>'+esc(m.team_a)+'</span><span>'+esc(m.team_b)+'</span></div><div class="last"><span class="ball">'+esc(m.source||"INTELLIGENT CRICKET")+'</span><span class="toast">'+stamp+(m.score_update_count?" · "+m.score_update_count+" SCORE UPDATES":"")+'</span></div>'+scorecardHtml(m.live_scorecard)+'<section class="scorecard"><div class="scorecard-heading">FULL LIVE SCORECARD · '+esc(m.team_a)+' VS '+esc(m.team_b)+'</div><div class="scoreboardFrame"><iframe title="Full scoreboard for '+esc(m.team_a)+' vs '+esc(m.team_b)+'" src="'+widgetUrl+'" loading="eager" scrolling="yes" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe></div><a class="scorecardLink" href="'+pageUrl+'" target="_blank" rel="noopener noreferrer">OPEN ORIGINAL SCORECARD ↗</a></section></article>';
}
function providerLabel(){const hasFeedEvent=all.some(m=>m.feed_connected===true);
 if(apiMode==="PREVIEW"||providerStatus==="PREVIEW")return "PREVIEW / SYNTHETIC DATA — NOT LIVE";
 if(providerStatus==="DISCONNECTED"||apiMode==="LIVE DISABLED")return "LIVE DISABLED";
 if(providerStatus==="CONNECTING")return "CONNECTING TO PROVIDER";
 if(providerStatus==="POLLING")return "LIVE SCORES · CRICAPI POLLING";
 if(providerStatus==="AUTH_REQUIRED")return "CRICAPI API KEY REQUIRED";
 if(providerStatus==="RATE_LIMITED")return "CRICAPI DAILY LIMIT REACHED";
 if(providerStatus==="CONNECTED")return hasFeedEvent?"LIVE FEED RECEIVING EVENTS":(all.length?"FIXTURES FOUND · WAITING FOR FIRST SCORE EVENT":"FIXTURE CHECK OK · NO CURRENT LIVE FIXTURES");
 if(providerStatus==="RECONNECTING")return "UPSTREAM FEED RECONNECTING";
 if(providerStatus==="ERROR")return "UPSTREAM FIXTURE REQUEST FAILED";
 if(providerStatus==="NO_LIVE_FIXTURES")return "NO CURRENT LIVE FIXTURES";
 if(providerStatus==="FIXTURES_OK")return all.length?"FIXTURES FOUND · WAITING FOR SCORE EVENTS":"NO CURRENT LIVE FIXTURES";
 if(providerStatus==="STREAM_CONNECTED")return "UPSTREAM SOCKET CONNECTED · WAITING FOR DATA";
 if(providerStatus==="STREAMING")return "LIVE FEED RECEIVING EVENTS";
 return apiMode==="LIVE CONNECTOR READY"?"LIVE CONNECTOR STARTING":apiMode;
}
function render(){const q=search.value.trim().toLowerCase();const shown=all.filter(m=>(format==="all"||(format==="other"?![1,5,20].includes(Number(m.overs)):Number(m.overs)===Number(format)))&&(!q||[m.team_a,m.team_b,m.id].join(" ").toLowerCase().includes(q)));const retainedFrames=new Map([...grid.querySelectorAll("iframe")].map(frame=>[frame.getAttribute("src"),frame]));grid.innerHTML=shown.length?shown.map(card).join(""):'<div class="empty">No matches in this filter.</div>';grid.querySelectorAll("iframe").forEach(frame=>{const old=retainedFrames.get(frame.getAttribute("src"));if(old)frame.replaceWith(old)});document.querySelector("#total").textContent=shown.length+" MATCHES IN VIEW";[1,5,20].forEach(n=>document.querySelector("#s"+n).textContent=all.filter(m=>Number(m.overs)===n).length);document.querySelector("#modelstatus").textContent=apiMode==="PREVIEW"?"PREVIEW / SYNTHETIC":(modelLoaded?"MULTIFORMAT AI READY":"MODEL NOT LOADED");refreshFeedBadges()}
function updateProviderStatus(data){if(data.provider_status)providerStatus=data.provider_status;providerNote=data.provider_note||providerNote;document.querySelector("#mode").textContent=providerLabel();const note=document.querySelector("#feedstatus");if(note)note.textContent=providerNote||"The application is online; waiting for provider status."; }
function setData(data){const next=Array.isArray(data)?data:[];const signature=JSON.stringify(next.map(m=>({id:m.id,team_a:m.team_a,team_b:m.team_b,score:m.score,runs:m.runs,wickets:m.wickets,over:m.over,team_scores:m.team_scores,score1:m.score1,score2:m.score2,innings:m.innings,current_batting_team:m.current_batting_team,target:m.target,last_ball:m.last_ball,last_balls:m.last_balls,score_update_count:m.score_update_count,last_score_update_at:m.last_score_update_at,feed_connected:m.feed_connected,stream_connected:m.stream_connected,source:m.source,status:m.status,winner:m.winner,win_a:m.win_a,win_b:m.win_b,live_scorecard:m.live_scorecard})));all=next;if(signature!==lastRenderSignature){lastRenderSignature=signature;render();document.querySelector("#updated").textContent="Last score update "+new Date().toLocaleTimeString()}}
function setSnapshot(snapshot){if(!snapshot||typeof snapshot!=="object")return;updateProviderStatus(snapshot);setData(snapshot.matches)}
async function boot(){try{const response=await fetch("/api/health");if(!response.ok)throw new Error("Health endpoint returned "+response.status);const h=await response.json();apiMode=h.mode||"UNKNOWN";modelLoaded=!!h.model_loaded;providerStatus=h.provider_status||"UNKNOWN";document.querySelector("#modelstatus").textContent=apiMode==="PREVIEW"?"PREVIEW / SYNTHETIC":(modelLoaded?"MULTIFORMAT AI READY":"MODEL NOT LOADED");document.querySelector("#connection").textContent="DASHBOARD API ONLINE";updateProviderStatus(h);const stateResponse=await fetch("/api/state");if(stateResponse.ok)setSnapshot(await stateResponse.json());else setData((await fetch("/api/matches").then(r=>r.json())).matches)}catch(e){document.querySelector("#connection").textContent="DASHBOARD API OFFLINE";const note=document.querySelector("#feedstatus");if(note)note.textContent="Cannot reach the dashboard API: "+e.message}connect()}
function connect(){const proto=location.protocol==="https:"?"wss":"ws";ws=new WebSocket(proto+"://"+location.host+"/ws");ws.onopen=()=>document.querySelector("#connection").textContent="DASHBOARD CHANNEL ONLINE";ws.onmessage=e=>{try{setSnapshot(JSON.parse(e.data))}catch(error){const note=document.querySelector("#feedstatus");if(note)note.textContent="Received an unreadable dashboard update."}};ws.onclose=()=>{document.querySelector("#connection").textContent="DASHBOARD CHANNEL RECONNECTING";setTimeout(connect,1800)};ws.onerror=()=>ws.close()}
function refreshFeedBadges(){
 const now=Date.now()/1000;
 document.querySelectorAll(".feed-state").forEach(el=>{
  const hasEvent=el.dataset.hasEvent==="1",streamUp=el.dataset.stream==="1";
  const t=Number(el.dataset.eventAt||0),age=t?Math.max(0,Math.floor(now-t)):null;
  if(!hasEvent){el.classList.add("feed-waiting");el.classList.remove("feed-stale");el.textContent=streamUp?"SOCKET CONNECTED · WAITING":"FIXTURE ONLY";return}
  el.classList.remove("feed-waiting");
  if(age===null){el.classList.add("feed-stale");el.textContent="EVENT TIME UNKNOWN";return}
  if(age<=35 && streamUp){el.classList.remove("feed-stale");el.textContent="LIVE · "+age+"s AGO"}
  else if(streamUp){el.classList.add("feed-stale");el.textContent="CONNECTED · NO NEW EVENT FOR "+age+"s"}
  else{el.classList.add("feed-stale");el.textContent="RECONNECTING · LAST EVENT "+age+"s AGO"}
 });
}
setInterval(refreshFeedBadges,1000);
document.querySelectorAll(".filter").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll(".filter").forEach(x=>x.classList.remove("active"));b.classList.add("active");format=b.dataset.format;render();refreshFeedBadges()}));search.addEventListener("input",render);boot();

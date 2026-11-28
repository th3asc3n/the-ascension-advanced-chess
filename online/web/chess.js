'use strict';
const $ = id => document.getElementById(id);
const glyph = {K:'♔',Q:'♕',R:'♖',B:'♗',N:'♘',P:'♙',k:'♚',q:'♛',r:'♜',b:'♝',n:'♞',p:'♟'};
let csrf = '', state = null, selected = null, advice = null, hints = true, hintBusy = false, polling = false;
let lastHintRevision = -1, received = performance.now();
const inviteCode = new URLSearchParams(location.hash.slice(1)).get('room');
if (inviteCode) $('room-code').value = inviteCode;
function notice(value) { $('notice').textContent = value || ''; }
async function request(path, body) {
  const response = await fetch('/api/chess/' + path, {
    method: body ? 'POST' : 'GET', credentials:'same-origin', cache:'no-store',
    headers: body ? {'Content-Type':'application/json','X-CSRF-Token':csrf} : {},
    body: body ? JSON.stringify(body) : undefined
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || 'Unable to reach the chess service.');
  return data;
}
async function session() {
  try {
    const response = await fetch('/api/members/session', {credentials:'same-origin',cache:'no-store'});
    const data = await response.json();
    csrf = data.csrf || '';
    $('account').textContent = data.user ? 'Signed in. Choose your initials and create or join a room.' : 'Sign in on The Ascension, then return here.';
    $('create').disabled = $('join').disabled = !data.user;
  } catch (_) { notice('Member sign-in is unavailable. This staged page needs the existing website proxy.'); }
}
function initials() { return $('initials').value.trim().toUpperCase(); }
async function enter(join) {
  try {
    notice('');
    const data = await request(join ? 'join' : 'create', join ? {initials:initials(),room:$('room-code').value.trim()} : {initials:initials(),side:$('side').value,mode:['Manual','Off','Auto'][Number($('mode').value)]});
    location.hash = new URLSearchParams({room:data.room});
    $('lobby').hidden = true; $('match').hidden = false;
    install(data);
  } catch (error) { notice(error.message); }
}
$('create').addEventListener('click',()=>enter(false));
$('join').addEventListener('click',()=>enter(true));
$('mode').addEventListener('input',()=>{$('mode').setAttribute('aria-valuetext',['Manual','Off','Auto'][Number($('mode').value)]);});
$('copy').addEventListener('click',async()=>{
  try { await navigator.clipboard.writeText(location.href); notice('Invitation copied.'); }
  catch (_) { notice('Copy the invitation from the address bar.'); }
});
function boardPieces() {
  const pieces = new Map(); let rank = 7, file = 0;
  for (const ch of state.fen.split(' ')[0]) {
    if (ch === '/') {rank--;file=0;}
    else if (/\d/.test(ch)) file += Number(ch);
    else {pieces.set(String.fromCharCode(97+file) + (rank+1), ch); file++;}
  }
  return pieces;
}
function drawBoard() {
  const pieces = boardPieces(), fragment = document.createDocumentFragment();
  const forward = state.you === 'white';
  for (let row=0;row<8;row++) for (let col=0;col<8;col++) {
    const f = forward ? col : 7-col, r = forward ? 7-row : row;
    const square = String.fromCharCode(97+f)+(r+1), piece = pieces.get(square);
    const node = document.createElement('button'); node.type='button';
    node.className = ((f+r)%2===0?'dark ':'') + (piece && piece===piece.toUpperCase()?'white-piece ':'');
    if (selected===square) node.classList.add('selected');
    if (hints && selected && state.legal.some(m=>m.startsWith(selected+square))) node.classList.add('legal');
    if (hints && advice?.revision===state.revision && (advice.move?.slice(0,2)===square || advice.move?.slice(2,4)===square)) node.classList.add('recommend');
    node.textContent=piece ? glyph[piece] : '';
    node.setAttribute('aria-label',square+(piece?' '+piece:''));
    const coordinate=document.createElement('small');coordinate.textContent=square;node.append(coordinate);
    node.addEventListener('click',()=>selectSquare(square,piece));fragment.append(node);
  }
  $('board').replaceChildren(fragment);
}
async function selectSquare(square,piece) {
  if (!state || state.result || state.turn!==state.you) return;
  if (selected && state.legal.some(m=>m.startsWith(selected+square))) {
    let move=selected+square;
    const variants=state.legal.filter(m=>m.startsWith(move));
    if (variants.some(m=>m.length===5)) {
      const dialog=$('promotion');dialog.showModal();
      const promotion=await new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue),{once:true}));
      if (!['q','r','b','n'].includes(promotion)) return;
      move+=promotion;
    }
    selected=null; drawBoard(); await act('move',move); return;
  }
  const own=piece && (piece===piece.toUpperCase())===(state.you==='white');
  selected=own?square:null;drawBoard();
}
function install(data) {
  const changed=!state || state.revision!==data.revision;
  state=data;received=performance.now();
  if (changed) {selected=null;advice=null;lastHintRevision=-1;$('meter').hidden=true;$('advice').textContent='';$('opening').textContent='';$('plans').textContent='';drawBoard();}
  $('status').textContent=data.result ? data.result.reason : Object.keys(data.players).length<2 ? 'Waiting for your opponent…' : data.turn+' to move';
  $('invite').textContent='Room '+data.room+' · You play '+data.you+'.';
  $('clock-help').textContent=data.clock.mode==='Off'?'Clocks off.':data.clock.mode==='Manual'?'10 + 5 · Space hands over after moving.':'10 + 5 · Moves switch clocks; Space requests pause/resume.';
  $('pause').hidden=$('resume').hidden=data.clock.mode==='Off';
  const votes=Object.entries(data.pauseVotes || {});
  if (votes.length) notice(votes.map(([color,action])=>color+' requests '+action).join('; '));
  $('history').textContent=data.moves.map((m,i)=>(i%2===0?Math.floor(i/2+1)+'. ':'')+m+(i%2?'\n':' ')).join('');
  if(changed)$('history').scrollTop=$('history').scrollHeight;
  renderTimes();getHint();
}
function renderTimes() {
  if(!state)return;
  for(const [color,key] of [['white',true],['black',false]]) {
    const left=state.clock[color]-(state.clock.running===key?(performance.now()-received)/1000:0);
    const n=Math.ceil(Math.max(0,left));
    $(color+'-time').textContent=(state.players[color]||color)+' '+String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');
  }
}
async function act(action,move) {
  try {install(await request('action',{room:state.room,revision:state.revision,action,move,requestId:crypto.randomUUID()}));notice('');}
  catch(error){notice(error.message);await poll();}
}
async function poll(){
  if(!state || polling)return;polling=true;
  try{install(await request('rooms/'+state.room));}
  catch(error){notice(error.message+' Reconnecting…');}
  finally{polling=false;}
}
async function getHint(){
  if(!state || !hints || hintBusy || state.result || state.you!==state.turn || lastHintRevision===state.revision)return;
  hintBusy=true;const revision=state.revision;
  try{
    const data=await request('advice',{room:state.room});
    if(data.revision===state.revision){
      advice=data;lastHintRevision=revision;$('advice').textContent=data.explanation+' · '+data.source;$('opening').textContent=data.opening;$('plans').textContent=data.continuations;
      const perspective=state.you==='white'?data.whiteMeter:-data.whiteMeter;
      $('strength').style.width=(50+50*perspective)+'%';drawBoard();
      $('meter').hidden=false;
    }
  }catch(error){notice(error.message);lastHintRevision=revision;}
  finally{hintBusy=false;}
}
$('hint').addEventListener('click',()=>{hints=!hints;$('hint').textContent='Hints: '+(hints?'On':'Off');if(!hints){advice=null;$('meter').hidden=true;$('advice').textContent='';$('opening').textContent='';$('plans').textContent='';}drawBoard();lastHintRevision=-1;getHint();});
$('pause').addEventListener('click',()=>act('pause'));
$('resume').addEventListener('click',()=>act('resume'));
document.addEventListener('keydown',event=>{
  if(event.code!=='Space'||event.repeat||!state||$('promotion').open||/INPUT|SELECT|TEXTAREA/.test(event.target.tagName))return;
  event.preventDefault();if(state.clock.mode==='Off')return;
  if(state.clock.pending!==null || (!state.moves.length && state.clock.running===null))act('press');
  else act(state.clock.running===null?'resume':'pause');
});
async function leaders(){try{const data=await request('leaderboard');$('leaderboard').replaceChildren(...data.players.map(p=>{const item=document.createElement('li');item.textContent=p.initials+' — '+p.elo+(p.provisional?' provisional':'')+' · '+p.wins+' wins, '+p.draws+' draws, '+p.losses+' losses';return item;}));}catch(_){}}
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')session();});
session().then(leaders);setInterval(session,5*60*1000);setInterval(poll,1000);setInterval(renderTimes,200);

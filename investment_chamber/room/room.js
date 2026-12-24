// Line icons share a 24-unit grid. No icon font or remote requests.
const paths = {
  chair:'M3 9 12 3 21 9Z M5 12v6m5-6v6m4-6v6m5-6v6M3 21h18',
  manager:'M3 7h18v13H3zM8 7V4h8v3M3 11l9 3 9-3M12 12v4',
  risk:'M12 2 3.5 5v6q0 7 8.5 11 8.5-4 8.5-11V5zM8 12l3 3 5-6',
  macro:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
  quant:'M3 3v18h18M6 14l5-6 4 3 6-7m-5 0h5v5M8 18v-1m5 1v-4m5 4v-6',
  equity:'M14 21H4V3h11l4 4v3M8 8h5M8 12h3M20 15a4 4 0 1 1-8 0 4 4 0 1 1 8 0M19 18l3 3',
  play:'M7 4 20 12 7 20Z', pause:'M8 5v14m8-14v14',next:'M9 5l7 7-7 7',
  prev:'M15 5l-7 7 7 7',reset:'M4 10a8 8 0 1 1 1 7M4 4v6h6',
  memory:'M4 11a8 8 0 1 1 1 5M4 5v6h6M12 7v5l3 2',
  logo:'M2 19V9l5-3v13M10 19V5l5-3v17M18 19v-9l4-2v11'
}
function icon(k) {
  return '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[k]+'"/></svg>'
}
export default function mount({parentElement,data,setTriggerValue}) {
  const root=parentElement.querySelector('.chamber')
  const {turns,roles,duties}=data
  const n=turns.length
  const $=s=>root.querySelector(s)
  let i=Number(root.dataset.at||0)%n, timer=null
  const fresh=data.focus && data.focus.id!==root.dataset.done
  if(fresh){
    i=data.focus.index
    root.dataset.done=data.focus.id
    delete root.dataset.pending
  }
  root.innerHTML=`
    <header><div class="logo">${icon('logo')}</div><div><b>The Investment Chamber</b>
      <small>NVIDIA &nbsp; / &nbsp; Q2 FY2026</small></div><span class="tag">${data.group?'Group Chat · Qwen4 × 6':data.live?'Equity · Qwen4 บนเครื่อง':'บทจำลอง · 6 Agents'}</span></header>
    <div class="workspace">
    <section class="map">
      <div class="sectionhead"><strong>A3</strong><h2>โครงสร้างทีม</h2><small>Hierarchical</small></div>
      <div class="tree">
        <div class="fork" aria-hidden="true"><i></i><i></i></div>
        <div class="analysts" role="group" aria-label="ทีมวิเคราะห์ของ Fund Manager"></div>
        <div class="risk-note"><b>ตรวจอิสระ</b><span>ผลของการกลับสำรอง H20 ต่อกำไร</span><span>รายงานตรงต่อ IC Chair</span></div>
      </div>
      <div class="legend"><span>รอคิว</span><span>กำลังคิด</span><span>ตอบแล้ว</span><span>เกิดข้อผิดพลาด</span></div>
      <div class="hint">เลือกไอคอนเพื่อไปยังรอบที่ Agent นั้นพูด</div>
    </section>
    <section class="debate">
      <div class="sectionhead"><strong>B3</strong><h2>ห้องประชุม</h2><small>Debate</small></div>
      <div class="detail" aria-live="polite" aria-atomic="true">
        <div class="who"><div class="symbol"></div><div><b></b><small></small></div></div>
        <div class="source"></div><div class="views"></div><div class="body"><p></p><dl></dl><div class="extra"></div></div><details class="refs"><summary>แหล่งอ้างอิงและวิธีคำนวณ</summary><div></div></details>
      </div>
      <div class="upnext"></div>
    </section>
    </div>
    <div class="controls">
      <button class="prev" aria-label="ย้อนหนึ่งขั้น">${icon('prev')}</button>
      <button class="play"></button>
      <button class="next" aria-label="ไปขั้นถัดไป">${icon('next')}</button>
      <div class="track" role="group" aria-label="เลือกขั้นตอนประชุม"></div>
      <output></output>
    </div>
    <footer><strong>C2</strong>${icon('memory')}<b>Reflection</b><span>ล็อกคำคาดจาก Q2</span><em>→</em><span>เทียบงบ Q3</span><em>→</em><span>ทบทวนสมมติฐาน</span></footer>`
  const cards={}, steps=[]
  for (const [k,label] of Object.entries(roles)) {
    const b=document.createElement('button')
    b.className='person '+k
    b.innerHTML='<span class="symbol">'+icon(k)+'</span><b></b><small></small><span class="speaking">กำลังพูด</span>'
    b.querySelector('b').textContent=label
    b.querySelector('small').textContent=duties[k]
    const indices=turns.flatMap((turn,j)=>turn.role===k?[j]:[])
    b.disabled=!indices.length
    b.title=label+' · ขั้นที่ '+indices.map(j=>j+1).join(', ')
    b.onclick=()=>go(indices.find(j=>j>i)??indices[0])
    const analyst=['macro','quant','equity'].includes(k)
    $(analyst ? '.analysts' : '.tree').append(b)
    cards[k]=b
  }
  turns.forEach((turn,j)=>{
    const b=document.createElement('button')
    b.title=(j+1)+' · '+roles[turn.role]+' · '+turn.title
    b.setAttribute('aria-label',b.title)
    b.textContent=j+1
    b.onclick=()=>go(j)
    $('.track').append(b)
    steps.push(b)
  })
  function stop(){clearTimeout(timer);timer=null}
  function go(j){stop();i=Math.max(0,Math.min(n-1,j));paint()}
  function ask(){
    if(root.dataset.pending)return
    const auto=Boolean(timer)
    stop()
    root.dataset.pending="yes"
    cards[turns[i].role].dataset.state='busy'
    cards[turns[i].role].querySelector('.speaking').textContent='กำลังคิด'
    root.querySelectorAll('button').forEach(b=>b.disabled=true)
    $('.source').textContent="Qwen4 · กำลังอ่านงบและตรวจคำตอบ…"
    $('.detail p').textContent=i===4?"วิเคราะห์รายได้และกำไรต่อหุ้น":"กำลังตรวจผล H20 และประเมินอัตรากำไรไตรมาสหน้า"
    $('.extra').replaceChildren()
    $('.play').textContent="รอผลวิเคราะห์"
    setTriggerValue("request",{index:i,auto,id:Date.now().toString(36)})
  }
  function views(t) {
    const bar=$('.views')
    bar.replaceChildren()
    $('.detail p').hidden=false
    $('dl').hidden=false
    if(!t.details)return
    const speech=t.speech||[t.claim,...t.notes.map(pair=>pair[1])].join('\n\n')
    for(const [label,text] of [['สรุป',null],['บทพูด',speech],['JSON และหลักฐาน',JSON.stringify(t.details,null,2)]]){
      const button=document.createElement('button')
      button.textContent=label
      button.setAttribute('aria-pressed',String(!text))
      button.onclick=()=>{
        stop()
        $('.play').innerHTML=icon('play')+'เล่นอัตโนมัติ'
        for(const item of bar.children)item.setAttribute('aria-pressed',String(item===button))
        $('.detail p').hidden=Boolean(text)
        $('dl').hidden=Boolean(text)
        $('.extra').replaceChildren()
        if(text){
          const pre=document.createElement('pre')
          pre.textContent=text
          $('.extra').append(pre)
        }
        $('.body').scrollTop=0
      }
      bar.append(button)
    }
  }
  function start(){
    stop()
    timer=setTimeout(()=>{
      if(i<n-1)i++
      if(i===n-1)stop()
      paint()
    },turns[i].live?22000:8000)
  }
  function paintCards(){
    // A live meeting keeps advancing even when a previous message is being read.
    const visible=data.group?turns:turns.slice(0,i+1)
    const states={}
    for(const turn of visible){
      let status='done'
      if(turn.failed||turn.error)status='failed'
      else if(turn.pending)status=data.pending==='ready'?'idle':'busy'
      else if(turn.live&&!turn.details)status=turn===turns[i]?'busy':'idle'
      states[turn.role]=status
    }
    for(const [role,card] of Object.entries(cards)){
      const status=states[role]||'idle'
      const label={idle:'รอคิว',busy:'กำลังคิด',done:'ตอบแล้ว',failed:'ผิดพลาด'}[status]
      card.dataset.state=status
      card.setAttribute('aria-pressed',String(role===turns[i].role))
      card.setAttribute('aria-label',roles[role]+' · '+duties[role]+' · '+label)
      card.querySelector('.speaking').textContent=status==='done'?'กำลังดู':label
    }
  }
  function paint(){
    root.dataset.at=i
    const t=turns[i]
    paintCards()
    steps.forEach((b,j)=>{b.className=j<i?'past':'';b.setAttribute('aria-current',j===i?'step':'false')})
    $('.who .symbol').innerHTML=icon(t.role)
    $('.who b').textContent=roles[t.role]
    $('.who small').textContent=t.title
    $('.detail p').textContent=t.claim
    $('.body').scrollTop=0
    $('.extra').replaceChildren()
    if(data.group){
      $('.hint').textContent=data.pending?'เมื่อแต่ละคนตอบแล้ว กดไอคอนเพื่อดูข้อความได้':'บันทึกการประชุมจริง · เลือกผู้พูดเพื่อย้อนดู'
    }
    $('.source').textContent=t.pending?(data.pending==='ready'?'Microsoft Agent Framework':'กำลังรอ Qwen4 บนเครื่อง…'):t.model?(data.group?'Qwen4 · ผ่านการตรวจ · ':'Qwen4 · ผ่านการตรวจ 3 ชั้น · ')+t.seconds+' วินาที':t.live?'Qwen4 บนเครื่อง':'บทจำลอง'
    if(t.error){
      stop()
      $('.detail p').textContent=t.error
      const retry=document.createElement('button')
      retry.textContent='ลองเรียก Qwen4 อีกครั้ง'
      retry.onclick=ask
      $('.extra').append(retry)
      if(t.attempts.length){
        const error=document.createElement('pre')
        error.textContent=JSON.stringify(t.attempts,null,2)
        $('.extra').append(error)
      }
    }
    const refs=$('.refs'), list=$('.refs div')
    refs.open=false
    refs.hidden=!t.refs||t.error||t.live&&!t.details
    list.replaceChildren()
    if(t.refs){
      list.textContent=t.refs.note
      for(const item of t.refs.links){
        const line=document.createElement('div'), link=document.createElement('a')
        link.textContent=item.source
        link.href=item.url
        link.target='_blank'
        link.rel='noopener noreferrer'
        line.append(link,' · '+item.label+' '+item.value)
        list.append(line)
      }
    }
    views(t)
    $('dl').replaceChildren()
    for(const [label,value] of t.notes){
      const dt=document.createElement('dt'), dd=document.createElement('dd')
      dt.textContent=label;dd.textContent=value
      $('dl').append(dt,dd)
    }
    $('.upnext').textContent=i===n-1?'จบการประชุม Q2  ·  พร้อมทบทวนคำคาด':'ผู้พูดถัดไป  →  '+roles[turns[i+1].role]
    if(t.failed||t.error)$('.source').textContent='เกิดข้อผิดพลาด'
    if(data.pending){
      $('.upnext').textContent=data.pending==='ready'?'รอยืนยันโจทย์กับ IC Chair ก่อนส่งงานให้ทีม':'กำลังประชุม · ตอบแล้ว '+(n-1)+' ครั้ง'
      if(data.pending==='failed')$('.upnext').textContent='หยุดการประมวลผล · ตอบแล้ว '+(n-1)+' ครั้ง'
      $('.play').disabled=true
      $('.controls').style.display='none'
    }
    $('.prev').disabled=i===0
    $('.next').disabled=i===n-1
    $('.play').innerHTML=timer?icon('pause')+'หยุดชั่วคราว':i===n-1?icon('reset')+'เริ่มใหม่':icon('play')+'เล่นอัตโนมัติ'
    $('output').textContent=String(i+1).padStart(2,'0')+' / '+n
    $('.body').classList.toggle('research',Boolean(t.details))
    if(t.live && !t.details && !t.error){
      if(!root.dataset.pending)ask()
      else {
        root.querySelectorAll('button').forEach(b=>b.disabled=true)
        $('.source').textContent="Qwen4 · กำลังอ่านงบและตรวจคำตอบ…"
      }
    } else if(timer)start()
  }
  $('.prev').onclick=()=>go(i-1)
  $('.next').onclick=()=>go(i+1)
  $('.play').onclick=()=>{
    if(timer){stop()} else {
      if(i===n-1)i=0
      start()
    }
    paint()
  }
  if(fresh && data.focus.auto && turns[i].details)start()
  paint()
  return stop
}

export default function mount({parentElement,data:d}) {
  const root=parentElement.querySelector('.guide')
  const $=s=>root.querySelector(s)
  const num=(label,value)=>`<div class="tile"><small>${label}</small><b>${value}</b></div>`
  const strip=(label,pct,detail)=>`<div class="bar"><div>${label}<b>${detail}</b></div><div class="rail"><div style="width:${pct}%"></div></div></div>`
  const chain=(...items)=>`<div class="chain">${items.join('<span aria-hidden="true">→</span>')}</div>`
  const chip=`<svg width="96" height="96" viewBox="0 0 100 100" aria-label="ชิป H20" role="img">
    <rect x="11" y="11" width="78" height="78" rx="13" fill="#174e5a"/>
    ${[0,90,180,270].map(r=>`<path transform="rotate(${r} 50 50)" stroke="#58ddc3" stroke-width="4" d="M24 3v14m13-14v14M50 3v14M63 3v14M76 3v14"/>`).join('')}
    <rect x="22" y="22" width="56" height="56" rx="7" stroke="#73e9c1" fill="#0c253e"/>
    <text x="50" y="56" text-anchor="middle" font-size="20" font-weight="bold" fill="white">H20</text></svg>`
  const pages=[
    ['H20','ชิปและการกลับสำรอง','h2o เอชยี่สิบ ชิป inventory reserve release สำรอง',
    'ทำไมชื่อชิปถึงไปอยู่ในกำไร?',
    'H20 อ่านว่า เอชยี่สิบ ตัวท้ายคือเลขศูนย์ เป็นชิปประมวลผล AI ของ NVIDIA ก่อนหน้านี้บริษัทเคยบันทึกค่าใช้จ่ายเผื่อว่าสินค้าคงเหลือจะขายได้ไม่เต็มมูลค่า',
    chain(chip,num('ขายชิปนอกจีน','ขายได้บางส่วน'),num('ลดค่าใช้จ่ายที่เคยตั้งไว้',d.release+' ล้านดอลลาร์')),
    'การกลับสำรองช่วยลดต้นทุนขายในงวดนี้ กำไรจึงสูงขึ้น ตัวเลขที่กลับสำรองไม่ใช่ยอดขายใหม่หรือเงินสดที่ได้รับเพิ่มเท่ากัน',
    'ถ้าตัดผลรายการนี้ กำไรต่อหุ้นยังสูงกว่าคาดไหม?'],
    ['EPS','กำไรต่อหุ้น','esp earnings per share diluted กำไรต่อหุ้น อีพีเอส',
    'หนึ่งหุ้นมีส่วนในกำไรเท่าไร?',
    'EPS ย่อมาจาก Earnings per Share ลองนึกว่าบริษัทมีกำไรสำหรับผู้ถือหุ้นสามัญ 12 บาท และมีหุ้น 4 หุ้นตลอดงวด',
    `<div class="equation">12 บาท &nbsp; ÷ &nbsp; 4 หุ้น &nbsp; = &nbsp; 3 บาทต่อหุ้น</div><div class="shares">${[1,2,3,4].map(i=>num('หุ้นที่ '+i,'฿3')).join('')}</div>`,
    'ตัวอย่างนี้สมมติให้เห็นวิธีหาร กำไรต่อหุ้นเป็นตัวเลขทางบัญชี ส่วนเงินปันผลขึ้นกับการตัดสินใจจ่ายของบริษัท งบ NVIDIA ใช้ Diluted EPS ซึ่งคำนึงถึงหุ้นที่อาจเพิ่มจากสิทธิแปลงสภาพที่ทำให้กำไรต่อหุ้นลดลงด้วย',
    'เวลาเห็น EPS ให้เช็กว่าคิดจากกำไรตามมาตรฐานหรือกำไรที่ปรับแล้ว'],
    ['GAAP / non-GAAP','ฐานกำไร','non-gap non gap nongap esp non-gap eps non-gaap adjusted กำไรปรับปรุง มาตรฐาน',
    'ทำไมงบเดียวมี EPS หลายค่า?',
    'GAAP คือหลักบัญชีที่ใช้จัดทำงบการเงินของสหรัฐฯ ส่วน non-GAAP คือตัวเลขที่บริษัทปรับบางรายการออกเพื่ออธิบายผลดำเนินงานอีกมุม เช่น กำไรจากเงินลงทุน วิธีปรับอาจต่างกันในแต่ละบริษัท',
    chain(num('GAAP EPS','$'+d.gaap),num('non-GAAP EPS','$'+d.reported.eps),num('ตัดผล H20 และภาษีด้วย','$'+d.adjusted.eps)),
    'อ่านจากซ้ายไปขวาตามวิธีปรับ ตัวเลข non-GAAP ในงวดนี้ยังรวมผลการกลับสำรอง H20 ส่วนตัวเลขสุดท้ายบริษัทแยกให้ดูเพิ่มเติม ทั้งสามค่าเป็นดอลลาร์ต่อหุ้น',
    'ก่อนเทียบกับประมาณการ ให้เช็กว่าทั้งสองฝั่งปรับรายการเหมือนกันหรือไม่'],
    ['EPS Surprise','สูงกว่าคาด','beat estimate surprise consensus คาด เปอร์เซ็นต์ ส่วนต่าง',
    'ตัดผล H20 แล้ว ยังชนะประมาณการไหม?',
    'Estimate คือค่าที่นักวิเคราะห์คาดไว้ก่อนประกาศงบ ส่วน Surprise คือส่วนต่างระหว่างผลจริงกับค่าคาด ลองเปลี่ยนตัวเลขฝั่งผลจริงโดยใช้ประมาณการเดิม',
    '<div class="options"><button>รวมผล H20</button><button>ตัดผล H20</button></div><div class="result" aria-live="polite"></div>',
    'เปอร์เซ็นต์ที่สูงกว่าคาดคำนวณจากส่วนต่างหารด้วยค่าคาด แล้วคูณ 100 แต่ละช่องสีเขียวแทน 1 เซนต์ต่อหุ้นที่สูงกว่าคาด',
    'การเทียบกับฐานเดิมช่วยแยกผล H20 แต่ยังยืนยันไม่ได้ว่าผู้ทำประมาณการปรับรายการพิเศษแบบเดียวกัน'],
    ['Data Center / YoY','รายได้และการเติบโต','data center yoy revenue ศูนย์ข้อมูล ยอดขาย รายได้ เติบโต',
    'รายได้มาจากธุรกิจไหนมากที่สุด?',
    'Data Center คือกลุ่มรายได้จากสินค้าและระบบสำหรับศูนย์ข้อมูล เช่น ชิปประมวลผลและระบบเครือข่าย ส่วน YoY หรือ Year over Year คือการเทียบกับช่วงเดียวกันของปีก่อน',
    strip('รายได้รวม',100,d.revenue+' ล้านดอลลาร์')+strip('Data Center',d.share,'≈ '+d.dc+' ล้านดอลลาร์'),
    `Data Center คิดเป็นประมาณ ${d.share}% ของรายได้งวดนี้ ส่วนที่บอกว่าโต ${d.growth}% YoY คือเอารายได้กลุ่มนี้เทียบกับ Q2 ปีก่อน สองเปอร์เซ็นต์นี้ใช้คนละฐาน`,
    'ถ้าลูกค้าศูนย์ข้อมูลลดการลงทุน รายได้ส่วนไหนจะได้รับผลมากที่สุด?'],
    ['Gross Margin','อัตรากำไรขั้นต้น','margin ต้นทุน จุดเปอร์เซ็นต์ กำไรขั้นต้น',
    'ขายได้ 100 ดอลลาร์ เหลือเท่าไรหลังหักต้นทุนขาย?',
    'นำรายได้ลบต้นทุนขาย แล้วหารด้วยรายได้ คูณ 100 จะได้อัตรากำไรขั้นต้น ยังต้องหักค่าใช้จ่ายอื่นอีกก่อนจะได้กำไรสุทธิ',
    strip('non-GAAP รวม H20',d.margin,d.margin+'%')+strip('ตัดผล H20',d.margin_ex,d.margin_ex+'%'),
    `ต่อยอดขาย 100 ดอลลาร์ บริษัทเหลือกำไรขั้นต้นแบบปรับแล้ว ${d.margin} ดอลลาร์ เมื่อตัดผล H20 อัตรากำไรลดลง ${(d.margin-d.margin_ex).toFixed(1)} จุดเปอร์เซ็นต์`,
    'เวลาลบเปอร์เซ็นต์สองค่าโดยตรง ให้อ่านผลต่างว่า “จุดเปอร์เซ็นต์”'],
    ['Cash Flow','เงินสดเทียบกำไร','cash flow operating cfo ocf fcf free net income เงินสด กำไรสุทธิ',
    'ขายของได้แล้ว ได้เงินสดเลยไหม?',
    'บริษัทขายสินค้าแบบให้เครดิตได้ จึงอาจรับรู้รายได้ก่อนเก็บเงิน กำไรสุทธิรวมรายได้และค่าใช้จ่ายตามเกณฑ์บัญชี ส่วนกระแสเงินสดจากการดำเนินงานดูเงินสดสุทธิจากธุรกิจหลัก',
    strip('กำไรสุทธิ GAAP',100,d.profit+' ล้านดอลลาร์')+strip('เงินสดจากการดำเนินงาน',d.ratio,d.cash+' ล้านดอลลาร์'),
    `ไตรมาสนี้เงินสดจากการดำเนินงานคิดเป็น ${d.ratio}% ของกำไรสุทธิ GAAP ส่วน Free Cash Flow คือเงินสดที่เหลือหลังหักรายจ่ายลงทุนตามนิยามบริษัท งวดนี้เหลือ ${d.fcf} ล้านดอลลาร์`,
    'ควรดูการเปลี่ยนแปลงลูกหนี้ สินค้าคงเหลือ และเจ้าหนี้เพิ่มก่อนสรุปคุณภาพกำไร'],
    ['Q2 / FY2026','ไตรมาสและปีบัญชี','quarter fiscal year q2 q3 forecast reflection คำคาด ไตรมาส ปีบัญชี',
    'ทำไมงบปี 2026 ถึงออกในปี 2025?',
    'FY คือปีบัญชี บริษัทแต่ละแห่งกำหนดวันสิ้นปีบัญชีต่างกันได้ Q2 คือไตรมาสที่สองของปีบัญชีนั้น',
    chain(num('ปิดงวด Q2','27 ก.ค. 2025'),num('เผยแพร่งบ','27 ส.ค. 2025'),num('รอผลจริง','Q3')),
    'ในห้องประชุม ทีมใช้ข้อมูลถึงวันที่เผยแพร่งบ Q2 ถ้ามีการบันทึก Forecast หรือคำคาด จึงค่อยใช้ Reflection เพื่อทบทวนสมมติฐานเมื่อมีผลจริงของ Q3',
    'ลองเช็กว่าสิ่งที่ทีมพูดเป็นผลที่เกิดขึ้นแล้ว หรือเป็นการคาดการณ์รอบถัดไป']
  ]
  root.innerHTML=`<header><small>THE INVESTMENT CHAMBER　 /　 NVIDIA Q2 FY2026</small><h2>ศัพท์ลงทุนฉบับภาพ</h2>
    <input type="search" aria-label="ค้นหาศัพท์" placeholder="ค้นหา เช่น H20, EPS, non-GAAP หรือเงินสด"></header>
    <div class="layout"><nav aria-label="เลือกศัพท์"></nav><article></article></div>`
  const normalize=s=>s.toLowerCase().replace(/[\s\-\/]/g,'')
  const search=$('input')
  function draw(i){
    root.dataset.selected=i
    const [term,, ,title,body,visual,detail,tip]=pages[i]
    for(const b of $('nav').children)b.setAttribute('aria-pressed',String(+b.dataset.id===i))
    $('article').innerHTML=`<small>${String(i+1).padStart(2,'0')}　/　${term}</small><h3>${title}</h3><p>${body}</p>
       <div class="visual">${visual}</div><p>${detail}</p><aside><b>ฟังในห้องประชุม</b>　${tip}</aside>`+
       (i<pages.length-1?`<button class="next">ถัดไป　${pages[i+1][0]} →</button>`:'')
    if($('.next'))$('.next').onclick=()=>{search.value='';root.dataset.query='';list(i+1)}
    if($('.options')){
      const buttons=[...$('.options').children]
      const compare=j=>{
        buttons.forEach((b,k)=>b.setAttribute('aria-pressed',String(j===k)))
        const v=j?d.adjusted:d.reported
        $('.result').innerHTML=`<div class="equation">$${v.eps} − $${d.base} = +${v.cents} เซนต์</div><div class="cents" aria-hidden="true">${Array.from({length:d.reported.cents},(_,k)=>k<v.cents?'<i></i>':'<i class="off"></i>').join('')}</div>สูงกว่าคาด <b>+${v.pct}%</b>`
      }
      buttons.forEach((b,j)=>b.onclick=()=>compare(j))
      compare(0)
    }
  }
  function list(selected){
    const q=normalize(search.value)
    const ids=pages.flatMap((p,i)=>normalize(p.slice(0,3).join(' ')).includes(q)?[i]:[])
    $('nav').innerHTML=ids.map(i=>`<button data-id="${i}"><b>${pages[i][0]}</b><span>${pages[i][1]}</span></button>`).join('')
    for(const b of $('nav').children)b.onclick=()=>draw(+b.dataset.id)
    if(ids.length)draw(ids.includes(selected)?selected:ids[0])
    else $('article').innerHTML='<p>ยังไม่มีคำนี้ ลองค้นหาด้วยคำสั้น ๆ หรือล้างช่องค้นหาเพื่อดูทุกคำ</p>'
  }
  search.value=root.dataset.query||''
  search.oninput=()=>{root.dataset.query=search.value;list()}
  list(Number(root.dataset.selected||0))
}

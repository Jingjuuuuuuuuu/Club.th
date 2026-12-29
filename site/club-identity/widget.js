window.ClubIdentity = (() => {
  const {clubs,links}=window.ClubRegistry;
  const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const url=s=>/^https:\/\//i.test(s||'')?esc(s):'';
  const norm=s=>String(s||'').trim().normalize('NFC').toLowerCase();
  const find=name=>{
    const rows=clubs.filter(c=>[c.name,...(c.aliases||[])].some(n=>norm(n)===norm(name)));
    return rows.length===1?rows[0]:null;
  };
  const valid=l=>l.verified===true && url(l.evidence) && ['organizer','co_organizer','host'].includes(l.role) && l.eventId && l.clubId;
  const matched=(c,e)=>c&&links.some(l=>valid(l)&&l.clubId===c.id&&l.eventId===e.id);
  const owners=e=>clubs.filter(c=>matched(c,e));
  function badge(name){
    const c=find(name);
    const initials=String(name||'?').trim().split(/\s+/).slice(0,2).map(w=>Array.from(w)[0]).join('').toUpperCase();
    const image=c?.approved===true&&url(c.source)&&/^[a-z0-9_-]+\.(png|jpe?g|webp)$/i.test(c.file)
      ? '<img loading="lazy" decoding="async" alt="" src="./club-identity/'+esc(c.file)+'">':'';
    return '<span class="ci-mark" aria-hidden="true">'+esc(initials)+image+'</span>';
  }
  document.addEventListener('error',e=>{
    if(e.target?.matches?.('.ci-mark > img'))e.target.remove();
  },true);
  function hosts(e,en,clickable=false){
    return owners(e).map(c=>{
      const inside=badge(c.name)+esc((en?'Hosted by ':'จัดโดย ')+c.name);
      const exists=clickable&&all.some(item=>item.type===2&&find(item.title)?.id===c.id);
      return exists?'<button type="button" class="ci-line" data-club="'+esc(c.id)+'" onclick="openHost(this)">'+inside+' ↗</button>':'<span class="ci-line">'+inside+'</span>';
    }).join('');
  }
  function profile(name,events,en){
    const c=find(name),rows=events.filter(e=>matched(c,e));
    const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
    const t=(th,eng)=>en?eng:th;
    const sections=[[],[],[]];
    for(const e of rows){
      const end=e.end_date||e.date;
      sections[!end||e.gone?2:end<today?1:0].push(e);
    }
    const labels=[t('กำลังจัดและเร็ว ๆ นี้','Current & upcoming'),t('จบแล้ว','Past events'),t('เช็กกับผู้จัด','Check with host')];
    return '<div class="ci-list">'+(rows.length?sections.map((items,i)=>{
      if(!items.length)return '';
      items.sort((a,b)=>(i===1?-1:1)*String(a.date).localeCompare(String(b.date)));
      return '<strong>'+labels[i]+'</strong>'+items.map(e=>{
        const full=e.spots_left===0||/^(full|sold[_ -]?out)$/i.test(e.sale||e.registration_status||'');
        const label=esc([e.date,e.title,full?t('เต็ม','Sold out'):''].filter(Boolean).join(' · '));
        return url(e.url)?'<a target="_blank" rel="noopener noreferrer" href="'+url(e.url)+'">'+label+' ↗</a>':'<span>'+label+'</span>';
      }).join('');
    }).join(''):t('ยังไม่มีข้อมูลกิจกรรมที่ยืนยันว่าเป็นของคลับนี้','No verified listings for this club yet.'))+'</div>';
  }
  return {badge,hosts,profile,owners,esc,find};
})();

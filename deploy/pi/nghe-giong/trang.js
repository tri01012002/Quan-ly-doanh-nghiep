const D={"mau": [["Chào khách", "Dạ em chào anh chị, em là trợ lý AI của Nha khoa Quốc tế APEC. Hôm nay em giúp gì được cho mình ạ?"], ["Đặt lịch", "Dạ vâng ạ. Chiều thứ năm bên em còn lịch lúc hai giờ rưỡi và bốn giờ. Mình thấy giờ nào tiện hơn ạ?"], ["Báo giá", "Dạ, chi phí còn tùy tình trạng răng của mình, nên bác sĩ sẽ khám rồi báo giá cụ thể trước khi làm. Mình yên tâm nhé."], ["Khách đau răng", "Ôi, đau cả đêm chắc mình mệt lắm. Mình có bị sưng mặt hay sốt không ạ? Để em xếp lịch sớm nhất cho mình."], ["Từ khó", "Dạ, trồng răng Implant bên em có chụp phim CT trước. Ngày mười lăm tháng một, tám giờ sáng, mình ghé được không ạ?"]], "giong": [["hcm-diemmy", "Diễm My", "Nữ miền Nam"], ["hcm-thuydung", "Thùy Dung", "Nữ miền Nam"], ["hcm-phuongly", "Phương Ly", "Nữ miền Nam"], ["hcm-thuyduyen", "Thùy Duyên", "Nữ miền Nam"], ["hn-leyen", "Lê Yến", "Nữ miền Nam"], ["hue-maingoc", "Mai Ngọc", "Nữ miền Trung"], ["hn-quynhanh", "Quỳnh Anh", "Nữ miền Bắc"], ["hn-thaochi", "Thảo Chi", "Nữ miền Bắc"], ["hn-phuongtrang", "Phương Trang", "Nữ miền Bắc"], ["hn-thanhha", "Thanh Hà", "Nữ miền Bắc"], ["hn-thanhphuong", "Thanh Phương", "Nữ miền Bắc"], ["hcm-minhquan", "Minh Quân", "Nam miền Nam"], ["hue-baoquoc", "Bảo Quốc", "Nam miền Trung"], ["hn-namkhanh", "Nam Khánh", "Nam miền Bắc"], ["hn-tienquan", "Tiến Quân", "Nam miền Bắc"], ["hn-thanhtung", "Thanh Tùng", "Nam miền Bắc"]]};
const $=i=>document.getElementById(i),E=(t,p={},...c)=>{const e=Object.assign(document.createElement(t),p);e.append(...c);return e}
const kho={get:k=>{try{return localStorage.getItem(k)}catch{return null}},set:(k,v)=>{try{localStorage.setItem(k,v)}catch{}}}
const luu=new Set(JSON.parse(kho.get('nghe-giong')||'[]')),a=new Audio();let i=0,dang=null
const nut=t=>t.querySelector('.n')
function dung(){a.pause();if(dang){dang.classList.remove('on');nut(dang).textContent='Nghe';dang=null}}
a.onended=dung
function cau(n){dung();i=n;$('cau').textContent=D.mau[n][1];[...$('mau').children].forEach((b,k)=>b.ariaPressed=k===n)}
D.mau.forEach(([t],k)=>$('mau').append(E('button',{type:'button',textContent:t,onclick:()=>cau(k)})))
function nghe(t,ma){if(dang===t)return dung();dung();dang=t;t.classList.add('on');nut(t).textContent='Dừng';a.src=`tieng/${ma}-${i}.mp3`;a.play().catch(e=>{if(e.name!=='AbortError'&&dang===t){dung();$('chon').textContent='Không phát được, bạn thử bấm lại.'}})}
const chon=()=>D.giong.filter(g=>luu.has(g[0])).map(g=>`${g[1]} (${g[2]})`)
function ve(){const c=chon();$('chon').textContent=c.length?'Đã chọn: '+c.join(', '):'Chưa chọn giọng nào.'}
for(const vung of ['miền Trung','miền Nam','miền Bắc']){const o=E('div',{className:'g'});$('ds').append(E('h2',{textContent:'Giọng '+vung}),o)
 for(const [ma,ten,mo] of D.giong.filter(g=>g[2].endsWith(vung))){const s=E('button',{type:'button',className:'s',textContent:'★',ariaLabel:'Thích giọng '+ten,ariaPressed:luu.has(ma)}),n=E('button',{type:'button',className:'n',textContent:'Nghe',ariaLabel:'Nghe giọng '+ten}),t=E('div',{className:'t'},E('div',{},E('b',{textContent:ten}),E('small',{textContent:mo.startsWith('Nữ')?'Giọng nữ':'Giọng nam'})),s,n)
  n.onclick=()=>nghe(t,ma);s.onclick=()=>{luu.has(ma)?luu.delete(ma):luu.add(ma);s.ariaPressed=luu.has(ma);kho.set('nghe-giong',JSON.stringify([...luu]));ve()};o.append(t)}}
$('ten').value=kho.get('nghe-giong-ten')||'';$('ten').onchange=()=>kho.set('nghe-giong-ten',$('ten').value.trim())
$('chep').onclick=async()=>{const c=chon();if(!c.length){$('chon').textContent='Bạn bấm ngôi sao ở giọng mình thích trước nhé.';return}
 const v=`${$('ten').value.trim()||'Tôi'} chọn giọng: ${c.join(', ')}`;try{await navigator.clipboard.writeText(v);$('chep').textContent='Đã chép';setTimeout(()=>$('chep').textContent='Chép kết quả',2000)}catch{prompt('Chép dòng này:',v)}}
cau(0);ve()

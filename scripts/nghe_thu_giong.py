"""Trang nghe thử giọng đọc tiếng Việt cho trợ lý của app APEC. Chỉ mở được trên máy đang chạy:

    .venv/Scripts/python.exe scripts/nghe_thu_giong.py        rồi mở http://127.0.0.1:8098

Khóa đọc từ deploy/app-apec/giong-noi/.env (không lên GitHub): VIETTEL_TOKEN=..., FPT_KEY=...
Chỉ gửi đi câu mẫu hoặc câu gõ trên trang. Mỗi câu với mỗi giọng chỉ gọi dịch vụ một lần, lần sau phát lại từ bộ nhớ.
"""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

ENV = Path(__file__).resolve().parent.parent / "deploy/app-apec/giong-noi/.env"
MAU = """# Dán khóa vào sau dấu bằng, lưu lại, rồi tải lại trang nghe thử. Không gửi tệp này cho ai.
# Viettel AI: đăng nhập viettelai.vn, lấy ở https://viettelai.vn/dashboard/token
VIETTEL_TOKEN=
# FPT.AI: đăng nhập https://console.fpt.ai, lấy api key của Text to Speech
FPT_KEY=
"""
DAI_NHAT = 300  # ký tự mỗi lần thử
GIONG = [  # hãng, mã, tên, vùng
    ("viettel", "hcm-diemmy", "Diễm My", "Nữ miền Nam"), ("viettel", "hcm-thuydung", "Thùy Dung", "Nữ miền Nam"),
    ("viettel", "hcm-phuongly", "Phương Ly", "Nữ miền Nam"), ("viettel", "hcm-thuyduyen", "Thùy Duyên", "Nữ miền Nam"),
    ("viettel", "hn-leyen", "Lê Yến", "Nữ miền Nam"), ("viettel", "hue-maingoc", "Mai Ngọc", "Nữ miền Trung"),
    ("viettel", "hn-quynhanh", "Quỳnh Anh", "Nữ miền Bắc"), ("viettel", "hn-thaochi", "Thảo Chi", "Nữ miền Bắc"),
    ("viettel", "hn-phuongtrang", "Phương Trang", "Nữ miền Bắc"), ("viettel", "hn-thanhha", "Thanh Hà", "Nữ miền Bắc"),
    ("viettel", "hn-thanhphuong", "Thanh Phương", "Nữ miền Bắc"), ("viettel", "hcm-minhquan", "Minh Quân", "Nam miền Nam"),
    ("viettel", "hue-baoquoc", "Bảo Quốc", "Nam miền Trung"), ("viettel", "hn-namkhanh", "Nam Khánh", "Nam miền Bắc"),
    ("viettel", "hn-tienquan", "Tiến Quân", "Nam miền Bắc"), ("viettel", "hn-thanhtung", "Thanh Tùng", "Nam miền Bắc"),
    ("fpt", "lannhi", "Lan Nhi", "Nữ miền Nam"), ("fpt", "linhsan", "Linh San", "Nữ miền Nam"),
    ("fpt", "myan", "Mỹ An", "Nữ miền Trung"), ("fpt", "banmai", "Ban Mai", "Nữ miền Bắc"),
    ("fpt", "thuminh", "Thu Minh", "Nữ miền Bắc"), ("fpt", "giahuy", "Gia Huy", "Nam miền Trung"),
    ("fpt", "leminh", "Lê Minh", "Nam miền Bắc"),
]
CO = {(h, m) for h, m, _, _ in GIONG}
NHO: dict[tuple, tuple[bytes, float]] = {}
KHOA_NHO = threading.Lock()


class Loi(Exception):
    pass


def khoa() -> dict[str, str]:
    dong = ENV.read_text("utf-8-sig").splitlines() if ENV.is_file() else []
    cap = (d.split("=", 1) for d in dong if "=" in d and not d.lstrip().startswith("#"))
    gt = {k.strip(): v.strip().strip("\"'") for k, v in cap}
    return {"viettel": gt.get("VIETTEL_TOKEN", ""), "fpt": gt.get("FPT_KEY", "")}


def la_tieng(du_lieu: bytes) -> bool:
    return du_lieu[:3] == b"ID3" or du_lieu[:4] == b"RIFF" or (len(du_lieu) > 2 and du_lieu[0] == 0xFF and du_lieu[1] & 0xE0 == 0xE0)


def viettel(c: httpx.Client, k: str, giong: str, cau: str) -> bytes:
    r = c.post("https://viettelai.vn/tts/speech_synthesis", json={"text": cau, "voice": giong, "speed": 1, "tts_return_option": 3, "token": k, "without_filter": False})
    if la_tieng(r.content):
        return r.content
    try:
        ly_do = str(r.json().get("vi_message") or "")
    except (ValueError, AttributeError):
        ly_do = ""
    raise Loi(f"Viettel báo lỗi {r.status_code}: {ly_do or 'không trả về âm thanh'}")


def fpt(c: httpx.Client, k: str, giong: str, cau: str) -> bytes:
    r = c.post("https://api.fpt.ai/hmi/tts/v5", content=cau.encode(), headers={"api_key": k, "voice": giong, "format": "mp3"})
    try:
        tl = r.json()
    except ValueError:
        tl = {}
    lk = str(tl.get("async") or "")
    if r.status_code != 200 or tl.get("error") or not lk.startswith("https://"):
        raise Loi(f"FPT báo lỗi {r.status_code}: {tl.get('message') or 'không trả về âm thanh'}")
    het = time.monotonic() + 60
    while time.monotonic() < het:  # tệp chưa có ngay, phải hỏi lại tới khi xong
        t = c.get(lk)
        if t.status_code == 200 and la_tieng(t.content):
            return t.content
        time.sleep(0.4)
    raise Loi("FPT chưa làm xong sau 60 giây, thử lại sau.")


def doc(hang: str, giong: str, cau: str) -> tuple[bytes, float]:
    cau = " ".join(cau.split())
    if (hang, giong) not in CO or not 3 <= len(cau) <= DAI_NHAT:
        raise Loi(f"Câu phải dài từ 3 đến {DAI_NHAT} ký tự.")
    if (hang, giong, cau) in NHO:
        return NHO[hang, giong, cau]
    k = khoa()[hang]
    if not k:
        raise Loi("Chưa có khóa của dịch vụ này.")
    dau = time.monotonic()
    try:
        with httpx.Client(timeout=30) as c:
            tieng = {"viettel": viettel, "fpt": fpt}[hang](c, k, giong, cau)
    except httpx.HTTPError as e:
        raise Loi(f"Không gọi được dịch vụ ({type(e).__name__}).") from None
    with KHOA_NHO:
        NHO[hang, giong, cau] = (tieng, time.monotonic() - dau)
    return NHO[hang, giong, cau]


class Trang(BaseHTTPRequestHandler):
    def gui(self, ma: int, loai: str, than: bytes, **them: str) -> None:
        self.send_response(ma)
        for a, b in {"Content-Type": loai, "Content-Length": str(len(than)), "Cache-Control": "no-store", **them}.items():
            self.send_header(a, b)
        self.end_headers()
        self.wfile.write(than)

    def noi_bo(self) -> bool:
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def do_GET(self) -> None:
        if not self.noi_bo() or self.path != "/":
            return self.gui(404, "text/plain", b"")
        co = {h: bool(v) for h, v in khoa().items()}
        dl = json.dumps({"giong": GIONG, "co": co, "tep": str(ENV), "max": DAI_NHAT}, ensure_ascii=False).replace("<", "\\u003c")
        self.gui(200, "text/html; charset=utf-8", HTML.replace("__DL__", dl).encode())

    def do_POST(self) -> None:
        # Chỉ nhận JSON từ chính trang này: trang web khác mở trong trình duyệt không dùng ké được khóa
        if not self.noi_bo() or self.path != "/doc" or self.headers.get("Content-Type") != "application/json":
            return self.gui(404, "text/plain", b"")
        try:
            v = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 5000)))
            tieng, giay = doc(str(v["hang"]), str(v["giong"]), str(v["cau"]))
        except Loi as e:
            return self.gui(502, "text/plain; charset=utf-8", str(e).encode())
        except (ValueError, KeyError, TypeError):
            return self.gui(400, "text/plain; charset=utf-8", "Yêu cầu không đúng.".encode())
        self.gui(200, "audio/wav" if tieng[:4] == b"RIFF" else "audio/mpeg", tieng, **{"X-Giay": f"{giay:.1f}"})

    def log_message(self, *a: object) -> None:
        pass


HTML = r"""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nghe thử giọng trợ lý APEC</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f8fd;color:#0b1f3a;font:16px/1.5 system-ui,"Segoe UI",sans-serif}main{max-width:980px;margin:auto;padding:28px 18px 60px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:26px 0 10px}p{margin:0 0 12px;color:#45587a}.o{background:#fff;border:1px solid #d5e3f2;border-radius:12px;padding:16px}
textarea{width:100%;min-height:84px;font:inherit;padding:12px;border:1px solid #b9cde4;border-radius:10px;resize:vertical;color:inherit}
button{font:inherit;cursor:pointer;border:1px solid #b9cde4;background:#fff;color:#0b1f3a;border-radius:99px;padding:7px 14px}button:hover{border-color:#1463c4}button:disabled{opacity:.5;cursor:default}
:focus-visible{outline:3px solid #7db4f2;outline-offset:2px}.m{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 10px}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(285px,1fr));gap:10px}
.t{display:flex;align-items:center;gap:12px;background:#fff;border:1px solid #d5e3f2;border-radius:12px;padding:11px 13px}.t.on{border-color:#1463c4;box-shadow:0 0 0 1px #1463c4}
.t>div{flex:1;min-width:0}.t small{display:block;color:#5a6d8c;overflow-wrap:anywhere}.t small.x{color:#b3261e}.n{background:#1463c4;color:#fff;border-color:#1463c4;min-width:78px}.s{padding:5px 11px;font-size:20px;line-height:1.2}.s[aria-pressed=true]{color:#c98a00;border-color:#e2b23c;background:#fff8e4}
code{overflow-wrap:anywhere;background:#e8f1fb;border-radius:5px;padding:1px 5px}#chon{font-weight:600;color:#0b1f3a}
</style><main><h1>Nghe thử giọng trợ lý APEC</h1><p>Bấm Nghe ở từng giọng, cùng một câu. Thích giọng nào thì bấm ngôi sao.</p>
<div id="thieu"></div><h2>Câu để đọc</h2><div class="m" id="mau"></div><textarea id="cau" aria-label="Câu để đọc"></textarea><p id="dem"></p><p id="chon" aria-live="polite"></p><div id="ds"></div></main>
<script>
const D=__DL__,$=i=>document.getElementById(i),E=(t,p={},...c)=>{const e=Object.assign(document.createElement(t),p);e.append(...c);return e}
const MAU={'Chào khách':'Dạ em chào anh chị, em là trợ lý AI của Nha khoa Quốc tế APEC. Hôm nay em giúp gì được cho mình ạ?','Đặt lịch':'Dạ vâng ạ. Chiều thứ năm bên em còn lịch lúc hai giờ rưỡi và bốn giờ. Mình thấy giờ nào tiện hơn ạ?','Báo giá':'Dạ, chi phí còn tùy tình trạng răng của mình, nên bác sĩ sẽ khám rồi báo giá cụ thể trước khi làm. Mình yên tâm nhé.','Khách đau răng':'Ôi, đau cả đêm chắc mình mệt lắm. Mình có bị sưng mặt hay sốt không ạ? Để em xếp lịch sớm nhất cho mình.','Từ khó':'Dạ, trồng răng Implant bên em có chụp phim CT trước. Ngày mười lăm tháng một, tám giờ sáng, mình ghé được không ạ?'}
const TEN={may:'Giọng có sẵn của máy này (app đang dùng kiểu này)',viettel:'Viettel AI',fpt:'FPT.AI'},cau=$('cau'),luu=new Set(JSON.parse(localStorage.getItem('giong')||'[]'));let a=null,luot=0,dang=null
for(const k in MAU)$('mau').append(E('button',{type:'button',textContent:k,onclick(){cau.value=MAU[k];dem()}}))
const dem=()=>{$('dem').textContent=`${cau.value.trim().length}/${D.max} ký tự`};cau.maxLength=D.max;cau.oninput=dem;cau.value=MAU['Chào khách'];dem()
const thieu=Object.keys(D.co).filter(h=>!D.co[h]);if(thieu.length)$('thieu').append(E('div',{className:'o'},E('b',{textContent:'Chưa có khóa: '+thieu.map(h=>TEN[h]).join(', ')}),E('p',{},'Dán khóa vào tệp ',E('code',{textContent:D.tep}),', lưu lại rồi tải lại trang này.')))
function dung(){luot++;a?.pause();a=null;speechSynthesis?.cancel();if(dang){dang.classList.remove('on');dang.querySelector('.n').textContent='Nghe';dang=null}}
async function nghe(t,h,m,tt){if(dang===t)return dung();dung();const l=luot,text=cau.value.trim();if(text.length<3)return cau.focus();dang=t;t.classList.add('on');t.querySelector('.n').textContent='Dừng';tt.className='';tt.textContent='Đang tạo giọng...'
 const hong=x=>{if(l===luot)dung();tt.className='x';tt.textContent=x}
 if(h==='may'){const v=speechSynthesis.getVoices().find(v=>v.lang.toLowerCase().startsWith('vi'));if(!v)return hong('Máy này không có giọng tiếng Việt.');const u=new SpeechSynthesisUtterance(text);u.voice=v;u.lang='vi-VN';tt.textContent=v.name;u.onend=()=>l===luot&&dung();return speechSynthesis.speak(u)}
 try{const r=await fetch('/doc',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({hang:h,giong:m,cau:text})});if(!r.ok)return hong(await r.text());const b=await r.blob();tt.textContent=`Chờ ${r.headers.get('X-Giay').replace('.',',')} giây mới có tiếng`;if(l!==luot)return;a=new Audio(URL.createObjectURL(b));a.onended=()=>l===luot&&dung();await a.play()}catch(e){if(l===luot)hong('Không phát được, thử lại.')}}
function chon(){const c=[['may','may','Giọng máy'],...D.giong].filter(g=>luu.has(g[0]+'/'+g[1]));$('chon').textContent=c.length?'Đã chọn: '+c.map(g=>`${g[2]} (${g[0]==='may'?'máy':TEN[g[0]]})`).join(', '):''}
for(const h of ['may','viettel','fpt']){const o=E('div',{className:'g'});$('ds').append(E('h2',{textContent:TEN[h]}),o)
 for(const [,m,ten,vung] of h==='may'?[['may','may','Giọng máy','']]:D.giong.filter(g=>g[0]===h)){const id=h+'/'+m,tt=E('small'),n=E('button',{type:'button',className:'n',textContent:'Nghe',ariaLabel:'Nghe '+ten,disabled:h!=='may'&&!D.co[h]}),s=E('button',{type:'button',className:'s',textContent:'★',ariaLabel:'Thích '+ten,ariaPressed:luu.has(id)}),t=E('div',{className:'t'},E('div',{},E('b',{textContent:ten}),E('small',{textContent:vung}),tt),s,n)
  n.onclick=()=>nghe(t,h,m,tt);s.onclick=()=>{luu.has(id)?luu.delete(id):luu.add(id);s.ariaPressed=luu.has(id);localStorage.setItem('giong',JSON.stringify([...luu]));chon()};o.append(t)}}
chon()
</script></html>"""


if __name__ == "__main__":
    if not ENV.is_file():
        ENV.parent.mkdir(parents=True, exist_ok=True)
        ENV.write_text(MAU, "utf-8")
    cong = int(sys.argv[1]) if len(sys.argv) > 1 else 8098
    print(f"http://127.0.0.1:{cong}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", cong), Trang).serve_forever()

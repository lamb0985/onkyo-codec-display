import base64, copy, hmac, json, logging, os, queue, re, socket, struct, threading, time, tempfile
from collections import deque
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

VERSION = "0.2.2"
WEB = Path(__file__).parent / "web"
CONFIG = Path(os.getenv("CONFIG_DIR", "/config"))
SELECTORS = {"10": ("BD ", "BD/DVD"), "01": ("CBL", "CBL/SAT"), "02": ("GAM", "GAME"), "11": ("STB", "STRM BOX"), "05": ("PC ", "PC"), "03": ("AUX", "AUX"), "12": ("TV ", "TV"), "23": ("CD ", "CD"), "22": ("PHO", "PHONO")}
def normalize(s):
    return re.sub(r"[^a-z0-9]+", "", s.lower().replace("+", "plus"))
GROUPS = {
    "Atmos": ["Atmos", "Dolby Atmos"], "Dolby Surr": ["Dolby Surround", "Dolby Audio - Surr", "DSur"],
    "TrueHD": ["TrueHD", "Dolby TrueHD", "Dolby Audio - TrueHD", "DTHD"],
    "Dolby D+": ["DD+", "Dolby Audio - DD+", "Dolby Digital Plus", "E-AC-3"],
    "Dolby D": ["DD", "Dolby Audio - DD", "Dolby Digital", "AC-3"],
    "DTS:X": ["DTS:X"], "Neural:X": ["Neural:X", "DTS Neural:X"],
    "DTS-HD MA": ["DTS-HD MA", "DTS-HD Master", "DTS-HD Master Audio", "DTS-HD MSTR"],
    "DTS-HD HR": ["DTS-HD HR", "DTS-HD High Resolution"], "DTSExpress": ["DTS Express"],
    "DTS 96/24": ["DTS 96/24"], "DTS-ES Dis": ["DTS-ES Discrete", "ES Discrete"],
    "DTS-ES Mtx": ["DTS-ES Matrix", "ES Matrix"], "DTS": ["DTS"],
    "IMAX DTS:X": ["IMAX DTS:X"], "IMAX DTS": ["IMAX DTS"], "IMAX NX": ["IMAX Neural:X"],
    "Stereo": ["Stereo"], "All Stereo": ["AllCh Stereo", "All Channel Stereo", "All Stereo"],
    "Direct": ["Direct"], "Pure Audio": ["Pure Audio"], "Mono": ["Mono"], "Mono Music": ["Mono Music", "Full Mono"],
    "MCH PCM": ["Multich", "Multichannel", "Multich PCM", "Multichannel PCM", "MCH PCM"],
    "PCM": ["PCM"], "DSD": ["DSD"], "AAC": ["AAC"],
    "THX Cinema": ["THX Cinema"], "THX Music": ["THX Music"], "THX Games": ["THX Games"],
    "THX SelCin": ["THX Sel Cin", "THX Sel Cinema", "THX Select Cinema"],
    "THX SelMus": ["THX Sel Mus", "THX Sel Music", "THX Select Music"],
    "THX SelGam": ["THX Sel Gam", "THX Sel Games", "THX Select Games"],
    "Orchestra": ["Orchestra"], "Unplugged": ["Unplugged"], "Studio Mix": ["Studio-Mix"],
    "TV Logic": ["TV Logic"], "Theater-D": ["Theater-Dimensional", "T-D"],
    "GameAction": ["Game-Action"], "Game Rock": ["Game-Rock"], "Game RPG": ["Game-RPG"], "GameSports": ["Game-Sports"]
}
for family, short in (("Dolby Surround", "DS"), ("DTS Neural:X", "NX")):
    for word, suffix in (("Cinema", "Cin"), ("Music", "Mus"), ("Games", "Gam")):
        GROUPS[f"{short}+THX {suffix}"] = [f"{family} THX {word}", f"{family} + THX {word}"]
DEFAULT_MODES = {a: label for label, aliases in GROUPS.items() for a in aliases}
DEFAULT_CODECS = {a: label for label, aliases in GROUPS.items() if label in ("Atmos","TrueHD","Dolby D+","Dolby D","DTS:X","DTS-HD MA","DTS-HD HR","DTSExpress","DTS 96/24","DTS-ES Dis","DTS-ES Mtx","DTS","IMAX DTS:X","IMAX DTS","MCH PCM","PCM","DSD","AAC") for a in aliases}
DEFAULT_CODECS.update({"Dolby Atmos/TrueHD":"Atmos","Dolby Atmos/DD+":"Atmos","Dolby Atmos/DDP":"Atmos","Dolby Atmos/MAT":"Atmos"})
def env_bool(key, default):
    return os.getenv(key, str(default)).lower() in ("true","1","yes","on")
def receiver_address():
    return os.getenv("ONKYO_IP", os.getenv("ONKYOIP", os.getenv("RECEIVER_IP", "")))

def receiver_port():
    return int(os.getenv("ONKYO_PORT", os.getenv("ONKYOPORT", "60128")))

def webui_port():
    port = int(os.getenv("WEBUI_PORT", os.getenv("WEB_PORT", "8080")))
    if not 1 <= port <= 65535:
        raise ValueError("WEBUI_PORT must be between 1 and 65535")
    return port

DEFAULT_SETTINGS = {"host": receiver_address(), "port": receiver_port(), "interval": float(os.getenv("POLL_INTERVAL","5")), "priority": os.getenv("DISPLAY_MODE","LISTENING_MODE").upper(), "restore_no_audio": env_bool("RESTORE_ON_NO_AUDIO",True), "menu_protection": env_bool("MENU_PROTECTION",True), "name_limit": int(os.getenv("NAME_LIMIT","10")), "display_width": 14, "paused": False}
DEFAULT_AUTH = {"REQUIRE_AUTH": env_bool("REQUIRE_AUTH", True), "AUTH_USER": os.getenv("AUTH_USER", "admin"), "AUTH_PSWD": os.getenv("AUTH_PSWD", "admin")}

def validate_auth(data,existing):
    if not isinstance(data,dict): raise ValueError("Expected authentication settings object")
    out={**existing,**{k:v for k,v in data.items() if k in DEFAULT_AUTH}}
    if type(out["REQUIRE_AUTH"])!=bool: raise ValueError("REQUIRE_AUTH must be a boolean")
    user=out["AUTH_USER"]; password=out["AUTH_PSWD"]
    if not isinstance(user,str) or not 1<=len(user)<=128 or ":" in user or any(ord(c)<32 or ord(c)==127 for c in user):
        raise ValueError("Invalid username; colons and control characters are not allowed")
    if not isinstance(password,str) or not 1<=len(password)<=1024 or any(ord(c)<32 or ord(c)==127 for c in password):
        raise ValueError("Password must contain 1–1024 characters without control characters")
    return out

def runtime_umask():
    return int(os.getenv("UMASK","002"),8)

class Store:
    def __init__(self, directory):
        self.directory = directory; directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.settings = self.load("config.json", DEFAULT_SETTINGS)
        self.auth = validate_auth(self.load("auth.json", DEFAULT_AUTH),DEFAULT_AUTH)
        self.save("auth.json",self.auth)
        self.inputs = self.load("inputs.json", {id: {"factory_name": factory, "original_name": None, "current_name": None, "last_applied_name": None, "enabled": True} for id, (_, factory) in SELECTORS.items()})
        self.mappings = self.load("mappings.json", {"listening_modes": DEFAULT_MODES, "audio_codecs": DEFAULT_CODECS})
        for k, v in DEFAULT_SETTINGS.items(): self.settings.setdefault(k,v)
        for name, data in (("config.json",self.settings),("inputs.json",self.inputs),("mappings.json",self.mappings)): self.save(name,data)
    def load(self, name, default):
        p = self.directory/name
        return json.loads(p.read_text()) if p.exists() else copy.deepcopy(default)
    def save(self,name,value):
        with self.lock:
            path = self.directory/name
            fd,tmp=tempfile.mkstemp(prefix="."+name+".",dir=self.directory)
            try:
                with os.fdopen(fd,"w") as file:
                    file.write(json.dumps(value,indent=2)+"\n")
                    file.flush()
                    os.fsync(file.fileno())
                mode=0o600 if name=="auth.json" else 0o666 & ~runtime_umask()
                os.chmod(tmp,mode)
                os.replace(tmp,path)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
    def snapshot(self):
        with self.lock: return copy.deepcopy({"settings":self.settings,"inputs":self.inputs,"mappings":self.mappings})

DOLBY_GLYPH = "\x12\x13"
DOLBY_TOKEN = "[DD]"

def glyph_text(value):
    return value.replace(DOLBY_GLYPH,DOLBY_TOKEN)

def valid_label(value, limit=10):
    if not isinstance(value,str):
        raise ValueError("Display name must be text")
    value=value.replace(DOLBY_TOKEN,DOLBY_GLYPH)
    if not value.strip() or len(value)>limit or any(ord(c)<32 or ord(c)>126 for c in value.replace(DOLBY_GLYPH,"")):
        raise ValueError(f"Names must contain 1–{limit} display characters: printable ASCII or the [DD] Dolby glyph pair")
    return value.rstrip()

def normal_display(display, name, width=14):
    name,display = name.strip(),display.strip()
    if not name: return False
    if display == name or re.fullmatch(re.escape(name)+r"\s+[+-]?\d+(?:\.\d+)?",display): return True
    if len(display)==width:
        for n in range(1,7):
            split=len(display)-n
            if re.fullmatch(r"[+-]?\d{1,3}(?:\.\d)?",display[split:]) and display[:split]==name[:split].ljust(split): return True
    return False

def mapped(value, mappings):
    normalized=normalize(value)
    if not normalized: return None
    index={normalize(key):label for key,label in mappings.items()}
    if normalized in index: return index[normalized]
    # Layout variants and combined mode strings.
    for key in ("dolbyatmos","atmos","dolbyaudiosurr","dsur"):
        if normalized.startswith(key) and key in index: return index[key]
    # Longest codec alias first, so DTS-HD is not collapsed to DTS.
    for key in sorted(index,key=len,reverse=True):
        if len(key)>=3 and normalized.startswith(key): return index[key]
    return None

def desired_label(audio, mappings, priority):
    fields=audio.removeprefix("IFA").split(",")
    if len(fields)<2 or normalize(fields[1]) in ("","na","none","unknown"): return None
    mode=fields[4] if len(fields)>4 else ""
    a=mapped(fields[1],mappings["audio_codecs"]); b=mapped(mode,mappings["listening_modes"])
    return (a or b) if priority=="CODEC" else (b or a)

def read_exact(sock,size,deadline):
    data=bytearray()
    while len(data)<size:
        remain=deadline-time.monotonic()
        if remain<=0: raise TimeoutError("Response timed out")
        sock.settimeout(remain); chunk=sock.recv(size-len(data))
        if not chunk: raise ConnectionError("Receiver closed connection")
        data.extend(chunk)
    return bytes(data)

class Receiver:
    def __init__(self,host,port): self.host,self.port=host,port
    def send(self,command,expected=None,write=False):
        payload=b"!1"+command.encode("ascii")+b"\r"
        with socket.create_connection((self.host,self.port),timeout=3) as s:
            s.sendall(struct.pack(">4sIIB3s",b"ISCP",16,len(payload),1,b"\0"*3)+payload)
            if write: time.sleep(1); return
            deadline=time.monotonic()+4; prefix="!1"+(expected or command[:3])
            while True:
                magic,hlen,size,_,_=struct.unpack(">4sIIB3s",read_exact(s,16,deadline))
                if magic!=b"ISCP" or not 16<=hlen<=256 or size>1048576: raise ValueError("Invalid eISCP frame")
                if hlen>16: read_exact(s,hlen-16,deadline)
                result=read_exact(s,size,deadline).decode("utf-8","replace").rstrip("\x1a\r\n")
                if result.startswith(prefix): return result[2:]
    def name(self,id):
        selector=SELECTORS[id][0]; prefix="sNMCSL"+selector+"NM"
        return self.send("sNMCQSTNSL"+selector,prefix)[len(prefix):]
    def display(self): return bytes.fromhex(self.send("FLDQSTN")[3:]).decode("utf-8","replace").strip()
    def rename(self,id,target,field):
        if len(field)<len(target): raise ValueError("Unsupported input name field")
        self.send("sNMCSL"+SELECTORS[id][0]+"NM"+target.ljust(len(field)),write=True)
        if self.name(id).strip()!=target: raise RuntimeError("Name write could not be verified")

class Manager:
    def __init__(self,store):
        self.store=store; self.logbuf=deque(maxlen=300); self.status={"connected":False,"model":"Onkyo","active":None,"display":"","audio_format":"","listening_mode":"","output_channels":"","volume":"","message":"Waiting for receiver"}; self.actions=queue.Queue(maxsize=25)
        self.last_status=None; self.identity=None; self.loglock=threading.Lock()
    def log(self,text):
        print(text,flush=True)
        with self.loglock: self.logbuf.append({"time":time.strftime("%Y-%m-%d %H:%M:%S"),"message":text})
    def note(self,text):
        self.status["message"]=text
        if text!=self.last_status: self.log(text); self.last_status=text
    def discover(self,r,host):
        try:
            raw=r.send("NRIQSTN")[3:]; root=ET.fromstring(glyph_text(raw[raw.index("<"):]))
            model=root.find(".//model")
            if model is not None and model.text: self.status["model"]=model.text
            with self.store.lock:
                changed=False
                for el in root.findall(".//selector"):
                    id=el.get("id","").upper(); name=el.get("name")
                    if id in self.store.inputs and name and self.store.inputs[id]["original_name"] is None:
                        self.store.inputs[id]["original_name"]=name.replace(DOLBY_TOKEN,DOLBY_GLYPH).strip(); changed=True
                if changed:self.store.save("inputs.json",self.store.inputs)
            self.identity=host
        except Exception as e: self.note("Input discovery unavailable: "+str(e))
    def update_name(self,r,id,target,settings,active):
        field=r.name(id); current=field.strip()
        with self.store.lock:
            item=self.store.inputs[id]
            if item["original_name"] is None or item["current_name"]!=current:
                if item["original_name"] is None: item["original_name"]=current
                item["current_name"]=current; self.store.save("inputs.json",self.store.inputs)
        if current==target: return True
        if settings["menu_protection"]:
            active_name=current if active==id else r.name(active).strip() if active in SELECTORS else ""
            if not normal_display(r.display(),active_name,settings["display_width"]): self.note("Display busy; rename suspended"); return
        if r.send("SLIQSTN")[3:].upper()!=active: return
        r.rename(id,target,field)
        with self.store.lock:
            item=self.store.inputs[id]; item["current_name"]=target; item["last_applied_name"]=target; self.store.save("inputs.json",self.store.inputs)
        self.log(f"Input {id}: {glyph_text(current)!r} -> {glyph_text(target)!r} (verified)"); return True
    def poll(self):
        cfg=self.store.snapshot(); settings=cfg["settings"]
        if not settings["host"]: self.status["connected"]=False; self.note("Set receiver IP in Settings"); return
        r=Receiver(settings["host"],settings["port"])
        active=r.send("SLIQSTN")[3:].upper(); audio=r.send("IFAQSTN"); fields=audio[3:].split(",")
        self.status.update(connected=True,active=active,audio_format=fields[1] if len(fields)>1 else "",listening_mode=fields[4] if len(fields)>4 else "",output_channels=fields[5] if len(fields)>5 else "")
        try: self.status["display"]=r.display()
        except Exception: self.status["display"]=""
        if self.identity!=settings["host"]: self.identity=settings["host"]; self.discover(r,settings["host"])
        while not self.actions.empty():
            action=self.actions.get_nowait()
            try:
                for id in (list(SELECTORS) if action["id"]=="all" else [action["id"]]):
                    item=self.store.snapshot()["inputs"][id]
                    target=action.get("name") if action["action"]=="test" else item["original_name"]
                    if target: self.update_name(r,id,valid_label(target,settings["name_limit"]),settings,active)
            except Exception as e: self.log("Action failed: "+str(e))
        if active not in SELECTORS or active not in cfg["inputs"]: self.note("Unsupported active input"); return
        cfg=self.store.snapshot(); settings=cfg["settings"]; item=cfg["inputs"][active]
        if settings["paused"] or not item["enabled"]: self.note("Automatic renaming paused for input"); return
        target=desired_label(audio,cfg["mappings"],settings["priority"])
        if target is None:
            target=item["original_name"] if settings["restore_no_audio"] else None
        if not target: self.note("No recognized audio; waiting"); return
        if self.update_name(r,active,valid_label(target,settings["name_limit"]),settings,active): self.note("Monitoring")
    def run(self):
        while True:
            start=time.monotonic()
            try:self.poll()
            except Exception as e:
                self.status["connected"]=False; self.note("Receiver communication: "+str(e))
            time.sleep(max(0.1,self.store.snapshot()["settings"]["interval"]-(time.monotonic()-start)))
    def snapshot(self):
        with self.loglock: logs=list(self.logbuf)
        with self.store.lock: auth={"REQUIRE_AUTH":self.store.auth["REQUIRE_AUTH"],"AUTH_USER":self.store.auth["AUTH_USER"]}
        return {"version":VERSION,**self.store.snapshot(),"status":copy.deepcopy(self.status),"logs":logs,"auth":auth}

def validate_settings(data,existing):
    allowed=set(DEFAULT_SETTINGS); result={**existing,**{k:v for k,v in data.items() if k in allowed}}
    if not isinstance(result["host"],str) or len(result["host"])>253 or any(c.isspace() for c in result["host"]): raise ValueError("Invalid receiver host")
    if type(result["port"])!=int or not 1<=result["port"]<=65535: raise ValueError("Invalid receiver port")
    if type(result["interval"]) not in (int,float) or not 1<=result["interval"]<=300: raise ValueError("Polling interval: 1–300 seconds")
    if result["priority"] not in ("CODEC","LISTENING_MODE"): raise ValueError("Invalid display mode")
    if type(result["name_limit"])!=int or not 1<=result["name_limit"]<=10: raise ValueError("Name limit: 1–10")
    if type(result["display_width"])!=int or not 10<=result["display_width"]<=32: raise ValueError("Invalid display width")
    for key in ("restore_no_audio","menu_protection","paused"):
        if type(result[key])!=bool: raise ValueError("Invalid boolean "+key)
    return result

def handler(manager):
    class Handler(BaseHTTPRequestHandler):
        def authenticated(self):
            with manager.store.lock: auth=dict(manager.store.auth)
            if not auth["REQUIRE_AUTH"]: return True
            expected="Basic "+base64.b64encode(f'{auth["AUTH_USER"]}:{auth["AUTH_PSWD"]}'.encode()).decode()
            if hmac.compare_digest(self.headers.get("Authorization","").encode(),expected.encode()):return True
            self.send_response(401); self.send_header("WWW-Authenticate",'Basic realm="OCD", charset="UTF-8"'); self.send_header("Cache-Control","no-store"); self.end_headers(); return False
        def respond(self,status,data,mime="application/json"):
            body=json.dumps(data).encode() if mime=="application/json" else data
            self.send_response(status); self.send_header("Content-Type",mime); self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if not self.authenticated():return
            path=urlsplit(self.path).path
            if path=="/api/state": return self.respond(200,manager.snapshot())
            if path=="/api/export": return self.respond(200,manager.store.snapshot())
            files={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript"),"/style.css":("style.css","text/css"),"/banner.png":("banner.png","image/png")}
            if path in files:
                file,mime=files[path]; return self.respond(200,(WEB/file).read_bytes(),mime)
            return self.respond(404,{"error":"Not found"})
        def do_POST(self):
            if not self.authenticated():return
            origin=self.headers.get("Origin")
            if origin and urlsplit(origin).netloc!=self.headers.get("Host"): return self.respond(403,{"error":"Cross-origin write rejected"})
            if not self.headers.get("Content-Type","").startswith("application/json"):return self.respond(415,{"error":"JSON required"})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=262144:raise ValueError("Invalid request length")
                data=json.loads(self.rfile.read(length)); path=urlsplit(self.path).path; store=manager.store
                if not isinstance(data,dict):raise ValueError("Expected object")
                with store.lock:
                    if path=="/api/auth":
                        updated=validate_auth(data,store.auth)
                        store.save("auth.json",updated);store.auth=updated
                        manager.log("WebUI authentication settings updated")
                    elif path=="/api/settings":
                        new=validate_settings(data,store.settings)
                        if new["host"]!=store.settings["host"] and any(v["original_name"] is not None for v in store.inputs.values()): raise ValueError("Receiver already has saved input names; use a separate configuration for a different receiver")
                        store.settings=new;store.save("config.json",store.settings);manager.identity=None
                    elif path=="/api/inputs":
                        id=data["id"];item=store.inputs[id]
                        if "original_name" in data: item["original_name"]=valid_label(data["original_name"],store.settings["name_limit"])
                        if "enabled" in data:
                            if type(data["enabled"])!=bool:raise ValueError("Invalid enabled")
                            item["enabled"]=data["enabled"]
                        store.save("inputs.json",store.inputs)
                    elif path=="/api/mappings":
                        kind=data["kind"]; name=data["name"]
                        if kind not in store.mappings or not isinstance(name,str) or not name.strip() or len(name)>128:raise ValueError("Invalid mapping")
                        if data.get("delete"):store.mappings[kind].pop(name,None)
                        else:store.mappings[kind][name]=valid_label(data["label"],store.settings["name_limit"])
                        store.save("mappings.json",store.mappings)
                    elif path=="/api/default-mappings":
                        store.mappings={"listening_modes":copy.deepcopy(DEFAULT_MODES),"audio_codecs":copy.deepcopy(DEFAULT_CODECS)}
                        store.save("mappings.json",store.mappings)
                    elif path=="/api/import":
                        settings=validate_settings(data["settings"],store.settings)
                        if settings["host"]!=store.settings["host"] and any(v["original_name"] is not None for v in store.inputs.values()): raise ValueError("Import cannot change a configured receiver host")
                        inputs=copy.deepcopy(store.inputs); mappings={}
                        for id,item in data["inputs"].items():
                            if id not in inputs or type(item["enabled"])!=bool:raise ValueError("Invalid input")
                            inputs[id]["enabled"]=item["enabled"]
                            name=item.get("original_name")
                            inputs[id]["original_name"]=valid_label(name,settings["name_limit"]) if name is not None else None
                        for kind in ("listening_modes","audio_codecs"):
                            mappings[kind]={}
                            for key,value in data["mappings"][kind].items():
                                if not isinstance(key,str) or not key.strip() or len(key)>128:raise ValueError("Invalid mapping key")
                                mappings[kind][key]=valid_label(value,settings["name_limit"])
                        store.settings=settings;store.inputs=inputs;store.mappings=mappings
                        for name,value in (("config.json",settings),("inputs.json",inputs),("mappings.json",mappings)):store.save(name,value)
                        manager.identity=None
                    elif path=="/api/action":
                        id=data["id"]; action=data["action"]
                        if action not in ("restore","test") or (id!="all" and id not in SELECTORS) or (id=="all" and action!="restore"):raise ValueError("Invalid action")
                        if action=="test":data["name"]=valid_label(data["name"],store.settings["name_limit"])
                        store.settings["paused"]=True;store.save("config.json",store.settings)
                        manager.actions.put_nowait(data)
                    else:return self.respond(404,{"error":"Not found"})
                return self.respond(200,{"ok":True})
            except (ValueError,KeyError,TypeError,queue.Full) as e:return self.respond(400,{"error":str(e)})
        def log_message(self,*args):pass
    return Handler

def main():
    store=Store(CONFIG); manager=Manager(store)
    threading.Thread(target=manager.run,daemon=True).start()
    port=webui_port()
    manager.log(f"OCD {VERSION} WebUI listening on port {port}")
    ThreadingHTTPServer(("0.0.0.0",port),handler(manager)).serve_forever()

if __name__=="__main__": main()

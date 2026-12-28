import ipaddress
import base64, binascii, hashlib, copy, hmac, secrets, json, logging, os, queue, re, socket, struct, threading, time, tempfile
from collections import deque
from http.cookies import SimpleCookie, CookieError
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

VERSION = "0.2.46"
SESSION_SECONDS = 43200
SESSION_COOKIE = "ocd_session"
MAX_SESSIONS = 256
TEST_SECONDS = 10
TEST_WAIT_SECONDS = 20
ORIGINAL_NAME_SECONDS = 1
DISPLAY_TYPE_SECONDS = 1
MAX_DISPLAY_SECONDS = 300
MODE_TRANSITION_SECONDS = 8
MODE_VERIFY_INTERVAL = 0.2
CONTROL_WAKE_INTERVAL = 0.05
WAKE_WINDOW = 30.0
WAKE_RETRY = 2.0
WEB = Path(__file__).parent / "web"
CONFIG = Path(os.getenv("CONFIG_DIR", "/config"))
SELECTORS = {"10": ("BD ", "BD/DVD"), "01": ("CBL", "CBL/SAT"), "02": ("GAM", "GAME"), "11": ("STB", "STRM BOX"), "05": ("PC ", "PC"), "03": ("AUX", "AUX"), "12": ("TV ", "TV"), "23": ("CD ", "CD"), "22": ("PHO", "PHONO")}
CONTROL_INPUTS = {**{id: factory for id, (_, factory) in SELECTORS.items()}, "26":"TUNER", "2B":"NET", "2E":"BLUETOOTH"}
REMOTE_KEYS = {
    "dimmer":"DIMDIM", "mute":"AMTTG", "quick":"OSDQUICK", "info":"DIFTG", "setup":"OSDMENU",
    "up":"OSDUP", "down":"OSDDOWN", "left":"OSDLEFT", "right":"OSDRIGHT",
    "enter":"OSDENTER", "return":"OSDEXIT",
    "input-down":"SLIDOWN", "input-up":"SLIUP",
    "volume-down":"MVLDOWN", "volume-up":"MVLUP",
    "movie":"LMDMOVIE", "music":"LMDMUSIC", "game":"LMDGAME",
}

def volume_db(status):
    """Prefer a live RZ50 MVL report, falling back to the panel before the first push."""
    if not status.get("connected") or status.get("power")!="on": return None
    raw=status.get("volume","")
    if status.get("model","").upper()=="TX-RZ50" and re.fullmatch(r"[0-9A-Fa-f]{2}",raw):
        ticks=int(raw,16)
        if ticks==0: return "Min"
        if ticks<=200: return f"{ticks/2-82:.1f}"
    # An unsigned absolute display and a signed relative display are different.
    match=re.search(r"(?<![\d.])([+-]?\d{1,3}\.\d)$",status.get("display",""))
    if match and match.start()>0:
        level=match.group(1)
        if level.startswith(("+","-")) and -82<=float(level)<=18: return level
        if not level.startswith(("+","-")) and 0<=float(level)<=100:
            return f"{float(level)-82:.1f}"
    return None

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
LEGACY_MODES = {a: label for label, aliases in GROUPS.items() for a in aliases}
LEGACY_CODECS = {a: label for label, aliases in GROUPS.items() if label in ("Atmos","TrueHD","Dolby D+","Dolby D","DTS:X","DTS-HD MA","DTS-HD HR","DTSExpress","DTS 96/24","DTS-ES Dis","DTS-ES Mtx","DTS","IMAX DTS:X","IMAX DTS","MCH PCM","PCM","DSD","AAC") for a in aliases}
LEGACY_CODECS.update({"Dolby Atmos/TrueHD":"Atmos","Dolby Atmos/DD+":"Atmos","Dolby Atmos/DDP":"Atmos","Dolby Atmos/MAT":"Atmos"})
# (Canonical name, display label, legacy group)
MODE_ROWS = [
    ("Dolby Atmos","Atmos","Atmos"),
    ("Dolby Surround","Surround","Dolby Surr"),
    ("Dolby Digital","Digital","Dolby D"),
    ("Dolby Digital Plus","Digital+","Dolby D+"),
    ("Dolby TrueHD","TrueHD","TrueHD"),
    ("DTS","DTS","DTS"),
    ("DTS:X","DTSX","DTS:X"),
    ("DTS Neural:X","DTS NX","Neural:X"),
    ("DTS 96/24","DTS 96/24","DTS 96/24"),
    ("DTS Express","Express","DTSExpress"),
    ("DTS-HD Master Audio","DTS-HD MA","DTS-HD MA"),
    ("DTS-HD High Resolution","DTS-HD HR","DTS-HD HR"),
    ("DTS-ES Discrete","Discrete","DTS-ES Dis"),
    ("DTS-ES Matrix","Matrix","DTS-ES Mtx"),
    ("IMAX DTS","IMAX DTS","IMAX DTS"),
    ("IMAX DTS:X","IMAX DTSX","IMAX DTS:X"),
    ("IMAX Neural:X","IMAX NX","IMAX NX"),
    ("Stereo","Stereo","Stereo"),
    ("All Channel Stereo","AllCh Ste","All Stereo"),
    ("Mono","Mono","Mono"),
    ("Mono Music","MonoMusic","Mono Music"),
    ("Direct","Direct","Direct"),
    ("Multichannel","Multich","MCH PCM"),
    ("PCM","PCM","PCM"),
    ("DSD","DSD","DSD"),
    ("THX Cinema","THXCinema","THX Cinema"),
    ("THX Music","THXMusic","THX Music"),
    ("THX Games","THXGames","THX Games"),
    ("THX Select Cinema","THXSelCin","THX SelCin"),
    ("THX Select Music","THXSelMus","THX SelMus"),
    ("THX Select Games","THXSelGam","THX SelGam"),
    ("Orchestra","Orchestra","Orchestra"),
    ("Unplugged","Unplugged","Unplugged"),
    ("Studio-Mix","StudioMix","Studio Mix"),
    ("TV Logic","TV Logic","TV Logic"),
    ("Theater-Dimensional","T-D","Theater-D"),
    ("Game-Action","Action","GameAction"),
    ("Game-Rock","Rock","Game Rock"),
    ("Game-RPG","RPG","Game RPG"),
    ("Game-Sports","Sport","GameSports"),
]
CODEC_ROWS = [
    ("Dolby Atmos","Atmos","Atmos"),
    ("Dolby Digital","DD","Dolby D"),
    ("Dolby Digital Plus","DD+","Dolby D+"),
    ("Dolby TrueHD","TrueHD","TrueHD"),
    ("DTS","DTS","DTS"),
    ("DTS:X","DTS:X","DTS:X"),
    ("DTS 96/24","DTS 96/24","DTS 96/24"),
    ("DTS Express","DTS Expre","DTSExpress"),
    ("DTS-HD Master Audio","DTS-HD MA","DTS-HD MA"),
    ("DTS-HD High Resolution","DTS-HD HR","DTS-HD HR"),
    ("DTS-ES Discrete","ESDiscret","DTS-ES Dis"),
    ("DTS-ES Matrix","ESMatrix","DTS-ES Mtx"),
    ("IMAX DTS","IMAX DTS","IMAX DTS"),
    ("IMAX DTS:X","IMAXDTS:X","IMAX DTS:X"),
    ("Multichannel PCM","MCH PCM","MCH PCM"),
    ("PCM","PCM","PCM"),
    ("DSD","DSD","DSD"),
    ("AAC","AAC","AAC"),
]
DEFAULT_MODES={name:label for name,label,_ in MODE_ROWS}
DEFAULT_CODECS={name:label for name,label,_ in CODEC_ROWS}
DEFAULT_MAPS={"listening_modes":DEFAULT_MODES,"audio_codecs":DEFAULT_CODECS}
LEGACY_MAPS={"listening_modes":LEGACY_MODES,"audio_codecs":LEGACY_CODECS}
PREVIOUS_DEFAULT_MAPS = {'listening_modes': {'Dolby Atmos': 'DD Atmos', 'Dolby Surround': 'DD Surr', 'Dolby Digital': 'DD', 'Dolby Digital Plus': 'DD+', 'Dolby TrueHD': 'DD TrueHD', 'DTS': 'DTS', 'DTS:X': 'DTS:X', 'DTS Neural:X': 'Neural:X', 'DTS 96/24': 'DTS 96/24', 'DTS Express': 'DTS Exp', 'DTS-HD Master Audio': 'DTS-HD MA', 'DTS-HD High Resolution': 'DTS-HD HR', 'DTS-ES Discrete': 'DTS-ES Dis', 'DTS-ES Matrix': 'DTS-ES Mtx', 'IMAX DTS': 'IMAX DTS', 'IMAX DTS:X': 'IMAX DTS:X', 'IMAX Neural:X': 'IMAX NX', 'Stereo': 'Stereo', 'All Channel Stereo': 'All Stereo', 'Mono': 'Mono', 'Mono Music': 'Mono Music', 'Direct': 'Direct', 'Pure Audio': 'Pure Audio', 'Multichannel': 'Multich', 'PCM': 'PCM', 'DSD': 'DSD', 'THX Cinema': 'THX Cinema', 'THX Music': 'THX Music', 'THX Games': 'THX Games', 'THX Select Cinema': 'THX SelCin', 'THX Select Music': 'THX SelMus', 'THX Select Games': 'THX SelGam', 'Orchestra': 'Orchestra', 'Unplugged': 'Unplugged', 'Studio-Mix': 'Studio Mix', 'TV Logic': 'TV Logic', 'Theater-Dimensional': 'Theater-D', 'Game-Action': 'GameAction', 'Game-Rock': 'Game Rock', 'Game-RPG': 'Game RPG', 'Game-Sports': 'GameSports'}, 'audio_codecs': {'Dolby Atmos': 'DD Atmos', 'Dolby Digital': 'DD', 'Dolby Digital Plus': 'DD+', 'Dolby TrueHD': 'DD TrueHD', 'DTS': 'DTS', 'DTS:X': 'DTS:X', 'DTS 96/24': 'DTS 96/24', 'DTS Express': 'DTS Exp', 'DTS-HD Master Audio': 'DTS-HD MA', 'DTS-HD High Resolution': 'DTS-HD HR', 'DTS-ES Discrete': 'DTS-ES Dis', 'DTS-ES Matrix': 'DTS-ES Mtx', 'IMAX DTS': 'IMAX DTS', 'IMAX DTS:X': 'IMAX DTS:X', 'Multichannel PCM': 'MCH PCM', 'PCM': 'PCM', 'DSD': 'DSD', 'AAC': 'AAC'}}
# TX-RZ50 Listening Modes and Descriptions, and manual pp. 188–190.

# TX-RZ50 pp. 188–191: mode columns and input rows use different labels.
FACTORY_NAMES = {
    "listening_modes": {**{name:name for name in DEFAULT_MODES},
        "Dolby Atmos":"Atmos", "Dolby Surround":"DSur", "Dolby Digital":"DD",
        "Dolby Digital Plus":"DD+", "Dolby TrueHD":"DTHD",
        "DTS-HD Master Audio":"DTS-HD Master", "DTS-HD High Resolution":"DTS-HD HR",
        "DTS-ES Discrete":"ES Discrete", "DTS-ES Matrix":"ES Matrix",
        "All Channel Stereo":"AllCh Stereo", "Multichannel":"Multich",
        "PCM":"PCM (Multich PCM)", "Theater-Dimensional":"T-D",
        "THX Select Cinema":"THX Sel Cin", "THX Select Music":"THX Sel Mus",
        "THX Select Games":"THX Sel Gam"},
    "audio_codecs": {**{name:name for name in DEFAULT_CODECS if name!="AAC"},
        "Dolby Atmos":"ATMOS", "Dolby Digital":"DD", "Dolby Digital Plus":"DD+",
        "Dolby TrueHD":"DTHD", "DTS-HD Master Audio":"DTS-HD MSTR",
        "DTS-HD High Resolution":"DTS-HD HR", "Multichannel PCM":"Multich PCM"}
}
def pure_audio(value):
    return normalize(value)=="pureaudio"

def upgrade_defaults(mappings):
    # Preserve user changes and deletions; replace only values matching the old defaults.
    for kind, table in mappings.items():
        for name, label in list(table.items()):
            if kind=="listening_modes" and pure_audio(name):
                del table[name]
            elif name in DEFAULT_MAPS[kind] and (label==PREVIOUS_DEFAULT_MAPS[kind].get(name) or (kind=="listening_modes" and name=="Game-RPG" and label=="G- RPG")):
                table[name]=DEFAULT_MAPS[kind][name]
    return mappings

ALIASES={}
for kind,rows in (("listening_modes",MODE_ROWS),("audio_codecs",CODEC_ROWS)):
    ALIASES[kind]={normalize(a):name for name,label,old in rows for a in [name,*GROUPS[old]]}
ALIASES["audio_codecs"].update({normalize(a):"Dolby Atmos" for a in ("Dolby Atmos/TrueHD","Dolby Atmos/DD+","Dolby Atmos/DDP","Dolby Atmos/MAT")})
ALIASES["listening_modes"].update({"dsurr":"Dolby Surround","dddsur":"Dolby Surround","dddsurr":"Dolby Surround",
                                   "ddsurr":"Dolby Surround","ddsurround":"Dolby Surround","ddatmos":"Dolby Atmos"})
ALIASES["audio_codecs"]["ddatmos"]="Dolby Atmos"

def canonical_name(value,kind):
    key=normalize(value)
    if key in ALIASES[kind]: return ALIASES[kind][key]
    if kind=="listening_modes":
        # Only documented speaker-layout suffixes, never arbitrary prefixes.
        match=re.fullmatch(r"(?:(?:Dolby\s+(?:Audio\s*-\s*)?|DD\s+))?(Atmos|DSurr?|Surr|Surround)\s+\d(?:\.\d){1,2}(?:/\d(?:\.\d){1,2})?(?:\s*\(Dolby Audio - Surr\))?",value.strip(),re.I)
        if match: return "Dolby Atmos" if match.group(1).lower()=="atmos" else "Dolby Surround"
    return None

# TX-RZ50 manual pp. 188–191; LMD codes from the eISCP command reference.
# 80 and 82 are source-dependent; 40 is straight decoding. The resulting
# listening mode is always checked against IFA, not inferred from the LMD echo.
MODE_COMMANDS = {
    "Stereo":"00","Direct":"01","Dolby Atmos":"80","Dolby Surround":"80",
    "DTS:X":"82","DTS Neural:X":"82","Mono":"0F","All Channel Stereo":"0C",
    "Mono Music":"13","Theater-Dimensional":"0D","Orchestra":"08","Unplugged":"09",
    "Studio-Mix":"0A","TV Logic":"0B","Game-Action":"05","Game-Rock":"06",
    "Game-RPG":"03","Game-Sports":"0E","THX Cinema":"42","THX Music":"44",
    "THX Games":"45","THX Select Cinema":"50","THX Select Music":"51","THX Select Games":"52",
    **{name:"40" for name in ("Dolby Digital","Dolby Digital Plus","Dolby TrueHD",
        "DTS","DTS 96/24","DTS Express","DTS-HD Master Audio","DTS-HD High Resolution",
        "DTS-ES Discrete","DTS-ES Matrix","Multichannel","DSD")}
}
DSP_MODES = ("Orchestra","Unplugged","Studio-Mix","TV Logic","Game-Action","Game-Rock","Game-RPG","Game-Sports")
THX_MODES = ("THX Cinema","THX Music","THX Games")
THX_SELECT = ("THX Select Cinema","THX Select Music","THX Select Games")

def input_channel_count(value):
    match=re.fullmatch(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?\s*(?:ch(?:annels?)?)?",value.strip(),re.I)
    return sum(int(x or 0) for x in match.groups()) if match else None

def info_codec_line(fields):
    """Simulate the single INFO input-format screen, not the speaker layout."""
    if len(fields)<4 or not fields[0].strip(): return ""
    raw=fields[1].strip()
    if normalize(raw) in ("","na","unknown","none"): return ""
    codec=canonical_name(raw,"audio_codecs") or raw
    pair="\x12\x13"
    if codec=="Dolby Atmos" and "/" in raw:
        carrier=raw.split("/",1)[1].strip()
        if carrier=="TrueHD": return pair+"Atmos/TrueHD"
        label=pair+"Atmos/"+carrier
    elif codec=="Dolby Digital": label=pair+" DD"
    elif codec=="Dolby Digital Plus": label=pair+" DD+"
    elif codec.startswith("Dolby "): label=pair+" "+codec[6:]
    else: label=raw
    # Some DTS sources report "7.1 ch B"; B is not on the front panel.
    match=re.fullmatch(r"(\d(?:\.\d){0,2})\s*(?:ch(?:annels?)?)?(?:\s+[AB])?",fields[3].strip(),re.I)
    channels=match[1] if match else ""
    if channels and len(label)+len(channels)<14: return label.ljust(14-len(channels))+channels
    return label if len(label)>14 else label.center(14)

def reported_mode(fields):
    if len(fields)<5: return ""
    mode=canonical_name(fields[4],"listening_modes") or fields[4]
    if mode=="PCM" and (input_channel_count(fields[3]) or 0)>2:
        return "Multichannel"
    return mode

def usable_audio(fields):
    # IFA can briefly be empty/N/A during DSP reconfiguration.
    return len(fields)>=6 and all(normalize(fields[i]) not in ("","na","none","unknown") for i in (0,1,4))

def mode_source(active,fields):
    # Input signal only: do not confuse the current output layout with the source.
    return [active,*[x.strip().casefold() if normalize(x) not in ("","na","none","unknown") else "" for x in fields[:4]]] if active and usable_audio(fields) else None

def mode_overlay_matches(display,modes):
    # Native Dolby icon bytes are display readback only, never sent as a name.
    text=display.replace("\x12\x13","").strip()
    text=re.sub(r"^DD\s+","",text,flags=re.I)
    if text and canonical_name(text,"listening_modes") in modes: return True
    return bool(text) and any(normalize(text) in {
        normalize(name),normalize(FACTORY_NAMES["listening_modes"].get(name,name))
    } for name in modes)

def compatible_modes(fields):
    if len(fields)<6: return {}
    codec=canonical_name(fields[1],"audio_codecs")
    if not codec and normalize(fields[1]) in ("analog","analogpcm","musicfile"): codec="PCM"
    if not codec: return {}
    count=input_channel_count(fields[3])
    if count is None and codec=="Multichannel PCM": count=3  # explicit multichannel format
    known_dolby=codec in ("Dolby Digital","Dolby Digital Plus","Dolby TrueHD")
    known_dts=codec in ("DTS","DTS 96/24","DTS Express","DTS-HD Master Audio","DTS-HD High Resolution","DTS-ES Discrete","DTS-ES Matrix")
    object_format=codec in ("Dolby Atmos","DTS:X","IMAX DTS","IMAX DTS:X")
    names=["Direct","Stereo"]
    if codec=="DSD" and re.search(r"(?:5[.,]6|11[.,]2)\s*MHz",fields[2],re.I):
        return {name:MODE_COMMANDS[name] for name in ("Stereo","All Channel Stereo","Mono Music")}
    if codec=="Dolby Atmos": names.append("Dolby Atmos")
    elif codec=="DTS:X": names.append("DTS:X")
    # IMAX is automatic and conditional on an AVR setting, not a verified
    # direct LMD command. Preserve current IMAX label in the UI.
    elif not object_format and codec!="AAC":
        if count is not None and count>2:
            if known_dolby or known_dts or codec=="DSD": names.append(codec)
            elif codec=="Multichannel PCM" or codec=="PCM": names.append("Multichannel")
        if codec!="DTS Express": names.append("Dolby Surround")
        # Mono PCM/music/DTS cannot use Neural:X. For unknown channel counts
        # omit it unless the codec itself establishes multichannel input.
        if (count is not None and count>1) or known_dolby or codec=="DSD":
            names.append("DTS Neural:X")
    if codec=="PCM" and count is not None and count<=2: names.append("Mono")
    if codec!="AAC":
        names.extend(DSP_MODES)
        names.extend(("All Channel Stereo","Mono Music","Theater-Dimensional"))
        if not object_format or codec=="IMAX DTS": names.extend(THX_MODES)
        if (not object_format or codec=="IMAX DTS") and count==6 and codec!="DTS-ES Discrete": names.extend(THX_SELECT)
    return {name:MODE_COMMANDS[name] for name in names}

def safe_legacy_label(value,limit=10,convert_marker=True):
    # v0.2.2 used both the actual pair and a textual marker for native glyphs.
    if not isinstance(value,str): return value
    value=value.replace("\x12\x13","DD")
    if convert_marker: value=value.replace("[DD]","DD")
    value="".join(c for c in value if c.isprintable()).strip()
    return value.encode("utf-8")[:limit].decode("utf-8","ignore").rstrip() or None

def migrate_maps(previous,limit):
    result=copy.deepcopy(DEFAULT_MAPS)
    for kind,defaults in DEFAULT_MAPS.items():
        old=previous.get(kind,{})
        custom={}
        for name,label in old.items():
            canonical=canonical_name(name,kind)
            if kind=="listening_modes" and pure_audio(name): continue
            if canonical is None:
                if name not in LEGACY_MAPS[kind]:
                    safe=safe_legacy_label(label,limit)
                    if safe: result[kind][name]=safe
                continue
            if LEGACY_MAPS[kind].get(name)==label: continue
            safe=safe_legacy_label(label,limit)
            if safe:
                # A custom canonical spelling wins; otherwise retain first custom alias.
                if canonical not in custom or name==canonical: custom[canonical]=safe
        result[kind].update(custom)
    return result

def canonical_mapping_key(name,kind,mappings):
    return canonical_name(name,kind) or next((key for key in mappings if normalize(key)==normalize(name)),name)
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

DEFAULT_SETTINGS = {"audio_poll_seconds": 2, "host": receiver_address(), "port": receiver_port(), "priority": "LISTENING_MODE", "show_original_before_switch": env_bool("SHOW_ORIGINAL_BEFORE_SWITCH",False), "original_name_seconds": ORIGINAL_NAME_SECONDS, "show_display_type_briefly": False, "display_type_seconds": DISPLAY_TYPE_SECONDS, "menu_protection": env_bool("MENU_PROTECTION",True), "name_limit": int(os.getenv("NAME_LIMIT","10")), "display_width": 14, "paused": False, "dynamic_naming": True, "auto_standby_fallback": False}
DEFAULT_AUTH = {"REQUIRE_AUTH": env_bool("REQUIRE_AUTH", True), "AUTH_USER": os.getenv("AUTH_USER", "admin"), "AUTH_PSWD": os.getenv("AUTH_PSWD", "admin")}

LOCAL_RANGES=tuple(ipaddress.ip_network(s) for s in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","fc00::/7"))

def local_subnets(entries):
    if not isinstance(entries,list) or len(entries)>64:
        raise ValueError("Provide up to 64 local subnets")
    result=[]
    for entry in entries:
        if not isinstance(entry,str) or not re.fullmatch(r"[0-9a-fA-F:.]+(?:/\d{1,3})?",entry):
            raise ValueError("Use private IP addresses or CIDR subnets")
        net=ipaddress.ip_network(entry)
        if not any(net.version==allowed.version and net.subnet_of(allowed) for allowed in LOCAL_RANGES):
            raise ValueError("Only private IPv4 and unique-local IPv6 networks are allowed")
        if str(net) not in result: result.append(str(net))
    return result

def validate_auth(data,existing):
    if not isinstance(data,dict): raise ValueError("Expected authentication settings object")
    out={**existing,**{k:v for k,v in data.items() if k in DEFAULT_AUTH}}
    if "local_subnets" in data or "local_subnets" in existing:
        out["local_subnets"]=local_subnets(data.get("local_subnets",existing.get("local_subnets",[])))
    if type(out["REQUIRE_AUTH"])!=bool: raise ValueError("REQUIRE_AUTH must be a boolean")
    user=out["AUTH_USER"]; password=out["AUTH_PSWD"]
    if not isinstance(user,str) or not 1<=len(user)<=128 or ":" in user or any(ord(c)<32 or ord(c)==127 for c in user):
        raise ValueError("Invalid username; colons and control characters are not allowed")
    if not isinstance(password,str) or not 1<=len(password)<=1024 or any(ord(c)<32 or ord(c)==127 for c in password):
        raise ValueError("Password must contain 1–1024 characters without control characters")
    return out

def runtime_umask():
    return int(os.getenv("UMASK","002"),8)

AVATAR_ICONS = ("initial", "person", "receiver")
MAX_AVATAR_BYTES = 120000

def validate_profile(data):
    if not isinstance(data,dict) or set(data)!={"icon","image"} or data["icon"] not in AVATAR_ICONS:
        raise ValueError("Invalid profile")
    image=data["image"]
    if image is not None:
        if not isinstance(image,str) or len(image)>MAX_AVATAR_BYTES*4//3:
            raise ValueError("Avatar is too large")
        try: raw=base64.b64decode(image,validate=True)
        except (ValueError,binascii.Error): raise ValueError("Invalid avatar encoding")
        # Only bounded PNG images are served, never SVG or user-supplied MIME types.
        if len(raw)<45 or len(raw)>MAX_AVATAR_BYTES or raw[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" or raw[-12:]!=b"\x00\x00\x00\x00IEND\xaeB`\x82":
            raise ValueError("Avatar must be a PNG image")
        width,height=struct.unpack(">II",raw[16:24])
        if not 1<=width<=128 or not 1<=height<=128:
            raise ValueError("Avatar dimensions exceed 128 pixels")
    return {"icon":data["icon"],"image":image}

def mirror_message(status,item,width):
    """Give live FLD messages priority, even while renaming is paused or disabled."""
    text=status.get("display","").strip()
    if not text: return False
    # A factory default is not a readback: a custom input may already be in use.
    name=item.get("current_name") or item.get("last_applied_name") or item.get("original_name")
    if name and normal_display(re.sub(r"\s*dB$","",text,flags=re.I),name,width): return False
    # Before the first name readback, recognize only explicit receiver messages.
    return bool(name or re.match(r"^(?:volume|vol\b|mute|muting|setup|menu|dialognorm|info|tuning|zone\s*[23])",text,re.I)
                or re.fullmatch(r"[+-]?\d{1,3}\.\d(?:\s*dB)?",text,re.I)
                or mode_overlay_matches(text,MODE_COMMANDS)
                or bool(status.get("listening_mode") and mode_overlay_matches(text,[status["listening_mode"]])))

def auto_standby_report(root):
    # Only a named, explicit setting is evidence. Network standby is unrelated.
    for node in root.iter():
        fields=list(node.attrib.items())+[(node.tag,node.text)]
        for key,value in fields:
            if re.sub(r"[-_ ]","",key.lower())!="autostandby": continue
            value=(value or "").strip().lower()
            if value in ("1","01","on","true","enabled"): return True
            if value in ("0","00","off","false","disabled"): return False
    return None

# Optional eISCP reports: never turn a selector, local keypress or input
# channel count into a speaker or connection report.
PANEL_REPORTS = ("ZPW","PW3","SLP","SPL","NLT","NDS","DIM")

def panel_report(status,code,value):
    value=value.upper()
    if code in ("ZPW","PW3"):
        status[code]={"01":True,"00":False}.get(value)
    elif code=="DIM":
        if value in ("00","01","02"): status["dimmer"]=value
    elif code=="SLP":
        status["sleep"]=bool(re.fullmatch(r"[0-9A-F]{2}",value) and 1<=int(value,16)<=90)
    elif code=="SPL":
        # The other SPL values describe speaker layouts, not A/B routing.
        status["speaker_route"]=value if value in ("A","B","AB") else ""
    elif code=="NDS":
        link=value[:1]
        status["wifi"]=link=="W"
        status["network_link"]=link if link in ("E","W","-") else ""
        status["usb_ports"]=value[1:3] if len(value)==3 else ""
    elif code=="NLT":
        # NET list title: service, UI, layer, cursor, number of items.
        status["net_title"]=value[:12] if re.match(r"^[0-9A-F]{12}",value) else ""

def network_lamps(status):
    if status.get("active")!="2B": return [],[]
    flags=[]; blink=[]
    link=status.get("network_link")
    if link in ("E","W","-"): flags.append("NET")
    if link=="-": blink.append("NET")
    title=status.get("net_title","")
    service=title[:2]
    if service in ("F0","F1"):
        port=status.get("usb_ports","")[int(service[-1]):][:1]
        if port in ("M","I","-"): flags.append("USB")
        if port=="-": blink.append("USB")
    if len(title)==12 and title[2]=="0" and int(title[8:12],16)>1:
        flags.extend(("CURSOR_UP","CURSOR_DOWN"))
    # FLD arrows are actual readback. OSD directional commands are not.
    for symbol,direction in zip("←↑↓→",("LEFT","UP","DOWN","RIGHT")):
        if symbol in status.get("display","") and "CURSOR_"+direction not in flags:
            flags.append("CURSOR_"+direction)
    return flags,blink

def output_lamps(channels,mode):
    # IFA field 6 is the output, never the source (field 4). The RZ50
    # has one shared height pair, regardless of the number of heights.
    match=re.fullmatch(r"([1-7])\.([01])(?:\.([24]))?(?:\s*ch)?",channels.strip(),re.I)
    if not match: return []
    bed,lfe,height=match.groups()
    flags=[]
    if bed=="1": flags.append("C")
    else:
        flags.extend(("FL","FR"))
        if bed in ("3","5","6","7"): flags.append("C")
        # IMAX DTS can redirect the 5.1 surrounds to the rear pair.
        # The count alone cannot establish those positions.
        if bed in ("4","5","6","7") and not (mode=="imaxdts" and bed=="5"):
            flags.extend(("SL","SR"))
        if bed=="7": flags.extend(("SBL","SBR"))
    if lfe=="1": flags.append("SW")
    if height: flags.extend(("HL","HR"))
    return flags

def panel_indicators(status,standby_fallback=False):
    """Derive a status preview only from observed main-zone data."""
    if not status.get("connected") or status.get("power")!="on": return []
    flags=[]
    flags.extend(network_lamps(status)[0])
    if status.get("ZPW") is True: flags.append("Z2")
    if status.get("PW3") is True: flags.append("Z3")
    if status.get("sleep") is True: flags.append("SLEEP")
    if status.get("speaker_route") in ("A","B","AB"): flags.append(status["speaker_route"])
    if status.get("wifi") is True: flags.append("WIFI")
    standby=status.get("auto_standby")
    if standby is True or (standby is None and standby_fallback): flags.append("AUTO STBY")
    audio=status.get("panel_audio") or []
    m=normalize(reported_mode(audio))
    # A known HDMI video signal is independent of audio codec availability.
    video=status.get("video_input","")
    if video and status.get("active") not in ("2B","2E","26"):
        flags.append("HDMI")
    if len(audio)>=2:
        source,codec=audio[:2]
        c=normalize(canonical_name(codec,"audio_codecs") or codec)
        # A listening mode can upmix a different source (e.g. PCM + Dolby Surround).
        # A missing input codec must not hide a reported decoder or layout.
        if c and c not in ("na","none","unknown"):
            if status.get("active") not in ("2B","2E","26"):
                if source.upper().startswith("HDMI") and "HDMI" not in flags: flags.append("HDMI")
                elif any(x in source.lower() for x in ("optical","coaxial","digital")): flags.append("DIGITAL")
            if c.startswith(("dolby","atmos","truehd","dd","ac3","eac3","dthd")): flags.append("DOLBY")
            elif c.startswith(("dts","imaxdts")): flags.append("DTS")
            elif c.startswith("dsd"): flags.append("DSD")
            elif c.endswith("pcm"): flags.append("PCM")
        if (m.startswith(("dolbysurround","dolbyaudiosurr","dsur","dsthx","surr")) or
                (c=="dolbydigitalplus" and m in ("gameaction","gamerock","gamerpg","gamesports"))):
            flags.append("SURR")
        if "neuralx" in m or m.startswith(("nxthx","imaxnx")):
            flags.append("NEURAL:X")
        if "thx" in m: flags.append("THX")
    channels=audio[5] if len(audio)>5 else status.get("output_channels","")
    flags.extend(output_lamps(channels,m))
    if status.get("muted") is True:flags.append("MUTING")
    return flags

WIRELESS_FONTS=("matrix","round","block","mono","sans")
DIMMER_DEFAULTS={"dim00":0,"dim01":50,"dim02":100}
WIRELESS_DEFAULTS={"dimmer_integration":False,**DIMMER_DEFAULTS,"show_empty":False,"inactive_brightness":0,"mode":"mirror","font":"matrix","wrap":True,"hide_volume":False,"text_color":"#a4edb3","indicator_color":"#a4edb3","revision":0,"updated_at_ms":0}

def wireless_settings(changes,existing):
    """Merge one client edit. Only the server assigns its order and timestamp."""
    if not isinstance(changes,dict) or not changes or changes.keys()-(WIRELESS_DEFAULTS.keys()-{"revision","updated_at_ms"}):
        raise ValueError("Invalid wireless setting")
    result={**WIRELESS_DEFAULTS,**existing,**changes}
    if type(result["dimmer_integration"]) is not bool: raise ValueError("Invalid dimmer integration setting")
    for key in DIMMER_DEFAULTS:
        if type(result[key]) is not int or not 0<=result[key]<=100:
            raise ValueError("Dimming must be a whole percentage from 0 to 100")
    if type(result["show_empty"]) is not bool: raise ValueError("Invalid empty character setting")
    if type(result["inactive_brightness"]) is not int or not 0<=result["inactive_brightness"]<=100:
        raise ValueError("Inactive icon brightness must be 0–100")
    if result["mode"] not in ("mirror","listening","codec","info"):
        raise ValueError("Invalid wireless mode")
    if result["font"] not in WIRELESS_FONTS:
        raise ValueError("Invalid wireless font")
    for key in ("text_color","indicator_color"):
        if not isinstance(result[key],str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",result[key]):
            raise ValueError("Use a six-digit hex color")
        result[key]=result[key].lower()
    if type(result["hide_volume"]) is not bool: raise ValueError("Invalid hide volume setting")
    if type(result["wrap"]) is not bool:
        raise ValueError("Invalid wireless wrap")
    return result

def migrate_monitoring(settings):
    # Older releases used "paused" to disable naming, not the connection.
    if "dynamic_naming" not in settings and "paused" in settings:
        if type(settings["paused"]) is not bool: raise ValueError("Invalid boolean paused")
        return {**settings,"dynamic_naming":not settings["paused"],"paused":False}
    return settings

class Store:
    def __init__(self, directory):
        self.directory = directory; directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.settings = migrate_monitoring(self.load("config.json", DEFAULT_SETTINGS))
        self.settings.setdefault("auto_standby_fallback",False)
        self.settings.pop("interval",None)  # obsolete settling delay
        self.settings.pop("add_padding",None)  # names are always unpadded
        self.settings.pop("restore_no_audio",None)  # retired; do not migrate its value
        self.auth = validate_auth(self.load("auth.json", DEFAULT_AUTH),DEFAULT_AUTH)
        self.save("auth.json",self.auth)
        self.wireless={**WIRELESS_DEFAULTS,**self.load("wireless.json",{})}
        if type(self.wireless["dimmer_integration"]) is not bool: self.wireless["dimmer_integration"]=False
        for key,default in DIMMER_DEFAULTS.items():
            if type(self.wireless[key]) is not int or not 0<=self.wireless[key]<=100: self.wireless[key]=default
        self.wireless.pop("enabled",None)  # obsolete; never change manual Pause
        if self.wireless["font"] not in WIRELESS_FONTS: self.wireless["font"]="matrix"
        if type(self.wireless["show_empty"]) is not bool: self.wireless["show_empty"]=False
        brightness=self.wireless["inactive_brightness"]
        if type(brightness) is not int or not 0<=brightness<=100: self.wireless["inactive_brightness"]=0
        for key in ("text_color","indicator_color"):
            if not isinstance(self.wireless[key],str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",self.wireless[key]):
                self.wireless[key]=WIRELESS_DEFAULTS[key]
        self.profile=validate_profile(self.load("profile.json",{"icon":"initial","image":None}))
        self.inputs = self.load("inputs.json", {id: {"factory_name": factory, "original_name": None, "current_name": None, "last_applied_name": None, "enabled": True} for id, (_, factory) in SELECTORS.items()})
        self.mappings = self.load("mappings.json", DEFAULT_MAPS)
        legacy_schema=self.settings.get("mapping_schema")!=2
        legacy_glyph_used=any(isinstance(v,str) and ("\x12" in v or "\x13" in v or "[DD]" in v) for table in self.mappings.values() for v in table.values())
        if legacy_schema:
            if (directory/"mappings.json").exists():
                if not (directory/"mappings-pre-0.2.3.json").exists(): self.save("mappings-pre-0.2.3.json",self.mappings)
                self.mappings=migrate_maps(self.mappings,self.settings.get("name_limit",10))
            self.settings["mapping_schema"]=2
        if self.settings.get("defaults_revision")!=1:
            if (directory/"mappings.json").exists() and not (directory/"mappings-pre-0.2.4.json").exists():
                self.save("mappings-pre-0.2.4.json",self.mappings)
            self.mappings=upgrade_defaults(self.mappings)
            self.settings["defaults_revision"]=1
        # Repair persisted glyph labels without ever writing native bytes.
        pending=set(self.settings.get("glyph_repair_pending",[]))
        old_inputs=copy.deepcopy(self.inputs)
        for id,item in self.inputs.items():
            for key in ("original_name","current_name","last_applied_name"):
                value=item.get(key)
                if isinstance(value,str) and ("\x12" in value or "\x13" in value or (legacy_schema and "[DD]" in value)):
                    pending.add(id); item[key]=safe_legacy_label(value,convert_marker=legacy_schema)
        if old_inputs!=self.inputs and not (directory/"inputs-pre-0.2.3.json").exists():
            self.save("inputs-pre-0.2.3.json",old_inputs)
        if legacy_schema and (legacy_glyph_used or pending): pending.update(SELECTORS)
        self.settings["glyph_repair_pending"]=sorted(pending)
        for table in self.mappings.values():
            for name,label in list(table.items()):
                if isinstance(label,str) and ("\x12" in label or "\x13" in label):
                    table[name]=safe_legacy_label(label) or "DD"
        for k, v in DEFAULT_SETTINGS.items(): self.settings.setdefault(k,v)
        if not valid_audio_interval(self.settings["audio_poll_seconds"]):
            self.settings["audio_poll_seconds"]=DEFAULT_SETTINGS["audio_poll_seconds"]
        # Existing saved configurations retain the old one-second option.
        # Invalid manually edited timing values cannot produce an endless hold.
        if self.settings["show_original_before_switch"] and self.settings["show_display_type_briefly"]:
            self.settings["show_display_type_briefly"]=False
        for key in ("original_name_seconds","display_type_seconds"):
            if type(self.settings[key])!=int or not 1<=self.settings[key]<=MAX_DISPLAY_SECONDS:
                self.settings[key]=DEFAULT_SETTINGS[key]
        for name, data in (("inputs.json",self.inputs),("mappings.json",self.mappings),("config.json",self.settings)): self.save(name,data)
    def update_wireless(self,changes):
        with self.lock:
            updated=wireless_settings(changes,self.wireless)
            if updated!=self.wireless:
                updated["revision"]+=1
                updated["updated_at_ms"]=time.time_ns()//1_000_000
                self.save("wireless.json",updated)
                self.wireless=updated
            return self.wireless.copy()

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
                mode=0o600 if name in ("auth.json","profile.json") else 0o666 & ~runtime_umask()
                os.chmod(tmp,mode)
                os.replace(tmp,path)
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
    def snapshot(self):
        with self.lock: return copy.deepcopy({"settings":self.settings,"inputs":self.inputs,"mappings":self.mappings})

def valid_label(value, limit=10):
    if not isinstance(value,str) or not value.strip() or not value.isprintable() or len(value.rstrip().encode("utf-8"))>limit:
        raise ValueError(f"Names must contain printable text (1–{limit} UTF-8 bytes; no control characters)")
    return value.rstrip()

def mapping_label(kind,name,label,limit):
    # A full source or factory name is a display label, not a receiver write.
    if label and label in (name,FACTORY_NAMES[kind].get(name),DEFAULT_MAPS[kind].get(name)):
        return valid_label(label,512)
    return valid_label(label,limit)

def receiver_alias(label,limit):
    # Automatic writes only. Never send FLD control bytes or rewrite saved mappings.
    label=label.replace("◗◖","DD").replace("Dꓷ","DD").replace("DԀ","DD")
    if not label.isascii() or not label.isprintable(): return None
    return label[:min(limit,9)].rstrip() or None

def decode_display(value,*,native=False):
    # Keep the receiver's cell positions for painting, not for write decisions.
    if not isinstance(value,str) or len(value)>256 or not re.fullmatch(r"(?:[0-9a-fA-F]{2})+",value):
        return ""
    text=bytes.fromhex(value).decode("utf-8","replace").strip("\x00")
    if not text.strip(): return ""
    # Only the adjacent pair has a known graphical meaning. Never pass other
    # controls, including isolated halves, to the browser as display commands.
    text=re.sub(r"\x12\x13|[\x00-\x1f\x7f-\x9f]",lambda m: m[0] if m[0]=="\x12\x13" else "�",text)
    return text if native else text.strip()

def normal_display(display, name, width=14):
    name,display = name.strip(),display.strip()
    if not name: return False
    if display == name or re.fullmatch(re.escape(name)+r"\s+[+-]?\d+(?:\.\d+)?",display): return True
    # The receiver budgets bytes, not Unicode code points, alongside volume.
    encoded=name.encode("utf-8")
    for n in range(1,7):
        split=width-n
        if split<=0 or len(display)<n: continue
        prefix=encoded[:split].ljust(split,b" ").decode("utf-8","replace")
        if re.fullmatch(r"[+-]?\d{1,3}(?:\.\d)?",display[-n:]) and display[:-n]==prefix: return True
    return False

def mapped(value,mappings,kind="listening_modes"):
    canonical=canonical_name(value,kind)
    if canonical is not None: return mappings.get(canonical)
    return next((label for key,label in mappings.items() if normalize(key)==normalize(value)),None) if normalize(value) else None

def wireless_label(value, mappings, kind):
    """Use the selected mapping without applying the receiver's write limit."""
    if not value: return ""
    name=canonical_name(value,kind) or value
    label=mapped(value,mappings[kind],kind)
    if not label: return ""
    # Only add the logo to known built-in Dolby labels. Custom text is literal.
    if label==name: return label
    if name.startswith("Dolby ") and label in (FACTORY_NAMES[kind].get(name),DEFAULT_MAPS[kind].get(name)):
        return "\x12\x13 "+label
    return label

def desired_label(audio, mappings, priority):
    fields=audio.removeprefix("IFA").split(",")
    if len(fields)>4 and pure_audio(fields[4]): return None
    if len(fields)<2 or normalize(fields[1]) in ("","na","none","unknown"): return None
    if priority=="CODEC": return mapped(fields[1],mappings["audio_codecs"],"audio_codecs")
    return mapped(fields[4] if len(fields)>4 else "",mappings["listening_modes"],"listening_modes")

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
        payload=b"!1"+command.encode("utf-8")+b"\r"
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
    def display(self): return decode_display(self.send("FLDQSTN")[3:])
    def rename(self,id,target):
        target=valid_label(target)
        self.send("sNMCSL"+SELECTORS[id][0]+"NM"+target,write=True)
        if self.name(id).strip()!=target: raise RuntimeError("Name write could not be verified")

class ReceiverEventPending(Exception):
    """A new receiver event must be handled before any further command."""

class PushReceiver(Receiver):
    """One TCP session; preserve unrelated messages while awaiting a reply."""
    def __init__(self,host,port):
        super().__init__(host,port)
        self.sock=socket.create_connection((host,port),timeout=3)
        if self.sock.family in (socket.AF_INET,socket.AF_INET6):
            self.sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        self.buffer=bytearray()
        self.events=deque()
        self.last_audio_at=time.monotonic()
        self.values={}
        self.names={}
        self.closed=False
        self.verifying_write=False
        self.on_frame=None

    def close(self):
        self.closed=True
        try: self.sock.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.sock.close()

    def read_message(self,timeout):
        deadline=time.monotonic()+timeout
        while not self.closed:
            if len(self.buffer)>=16:
                magic,hlen,size,_,_=struct.unpack(">4sIIB3s",self.buffer[:16])
                if magic!=b"ISCP" or not 16<=hlen<=256 or size>1048576:
                    raise ValueError("Invalid eISCP frame")
                if len(self.buffer)>=hlen+size:
                    raw=bytes(self.buffer[hlen:hlen+size])
                    del self.buffer[:hlen+size]
                    result=raw.decode("utf-8","replace").rstrip("\x1a\r\n")
                    if result.startswith("!1"):
                        message=result[2:]
                        if self.on_frame is not None: self.on_frame(message)
                        return message
                    continue
            remain=deadline-time.monotonic()
            if remain<=0: return None
            self.sock.settimeout(remain)
            try: chunk=self.sock.recv(65536)
            except socket.timeout: return None
            if not chunk: raise ConnectionError("Receiver closed connection")
            self.buffer.extend(chunk)
        raise ConnectionError("Receiver session closed")

    def remember(self,message,notify=False):
        key=message[:3]
        if message.startswith("sNMCSL"):
            for id,(selector,_) in SELECTORS.items():
                prefix="sNMCSL"+selector+"NM"
                if message.startswith(prefix): self.names[id]=message[len(prefix):]; break
            return
        # Name and discovery replies are not spontaneous audio/display events.
        if key not in PANEL_REPORTS and key not in ("SLI","IFA","IFV","FLD","LMD","MVL","AMT","DIF","OSD","PWR"): return
        if key=="IFA": self.last_audio_at=time.monotonic()
        changed=self.values.get(key)!=message
        if changed and key in ("SLI","LMD","IFV"): self.values.pop("IFA",None)
        self.values[key]=message
        if notify and (changed or key in ("OSD","DIF")):
            self.events.append(message)

    def observed(self,code):
        # Cached unsolicited updates are the primary source of state; only
        # fetch missing values during a bounded event evaluation.
        return self.values.get(code) or self.send(code+"QSTN")

    def observed_display(self):
        return decode_display(self.observed("FLD")[3:])

    def observed_name(self,id):
        return self.names.get(id) or self.name(id)

    def receive(self,timeout=0.25):
        message=self.read_message(timeout)
        if message is not None: self.remember(message,notify=True)
        return message is not None

    def rename(self,id,target):
        target=valid_label(target)
        if self.events: raise ReceiverEventPending("Receiver activity arrived before rename")
        self.verifying_write=True
        try:
            # The name query is the acknowledgement. Do not wait for an
            # optional FLD echo, and never repeat a write on a stale readback.
            self.transmit("sNMCSL"+SELECTORS[id][0]+"NM"+target)
            deadline=time.monotonic()+1
            while self.name(id).strip()!=target:
                remaining=deadline-time.monotonic()
                if remaining<=0: raise RuntimeError("Name write could not be verified")
                time.sleep(min(0.05,remaining))
        finally:
            self.verifying_write=False

    def transmit(self,command):
        if self.closed: raise ConnectionError("Receiver session closed")
        if self.events and not self.verifying_write:
            raise ReceiverEventPending("Receiver activity arrived before query")
        payload=b"!1"+command.encode("utf-8")+b"\r"
        self.sock.settimeout(4)
        self.sock.sendall(struct.pack(">4sIIB3s",b"ISCP",16,len(payload),1,b"\0"*3)+payload)

    def send(self,command,expected=None,write=False):
        self.transmit(command)
        if write: return
        deadline=time.monotonic()+4
        prefix=expected or command[:3]
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError("Response timed out: "+command[:3])
            message=self.read_message(remaining)
            if message is None: raise TimeoutError("Response timed out: "+command[:3])
            if message.startswith(prefix):
                self.remember(message)
                return message
            self.remember(message,notify=True)

class Manager:
    def __init__(self,store):
        self.store=store; self.logbuf=deque(maxlen=300); self.status={"connected":False,"model":"Onkyo","power":"unknown","active":None,"display":"","audio_format":"","listening_mode":"","output_channels":"","volume":"","message":"Waiting for receiver","operation":"waiting"}; self.actions=queue.Queue(maxsize=25)
        self.transport_discovered=False; self.last_status=None; self.identity=None; self.loglock=threading.Lock(); self.glyph_checked=set()
        self.routine_notes=set()
        self.shutdown_dimmer=None
        self.pending_test=None; self.preview=None; self.control_generation=0
        self.stable_key=None; self.stable_reads=0
        self.transport=None
        self.event_due=None; self.event_budget=0; self.menu_busy=False; self.power_off=False
        self.last_event_time=0
        self.display_wakeup=0
        self.clear_wake()
        self.original_transition=None; self.last_write_started=0
        self.brief_display=None; self.brief_seen=None
        self.control_request=None; self.control_inputs=dict(CONTROL_INPUTS)
        self.mode_overlay_until=0; self.mode_overlay_modes=set()
        self.overlay_due=None
        self.blank_due=None; self.blank_retries=0
        self.audio_retries=0; self.notice_until=0; self.volume_notice_until=0
        self.wireless_audio_due=None; self.wireless_audio_retries=0; self.mode_readback=False
        self.state_condition=threading.Condition(); self.state_revision=0
        self.capture_until=0
        self.dimmer_queried=False
        self.reconnect_display=None
        self.pure_until=None; self.pure_message=""; self.pure_raw=""
    def clear_wake(self):
        self.wake_until=0
        self.wake_due={}
        self.wake_line=None

    def wake_read_pending(self,r,code):
        # During startup, let the normal receive loop handle replies and pushes.
        # A missing status must not block FLD updates or tear down the socket.
        if not self.wake_until or not isinstance(r,PushReceiver): return False
        if code!="PWR" and code in r.values: return False
        now=time.monotonic()
        if now>=self.wake_due.get(code,0):
            r.transmit(code+"QSTN")
            self.wake_due[code]=now+WAKE_RETRY
        if code!="PWR":
            self.event_due=min(self.wake_until,self.wake_due[code])
            self.event_budget=max(1,self.event_budget)
        return True

    def reset_panel_reports(self):
        self.dimmer_queried=False
        for key in ("dimmer","ZPW","PW3","sleep","speaker_route","network_link","usb_ports","net_title","video_input"):
            self.status.pop(key,None)

    def state_changed(self):
        with self.state_condition:
            self.state_revision+=1
            self.state_condition.notify_all()

    def wait_for_state(self,revision,timeout):
        with self.state_condition:
            self.state_condition.wait_for(lambda:self.state_revision!=revision,timeout)
            return self.state_revision

    def reset_observation(self):
        self.stable_key=None; self.stable_reads=0
    def cancel_tests(self):
        # Caller holds store.lock. A written preview is cleaned up on a safe poll.
        self.pending_test=None
        self.original_transition=None
        if self.preview: self.preview["until"]=0
        self.control_generation+=1
        self.reset_observation()
        self.note("Receiver monitoring paused" if self.store.settings["paused"] else "Waiting for a safe receiver reading","paused" if self.store.settings["paused"] else "settling")
    def stop_communication(self):
        # Caller holds store.lock. Disconnect; preview cleanup is deferred until Resume.
        self.cancel_tests()
        self.clear_wake()
        self.control_request=None
        self.clear_mode_overlay()
        while not self.actions.empty():
            try: self.actions.get_nowait()
            except queue.Empty: break
        self.menu_busy=False
        self.event_due=None
        self.reconnect_display=None
        self.event_budget=0
        self.blank_due=self.wireless_audio_due=self.pure_until=None
        self.mode_readback=False
        if self.transport:
            self.transport.close()
            self.transport=None
        self.status.update(connected=False,power="unknown",active=None,display="",display_hex="",
                           panel_audio=[],audio_format="",listening_mode="",output_channels="",volume="",volume_until=0,
                           muted=None,wifi=False,auto_standby=None)
        self.reset_panel_reports()
        self.note("Receiver monitoring paused","paused")

    def update_wireless(self,changes):
        return self.store.update_wireless(changes)

    def manual_work(self):
        return self.control_request is not None or self.pending_test is not None or not self.actions.empty() or (
            self.preview is not None)

    def queue_control(self,data):
        # Caller holds store.lock. Only allow specific main-zone commands.
        if self.store.settings["paused"]: raise ValueError("Resume receiver monitoring first")
        if not self.store.settings["host"]: raise ValueError("Set receiver IP in Settings")
        if self.control_request is not None: raise ValueError("A receiver control is already pending")
        action=data.get("action"); value=data.get("value")
        if action=="power" and value in ("on","standby"):
            command="PWR01" if value=="on" else "PWR00"
        elif action=="input" and isinstance(value,str) and value in self.control_inputs:
            command="SLI"+value
        elif action=="remote" and isinstance(value,str) and value in REMOTE_KEYS:
            if set(data)!={"action","value"}: raise ValueError("Main-zone remote keys only")
            if not self.status.get("connected") or self.status.get("power")!="on":
                raise ValueError("Receiver must be connected and powered on")
            command=REMOTE_KEYS[value]
        elif action=="listening-mode" and isinstance(value,str):
            fields=self.status.get("panel_audio") or []
            source=mode_source(self.status.get("active"),fields)
            if not self.status.get("connected") or self.status.get("power")!="on" or not source:
                raise ValueError("Receiver audio source is not available")
            if data.get("source")!=source: raise ValueError("Audio source changed; choose a listening mode again")
            options=compatible_modes(fields)
            if value not in options: raise ValueError("Listening mode is not compatible with the current source")
            command="LMD"+options[value]
        else: raise ValueError("Invalid receiver control")
        self.control_request={"command":command,"expires":time.monotonic()+15,
                              "address":(self.store.settings["host"],self.store.settings["port"])}
        if action=="remote":
            # A key is momentary. Never replay a stale volume step or toggle.
            self.control_request.update(remote=True,expires=time.monotonic()+1)
            self.status["control_result"]=""
            self.log("Remote key queued: "+command)
            return
        if action=="listening-mode":
            self.control_request.update(mode=value,source=source,sent=False)
            self.status["control_result"]=""
        self.original_transition=None
        self.control_generation+=1
        self.log("Receiver control queued: "+command)

    def process_control(self,r,settings):
        with self.store.lock:
            request=self.control_request
            if request is None: return False
            if time.monotonic()>=request["expires"]:
                self.control_request=None; self.log("Receiver control expired"); return True
            if request["address"]!=(settings["host"],settings["port"]) or request["address"]!=(self.store.settings["host"],self.store.settings["port"]):
                self.control_request=None; self.log("Receiver control cancelled: address changed"); return True
            command=request["command"]
        if "mode" in request:
            return self.process_mode_control(r,settings,request)
        if request.get("remote"):
            return self.process_remote_key(r,request)
        try:
            # Explicit user controls are not automatic rename operations.
            # Use the existing connection and never retry an unconfirmed write.
            if command=="PWR00": self.clear_wake()
            if command=="PWR01" and self.power_off and isinstance(r,PushReceiver):
                # Power On is a write, never a retry. Only query its status.
                r.transmit(command)
                now=time.monotonic()
                self.clear_wake()
                self.wake_until=now+WAKE_WINDOW
                self.wake_due["PWR"]=now+WAKE_RETRY
                self.note("Waiting for receiver power-on confirmation","settling")
                with self.store.lock:
                    if self.control_request is request: self.control_request=None
                return True
            reply=r.send(command)
            if reply!=command: raise RuntimeError("Receiver returned "+repr(reply))
            if command.startswith("SLI"):
                r.values.pop("FLD",None); r.values.pop("IFA",None)
                self.menu_busy=False
            self.handle_push(reply,time.monotonic(),settings,self.store.snapshot()["inputs"])
            if command.startswith("SLI") and not self.power_off:
                self.schedule_event(time.monotonic())
            self.log("Receiver control confirmed: "+command)
        except ReceiverEventPending:
            # No command was transmitted; drain the pending event first.
            raise
        except Exception as e:
            with self.store.lock:
                if self.control_request is request:self.control_request=None
            self.log("Receiver control not confirmed: "+command+" ("+str(e)+")")
            raise
        else:
            with self.store.lock:
                if self.control_request is request:self.control_request=None
            self.state_changed()
            return True

    def process_remote_key(self,r,request):
        command=request["command"]
        with self.store.lock:
            if self.control_request is not request: return True
            if self.power_off or not self.status.get("connected") or self.status.get("power")!="on":
                self.control_request=None
                self.log("Remote key cancelled: receiver not on")
                return True
            try:
                # Menu keys may not echo, and a step returns a value, not the
                # command. Let the normal push path handle SLI/MVL/AMT/IFA/FLD.
                r.transmit(command)
            except ReceiverEventPending:
                raise  # Nothing was sent; drain the pending event first.
            except Exception:
                self.control_request=None
                self.log("Remote key delivery unconfirmed: "+command)
                raise
            self.control_request=None
            self.wake_pure(time.monotonic())
            if command.startswith("LMD"):
                # The receiver chooses the next compatible mode, not OCD.
                self.start_mode_overlay(time.monotonic(),compatible_modes(self.status.get("panel_audio") or []))
                r.values.pop("IFA",None)
                if not self.menu_busy: self.schedule_event(time.monotonic())
            self.log("Remote key sent: "+command)
            return True

    def clear_mode_overlay(self):
        self.mode_overlay_until=0; self.mode_overlay_modes=set(); self.overlay_due=None; self.notice_until=0; self.volume_notice_until=0

    def start_mode_overlay(self,now,modes):
        self.mode_overlay_until=now+MODE_TRANSITION_SECONDS
        self.mode_overlay_modes=set(modes)

    def classify_mode_overlay(self,display,now):
        # A volume notice can arrive on either side of MVL, without an LMD.
        volume=now<max(self.status.get("volume_until",0),self.volume_notice_until) and re.fullmatch(r"Vol(?:ume)?\s*[+\-−]?\d{1,3}(?:\.\d)?(?:\s*dB)?",display,re.I)
        notice=now<self.notice_until and mode_overlay_matches(display,[reported_mode(self.status.get("panel_audio") or [])])
        if not volume and not notice and (now>=self.mode_overlay_until or not mode_overlay_matches(display,self.mode_overlay_modes)):
            self.overlay_due=None
            return False
        self.menu_busy=False
        self.overlay_due=now+MODE_VERIFY_INTERVAL
        self.event_due=None
        self.note("Receiver notification; waiting for normal display","settling")
        return True

    def process_mode_control(self,r,settings,request):
        def finish(message,confirmed=False):
            with self.store.lock:
                if self.control_request is request:
                    self.control_request=None
                    self.status["control_result"]=message
            self.log(message)
            if confirmed and not self.power_off and self.overlay_due is None:
                self.schedule_event(time.monotonic())
            self.state_changed()
            return True
        try:
            if not request["sent"]:
                # Recheck the actual signal immediately before writing, so a
                # stale dropdown cannot change a newly selected source.
                active=r.send("SLIQSTN")[3:].upper()
                fields=r.send("IFAQSTN")[3:].split(",")
                if mode_source(active,fields)!=request["source"] or request["mode"] not in compatible_modes(fields):
                    if active!=self.status.get("active"):
                        self.handle_push("SLI"+active,time.monotonic(),settings,self.store.snapshot()["inputs"])
                    self.handle_push("IFA"+",".join(fields),time.monotonic(),settings,self.store.snapshot()["inputs"])
                    return finish("Listening mode not applied: audio source changed")
                with self.store.lock:
                    if self.control_request is not request: return True
                self.start_mode_overlay(time.monotonic(),[request["mode"]])
                # LMD echoes are optional and cannot confirm a source-dependent
                # mode. Let the receiver loop process IFA pushes immediately.
                r.transmit(request["command"])
                r.values.pop("IFA",None)
                request["sent"]=True
                request["verify_until"]=time.monotonic()+MODE_TRANSITION_SECONDS
                request["next_verify"]=time.monotonic()+CONTROL_WAKE_INTERVAL
                self.state_changed()
                return True
            if self.status.get("active")!=request["source"][0]:
                return finish("Listening mode not confirmed: audio source changed")
            pushed=r.values.get("IFA")
            if not pushed and time.monotonic()<request["next_verify"]: return True
            message=pushed or r.send("IFAQSTN")
            # Consume only this observation. A later push may supersede it
            # before the next timed verification, including without an echo.
            r.values.pop("IFA",None)
            fields=message[3:].split(",")
            self.handle_push(message,time.monotonic(),settings,self.store.snapshot()["inputs"])
            actual=reported_mode(fields)
            source=mode_source(self.status.get("active"),fields)
            if source:
                # A temporarily missing sample rate or channel count isn't a
                # new signal. Wait for the original signal to be fully reported.
                if any(old and new and old!=new for old,new in zip(request["source"],source)):
                    return finish("Listening mode not confirmed: audio source changed")
                if all(not old or new==old for old,new in zip(request["source"],source)) and actual==request["mode"]:
                    active=r.send("SLIQSTN")[3:].upper()
                    if active!=request["source"][0]:
                        self.handle_push("SLI"+active,time.monotonic(),settings,self.store.snapshot()["inputs"])
                        return finish("Listening mode not confirmed: audio source changed")
                    r.values["IFA"]=message
                    return finish("Listening mode confirmed: "+request["mode"],True)
            if time.monotonic()>=request["verify_until"]:
                if source: r.values["IFA"]=message
                if not source:
                    self.status.update(panel_audio=[],audio_format="",listening_mode="",output_channels="")
                return finish("Listening mode not confirmed: receiver reports "+(fields[4] if source else "unknown"))
            request["next_verify"]=time.monotonic()+MODE_VERIFY_INTERVAL
            return True
        except ReceiverEventPending:
            # The transport raises this only before transmitting a command.
            # Once sent, resume verification without sending another LMD.
            raise
        except Exception as e:
            return finish("Listening mode not confirmed: "+str(e))

    def schedule_event(self,now,*,fresh=True):
        self.event_due=now
        if fresh: self.event_budget=3

    def track_display(self,display,now,raw=""):
        # A blank FLD is not proof that a menu closed. Retry only twice
        # per blank interval, then wait for the next receiver event.
        self.status.update(display=display,display_hex=raw.upper() if display else "")
        if display:
            self.blank_due=None; self.blank_retries=0
        elif self.blank_due is None and self.blank_retries<2:
            self.blank_due=now+MODE_VERIFY_INTERVAL

    def pushed_display_normal(self,display,settings,inputs):
        active=self.status.get("active")
        item=inputs.get(active,{})
        # Use the most recently verified/reported input name, not arbitrary
        # factory aliases that could also appear in setup screens.
        name=item.get("current_name") or item.get("last_applied_name") or item.get("original_name") or item.get("factory_name")
        return bool(name and normal_display(display,name,settings["display_width"]))

    def wake_pure(self,now,message="",raw=""):
        if pure_audio(self.status.get("listening_mode","")):
            self.pure_until=now+3
            self.pure_message=message
            self.pure_raw=raw

    def enter_pure(self,now):
        if not pure_audio(self.status.get("listening_mode","")):
            self.status.update(listening_mode="Pure Audio",display="",display_hex="",volume_until=0)
            self.wake_pure(now)
        self.clear_mode_overlay()
        self.blank_due=None; self.wireless_audio_due=None
        self.event_due=None; self.reset_observation()

    def record_panel_audio(self,fields,now=None):
        mode=fields[4] if len(fields)>4 else ""
        if pure_audio(mode):
            self.enter_pure(time.monotonic() if now is None else now)
        elif pure_audio(self.status.get("listening_mode","")):
            if normalize(mode) in ("","na","none","unknown"): return
            self.pure_until=None
            self.status.update(display="",display_hex="")
            self.blank_retries=0
            if self.transport: self.transport.values.pop("FLD",None)

        # Only presentation uses partial reports. Source checks and writes
        # continue to require the live, complete receiver readings.
        if usable_audio(fields) or pure_audio(mode): self.clear_wake()
        self.status.update(panel_audio=fields,audio_format=fields[1] if len(fields)>1 else "",
                           listening_mode=fields[4] if len(fields)>4 else "",
                           output_channels=fields[5] if len(fields)>5 else "")

    def handle_push(self,message,now,settings,inputs):
        try: return self._handle_push(message,now,settings,inputs)
        finally: self.state_changed()

    def _handle_push(self,message,now,settings,inputs):
        if self.store.settings["paused"]: return
        code=message[:3]; value=message[3:]
        if self.power_off and code!="PWR":
            if self.wake_until and code=="FLD": self.wake_line=message
            return
        if code in ("OSD","DIF"): self.wake_pure(now)
        if code in ("SLI","PWR"):
            self.wireless_audio_due=None; self.wireless_audio_retries=0
        if code in PANEL_REPORTS:
            panel_report(self.status,code,value)
            return
        if code=="SLI":
            if self.original_transition and self.original_transition[0]!=value.upper(): self.original_transition=None
            if self.status.get("active")!=value.upper():
                self.brief_seen=None; self.clear_mode_overlay()
                self.status.pop("net_title",None)
                self.status.pop("video_input",None)
                self.blank_due=None; self.blank_retries=0
                # The first input report can arrive after the startup FLD.
                if not (self.wake_until and self.status.get("active") is None):
                    self.status.update(display="",display_hex="")
                self.audio_retries=0
                if pure_audio(self.status.get("listening_mode","")):
                    self.wake_pure(now)
                    self.status.update(panel_audio=[],audio_format="",output_channels="",control_result="")
                else:
                    self.status.update(panel_audio=[],audio_format="",listening_mode="",output_channels="",control_result="")
            self.status["active"]=value.upper()
            if self.menu_busy and self.pushed_display_normal(self.status["display"],settings,inputs):
                self.menu_busy=False
        elif code=="IFV":
            video=value.split(",")
            self.status["video_input"]=video[0] if (len(video)>1 and video[0].upper().startswith("HDMI")
                and normalize(video[1]) not in ("","na","none","unknown","nosignal")) else ""
        elif code=="IFA":
            fields=value.split(",")
            if usable_audio(fields): self.audio_retries=0
            if usable_audio(fields) and not self.status.get("display") and self.blank_due is None and self.blank_retries>=2:
                # A new signal can follow a long blank interval.
                self.blank_retries=0; self.track_display("",now)
            pure=len(fields)>4 and pure_audio(fields[4])
            self.mode_readback=False
            if usable_audio(fields) or pure:
                self.wireless_audio_due=None; self.wireless_audio_retries=0
            elif now<self.mode_overlay_until and settings["dynamic_naming"]:
                # Keep the last valid status through a bounded DSP transition.
                return
            elif self.wireless_audio_retries<2 and self.wireless_audio_due is None:
                self.wireless_audio_due=now+MODE_VERIFY_INTERVAL
            previous_mode=reported_mode(self.status.get("panel_audio") or [])
            self.record_panel_audio(fields,now)
            if usable_audio(fields) and settings["dynamic_naming"] and settings["menu_protection"]:
                mode=reported_mode(fields)
                if mode in MODE_COMMANDS and mode!=previous_mode:
                    self.notice_until=now+3
                    if self.menu_busy and not self.pushed_display_normal(self.status["display"],settings,inputs):
                        self.classify_mode_overlay(self.status["display"],now)
        elif code=="FLD":
            display=decode_display(value)
            previous=self.status.get("display","")
            self.track_display(display,now,value)
            if pure_audio(self.status.get("listening_mode","")):
                self.blank_due=None
                if display and display!=previous:
                    self.wake_pure(now,display,value)
                return
            standby=re.fullmatch(r"AUTO\s*ST(?:BY|ANDBY)\s*[:=]?\s*(ON|OFF)",display,re.I)
            if standby: self.status["auto_standby"]=standby[1].upper()=="ON"
            if not settings["dynamic_naming"] and not self.manual_work():
                self.menu_busy=False; self.overlay_due=None
                self.note("Monitoring receiver updates; dynamic input naming is off","monitoring"); return
            if settings["menu_protection"] and inputs.get(self.status.get("active"),{}).get("current_name"):
                if not self.pushed_display_normal(display,settings,inputs):
                    if self.classify_mode_overlay(display,now): return
                    self.menu_busy=True; self.event_due=None; self.reset_observation()
                    self.note(f"Menu protection: pushed display busy ({display!r}); waiting for receiver update","menu_protection")
                    return
                was_busy=self.menu_busy or self.overlay_due is not None; self.menu_busy=False
                self.overlay_due=None
                if was_busy and self.transport: self.transport.values.pop("IFA",None)
                if not was_busy:
                    if self.event_due is not None: self.schedule_event(now,fresh=False)
                    return
        elif code=="PWR":
            if value not in ("00","01"): return
            was_off=self.power_off
            if was_off and self.wake_until and value=="00": return
            self.power_off=value=="00"
            if self.power_off: self.clear_wake()
            if self.power_off and not was_off:
                self.shutdown_dimmer=self.status.get("dimmer")
            elif not self.power_off:
                self.shutdown_dimmer=None
            if was_off and not self.power_off:
                self.display_wakeup+=1
                if self.wake_until: self.log("Receiver control confirmed: PWR01")
                self.wake_until=now+WAKE_WINDOW
            self.status["power"]="standby" if self.power_off else "on"
            if self.power_off: self.reconnect_display=None
            if self.power_off:
                self.network_queried=False; self.transport_discovered=False
                self.reset_panel_reports()
                self.blank_due=None; self.blank_retries=0
                self.pure_until=None
                self.status.update(active=None,display="",display_hex="",audio_format="",listening_mode="",output_channels="",panel_audio=[],muted=None,volume="",volume_until=0,wifi=False,auto_standby=None)
                self.menu_busy=False
                self.clear_mode_overlay()
                self.original_transition=None
                self.brief_seen=None
                self.event_due=None; self.reset_observation()
                self.note("Receiver standby; waiting for power-on update")
                return
            if was_off:
                self.audio_retries=0
                self.menu_busy=False
                self.status["active"]=None
                if self.transport:
                    for key in ("FLD","SLI","IFA","LMD","MVL",*PANEL_REPORTS): self.transport.values.pop(key,None)
                    if self.wake_line:
                        self.transport.remember(self.wake_line,notify=True)
                self.wake_line=None
        elif code=="MVL":
            previous=self.status.get("volume","")
            if re.fullmatch(r"[0-9A-Fa-f]{2}",value) and re.fullmatch(r"[0-9A-Fa-f]{2}",previous) and value.upper()!=previous.upper():
                self.status["volume_until"]=now+3
            if self.menu_busy and settings["dynamic_naming"] and re.fullmatch(r"[0-9A-Fa-f]{2}",value):
                self.volume_notice_until=now+3
                self.classify_mode_overlay(self.status["display"],now)
            self.status["volume"]=value
            if self.status.get("volume_until")==now+3:
                level=volume_db(self.status)
                self.wake_pure(now,"Volume   "+level if level else "")
        elif code=="AMT":
            muted={"00":False,"01":True}.get(value)
            if muted is not None and self.status.get("muted") is not None and muted!=self.status["muted"]:
                self.wake_pure(now,"Muting" if muted else "")
            self.status["muted"]=muted
        if code=="LMD":
            self.wireless_audio_retries=0
            self.wireless_audio_due=now+MODE_VERIFY_INTERVAL if value not in ("11","N/A") else None
            # A mode notification alone carries no speaker information.
            # Allow one readback on a normal display if no IFA accompanies it.
            self.mode_readback=self.wireless_audio_due is not None
        if code=="LMD" and value!="11":
            # LMD is a notification, not a complete IFA report. Preserve
            # indicators and metadata until a new valid report arrives.
            modes=[name for name,cmd in MODE_COMMANDS.items() if cmd==value]
            if modes:
                if pure_audio(self.status.get("listening_mode","")):
                    self.pure_until=None
                    self.status.update(listening_mode="",display="",display_hex="",panel_audio=[],output_channels="",audio_format="")
                    if self.transport: self.transport.values.pop("FLD",None)
                self.start_mode_overlay(now,modes)
                if self.menu_busy and self.classify_mode_overlay(self.status["display"],now): return
        if code=="LMD" and value=="11":
            self.enter_pure(now)
            self.note("Pure Audio; waiting for receiver updates","menu_protection"); return
        if code=="IFA" and pure_audio(self.status["listening_mode"]):
            self.blank_due=None; self.clear_mode_overlay()
            self.event_due=None; self.reset_observation()
            self.note("Pure Audio; waiting for receiver updates","menu_protection"); return
        if self.menu_busy or self.power_off or self.overlay_due is not None: return
        if code in ("SLI","IFA","IFV","LMD","PWR","FLD"):
            self.reset_observation(); self.schedule_event(now)
            if code=="IFA" and not usable_audio(fields): self.event_due=now+MODE_VERIFY_INTERVAL
        elif code in ("MVL","AMT","DIF","OSD") and self.event_due is not None:
            # Defer already-pending work during remote operation. Volume-only
            # changes must not trigger a new audio interrogation.
            self.reset_observation(); self.schedule_event(now,fresh=False)

    def follow_up(self,now,settings):
        """Bounded settling, preview and restore checks."""
        if self.menu_busy or self.power_off or self.overlay_due is not None: return
        if self.event_due is not None and self.event_due>now: return
        operation=self.status.get("operation")
        if self.preview is not None and self.preview["until"]>now:
            self.event_due=self.preview["until"]
            self.event_budget=3
        elif self.brief_display is not None and operation=="display_brief":
            self.event_due=max(now,self.brief_display["until"])
            self.event_budget=3
        elif self.original_transition is not None and operation=="transition":
            self.event_due=max(now,self.original_transition[2])
            self.event_budget=3
        elif (operation=="settling" or self.preview is not None or self.pending_test is not None or not self.actions.empty()) and self.event_budget>0:
            self.event_due=now
        elif operation=="monitoring":
            self.note("Monitoring receiver-pushed updates","monitoring")

    def queue_test(self,action):
        # Caller holds store.lock. Latest test replaces an unexecuted test.
        if self.store.settings["paused"]: raise ValueError("Resume receiver monitoring first")
        self.original_transition=None
        self.pending_test={**action,"expires":time.monotonic()+TEST_WAIT_SECONDS}
        self.control_generation+=1
        self.note("Test queued; waiting for a stable receiver display","testing")
    def audio_key(self,active,audio):
        # Track both codec and listening mode even when only one is displayed.
        fields=audio[3:].split(",")
        return (active,tuple(x.strip().casefold() for x in fields[:6]))
    def observe(self,key):
        if key==self.stable_key: self.stable_reads+=1
        else: self.stable_key=key; self.stable_reads=1
        return self.stable_reads>=2
    def set_capture(self,enabled):
        if type(enabled) is not bool: raise ValueError("Expected capture enabled or disabled")
        with self.loglock:
            self.capture_until=time.monotonic()+180 if enabled else 0
        self.log("FLD capture started (3 minutes maximum)" if enabled else "FLD capture stopped")

    def capture_frame(self,message):
        # Observe incoming frames before duplicate suppression, including replies.
        # No socket operations, disk writes or credentials in this diagnostic.
        if not self.capture_until or message[:3] not in ("FLD","IFA","LMD","MVL","DIM"): return
        with self.loglock:
            if time.monotonic()>=self.capture_until: return
            line=message[:260]
            if line.startswith("FLD"):
                line+=" "+repr(decode_display(line[3:],native=True))
            elif not line.isprintable(): line=repr(line)
            self.logbuf.append({"time":time.strftime("%Y-%m-%d %H:%M:%S"),"message":"RX "+line})
        self.state_changed()

    def log(self,text):
        print(text,flush=True)
        with self.loglock: self.logbuf.append({"time":time.strftime("%Y-%m-%d %H:%M:%S"),"message":text})
        self.state_changed()
    def note(self,text,operation="waiting"):
        self.status.update(message=text,operation=operation)
        # Repeated receiver updates cycle between these notes even when nothing changes.
        # Keep live status current without filling the log with the same cycle.
        routine=text in ("Monitoring receiver updates; dynamic input naming is off",
                         "Monitoring receiver-pushed updates","Waiting for receiver audio confirmation")
        if not routine: self.routine_notes.clear()
        if text!=self.last_status and text not in self.routine_notes:
            if routine: self.routine_notes.add(text)
            self.log(text)
        else: self.state_changed()
        self.last_status=text
    def discover(self,r,host):
        try:
            raw=r.send("NRIQSTN")[3:]; root=ET.fromstring(raw[raw.index("<"):].replace("\x12\x13","DD"))
            reported=auto_standby_report(root)
            if reported is not None: self.status["auto_standby"]=reported
            model=root.find(".//model")
            if model is not None and model.text: self.status["model"]=model.text
            with self.store.lock:
                changed=False; available={}
                for el in root.findall(".//selector"):
                    id=el.get("id","").upper(); name=el.get("name")
                    if re.fullmatch(r"[0-9A-F]{2}",id) and name and el.get("value","1") in ("1","2"):
                        try: main_zone=int(el.get("zone","01"),16)&1
                        except ValueError: main_zone=False
                        if main_zone: available[id]=CONTROL_INPUTS.get(id,name)
                    if id in self.store.inputs and name and self.store.inputs[id]["original_name"] is None:
                        self.store.inputs[id]["original_name"]=safe_legacy_label(name,convert_marker=False); changed=True
                if available:self.control_inputs=available
                if changed:self.store.save("inputs.json",self.store.inputs)
            self.identity=host
        except Exception as e: self.note("Input discovery unavailable: "+str(e))
    def update_name(self,r,id,target,settings,active,expected=None,generation=None):
        if isinstance(r,PushReceiver) and settings["menu_protection"]:
            live_display=r.display()
            self.track_display(live_display,time.monotonic(),r.values.get("FLD","")[3:])
            if not self.pushed_display_normal(live_display,settings,self.store.snapshot()["inputs"]):
                if self.classify_mode_overlay(live_display,time.monotonic()): return False
                self.menu_busy=True; self.reset_observation()
                self.note(f"Menu protection: display busy ({live_display!r}); waiting for receiver update","menu_protection"); return False
        field=r.name(id); current=field.strip()
        with self.store.lock:
            item=self.store.inputs[id]
            if item["original_name"] is None or item["current_name"]!=current:
                if item["original_name"] is None: item["original_name"]=safe_legacy_label(current,convert_marker=False)
                item["current_name"]=current; self.store.save("inputs.json",self.store.inputs)
        if current==target: return True
        # Check the input and complete audio state again immediately before writing.
        if r.send("SLIQSTN")[3:].upper()!=active:
            self.reset_observation(); self.note("Input changed; waiting for stability","settling"); return False
        if expected is not None and self.audio_key(active,r.send("IFAQSTN"))!=expected[0]:
            self.reset_observation(); self.note("Audio changed; waiting for stability","settling"); return False
        if settings["menu_protection"]:
            active_name=current if active==id else r.name(active).strip() if active in SELECTORS else ""
            display=r.display()
            if isinstance(r,PushReceiver): self.track_display(display,time.monotonic(),r.values.get("FLD","")[3:])
            if not normal_display(display,active_name,settings["display_width"]) or (expected is not None and display!=expected[1]):
                if not normal_display(display,active_name,settings["display_width"]):
                    if self.classify_mode_overlay(display,time.monotonic()): return False
                    self.menu_busy=True
                    self.reset_observation(); self.note(f"Menu protection: display busy ({display!r}); renaming suspended","menu_protection")
                else:
                    self.reset_observation(); self.note("Display changed; waiting for stability","settling")
                return False
        with self.store.lock:
            if self.store.settings["paused"] or (generation is not None and generation!=self.control_generation): return False
            self.last_write_started=time.monotonic()
            r.rename(id,target)
            item=self.store.inputs[id]; item["current_name"]=target; item["last_applied_name"]=target; self.store.save("inputs.json",self.store.inputs)
        if isinstance(r,PushReceiver) and active==id:
            # If the receiver does not push its own rename display, the old
            # cached FLD text must not be treated as the next menu state.
            cached=decode_display(r.values.get("FLD","")[3:])
            if not normal_display(cached,target,settings["display_width"]):
                r.values.pop("FLD",None)
                # Some receivers update the name silently. Fetch the actual
                # display once instead of leaving the previous text onscreen.
                self.schedule_event(time.monotonic())
        self.reset_observation()
        self.log(f"Input {id}: {current!r} -> {target!r} (verified)"); return True
    def repair_glyph_names(self,r,settings,active,expected=None,generation=None):
        # Check the active input once per process and any known affected inputs.
        # Only rewrite a name actually containing the old control bytes; respect setup menus.
        pending=set(settings.get("glyph_repair_pending",[]))
        for id in sorted(pending | ({active} if active not in self.glyph_checked else set()),key=lambda id:id!=active):
            if id not in SELECTORS: continue
            try:
                current=r.name(id).strip()
                if "\x12" in current or "\x13" in current:
                    target=safe_legacy_label(current) or SELECTORS[id][1][:10]
                    if not self.update_name(r,id,target,settings,active,expected=expected,generation=generation): continue
                    self.log(f"Recovered unsafe legacy input name on {id}")
                self.glyph_checked.add(id)
                if id in pending:
                    with self.store.lock:
                        self.store.settings["glyph_repair_pending"]=[x for x in self.store.settings.get("glyph_repair_pending",[]) if x!=id]
                        self.store.save("config.json",self.store.settings)
            except Exception as e: self.note("Legacy name recovery pending: "+str(e))

    def brief_type(self,r,settings,active,item,current,target,expected,generation,now):
        """Show each selected alias once, then restore the saved original name."""
        enabled=settings["show_display_type_briefly"]
        pending=self.brief_display
        if not enabled: self.brief_seen=None
        # An input switch must not strand a temporary alias on the old input.
        # Restore only a name we wrote, never overwrite an unrelated manual edit.
        if pending and pending["id"]!=active:
            old=pending["id"]
            if r.name(old).strip()==pending["label"]:
                if not self.update_name(r,old,pending["original"],settings,active,expected=expected,generation=generation): return True
            self.brief_display=None
            self.note("Previous input restored; checking new input","settling")
            return True
        if not enabled:
            self.brief_display=None
            return False
        self.original_transition=None
        label=valid_label(target,settings["name_limit"]) if target and item["enabled"] else None
        selection=(active,settings["priority"],label)
        if label is None: self.brief_seen=None
        if pending:
            if current!=pending["label"]:
                # A different stored name is not ours to restore.
                self.brief_display=None; pending=None
            elif label is not None and selection!=pending["selection"] and label!=pending["label"]:
                # A genuinely new selected alias replaces the old one and
                # starts its own hold rather than flashing the original between them.
                pass
            elif now>=pending["until"] or not item["enabled"]:
                if label==pending["label"]: self.brief_seen=selection
                if not self.update_name(r,active,pending["original"],settings,active,expected=expected,generation=generation): return True
                self.brief_display=None
                self.note("Input name restored","monitoring")
                return True
            else:
                if label==pending["label"]: self.brief_seen=selection
                self.note("Showing mapped name briefly","display_brief")
                return True
        if label is None:
            self.note("No recognized audio; waiting" if item["enabled"] else "Monitoring; automatic naming disabled for this input","waiting" if item["enabled"] else "monitoring")
            return True
        if selection==self.brief_seen:
            self.note("Monitoring","monitoring")
            return True
        original=self.store.snapshot()["inputs"][active]["original_name"]
        if original is None: original=safe_legacy_label(current,convert_marker=False)
        try: original=valid_label(original,settings["name_limit"])
        except ValueError:
            self.note("Original input name unavailable; brief display skipped","waiting")
            return True
        if label==original:
            # No visible difference; restore a previous alias if necessary.
            if pending and current!=original:
                if not self.update_name(r,active,original,settings,active,expected=expected,generation=generation): return True
            self.brief_display=None; self.brief_seen=selection
            self.note("Monitoring","monitoring")
            return True
        if current!=label:
            if not self.update_name(r,active,label,settings,active,expected=expected,generation=generation): return True
        with self.store.lock:
            # Preserve cleanup information even if a pause or settings save
            # arrived just after the verified write.
            self.brief_display={"id":active,"label":label,"original":original,"selection":selection,
                                "until":time.monotonic()+settings["display_type_seconds"]}
            self.brief_seen=selection
        self.note("Showing mapped name briefly","display_brief")
        return True

    def poll(self,r=None):
        try: return self._poll(r)
        finally: self.state_changed()

    def _poll(self,r=None):
        with self.store.lock:
            if self.store.settings["paused"] or (isinstance(r,PushReceiver) and r.closed): return
            cfg=self.store.snapshot(); generation=self.control_generation
        settings=cfg["settings"]
        automatic_paused=not settings["dynamic_naming"]
        if not settings["host"]:
            self.status["connected"]=False; self.note("Set receiver IP in Settings"); return
        if r is None: r=Receiver(settings["host"],settings["port"])
        # Check the display first in push mode. Do not send status/name commands
        # while a known active input's display is occupied by a receiver menu.
        first_display=None; observed_current=None; audio=None
        pushed=isinstance(r,PushReceiver)
        if pushed and settings["menu_protection"] and (settings["dynamic_naming"] or self.manual_work()):
            if self.wake_read_pending(r,"FLD"): return
            first_display=r.observed_display()
            self.track_display(first_display,time.monotonic(),r.values.get("FLD","")[3:])
            if not first_display:
                # Pure Audio can already be selected on startup. A blank
                # display still blocks all writes, even if IFA is unavailable.
                if self.wake_read_pending(r,"IFA"): return
                audio=r.observed("IFA")
                fields=audio[3:].split(",")
                if len(fields)>4 and pure_audio(fields[4]):
                    self.record_panel_audio(fields)
                    self.note("Pure Audio; display renaming suspended","menu_protection"); return
            active_known=self.status.get("active")
            if active_known in SELECTORS and cfg["inputs"][active_known].get("current_name") and not self.pushed_display_normal(first_display,settings,cfg["inputs"]):
                self.status["display"]=first_display
                if self.classify_mode_overlay(first_display,time.monotonic()): return
                self.menu_busy=True; self.reset_observation()
                self.note(f"Menu protection: display busy ({first_display!r}); waiting for receiver update","menu_protection"); return
        if self.wake_read_pending(r,"SLI"): return
        active=(r.observed("SLI") if pushed else r.send("SLIQSTN"))[3:].upper()
        if pushed and settings["menu_protection"] and (settings["dynamic_naming"] or self.manual_work()):
            self.status["active"]=active
            if active not in SELECTORS:
                self.note("Unsupported active input"); return
            observed_current=r.observed_name(active).strip()
            if not normal_display(first_display or "",observed_current,settings["display_width"]):
                self.status["display"]=first_display or ""
                if self.classify_mode_overlay(first_display or "",time.monotonic()): return
                with self.store.lock:
                    self.store.inputs[active]["current_name"]=observed_current
                    self.store.save("inputs.json",self.store.inputs)
                self.menu_busy=True; self.reset_observation()
                self.note(f"Menu protection: display busy ({first_display!r}); waiting for receiver update","menu_protection"); return
        # A read-only monitor needs the physical line even with no source codec.
        # Publish readbacks before IFA can defer this pass. Do not change the
        # guarded naming path or treat a retained frame as a live readback.
        if pushed and automatic_paused and not self.manual_work():
            self.status.update(connected=True,active=active)
            if first_display is None:
                if self.wake_read_pending(r,"FLD"): return
                first_display=r.observed_display()
                self.track_display(first_display,time.monotonic(),r.values.get("FLD","")[3:])
            self.state_changed()
        if not audio and self.wake_read_pending(r,"IFA"): return
        audio=audio or (r.observed("IFA") if pushed else r.send("IFAQSTN")); fields=audio[3:].split(",")
        if not usable_audio(fields) and time.monotonic()<self.mode_overlay_until and not (len(fields)>4 and pure_audio(fields[4])):
            # Never rename based on a transient/incomplete signal.
            if pushed: r.values.pop("IFA",None)
            self.note("Waiting for receiver audio confirmation","settling")
            # Bound retries to this DSP transition.
            self.event_due=min(self.mode_overlay_until,time.monotonic()+MODE_VERIFY_INTERVAL)
            self.event_budget=3
            return
        # IFA replies to queries bypass the push handler. Publish each
        # reported field before incomplete audio can defer the next pass.
        self.record_panel_audio(fields)
        if pure_audio(self.status["listening_mode"]):
            self.note("Pure Audio; display renaming suspended","menu_protection"); return
        if pushed and not usable_audio(fields) and self.audio_retries<2:
            # A brief no-signal report may be the only push at playback stop.
            # Re-read IFA, never write from an incomplete report.
            self.audio_retries+=1
            r.values.pop("IFA",None)
            self.event_due=time.monotonic()+MODE_VERIFY_INTERVAL
            self.note("Waiting for receiver audio confirmation","settling")
            return
        if usable_audio(fields): self.audio_retries=0
        self.status.update(connected=True,active=active)
        try:
            display=first_display if first_display is not None else (r.observed_display() if pushed else r.display())
            if pushed: self.track_display(display,time.monotonic(),r.values.get("FLD","")[3:])
            else: self.status.update(display=display,display_hex="")
        except Exception:
            if pushed: self.track_display("",time.monotonic())
            else: self.status["display"]=""
        if automatic_paused and not self.manual_work():
            self.note("Monitoring receiver updates; dynamic input naming is off","monitoring"); return
        if self.identity!=settings["host"] or (pushed and not self.transport_discovered):
            if self.identity!=settings["host"]:
                self.identity=settings["host"]; self.glyph_checked.clear(); self.reset_observation()
            self.transport_discovered=True
            self.discover(r,settings["host"])
        now=time.monotonic()
        with self.store.lock:
            if generation!=self.control_generation: return
            if self.pending_test and now>=self.pending_test["expires"]:
                self.pending_test=None; self.log("Test expired before the receiver was ready")
            pending=self.pending_test
            preview=copy.copy(self.preview)
        if active not in SELECTORS or active not in cfg["inputs"]:
            self.reset_observation(); self.note("Unsupported active input"); return
        item=cfg["inputs"][active]
        current=observed_current if observed_current is not None else (r.observed_name(active) if pushed else r.name(active)).strip()
        key=self.audio_key(active,audio)
        display=self.status["display"]
        expected=(key,display)
        if settings["menu_protection"] and not normal_display(display,current,settings["display_width"]):
            if self.classify_mode_overlay(display,time.monotonic()): return
            self.menu_busy=True; self.reset_observation(); self.note(f"Menu protection: display busy ({display!r}); renaming suspended","menu_protection"); return
        self.menu_busy=False
        if pushed and item.get("current_name")!=current:
            with self.store.lock:
                saved=self.store.inputs[active]
                saved["current_name"]=current
                if saved["original_name"] is None: saved["original_name"]=safe_legacy_label(current,convert_marker=False)
                self.store.save("inputs.json",self.store.inputs)
        # A normal pushed display plus the live input/audio/display guard
        # below is sufficient for automatic naming. Do not require a second
        # pass over the same cached values, especially after a menu closes.
        immediate=pushed and pending is None and preview is None and self.actions.empty()
        stable=self.observe((key,display if settings["menu_protection"] else ""))
        target=desired_label(audio,cfg["mappings"],settings["priority"])
        if target:
            target=receiver_alias(target,settings["name_limit"])
        if not stable and not immediate:
            self.note("Waiting for two stable receiver readings","settling"); return

        # Manual previews never change the persistent pause setting.
        if pending and pending.get("active_test") and pending["id"]!=active:
            with self.store.lock:
                if self.pending_test is pending: self.pending_test=None
            self.log("Test cancelled: active input changed"); pending=None
        if preview and (now>=preview["until"] or active!=preview["active"] or (pending and pending["id"]!=preview["id"])):
            # For an active, enabled input with a recognized alias, normal automation
            # replaces the preview directly. Otherwise restore its pre-test name.
            direct=(preview["id"]==active and not automatic_paused and item["enabled"] and target is not None and not pending and not settings["show_display_type_briefly"])
            try:
                label=valid_label(target,settings["name_limit"]) if direct else preview["previous"]
                if not self.update_name(r,preview["id"],label,settings,active,expected=expected,generation=generation): return
            except Exception as e:
                self.log("Test cleanup failed: "+str(e)); self.reset_observation(); return
            with self.store.lock:
                if generation!=self.control_generation: return
                self.preview=None
            self.note("Monitoring" if direct else "Test finished; previous name restored","monitoring" if direct else "settling"); return
        if pending:
            with self.store.lock:
                if generation!=self.control_generation or self.pending_test is not pending: return
                self.pending_test=None
            try:
                id=pending["id"]; previous=preview["previous"] if preview else r.name(id).strip()
                # Keep cleanup information even if the write succeeds but readback fails.
                with self.store.lock:
                    if generation!=self.control_generation: return
                    self.preview={"id":id,"previous":previous,"active":active,"until":now+TEST_SECONDS}
                ok=self.update_name(r,id,pending["name"],settings,active,expected=expected,generation=generation)
                if not ok:
                    with self.store.lock:
                        if self.preview: self.preview["until"]=0
                    self.log("Test not applied; receiver changed or was busy"); return
                with self.store.lock:
                    if generation==self.control_generation and self.preview: self.preview["until"]=time.monotonic()+TEST_SECONDS
                self.note("Testing name for 10 seconds","testing"); return
            except Exception as e:
                with self.store.lock:
                    if self.preview: self.preview["until"]=0
                self.reset_observation(); self.note("Test failed: "+str(e),"test_failed"); return
        if preview:
            self.note("Testing name; waiting for cleanup","testing"); return

        if not automatic_paused: self.repair_glyph_names(r,settings,active,expected=expected,generation=generation)
        if self.stable_reads==0 or (not immediate and self.stable_reads<2):
            self.note("Receiver name changed; rechecking current state","settling"); return
        # Restore requests are explicit. Process one changed input per safe poll;
        # after a rename, the receiver must settle again before the next write.
        if not self.actions.empty():
            try:
                action=self.actions.get_nowait()
                remaining=action.get("remaining",list(SELECTORS) if action["id"]=="all" else [action["id"]])
                while remaining:
                    id=remaining[0]
                    original=self.store.snapshot()["inputs"][id]["original_name"]
                    if original:
                        changed=r.name(id).strip()!=original
                        if not self.update_name(r,id,valid_label(original,settings["name_limit"]),settings,active,expected=expected,generation=generation): break
                        remaining=remaining[1:]
                        if changed: break
                    else: remaining=remaining[1:]
                if remaining:
                    self.actions.put_nowait({**action,"remaining":remaining})
            except Exception as e: self.log("Action failed: "+str(e))
            return
        if not automatic_paused and self.brief_type(r,settings,active,item,current,target,expected,generation,now): return
        if automatic_paused or not item["enabled"]:
            self.original_transition=None
            self.note("Monitoring; automatic naming disabled for this input","monitoring"); return
        if not target:
            self.original_transition=None
            self.note("No recognized audio; waiting","waiting"); return
        label=valid_label(target,settings["name_limit"])
        if pushed and current==label:
            self.original_transition=None
            self.note("Monitoring","monitoring"); return
        if pushed and settings["show_original_before_switch"]:
            # Use the user's saved original, never the receiver's factory alias.
            # On first use the existing capture path records the actual name.
            original=self.store.snapshot()["inputs"][active]["original_name"]
            if original is None: original=safe_legacy_label(current,convert_marker=False)
            try: original=valid_label(original,settings["name_limit"])
            except ValueError: original=None
            if original and original!=label:
                transition=self.original_transition
                if not transition or transition[:2]!=(active,original) or current!=original:
                    started=time.monotonic()
                    if current!=original:
                        if not self.update_name(r,active,original,settings,active,expected=expected,generation=generation): return
                        started=time.monotonic()
                    with self.store.lock:
                        if generation!=self.control_generation: return
                        self.original_transition=(active,original,started+settings["original_name_seconds"])
                    self.note("Showing original input name before audio name","transition"); return
                if now<transition[2]:
                    self.note("Showing original input name before audio name","transition"); return
            else: self.original_transition=None
        else: self.original_transition=None
        updated=self.update_name(r,active,label,settings,active,expected=expected,generation=generation)
        if updated:
            self.original_transition=None
            self.note("Monitoring","monitoring")
    def refresh_audio(self,transport):
        # A codec can change on the same HDMI input without a push. Only
        # changed readings go through the normal event and write guards.
        previous=transport.values.get("IFA")
        reply=transport.send("IFAQSTN")
        fields=reply[3:].split(",")
        if not usable_audio(fields) and not (len(fields)>4 and pure_audio(fields[4])):
            # A temporary N/A must not replace the last usable observation.
            if previous is None or any(msg[:3] in ("SLI","LMD","IFV","PWR") for msg in transport.events):
                transport.values.pop("IFA",None)
            else:
                transport.values["IFA"]=previous
            return
        current=self.status.get("panel_audio") or []
        if fields[:6]!=current[:6]:
            # Preserve the order of any menu/power events received in send().
            transport.events.append(reply)

    def run(self,stop_event=None):
        # Pushes and explicit commands take priority over idle audio checks.
        seen_generation=-1; retry_at=0; address=None; retry_delay=0.5; connected_at=0
        while stop_event is None or not stop_event.is_set():
            with self.store.lock:
                cfg=self.store.snapshot(); settings=cfg["settings"]; generation=self.control_generation
                if self.control_request and time.monotonic()>=self.control_request["expires"]:
                    self.log("Receiver control expired before connection was ready"); self.control_request=None
                manual=self.manual_work()
                if self.pending_test and time.monotonic()>=self.pending_test["expires"]:
                    self.pending_test=None; self.log("Test expired before the receiver was ready")
                    manual=self.manual_work()
                transport=self.transport
                if settings["paused"] and (transport or self.status["operation"]!="paused"):
                    self.stop_communication()
            if settings["paused"]:
                address=None; retry_at=0; seen_generation=-1
                time.sleep(0.25)
                continue
            now=time.monotonic()
            wanted=(settings["host"],settings["port"])
            if not wanted[0]:
                self.reconnect_display=None
                if transport:
                    transport.close()
                    with self.store.lock:
                        if self.transport is transport: self.transport=None
                address=None; self.event_due=None; self.event_budget=0
                self.status["connected"]=False
                self.note("Set receiver IP in Settings")
                time.sleep(0.25); continue
            if address and wanted!=address: self.reconnect_display=None
            if transport and (transport.closed or wanted!=address):
                transport.close()
                with self.store.lock:
                    if self.transport is transport: self.transport=None
                transport=None
            try:
                if transport is None:
                    if now<retry_at:
                        time.sleep(min(0.25,retry_at-now)); continue
                    transport=PushReceiver(*wanted)
                    transport.on_frame=self.capture_frame
                    with self.store.lock:
                        if self.store.settings["paused"] or generation!=self.control_generation:
                            transport.close()
                            continue
                        self.transport=transport
                    connected_at=time.monotonic()
                    address=wanted; self.status["connected"]=True
                    self.network_queried=False; self.transport_discovered=False
                    self.blank_due=None; self.blank_retries=0; self.reset_panel_reports(); self.audio_retries=0
                    self.wireless_audio_due=None; self.wireless_audio_retries=0
                    self.pure_until=None
                    self.status.update(active=None,power="unknown",panel_audio=[],muted=None,volume="",volume_until=0,wifi=False,auto_standby=None,display="",display_hex="",audio_format="",listening_mode="",output_channels="")
                    self.clear_wake()
                    self.menu_busy=False; self.power_off=False; self.original_transition=None; self.reset_observation()
                    self.clear_mode_overlay()
                    if self.brief_display is None: self.brief_seen=None
                    self.note("Connected; listening for receiver-pushed updates","waiting")
                    self.schedule_event(now)
                    seen_generation=generation
                # A user-requested save/resume/test triggers one new evaluation,
                # but never bypasses known menu protection.
                if generation!=seen_generation:
                    seen_generation=generation
                    if not self.menu_busy and not self.power_off:
                        if settings["dynamic_naming"]:
                            transport.names.clear()
                        self.reset_observation(); self.schedule_event(now)
                # Wake on an incoming frame or the next genuinely required
                # deadline. Drain queued frames before acting on audio so a
                # busy-display event in the same burst takes precedence.
                # The local socket timeout also bounds the audio timer's latency.
                timeout=CONTROL_WAKE_INTERVAL if self.event_due is None else max(0.001,min(CONTROL_WAKE_INTERVAL,self.event_due-time.monotonic()))
                request=self.control_request
                if request:
                    timeout=max(0.001,min(CONTROL_WAKE_INTERVAL,request.get("next_verify",0)-time.monotonic()))
                for due in (self.overlay_due,self.blank_due,self.wireless_audio_due,self.pure_until):
                    if due is not None: timeout=min(timeout,max(0.001,due-time.monotonic()))
                if transport.receive(timeout):
                    for _ in range(63):
                        if not transport.receive(0.001): break
                if transport.closed: continue
                while transport.events and not transport.closed:
                    message=transport.events.popleft()
                    # Use current stored input names after a verified rename.
                    latest=self.store.snapshot()
                    self.handle_push(message,time.monotonic(),latest["settings"],latest["inputs"])
                if transport.closed: continue
                now=time.monotonic()
                if self.control_request is not None:
                    if self.process_control(transport,settings): continue
                if self.wake_until and now>=self.wake_until:
                    if self.power_off:
                        self.note("Receiver control not confirmed: PWR01 (power-on timed out)","waiting")
                    self.clear_wake()
                if self.power_off and self.wake_read_pending(transport,"PWR"): continue
                if self.pure_until is not None and now>=self.pure_until:
                    self.pure_until=None; self.state_changed()
                if self.blank_due is not None and now>=self.blank_due and not self.power_off:
                    if pure_audio(self.status.get("listening_mode","")):
                        self.blank_due=None
                        continue
                    reply=transport.send("FLDQSTN")
                    self.blank_due=None; self.blank_retries+=1
                    self.handle_push(reply,time.monotonic(),settings,self.store.snapshot()["inputs"])
                    continue
                if self.wireless_audio_due is not None and now>=self.wireless_audio_due:
                    self.wireless_audio_due=None
                    # One mode readback, or bounded recovery for a blank display.
                    # Keep the existing bounded blank recovery; never probe menu text.
                    display=self.status.get("display","")
                    normal=self.mode_readback and self.pushed_display_normal(display,settings,self.store.snapshot()["inputs"])
                    self.mode_readback=False
                    if (not self.power_off and (not display or (normal and not self.menu_busy)) and not pure_audio(self.status.get("listening_mode",""))):
                        if self.wake_read_pending(transport,"IFA"): continue
                        self.wireless_audio_retries+=1
                        reply=transport.send("IFAQSTN")
                        self.handle_push(reply,time.monotonic(),settings,self.store.snapshot()["inputs"])
                        continue
                if self.overlay_due is not None and now>=self.overlay_due:
                    # Only probe a recognized, bounded mode notification.
                    # Any other busy display immediately restores menu protection.
                    reply=transport.send("FLDQSTN")
                    self.handle_push(reply,time.monotonic(),settings,self.store.snapshot()["inputs"])
                    continue
                if self.status["power"]=="unknown":
                    reply=transport.observed("PWR")
                    self.handle_push(reply,now,settings,self.store.snapshot()["inputs"])
                    if self.status["power"]=="unknown": raise RuntimeError("Power state unavailable")
                    if self.power_off: continue
                if not self.power_off and not self.network_queried and not self.menu_busy and not manual:
                    # One non-blocking query per wake; subsequent changes arrive as pushes.
                    if "NDS" not in transport.values: transport.transmit("NDSQSTN")
                    # Optional status is non-blocking: unsupported models
                    # may not answer. No retries or additional idle traffic.
                    for code in ("ZPW","PW3","SLP"):
                        if code not in transport.values: transport.transmit(code+"QSTN")
                    # Establish a baseline so the first volume adjustment also triggers.
                    if "MVL" not in transport.values: transport.transmit("MVLQSTN")
                    self.network_queried=True
                # Read once on enable or wake. The remote pushes subsequent DIM changes.
                if (self.network_queried and not self.dimmer_queried and self.store.wireless["dimmer_integration"]
                    and not self.power_off and not self.menu_busy and not manual and not transport.events):
                    if "dimmer" not in self.status: transport.transmit("DIMQSTN")
                    self.dimmer_queried=True
                if self.event_due is not None and now>=self.event_due and not self.menu_busy and self.overlay_due is None and not self.power_off and self.event_budget>0:
                    self.event_due=None; self.event_budget-=1
                    self.poll(transport)
                    if self.status["operation"]=="menu_protection":
                        # No periodic probes of an occupied display. A normal
                        # pushed FLD update re-enables processing.
                        self.event_due=None
                    else:
                        self.follow_up(time.monotonic(),settings)
                elif (self.event_due is None and not transport.events and not manual
                      and self.control_request is None and self.status["power"]=="on" and not self.wake_until
                      and not self.power_off and not self.menu_busy and self.overlay_due is None
                      and self.wireless_audio_due is None and not pure_audio(self.status.get("listening_mode",""))
                      and now-transport.last_audio_at>=settings["audio_poll_seconds"]):
                    self.refresh_audio(transport)
            except ReceiverEventPending:
                if self.store.settings["paused"] or (transport and transport.closed): continue
                self.reset_observation()
                self.schedule_event(time.monotonic(),fresh=False)
                self.note("Receiver activity; waiting for stability","settling")
            except Exception as e:
                intentionally_closed=transport is not None and transport.closed
                if transport: transport.close()
                with self.store.lock:
                    if self.transport is transport: self.transport=None
                    if self.store.settings["paused"] or intentionally_closed:
                        address=None; retry_at=0
                        continue
                address=None; self.event_due=None; self.event_budget=0; self.reset_observation()
                now=time.monotonic()
                if transport and now-connected_at>10: retry_delay=0.5
                # Retain the last known wireless frame briefly for presentation
                # only. Never use it as a live guard or replay a failed command.
                if self.status.get("power")=="on":
                    last=self.display_snapshot()
                    if last.get("power")=="on" and (last.get("display") or last.get("info")):
                        self.reconnect_display=(now+5,last)
                self.status["connected"]=False
                self.status["power"]="unknown"
                self.note("Receiver communication: "+str(e),"disconnected")
                retry_at=now+retry_delay
                retry_delay=min(5,retry_delay*2)
        if self.transport: self.transport.close(); self.transport=None
    def panel_status(self):
        # Presentation only: a fallback must never satisfy a live write guard.
        status=copy.deepcopy(self.status)
        if self.store.settings["paused"]:
            status.update(connected=False,power="unknown",active=None,display="",display_hex="",panel_audio=[],
                          audio_format="",listening_mode="",output_channels="",volume="",volume_until=0,muted=None,
                          operation="paused",message="Receiver monitoring paused",volume_db="",panel_indicators=[],panel_blink=[],
                          pure_audio=False,blackout=False,mirror_message=False)
            return status
        status["volume_db"]=volume_db(status)
        status["panel_indicators"]=panel_indicators(status,self.store.settings.get("auto_standby_fallback",False))
        status["panel_blink"]=network_lamps(status)[1] if status["power"]=="on" else []
        status["pure_audio"]=pure_audio(status.get("listening_mode",""))
        status["blackout"]=status["pure_audio"] and (self.pure_until is None or time.monotonic()>=self.pure_until)
        if status["pure_audio"]:
            status["mirror_message"]=True
            status["display"]="" if status["blackout"] else self.pure_message or "Pure Audio"
            if status["blackout"]:
                status["panel_indicators"]=[]; status["panel_blink"]=[]
            elif self.pure_raw:
                status["native_display"]=decode_display(self.pure_raw,native=True)
            return status
        item=self.store.inputs.get(status.get("active"),{})
        status["mirror_message"]=mirror_message(status,item,self.store.settings["display_width"])
        native=decode_display(status.get("display_hex"),native=True)
        # Ignore an outdated FLD after a blank, input change or live preflight.
        if native and native.strip()==status.get("display"):
            status["native_display"]=native
        if status.get("power")=="on" and not status.get("display") and not pure_audio(status.get("listening_mode","")):
            name=item.get("current_name") or item.get("last_applied_name") or item.get("original_name")
            if name:
                level=status["volume_db"]
                status["display"]=name+(" "+level if level else "")
        return status

    def display_snapshot(self):
        """Project the existing receiver state without reading the AVR or sending controls."""
        with self.store.lock:
            status=self.panel_status()
            wakeup=self.display_wakeup
            wireless=self.store.wireless.copy()
            mappings=self.store.mappings
            item=self.store.inputs.get(status.get("active"),{}).copy()
            mirror=status["mirror_message"]
        power=status.get("power") if status.get("connected") else "unknown"
        result={"power":power,"wakeup":wakeup}
        if self.reconnect_display and not self.store.settings["paused"]:
            until,last=self.reconnect_display
            # An audio-only packet isn't a replacement for a still-missing FLD.
            same_input=status.get("active") in (None,last.get("active"))
            if time.monotonic()<until and (power=="unknown" or
                    (power=="on" and same_input and not self.status.get("display") and
                     not pure_audio(status.get("listening_mode","")))):
                return {**last,"wireless":wireless,"reconnecting":True}
            self.reconnect_display=None
        if power=="standby" and wireless["dimmer_integration"] and self.shutdown_dimmer is not None:
            result.update(wireless=wireless,dimmer=self.shutdown_dimmer)
        if power!="on": return result
        result["version"]=VERSION
        result["wireless"]=wireless
        if "dimmer" in status: result["dimmer"]=status["dimmer"]
        result.update(pure_audio=status["pure_audio"],blackout=status["blackout"])
        if wireless.get("hide_volume") and wireless.get("mode") in ("listening","codec","info"):
            remaining=max(0,round((status.get("volume_until",0)-time.monotonic())*1000))
            if remaining:
                result["volume_ms"]=remaining
                result["volume_input"]=item.get("original_name") or item.get("current_name") or item.get("last_applied_name") or ""
        if "native_display" in status: result["native_display"]=status["native_display"]
        fields=status.get("panel_audio") or []
        def audio_text(value):
            return "" if normalize(value) in ("","na","none","unknown") else value.strip()
        raw=audio_text(status.get("audio_format",""))
        codec=canonical_name(raw,"audio_codecs") or raw
        # Preserve the transport when the AVR reports Atmos over a specific codec.
        if codec=="Dolby Atmos" and "/" in raw:
            carrier=raw.split("/",1)[1].strip()
            codec+=" / "+(canonical_name(carrier,"audio_codecs") or carrier)
        mode="Pure Audio" if status["pure_audio"] else audio_text(reported_mode(fields) if fields else status.get("listening_mode",""))
        # Keep canonical metadata for clients; the two Full views use their
        # respective saved labels. INFO uses the source, never the DSP mode.
        result["labels"]={"codec":wireless_label(raw,mappings,"audio_codecs"),
                          "listening":wireless_label(mode,mappings,"listening_modes")}
        result["info"]=info_codec_line(fields)
        if mirror and mode and mode_overlay_matches(status.get("display",""),[mode]):
            result["mode_notice"]=True
        original=item.get("original_name") or item.get("current_name")
        if original and not pure_audio(mode) and (not mirror or result.get("mode_notice")):
            level=status["volume_db"]
            result["fallback"]=original+(" "+level if level else "")
        result.update(connected=True, active=status.get("active"), display=status.get("display",""),
                      panel_indicators=status["panel_indicators"], panel_blink=status["panel_blink"], volume_db=status["volume_db"],
                      mirror_message=mirror, codec=codec, listening=canonical_name(mode,"listening_modes") or mode)
        return result

    def snapshot(self):
        with self.loglock:
            logs=list(self.logbuf)
            capturing=time.monotonic()<self.capture_until
        with self.store.lock:
            auth={"REQUIRE_AUTH":self.store.auth["REQUIRE_AUTH"],"AUTH_USER":self.store.auth["AUTH_USER"]}
            if self.store.auth.get("local_subnets"): auth["local_subnets"]=self.store.auth["local_subnets"].copy()
            status=self.panel_status()
            status["capturing"]=capturing
            audio=status.pop("panel_audio",[]) or []
            source=mode_source(status.get("active"),audio) if status.get("connected") and status.get("power")=="on" else None
            status["mode_source"]=source
            status["listening_modes"]=list(compatible_modes(audio)) if source else []
            status["current_listening_mode"]="Pure Audio" if status["pure_audio"] else reported_mode(audio) if audio else (canonical_name(status["listening_mode"],"listening_modes") or status["listening_mode"])
            status["test_active"]=self.pending_test is not None or (self.preview is not None and self.preview["until"]>time.monotonic())
            status["test_cleanup"]=self.preview is not None and self.preview["until"]<=time.monotonic()
            status["test_pending"]=self.pending_test is not None
            status["control_pending"]=self.control_request is not None
            status["pending_mode"]=(self.control_request or {}).get("mode")
            status["control_inputs"]={id:(self.store.inputs.get(id,{}).get("original_name") or label) for id,label in self.control_inputs.items()}
            profile=self.store.profile
            avatar=hashlib.sha256(profile["image"].encode()).hexdigest() if profile["image"] else None
            return {"profile":{"icon":profile["icon"],"avatar":avatar},"version":VERSION,"wireless":self.store.wireless.copy(),**self.store.snapshot(),"status":status,"logs":logs,"auth":auth,"factory_names":FACTORY_NAMES,"default_names":DEFAULT_MAPS}

def valid_audio_interval(value):
    return type(value)==int and 2<=value<=60

def validate_settings(data,existing):
    allowed=set(DEFAULT_SETTINGS); result={**existing,**{k:v for k,v in data.items() if k in allowed}}
    if not isinstance(result["host"],str) or len(result["host"])>253 or any(c.isspace() for c in result["host"]): raise ValueError("Invalid receiver host")
    if type(result["port"])!=int or not 1<=result["port"]<=65535: raise ValueError("Invalid receiver port")
    result.setdefault("audio_poll_seconds",DEFAULT_SETTINGS["audio_poll_seconds"])
    if not valid_audio_interval(result["audio_poll_seconds"]):
        raise ValueError("Audio polling interval must be a whole number of seconds (2–60)")
    result.pop("interval",None)  # ignore old configuration and backups
    result.pop("add_padding",None)
    result.pop("restore_no_audio",None)
    for key in ("show_original_before_switch","original_name_seconds","show_display_type_briefly","display_type_seconds"):
        result.setdefault(key,DEFAULT_SETTINGS[key])
    for key in ("original_name_seconds","display_type_seconds"):
        if type(result[key])!=int or not 1<=result[key]<=MAX_DISPLAY_SECONDS:
            raise ValueError("Display duration must be a whole number of seconds (1–300)")
    if result["show_original_before_switch"] and result["show_display_type_briefly"]:
        raise ValueError("Choose only one brief display option")
    if result["priority"] not in ("CODEC","LISTENING_MODE"): raise ValueError("Invalid display mode")
    if type(result["name_limit"])!=int or not 1<=result["name_limit"]<=10: raise ValueError("Name limit: 1–10")
    if type(result["display_width"])!=int or not 10<=result["display_width"]<=32: raise ValueError("Invalid display width")
    result.setdefault("auto_standby_fallback",False)
    result.setdefault("dynamic_naming",True)
    for key in ("show_original_before_switch","show_display_type_briefly","menu_protection","paused","dynamic_naming","auto_standby_fallback"):
        if type(result[key])!=bool: raise ValueError("Invalid boolean "+key)
    return result

def handler(manager):
    # Only opaque random tokens are sent to clients; session state stays in memory.
    # The store lock serializes login, revocation, and authenticated mutations.
    sessions = {}
    stream_slots=threading.BoundedSemaphore(24)
    class Handler(BaseHTTPRequestHandler):
        def session_token(self):
            try:
                cookies = SimpleCookie(self.headers.get("Cookie", ""))
                return cookies[SESSION_COOKIE].value if SESSION_COOKIE in cookies else ""
            except CookieError:
                return ""
        def local_access(self):
            with manager.store.lock:
                auth=manager.store.auth
                ranges=auth.get("local_subnets",())
                if not ranges or not auth["REQUIRE_AUTH"]: return False
            # Never grant a proxied request the trust of the proxy's LAN address.
            if any(k.lower().startswith(("x-forwarded-","cf-")) or k.lower() in ("forwarded","x-real-ip","via","true-client-ip") for k in self.headers):
                return False
            peer=ipaddress.ip_address(self.client_address[0])
            if peer.version==6 and peer.ipv4_mapped: peer=peer.ipv4_mapped
            return any(peer in ipaddress.ip_network(net) for net in ranges)

        def client_state(self):
            data=manager.snapshot()
            if self.local_access(): data["local_access"]=True
            return data

        def signed_in(self):
            with manager.store.lock:
                if not manager.store.auth["REQUIRE_AUTH"] or self.local_access(): return True
                token = self.session_token()
                if sessions.get(token, 0) > time.monotonic(): return True
                sessions.pop(token, None)
                return False
        def session_cookie(self, token="", max_age=0):
            # HTTPS reverse proxies normally set X-Forwarded-Proto; Cloudflare
            # also supplies CF-Visitor. Plain HTTP remains usable on trusted LANs.
            secure = self.headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower() == "https"
            try:
                secure = secure or json.loads(self.headers.get("CF-Visitor", "{}")).get("scheme") == "https"
            except (ValueError, AttributeError):
                pass
            return f"{SESSION_COOKIE}={token}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Strict" + ("; Secure" if secure else "")
        def respond(self,status,data,mime="application/json",headers=None):
            body=json.dumps(data).encode() if mime=="application/json" else data
            try:
                self.send_response(status); self.send_header("Content-Type",mime); self.send_header("Cache-Control","no-store"); self.send_header("X-Content-Type-Options","nosniff"); self.send_header("Content-Length",str(len(body)))
                for key,value in (headers or {}).items(): self.send_header(key,value)
                self.end_headers()
                if self.command!="HEAD": self.wfile.write(body)
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                pass  # A disconnected HTTP client must not disrupt receiver monitoring.
        def do_HEAD(self):
            self.do_GET()
        def redirect(self,path):
            return self.respond(303,b"","text/plain",{"Location":path})
        def unauthorized(self):
            return self.respond(401,{"error":"Sign in required"})
        def stream_state(self,display=False):
            snapshot=manager.display_snapshot if display else self.client_state
            if self.command=="HEAD":
                return self.respond(200,b"","text/event-stream; charset=utf-8")
            if not stream_slots.acquire(blocking=False):
                return self.respond(503,{"error":"Too many live connections; retry"})
            try:
                self.connection.settimeout(5)
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream; charset=utf-8")
                self.send_header("Cache-Control","no-cache, no-store, no-transform")
                self.send_header("X-Accel-Buffering","no")
                self.send_header("X-Content-Type-Options","nosniff")
                self.send_header("Connection","close")
                self.end_headers()
                self.close_connection=True
                previous=None; heartbeat=time.monotonic(); revision=-1
                while True:
                    if not self.signed_in():
                        self.wfile.write(b"event: auth\ndata: {}\n\n");self.wfile.flush();return
                    current=json.dumps(snapshot(),separators=(",",":"))
                    if current!=previous:
                        self.wfile.write(("event: state\ndata: "+current+"\n\n").encode());self.wfile.flush()
                        previous=current;heartbeat=time.monotonic()
                    elif time.monotonic()-heartbeat>=10:
                        self.wfile.write(b"event: ping\ndata: {}\n\n");self.wfile.flush();heartbeat=time.monotonic()
                    # Changes wake the stream immediately. The bounded timeout
                    # also checks session expiry and incidental local state.
                    revision=manager.wait_for_state(revision,1)
            except (OSError,ConnectionError): pass
            finally: stream_slots.release()

        def do_GET(self):
            path=urlsplit(self.path).path
            public={"/icon.png":("icon.png","image/png"),"/style.css":("style.css","text/css"),"/login.js":("login.js","application/javascript")}
            if path=="/login":
                if self.signed_in(): return self.redirect("/display" if urlsplit(self.path).query=="display" else "/")
                return self.respond(200,(WEB/"login.html").read_bytes(),"text/html; charset=utf-8")
            if path in public:
                file,mime=public[path]; return self.respond(200,(WEB/file).read_bytes(),mime)
            if not self.signed_in():
                if path=="/display": return self.redirect("/login?display")
                return self.redirect("/login") if path=="/" else self.unauthorized()
            if path=="/api/display": return self.respond(200,manager.display_snapshot())
            if path=="/api/display/events": return self.stream_state(display=True)
            if path=="/api/state": return self.respond(200,self.client_state())
            if path=="/api/events": return self.stream_state()
            if path=="/api/avatar":
                with manager.store.lock: image=manager.store.profile["image"]
                if image is None:return self.respond(404,{"error":"No profile picture"})
                return self.respond(200,base64.b64decode(image),"image/png")
            if path=="/api/export": return self.respond(200,manager.store.snapshot())
            files={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript"),"/banner.png":("banner.png","image/png")}
            files.update({"/display":("display.html","text/html; charset=utf-8"),
                          "/panel.js":("panel.js","application/javascript"),
                          "/receiver.js":("receiver.js","application/javascript"),
                          "/display.js":("display.js","application/javascript"),
                          "/vfd.js":("vfd.js","application/javascript"),
                          "/display.css":("display.css","text/css")})
            if path in files:
                file,mime=files[path]
                body=(WEB/file).read_bytes()
                if file=="display.html": body=body.replace(b"__OCD_VERSION__",VERSION.encode("ascii"))
                return self.respond(200,body,mime)
            return self.respond(404,{"error":"Not found"})
        def do_POST(self):
            path=urlsplit(self.path).path
            if path not in ("/api/login","/api/logout") and not self.signed_in(): return self.unauthorized()
            origin=self.headers.get("Origin")
            if self.headers.get("Sec-Fetch-Site")=="cross-site" or (origin and urlsplit(origin).netloc!=self.headers.get("Host")): return self.respond(403,{"error":"Cross-origin write rejected"})
            if not self.headers.get("Content-Type","").startswith("application/json"):return self.respond(415,{"error":"JSON required"})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=262144:raise ValueError("Invalid request length")
                data=json.loads(self.rfile.read(length)); path=urlsplit(self.path).path; store=manager.store
                if not isinstance(data,dict):raise ValueError("Expected object")
                if path=="/api/login":
                    token=None
                    with store.lock:
                        if not store.auth["REQUIRE_AUTH"]:
                            return self.respond(200,{"ok":True})
                        user,password=data.get("username"),data.get("password")
                        if isinstance(user,str) and isinstance(password,str) and len(user)<=128 and len(password)<=1024:
                            user_ok=hmac.compare_digest(user.encode(),store.auth["AUTH_USER"].encode())
                            password_ok=hmac.compare_digest(password.encode(),store.auth["AUTH_PSWD"].encode())
                            if user_ok and password_ok:
                                now=time.monotonic()
                                for expired,expiry in list(sessions.items()):
                                    if expiry<=now: sessions.pop(expired,None)
                                sessions.pop(self.session_token(),None)
                                if len(sessions)>=MAX_SESSIONS:
                                    sessions.pop(next(iter(sessions)))
                                token=secrets.token_urlsafe(32)
                                sessions[token]=now+SESSION_SECONDS
                    if token is None:
                        time.sleep(0.5)
                        return self.respond(401,{"error":"Invalid username or password"})
                    return self.respond(200,{"ok":True},headers={"Set-Cookie":self.session_cookie(token,SESSION_SECONDS)})
                with store.lock:
                    if path=="/api/logout":
                        sessions.pop(self.session_token(),None);manager.state_changed()
                        return self.respond(200,{"ok":True},headers={"Set-Cookie":self.session_cookie()})
                    if not self.signed_in(): return self.unauthorized()
                    if path=="/api/auth":
                        updated=validate_auth(data,store.auth)
                        changed=updated!=store.auth
                        store.save("auth.json",updated);store.auth=updated
                        if changed: sessions.clear()
                        manager.log("WebUI authentication settings updated")
                        return self.respond(200,{"ok":True},headers={"Set-Cookie":self.session_cookie()} if changed else None)
                    elif path=="/api/fld-capture":
                        if data.keys()!={"enabled"}: raise ValueError("Expected enabled")
                        manager.set_capture(data["enabled"])
                    elif path=="/api/wireless":
                        try: wireless=manager.update_wireless(data)
                        except OSError: return self.respond(500,{"error":"Could not save wireless settings"})
                    elif path=="/api/profile":
                        profile=validate_profile({"image":store.profile["image"],**data})
                        store.save("profile.json",profile);store.profile=profile
                    elif path=="/api/settings":
                        new=validate_settings(data,store.settings)
                        if new["host"]!=store.settings["host"] and any(v["original_name"] is not None for v in store.inputs.values()): raise ValueError("Receiver already has saved input names; use a separate configuration for a different receiver")
                        store.settings=new;store.save("config.json",store.settings)
                        if "paused" in data:
                            if new["paused"]: manager.stop_communication()
                            else: manager.cancel_tests()
                        else:
                            manager.control_generation+=1
                            if not new["dynamic_naming"]:
                                manager.original_transition=None
                                if not manager.manual_work():
                                    manager.menu_busy=False; manager.clear_mode_overlay()
                        if new["host"]!=manager.identity: manager.identity=None
                    elif path=="/api/inputs":
                        id=data["id"];item=store.inputs[id]
                        if "original_name" in data: item["original_name"]=valid_label(data["original_name"],store.settings["name_limit"])
                        if "enabled" in data:
                            if type(data["enabled"])!=bool:raise ValueError("Invalid enabled")
                            item["enabled"]=data["enabled"]
                        store.save("inputs.json",store.inputs);manager.control_generation+=1
                    elif path=="/api/mappings":
                        kind=data["kind"]; name=data["name"]
                        if kind not in store.mappings or not isinstance(name,str) or not name.strip() or len(name)>128:raise ValueError("Invalid mapping")
                        if kind=="listening_modes" and pure_audio(name): raise ValueError("Pure Audio turns off the display")
                        name=canonical_mapping_key(name,kind,store.mappings[kind])
                        if data.get("delete"):store.mappings[kind].pop(name,None)
                        else:store.mappings[kind][name]=mapping_label(kind,name,data["label"],store.settings["name_limit"])
                        store.save("mappings.json",store.mappings);manager.control_generation+=1
                    elif path=="/api/mappings-bulk":
                        updated=copy.deepcopy(store.mappings)
                        changes_by_kind=data.get("changes",{})
                        if not isinstance(changes_by_kind,dict): raise ValueError("Invalid mapping changes")
                        for kind,changes in changes_by_kind.items():
                            if kind not in updated or not isinstance(changes,dict): raise ValueError("Invalid mapping group")
                            for name,label in changes.items():
                                if name not in updated[kind]: raise ValueError("Mapping no longer exists: "+name)
                                if kind=="listening_modes" and pure_audio(name): raise ValueError("Pure Audio turns off the display")
                                updated[kind][name]=mapping_label(kind,name,label,store.settings["name_limit"])
                        store.save("mappings.json",updated);store.mappings=updated
                        manager.control_generation+=1
                    elif path in ("/api/default-mappings","/api/factory-mappings","/api/source-mappings"):
                        kind=data.get("kind")
                        if not isinstance(kind,str) or kind not in DEFAULT_MAPS or set(data)!={"kind"}:
                            raise ValueError("Select one mapping tab")
                        updated=copy.deepcopy(store.mappings)
                        if path=="/api/source-mappings":
                            updated[kind]={name:mapping_label(kind,name,name,store.settings["name_limit"])
                                           for name in updated[kind]}
                        else:
                            names=(DEFAULT_MAPS if path=="/api/default-mappings" else FACTORY_NAMES)[kind]
                            # Keep custom rows that have no corresponding template or factory name.
                            updated[kind].update(names)
                        store.save("mappings.json",updated)
                        store.mappings=updated;manager.control_generation+=1
                    elif path=="/api/import":
                        settings=validate_settings({**{k:DEFAULT_SETTINGS[k] for k in ("audio_poll_seconds","original_name_seconds","show_display_type_briefly","display_type_seconds")},**migrate_monitoring(data["settings"])},store.settings)
                        if settings["host"]!=store.settings["host"] and any(v["original_name"] is not None for v in store.inputs.values()): raise ValueError("Import cannot change a configured receiver host")
                        inputs=copy.deepcopy(store.inputs); mappings={}
                        legacy_import=data["settings"].get("mapping_schema")!=2
                        source_maps=migrate_maps(data["mappings"],settings["name_limit"]) if legacy_import else data["mappings"]
                        for id,item in data["inputs"].items():
                            if id not in inputs or type(item["enabled"])!=bool:raise ValueError("Invalid input")
                            inputs[id]["enabled"]=item["enabled"]
                            name=item.get("original_name")
                            inputs[id]["original_name"]=valid_label(safe_legacy_label(name,settings["name_limit"]) if legacy_import else name,settings["name_limit"]) if name is not None else None
                        for kind in ("listening_modes","audio_codecs"):
                            mappings[kind]={}
                            for key,value in source_maps[kind].items():
                                if not isinstance(key,str) or not key.strip() or len(key)>128:raise ValueError("Invalid mapping key")
                                if kind=="listening_modes" and pure_audio(key): continue
                                name=canonical_mapping_key(key,kind,mappings[kind])
                                mappings[kind][name]=mapping_label(kind,name,value,settings["name_limit"])
                        store.settings=settings;store.inputs=inputs;store.mappings=mappings
                        for name,value in (("config.json",settings),("inputs.json",inputs),("mappings.json",mappings)):store.save(name,value)
                        manager.identity=None;manager.control_generation+=1
                        if settings["paused"]: manager.stop_communication()
                        else: manager.cancel_tests()
                    elif path=="/api/receiver-control":
                        manager.queue_control(data)
                    elif path=="/api/action":
                        if store.settings["paused"]: raise ValueError("Resume receiver monitoring first")
                        data.pop("active_test",None)
                        data.pop("remaining",None)
                        id=data["id"]; action=data["action"]
                        if action not in ("restore","test") or (id not in ("all","active") and id not in SELECTORS) or (id=="all" and action!="restore") or (id=="active" and action!="test"):raise ValueError("Invalid action")
                        if action=="test":
                            data["name"]=valid_label(data["name"],store.settings["name_limit"])
                            data.pop("add_padding",None)  # ignore requests from older WebUI
                            if id=="active":
                                if not manager.status["connected"] or manager.status["active"] not in SELECTORS: raise ValueError("No supported active input")
                                if pure_audio(manager.status["listening_mode"]): raise ValueError("Pure Audio turns off the display")
                                data["id"]=manager.status["active"]
                                data["active_test"]=True
                        if action=="test":
                            manager.queue_test(data)
                        else:
                            if manager.actions.full(): raise ValueError("Action queue is full")
                            store.settings["dynamic_naming"]=False;store.save("config.json",store.settings)
                            manager.cancel_tests()
                            manager.actions.put_nowait(data)
                    else:return self.respond(404,{"error":"Not found"})
                manager.state_changed()
                if path=="/api/wireless": return self.respond(200,{"ok":True,"wireless":wireless})
                return self.respond(200,{"ok":True})
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError): return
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


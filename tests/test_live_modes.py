import http.client
import json
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from app import Store, Manager, compatible_modes, input_channel_count, mode_source, handler

def audio(codec, channels="5.1 ch", rate="48 kHz", mode="Direct", output="2.0 ch"):
    return ["HDMI 1",codec,rate,channels,mode,output]

class ModesTest(unittest.TestCase):
    def test_compatibility(self):
        self.assertEqual(input_channel_count("5.1.4 ch"),10)
        self.assertEqual(input_channel_count("2 ch"),2)
        self.assertIsNone(input_channel_count(""))
        for codec in ("Dolby Atmos/TrueHD","Dolby Atmos/DD+","Dolby Atmos/MAT"):
            modes=compatible_modes(audio(codec))
            self.assertEqual(modes["Dolby Atmos"],"80")
            self.assertNotIn("Dolby Surround",modes)
            self.assertNotIn("DTS Neural:X",modes)
            self.assertNotIn("DTS:X",modes)
        modes=compatible_modes(audio("DTS:X"))
        self.assertEqual(modes["DTS:X"],"82")
        self.assertNotIn("DTS Neural:X",modes)
        self.assertNotIn("Dolby Atmos",modes)
        modes=compatible_modes(audio("PCM","2.0 ch",output="7.1.4 ch"))
        self.assertIn("Mono",modes)
        self.assertIn("Dolby Surround",modes)
        self.assertIn("DTS Neural:X",modes)
        self.assertNotIn("Multichannel",modes)
        self.assertNotIn("THX Select Cinema",modes)
        modes=compatible_modes(audio("Multich PCM","5.1 ch",output="2.0 ch"))
        self.assertIn("Multichannel",modes)
        self.assertNotIn("Mono",modes)
        self.assertIn("THX Select Cinema",modes)
        self.assertNotIn("Dolby Digital",compatible_modes(audio("Dolby Digital","2.0 ch")))
        self.assertIn("Dolby Digital",compatible_modes(audio("Dolby Digital","5.1 ch")))
        self.assertNotIn("Dolby Surround",compatible_modes(audio("DTS Express")))
        self.assertNotIn("DTS Neural:X",compatible_modes(audio("PCM","1.0 ch")))
        self.assertEqual(set(compatible_modes(audio("DSD","5.1 ch","5.6 MHz"))),{"Stereo","All Channel Stereo","Mono Music"})
        self.assertEqual(compatible_modes(audio("unknown")),{})
        self.assertEqual(compatible_modes([]),{})
        self.assertNotIn("Pure Audio",compatible_modes(audio("PCM")))
        self.assertNotIn("IMAX DTS:X",compatible_modes(audio("IMAX DTS:X")))
        self.assertEqual(mode_source("10",audio("PCM",output="2.0 ch")),mode_source("10",audio("PCM",output="7.1.4 ch",mode="Stereo")))

    def test_authenticated_live_updates_and_revocation(self):
        with tempfile.TemporaryDirectory() as d,patch("app.DEFAULT_AUTH",{"REQUIRE_AUTH":True,"AUTH_USER":"admin","AUTH_PSWD":"admin"}):
            store=Store(Path(d));manager=Manager(store)
            server=ThreadingHTTPServer(("127.0.0.1",0),handler(manager))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def conn(): return http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            def request(path,data=None,cookie=None):
                c=conn()
                headers={"Content-Type":"application/json"} if data is not None else {}
                if cookie:headers["Cookie"]=cookie
                c.request("POST" if data is not None else "GET",path,json.dumps(data) if data is not None else None,headers=headers)
                response=c.getresponse();code=response.status;headers=dict(response.getheaders());response.read();c.close()
                return code,headers
            stream=None
            try:
                self.assertEqual(request("/api/events")[0],401)
                code,headers=request("/api/login",{"username":"admin","password":"admin"})
                self.assertEqual(code,200);cookie=headers["Set-Cookie"].split(";",1)[0]
                stream=conn();stream.request("GET","/api/events",headers={"Cookie":cookie})
                r=stream.getresponse()
                self.assertEqual(r.status,200)
                self.assertIn("text/event-stream",r.getheader("Content-Type"))
                self.assertEqual(r.getheader("X-Accel-Buffering"),"no")
                def event():
                    name=r.readline().decode().strip();payload=r.readline().decode().strip()
                    self.assertEqual(r.readline(),b"\n")
                    return name,json.loads(payload.removeprefix("data: "))
                name,first=event();self.assertEqual(name,"event: state")
                self.assertNotIn("AUTH_PSWD",first["auth"])
                started=time.monotonic()
                manager.status.update(connected=True,power="on",active="10")
                manager.handle_push("IFAHDMI 1,PCM,48 kHz,2.0 ch,Stereo,2.0 ch,",started,store.settings,store.inputs)
                name,second=event()
                self.assertEqual(name,"event: state")
                self.assertIn("Dolby Surround",second["status"]["listening_modes"])
                self.assertEqual(second["status"]["current_listening_mode"],"Stereo")
                self.assertLess(time.monotonic()-started,0.8)
                self.assertEqual(request("/api/logout",{},cookie)[0],200)
                self.assertEqual(event()[0],"event: auth")
                self.assertEqual(r.readline(),b"")
            finally:
                if stream:stream.close()
                server.shutdown();server.server_close();thread.join(2)

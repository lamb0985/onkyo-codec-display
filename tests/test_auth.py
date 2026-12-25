import base64
from http.cookies import SimpleCookie
import json
import stat
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from app import Store,Manager,handler,validate_auth,receiver_address,receiver_port,webui_port
from entrypoint import runtime_config

class AuthTest(unittest.TestCase):
    def test_direct_private_subnets(self):
        with TemporaryDirectory() as directory:
            store=Store(Path(directory))
            store.auth=validate_auth({"REQUIRE_AUTH":True,"local_subnets":["192.168.1.0/24","10.2.0.0/16"]},store.auth)
            cls=handler(Manager(store))
            client=cls.__new__(cls)
            client.headers={}
            for ip,allowed in (("192.168.1.3",True),("::ffff:10.2.1.5",True),("10.3.0.9",False),("127.0.0.1",False)):
                client.client_address=(ip,1234)
                self.assertEqual(client.signed_in(),allowed)
            client.client_address=("192.168.1.3",1234)
            client.headers={"X-Forwarded-For":"192.168.1.8"}
            self.assertFalse(client.signed_in())
            for invalid in ("0.0.0.0/0","10.2.3.4/24","127.0.0.0/8","bad"):
                with self.assertRaises(ValueError): validate_auth({"local_subnets":[invalid]},store.auth)

    def test_environment_names(self):
        for variables, expected in (
            ({}, ("", 60128, 8080)),
            ({"ONKYOIP":"legacy", "ONKYOPORT":"60129", "WEB_PORT":"8091"}, ("legacy",60129,8091)),
            ({"ONKYO_IP":"new", "ONKYOIP":"old", "ONKYO_PORT":"60130", "ONKYOPORT":"60129", "WEBUI_PORT":"8090", "WEB_PORT":"8091"}, ("new",60130,8090)),
            ({"RECEIVER_IP":"fallback"}, ("fallback",60128,8080)),
        ):
            with patch.dict("os.environ", variables, clear=True):
                self.assertEqual((receiver_address(),receiver_port(),webui_port()),expected)
        for value in ("0", "65536", "invalid"):
            with patch.dict("os.environ", {"WEBUI_PORT":value}, clear=True):
                with self.assertRaises(ValueError):webui_port()

    def test_runtime(self):
        self.assertEqual(runtime_config({}),(1000,100,0o002))
        self.assertEqual(runtime_config({"PUID":"123","PGID":"456","UMASK":"027"}),(123,456,0o027))
        for env in ({"PUID":"0"},{"PGID":"-1"},{"UMASK":"888"},{"UMASK":"1000"}):
            with self.assertRaises(ValueError):runtime_config(env)
    def test_auth_validation(self):
        base={"REQUIRE_AUTH":True,"AUTH_USER":"admin","AUTH_PSWD":"admin"}
        for value in ({"AUTH_USER":"x:y"},{"AUTH_PSWD":""},{"REQUIRE_AUTH":"true"}):
            with self.assertRaises(ValueError):validate_auth(value,base)
    def test_web_session_lifecycle(self):
        with TemporaryDirectory() as temp, patch("app.DEFAULT_AUTH",{"REQUIRE_AUTH":True,"AUTH_USER":"admin","AUTH_PSWD":"admin"}):
            store=Store(Path(temp));manager=Manager(store)
            server=ThreadingHTTPServer(("127.0.0.1",0),handler(manager))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            def call(path, data=None, cookie=None, headers=None, method=None):
                headers=dict(headers or {})
                if cookie: headers["Cookie"]=cookie
                body=None
                if data is not None:
                    headers["Content-Type"]="application/json"
                    body=json.dumps(data).encode()
                req=urllib.request.Request(base+path,headers=headers,data=body,method=method)
                try: response=urllib.request.urlopen(req,timeout=4)
                except urllib.error.HTTPError as error: response=error
                with response: return response.code,response.headers,response.read()
            try:
                code,headers,body=call("/")
                self.assertEqual(code,200)
                self.assertIn(b'id="login-form"',body)
                self.assertNotIn("WWW-Authenticate",headers)
                self.assertEqual(call("/login.js")[0],200)
                self.assertEqual(call("/login",method="HEAD")[2],b"")
                self.assertEqual(call("/api/state")[0],401)
                self.assertEqual(call("/app.js")[0],401)
                self.assertIn(b'id="login-form"',call("/display")[2])
                for path in ("/api/display","/api/display/events","/display.js","/display.css","/panel.js","/vfd.js"):
                    self.assertEqual(call(path,method="HEAD")[0],401)
                self.assertEqual(call("/api/login",{"username":"admin","password":"wrong"})[0],401)
                self.assertEqual(call("/api/login",{"username":"admin","password":"admin"},headers={"Origin":"https://other.example"})[0],403)
                credentials={"username":"admin","password":"admin"}
                code,headers,body=call("/api/login",credentials,headers={"X-Forwarded-Proto":"https"})
                self.assertEqual(code,200)
                secure=headers["Set-Cookie"]
                for flag in ("HttpOnly","SameSite=Strict","Secure","Max-Age=43200"):
                    self.assertIn(flag,secure)
                code,headers,body=call("/api/login",credentials)
                self.assertEqual(code,200)
                cookie=headers["Set-Cookie"].split(";",1)[0]
                self.assertNotIn("Secure",headers["Set-Cookie"])
                self.assertIn(b'id="logout"',call("/",cookie=cookie)[2])
                self.assertIn(b'id="wireless-panel"',call("/display",cookie=cookie)[2])
                self.assertIn(b'id="wireless-panel"',call("/login?display",cookie=cookie)[2])
                status=json.loads(call("/api/display",cookie=cookie)[2])
                self.assertEqual(set(status),{"power","wakeup"})
                self.assertEqual(call("/api/display/events",cookie=cookie,method="HEAD")[1]["Content-Type"],"text/event-stream; charset=utf-8")
                self.assertEqual(call("/api/state",cookie=cookie)[0],200)
                self.assertEqual(call("/api/settings",{"paused":True},cookie=cookie,headers={"Sec-Fetch-Site":"cross-site"})[0],403)
                from test_profile_panel import PNG
                self.assertEqual(call("/api/avatar")[0],401)
                self.assertEqual(call("/api/avatar",cookie=cookie)[0],404)
                self.assertEqual(call("/api/profile",{"icon":"receiver","image":PNG})[0],401)
                self.assertEqual(call("/api/profile",{"icon":"receiver","image":PNG},cookie=cookie,headers={"Origin":"https://other.example"})[0],403)
                self.assertEqual(call("/api/profile",{"icon":"receiver","image":PNG},cookie=cookie)[0],200)
                code,headers,body=call("/api/avatar",cookie=cookie)
                self.assertEqual((code,headers["Content-Type"],body),(200,"image/png",base64.b64decode(PNG)))
                self.assertNotIn(PNG.encode(),call("/api/state",cookie=cookie)[2])
                self.assertNotIn(PNG.encode(),call("/api/export",cookie=cookie)[2])
                self.assertEqual(call("/api/profile",{"icon":"person"},cookie=cookie)[0],200)
                self.assertEqual(call("/api/avatar",cookie=cookie)[0],200)
                self.assertEqual(call("/api/profile",{"icon":"person","image":"bad"},cookie=cookie)[0],400)
                self.assertEqual(call("/api/profile",{"icon":"person","image":None},cookie=cookie)[0],200)
                self.assertEqual(call("/api/avatar",cookie=cookie)[0],404)
                # Browser-cached Basic Auth cannot bypass login or logout.
                basic={"Authorization":"Basic "+base64.b64encode(b"admin:admin").decode()}
                self.assertIn(b'id="login-form"',call("/",headers=basic)[2])
                self.assertEqual(call("/api/state",headers={**basic,"Sec-Fetch-Site":"same-origin"})[0],401)
                self.assertEqual(call("/api/state",headers=basic)[0],401)
                code,headers,_=call("/api/logout",{},cookie=cookie)
                self.assertEqual(code,200)
                self.assertIn("Max-Age=0",headers["Set-Cookie"])
                self.assertEqual(call("/api/state",cookie=cookie)[0],401)
                self.assertIn(b'id="login-form"',call("/",cookie=cookie)[2])
                with patch("app.SESSION_SECONDS",0):
                    code,headers,_=call("/api/login",credentials)
                    expired=headers["Set-Cookie"].split(";",1)[0]
                    self.assertEqual(call("/api/state",cookie=expired)[0],401)
                _,headers,_=call("/api/login",credentials)
                cookie=headers["Set-Cookie"].split(";",1)[0]
                self.assertEqual(call("/api/auth",{"AUTH_PSWD":"new-password"},cookie=cookie)[0],200)
                self.assertEqual(call("/api/state",cookie=cookie)[0],401)
                self.assertEqual(call("/api/state",headers=basic)[0],401)
                self.assertEqual(call("/api/login",{"username":"admin","password":"new-password"})[0],200)
                _,headers,_=call("/api/login",{"username":"admin","password":"new-password"})
                newcookie=headers["Set-Cookie"].split(";",1)[0]
                self.assertEqual(call("/api/auth",{"REQUIRE_AUTH":False},cookie=newcookie)[0],200)
                self.assertIn(b'id="logout"',call("/")[2])
                self.assertEqual(call("/api/state")[0],200)
            finally:
                server.shutdown();server.server_close();thread.join()

    def test_disconnected_response_is_ignored(self):
        from unittest.mock import MagicMock
        http_handler=handler(MagicMock())
        request=object.__new__(http_handler)
        request.command="GET"
        request.send_response=MagicMock()
        request.send_header=MagicMock()
        request.end_headers=MagicMock()
        request.wfile=MagicMock()
        for error in (ConnectionResetError,BrokenPipeError,ConnectionAbortedError):
            request.wfile.write.side_effect=error
            request.respond(200,{"ok":True})
        request.wfile.write.side_effect=ValueError
        with self.assertRaises(ValueError): request.respond(200,{"ok":True})

    def test_api_auth_persistence_and_redaction(self):
        with TemporaryDirectory() as temp:
            with patch("app.DEFAULT_AUTH",{"REQUIRE_AUTH":True,"AUTH_USER":"admin","AUTH_PSWD":"admin"}):
                store=Store(Path(temp));self.assertEqual(stat.S_IMODE((Path(temp)/"auth.json").stat().st_mode),0o600)
                manager=Manager(store);server=ThreadingHTTPServer(("127.0.0.1",0),handler(manager))
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                base=f"http://127.0.0.1:{server.server_port}"
                tokens={}
                def request(path,credentials=None,data=None,headers=None):
                    headers=dict(headers or {})
                    if credentials:headers["Cookie"]=tokens[credentials]
                    body=None
                    if data is not None:headers["Content-Type"]="application/json";body=json.dumps(data).encode()
                    return urllib.request.urlopen(urllib.request.Request(base+path,headers=headers,data=body),timeout=2)
                def call(path,credentials=None,data=None,headers=None):
                    with request(path,credentials,data,headers) as r:return json.load(r)
                def login(credentials,headers=None):
                    user,password=credentials.split(":",1)
                    with request("/api/login",data={"username":user,"password":password},headers=headers) as response:
                        cookie=response.headers["Set-Cookie"]
                        parsed=SimpleCookie(cookie)
                        tokens[credentials]="ocd_session="+parsed["ocd_session"].value
                        self.assertTrue(parsed["ocd_session"]["httponly"])
                        self.assertEqual(parsed["ocd_session"]["samesite"],"Strict")
                        self.assertEqual(parsed["ocd_session"]["path"],"/")
                        self.assertEqual(response.headers["Cache-Control"],"no-store")
                        return parsed["ocd_session"]
                try:
                    with self.assertRaises(urllib.error.HTTPError) as error:call("/api/state")
                    self.assertEqual(error.exception.code,401)
                    self.assertIsNone(error.exception.headers.get("WWW-Authenticate"))
                    with request("/") as response:
                        self.assertTrue(response.geturl().endswith("/login"))
                        self.assertIn(b'Sign in',response.read())
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        call("/api/state",headers={"Authorization":"Basic "+base64.b64encode(b"admin:admin").decode()})
                    self.assertEqual(error.exception.code,401)
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        login("admin:wrong")
                    self.assertEqual(error.exception.code,401)
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        login("admin:admin",{"Origin":"https://other.example"})
                    self.assertEqual(error.exception.code,403)
                    self.assertTrue(login("admin:admin",{"X-Forwarded-Proto":"https"})["secure"])
                    first=tokens["admin:admin"]
                    self.assertTrue(call("/api/logout","admin:admin",{})["ok"])
                    with self.assertRaises(urllib.error.HTTPError) as error:call("/api/state","admin:admin")
                    self.assertEqual(error.exception.code,401)
                    self.assertFalse(login("admin:admin")["secure"])
                    self.assertNotEqual(first,tokens["admin:admin"])
                    with patch("app.time.monotonic",return_value=10**12):
                        with self.assertRaises(urllib.error.HTTPError) as error:call("/api/state","admin:admin")
                        self.assertEqual(error.exception.code,401)
                    login("admin:admin")
                    status=call("/api/state","admin:admin")
                    self.assertEqual(status["auth"],{"REQUIRE_AUTH":True,"AUTH_USER":"admin"})
                    self.assertNotIn("AUTH_PSWD",json.dumps(status))
                    self.assertNotIn("auth",call("/api/export","admin:admin"))
                    self.assertTrue(call("/api/mappings","admin:admin",{"kind":"listening_modes","name":"Atmos","label":"DꓷAtmos"})["ok"])
                    glyph="DꓷAtmos"
                    self.assertEqual(call("/api/state","admin:admin")["mappings"]["listening_modes"]["Dolby Atmos"],glyph)
                    self.assertEqual(call("/api/export","admin:admin")["mappings"]["listening_modes"]["Dolby Atmos"],glyph)
                    self.assertEqual(Store(Path(temp)).mappings["listening_modes"]["Dolby Atmos"],glyph)
                    self.assertEqual(len(call("/api/state","admin:admin")["mappings"]["listening_modes"]),40)
                    self.assertTrue(call("/api/default-mappings","admin:admin",{"kind":"listening_modes"})["ok"])
                    from app import DEFAULT_MAPS
                    self.assertEqual(call("/api/state","admin:admin")["mappings"],DEFAULT_MAPS)
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        call("/api/mappings","admin:admin",{"kind":"listening_modes","name":"Dolby Atmos","label":"\x12\x13 Atmos"})
                    self.assertEqual(error.exception.code,400)
                    self.assertTrue(call("/api/mappings-bulk","admin:admin",{"changes":{"listening_modes":{"Stereo":"Stereo   "},"audio_codecs":{"PCM":"PCM test"}}})["ok"])
                    self.assertEqual(Store(Path(temp)).mappings["audio_codecs"]["PCM"],"PCM test")
                    self.assertNotIn("add_padding",Store(Path(temp)).settings)
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        call("/api/mappings-bulk","admin:admin",{"changes":{"listening_modes":{"Stereo":"New"},"audio_codecs":{"PCM":"12345678901"}},"add_padding":True})
                    self.assertEqual(error.exception.code,400)
                    self.assertEqual(store.mappings["listening_modes"]["Stereo"],"Stereo")
                    self.assertNotIn("add_padding",store.settings)
                    self.assertIn("control_inputs",call("/api/state","admin:admin")["status"])
                    store.settings["host"]="receiver.test"
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        call("/api/receiver-control",None,{"action":"power","value":"on"})
                    self.assertEqual(error.exception.code,401)
                    for data in ({"action":"raw","value":"PWR00"},{"action":"input","value":"80"},{"action":"power","value":"toggle"}):
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            call("/api/receiver-control","admin:admin",data)
                        self.assertEqual(error.exception.code,400)
                    self.assertTrue(call("/api/receiver-control","admin:admin",{"action":"power","value":"on"})["ok"])
                    self.assertEqual(manager.control_request["command"],"PWR01")
                    self.assertTrue(call("/api/state","admin:admin")["status"]["control_pending"])
                    manager.control_request=None
                    manager.status.update(connected=True,active="10",listening_mode="Stereo")
                    self.assertTrue(call("/api/action","admin:admin",{"id":"active","action":"test","name":"◗◖"})["ok"])
                    queued=manager.pending_test
                    self.assertEqual(queued["id"],"10")
                    self.assertEqual(queued["name"],"◗◖")
                    self.assertFalse(store.settings["paused"])
                    self.assertTrue(call("/api/state","admin:admin")["status"]["test_active"])
                    self.assertTrue(call("/api/settings","admin:admin",{"paused":False})["ok"])
                    self.assertIsNone(manager.pending_test)
                    self.assertFalse(call("/api/state","admin:admin")["status"]["test_active"])
                    self.assertTrue(call("/api/auth","admin:admin",{"AUTH_USER":"newuser","AUTH_PSWD":"newpassword"})["ok"])
                    with self.assertRaises(urllib.error.HTTPError) as error:call("/api/state","admin:admin")
                    self.assertEqual(error.exception.code,401)
                    login("newuser:newpassword")
                    self.assertEqual(call("/api/state","newuser:newpassword")["auth"]["AUTH_USER"],"newuser")
                    self.assertNotIn("newpassword",json.dumps(call("/api/state","newuser:newpassword")))
                    self.assertEqual(Store(Path(temp)).auth["AUTH_PSWD"],"newpassword")
                    self.assertTrue(call("/api/auth","newuser:newpassword",{"REQUIRE_AUTH":False})["ok"])
                    self.assertFalse(call("/api/state")["auth"]["REQUIRE_AUTH"])
                    with request("/login") as response:self.assertTrue(response.geturl().endswith("/"))
                    self.assertTrue(call("/api/auth",data={"REQUIRE_AUTH":True})["ok"])
                    with self.assertRaises(urllib.error.HTTPError) as error:call("/api/state","newuser:newpassword")
                    self.assertEqual(error.exception.code,401)
                    self.assertEqual(stat.S_IMODE((Path(temp)/"auth.json").stat().st_mode),0o600)
                finally:
                    server.shutdown();server.server_close();thread.join()

if __name__=="__main__":unittest.main()


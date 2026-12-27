import http.client
import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app import Manager, Store, ThreadingHTTPServer, handler, WIRELESS_FONT_FILES, WIRELESS_FONTS


class WirelessSyncTests(unittest.TestCase):
    def test_clients_and_restart(self):
        with TemporaryDirectory() as directory:
            store=Store(Path(directory))
            store.auth.update(REQUIRE_AUTH=True,AUTH_USER="test",AUTH_PSWD="test")
            manager=Manager(store)
            manager.status.update(connected=True,power="on",display="DVD",listening_mode="Stereo",audio_format="DTS")
            server=ThreadingHTTPServer(("127.0.0.1",0),handler(manager))
            thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
            thread.start()
            def client():
                return http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            def post(data,cookie="",path="/api/wireless",expected=200):
                with_client=client()
                try:
                    with_client.request("POST",path,json.dumps(data),{"Content-Type":"application/json","Cookie":cookie})
                    reply=with_client.getresponse()
                    self.assertEqual(reply.status,expected)
                    return json.loads(reply.read()),reply.getheader("Set-Cookie")
                finally: with_client.close()
            def login():
                return post({"username":"test","password":"test"},path="/api/login")[1].split(";")[0]
            display=client()
            try:
                post({"mode":"codec"},expected=401)
                phone,screen=login(),login()
                for name in WIRELESS_FONT_FILES:
                    font=client()
                    try:
                        font.request("GET","/fonts/"+name+".woff2",headers={"Cookie":screen})
                        response=font.getresponse()
                        self.assertEqual((response.status,response.getheader("Content-Type")),(200,"font/woff2"))
                        self.assertEqual(response.read()[:4],b"wOF2")
                    finally: font.close()
                post({"enabled":True},path="/api/fld-capture",expected=401)
                post({"enabled":1},phone,path="/api/fld-capture",expected=400)
                post({"enabled":True},phone,path="/api/fld-capture")
                self.assertTrue(manager.snapshot()["status"]["capturing"])
                post({"enabled":False},phone,path="/api/fld-capture")
                self.assertFalse(manager.snapshot()["status"]["capturing"])
                store.mappings["audio_codecs"]["Custom"]="Mine"
                for source in ("default","factory","source"):
                    path="/api/"+source+"-mappings"
                    for bad in ({},{"kind":"both"},{"kind":["audio_codecs"]}):
                        post(bad,phone,path=path,expected=400)
                    for kind,other in (("listening_modes","audio_codecs"),("audio_codecs","listening_modes")):
                        before=store.mappings[other].copy()
                        post({"kind":kind},phone,path=path)
                        self.assertEqual(store.mappings[other],before)
                        selected=store.mappings[kind]
                        if source=="source":
                            self.assertEqual(selected,{key:key for key in selected})
                        else:
                            names=manager.snapshot()[source+"_names"][kind]
                            self.assertEqual({name:selected[name] for name in names},names)
                            self.assertEqual(store.mappings["audio_codecs"]["Custom"],"Mine")
                self.assertEqual(Store(Path(directory)).mappings,store.mappings)
                self.assertNotEqual(phone,screen)
                display.request("GET","/api/display/events",headers={"Cookie":screen})
                stream=display.getresponse()
                self.assertEqual(stream.status,200)
                def receive():
                    self.assertEqual(stream.readline(),b"event: state\n")
                    snapshot=json.loads(stream.readline()[6:])
                    self.assertEqual(stream.readline(),b"\n")
                    return snapshot
                self.assertEqual(receive()["wireless"]["mode"],"mirror")
                for change in ({"mode":"listening"},{"font":"round","wrap":False},{"mode":"codec"},{"text_color":"#112233","indicator_color":"#123456"}):
                    latest=post(change,phone)[0]["wireless"]
                    self.assertEqual(receive()["wireless"],latest)
                self.assertEqual(latest["revision"],4)
                self.assertGreater(latest["updated_at_ms"],0)
                self.assertEqual((latest["mode"],latest["font"],latest["wrap"]),("codec","round",False))
                self.assertEqual(post({"mode":"codec"},phone)[0]["wireless"],latest)
                for invalid in ({"show_empty":1},{"show_empty":"yes"},{"enabled":True},{"enabled":False},{"inactive_brightness":True},{"inactive_brightness":101},{"inactive_brightness":-1},{"inactive_brightness":1.2},{"mode":"unknown"},{"wrap":1},{"font":"bad"},{"updated_at_ms":1},{"text_color":"#123"},{"indicator_color":"red"},{"text_color":None},{}):
                    post(invalid,phone,expected=400)
                self.assertEqual(manager.snapshot()["wireless"],latest)
                latest=post({"hide_volume":True},phone)[0]["wireless"]
                self.assertTrue(receive()["wireless"]["hide_volume"])
                latest=post({"mode":"info","font":"orbitron","inactive_brightness":60,"show_empty":True},phone)[0]["wireless"]
                self.assertEqual(receive()["wireless"],latest)
                self.assertTrue(latest["show_empty"])
                self.assertEqual(latest["inactive_brightness"],60)
                self.assertEqual(len(WIRELESS_FONTS),25)
                self.assertFalse(store.settings["paused"])
                restarted=Manager(Store(Path(directory)))
                self.assertEqual(restarted.snapshot()["wireless"],latest)
                self.assertNotIn("wireless",restarted.display_snapshot())
                restarted.status.update(connected=True,power="on")
                self.assertEqual(restarted.display_snapshot()["wireless"],latest)
                self.assertIsNone(manager.control_request)
                self.assertTrue(manager.actions.empty())
                post({},screen,path="/api/logout")
                self.assertEqual(stream.readline(),b"event: auth\n")
                stream.close()
            finally:
                display.close()
                server.shutdown()
                server.server_close()
                thread.join()

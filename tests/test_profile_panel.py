import base64
import json
import stat
import struct
import tempfile
import time
import unittest
from pathlib import Path
from app import Store, Manager, panel_indicators, validate_profile

PNG="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aO8sAAAAASUVORK5CYII="

class ProfilePanelTest(unittest.TestCase):
    def test_profile_validation_and_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d); store=Store(path)
            self.assertEqual(store.profile,{"icon":"initial","image":None})
            profile=validate_profile({"icon":"receiver","image":PNG})
            store.save("profile.json",profile)
            self.assertEqual(stat.S_IMODE((path/"profile.json").stat().st_mode),0o600)
            restored=Store(path)
            self.assertEqual(restored.profile,profile)
            self.assertNotIn("profile",restored.snapshot())
            state=Manager(restored).snapshot()
            self.assertEqual(state["profile"]["icon"],"receiver")
            self.assertEqual(len(state["profile"]["avatar"]),64)
            self.assertNotIn(PNG,json.dumps(state))
        for image in ("bad",base64.b64encode(b"<svg/>").decode(),"A"*160001):
            with self.assertRaises(ValueError):validate_profile({"icon":"initial","image":image})
        with self.assertRaises(ValueError):validate_profile({"icon":"bad","image":None})
        raw=bytearray(base64.b64decode(PNG));raw[16:20]=struct.pack(">I",129)
        with self.assertRaises(ValueError):validate_profile({"icon":"initial","image":base64.b64encode(raw).decode()})

    def test_panel_flags(self):
        state={"connected":True,"power":"on","panel_audio":["HDMI 1","Dolby Atmos/TrueHD","48 kHz","","Dolby Atmos","5.1.4 ch"],"muted":True}
        flags=set(panel_indicators(state))
        self.assertEqual(flags,{"HDMI","DOLBY","FL","C","FR","SL","SR","SW","HL","HR","MUTING"})
        state.update(panel_audio=["HDMI 1","DTS-HD MA","48 kHz","","DTS Neural:X","7.1 ch"],muted=False)
        self.assertEqual(set(panel_indicators(state)),{"HDMI","DTS","NEURAL:X","FL","C","FR","SL","SR","SBL","SBR","SW"})
        state["panel_audio"]=["Optical","Multich PCM","48 kHz","","Stereo","2.0 ch"]
        self.assertEqual(set(panel_indicators(state)),{"DIGITAL","PCM","FL","FR"})
        state["power"]="standby"
        self.assertEqual(panel_indicators(state),[])
        state.update(power="on",connected=False)
        self.assertEqual(panel_indicators(state),[])
        state.update(connected=True,panel_audio=[])
        self.assertEqual(panel_indicators(state),[])

    def test_push_and_standby(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d));m=Manager(store);m.status["connected"]=True
            def push(msg):m.handle_push(msg,time.monotonic(),store.settings,store.inputs)
            push("PWR01");push("SLI10");push("IFAHDMI 1,PCM,48 kHz,,Stereo,2.0 ch,");push("AMT01")
            self.assertEqual(set(m.snapshot()["status"]["panel_indicators"]),{"HDMI","PCM","FL","FR","MUTING"})
            push("SLI11")
            self.assertEqual(m.snapshot()["status"]["panel_indicators"],["MUTING"])
            push("AMT00")
            self.assertEqual(m.snapshot()["status"]["panel_indicators"],[])
            push("IFAHDMI 2,Dolby Digital,48 kHz,,Dolby Surround,5.1 ch,")
            self.assertIn("SURR",m.snapshot()["status"]["panel_indicators"])
            push("PWR00")
            self.assertEqual(m.snapshot()["status"]["panel_indicators"],[])

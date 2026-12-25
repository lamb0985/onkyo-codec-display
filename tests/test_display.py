import tempfile
import unittest
from pathlib import Path
from app import Manager, Store

class WirelessDisplayTest(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store=Store(Path(directory.name))
        self.manager=Manager(self.store)
        self.manager.status.update(connected=True,model="TX-RZ50",volume="64")

    def push(self,message):
        self.manager.handle_push(message,1,self.store.settings,self.store.inputs)
        return self.manager.display_snapshot()

    def test_volume_changes_and_lamps(self):
        from unittest.mock import patch
        self.store.wireless["hide_volume"]=True
        self.push("PWR01")
        self.push("SLI10")
        with patch("app.time.monotonic",return_value=1) as clock:
            self.assertNotIn("volume_ms",self.push("MVL64"))
            self.assertEqual(self.push("MVL65")["volume_ms"],3000)
            clock.return_value=2
            self.assertEqual(self.push("MVL65")["volume_ms"],2000)
            clock.return_value=4
            self.assertNotIn("volume_ms",self.manager.display_snapshot())
        self.assertIn("WIFI",self.push("NDSW--")["panel_indicators"])
        self.assertNotIn("WIFI",self.push("NDSE-W")["panel_indicators"])
        self.store.settings["auto_standby_fallback"]=True
        self.assertIn("AUTO STBY",self.manager.display_snapshot()["panel_indicators"])
        self.assertNotIn("AUTO STBY",self.push("FLD"+"Auto Stby Off".encode().hex())["panel_indicators"])

    def test_real_audio_not_input_or_custom_alias(self):
        self.push("PWR01")
        self.push("SLI10")
        self.manager.status["display"]="DVD -32.0"
        result=self.push("IFAHDMI 1,DTS-HD MSTR,48 kHz,5.1 ch,DSur,5.1.2 ch,")
        self.assertEqual(result["display"],"DVD -32.0")
        self.assertEqual(result["codec"],"DTS-HD Master Audio")
        self.assertEqual(result["listening"],"Dolby Surround")
        self.assertEqual(result["volume_db"],"-32.0")
        self.assertIn("DTS",result["panel_indicators"])
        self.assertNotIn("settings",result)
        self.assertNotIn("logs",result)
        result=self.push("IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,7.1 ch,Atmos,7.1.2 ch,")
        self.assertEqual(result["codec"],"Dolby Atmos / Dolby TrueHD")
        self.assertEqual(result["listening"],"Dolby Atmos")
        result=self.push("SLI01")
        self.assertEqual((result["codec"],result["listening"]),("",""))
        result=self.push("IFAHDMI 1,N/A,48 kHz,2.0 ch,Unknown,2.0 ch,")
        self.assertEqual((result["codec"],result["listening"]),("",""))

    def test_blank_fallback_and_unicode_indicators(self):
        self.store.inputs["10"].update(current_name="Custom")
        self.push("PWR01"); self.push("SLI10")
        result=self.push("FLD0000")
        self.assertEqual(result["display"],"Custom -32.0")
        self.assertEqual(self.manager.snapshot()["status"]["display"],result["display"])
        self.assertEqual(self.manager.status["display"],"")
        self.assertTrue(self.manager.menu_busy)
        self.assertFalse(result["mirror_message"])
        result=self.push("FLD"+"←↑↓→".encode().hex())
        self.assertEqual(result["display"],"←↑↓→")
        self.assertCountEqual([i for i in result["panel_indicators"] if i.startswith("CURSOR_")],
                              ["CURSOR_LEFT","CURSOR_UP","CURSOR_DOWN","CURSOR_RIGHT"])
        self.assertIsNone(self.manager.blank_due)
        self.push("FLD"+"Custom -32.0".encode().hex())
        self.assertIn("CURSOR_RIGHT",self.push("OSDRIGHT")["panel_indicators"])
        self.assertNotIn("CURSOR_RIGHT",self.push("OSDENTER")["panel_indicators"])

    def test_wakeup_not_a_page_load_or_duplicate_power_message(self):
        self.assertEqual(self.push("PWR01")["wakeup"],0)
        self.assertEqual(self.push("PWR00"),{"power":"standby","wakeup":0})
        self.assertEqual(self.push("PWR01")["wakeup"],1)
        self.assertEqual(self.push("PWR01")["wakeup"],1)
        self.manager.status["connected"]=False
        self.assertEqual(self.manager.display_snapshot(),{"power":"unknown","wakeup":1})

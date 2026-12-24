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

    def test_wakeup_not_a_page_load_or_duplicate_power_message(self):
        self.assertEqual(self.push("PWR01")["wakeup"],0)
        self.assertEqual(self.push("PWR00"),{"power":"standby","wakeup":0})
        self.assertEqual(self.push("PWR01")["wakeup"],1)
        self.assertEqual(self.push("PWR01")["wakeup"],1)
        self.manager.status["connected"]=False
        self.assertEqual(self.manager.display_snapshot(),{"power":"unknown","wakeup":1})

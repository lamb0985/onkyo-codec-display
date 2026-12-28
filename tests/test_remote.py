import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from app import Manager, Store, volume_db
from test_push import MockAVR, wait_for


class RemoteTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name))
        self.store.settings.update(host="127.0.0.1")
        self.store.inputs["10"].update(original_name="Volume", current_name="Surround")
        self.manager = Manager(self.store)
        self.manager.status.update(connected=True, power="on", model="TX-RZ50", active="10")

    def press(self, key):
        with self.store.lock:
            self.manager.queue_control({"action":"remote", "value":key})

    def test_allowlist_and_cancellation(self):
        m = self.manager
        for key in ("PWR00", "MVLC8", "OSDMENU", "zone2", "volume-up\r", None, ["up"]):
            with self.assertRaises(ValueError):
                self.press(key)
        with self.assertRaises(ValueError):
            m.queue_control({"action":"remote", "value":"up", "zone":2})
        for status in (dict(connected=False), dict(connected=True, power="standby")):
            m.status.update(status)
            with self.assertRaises(ValueError):
                self.press("volume-up")
        m.status.update(power="on")
        r = Mock()
        self.press("volume-up")
        m.status.update(power="standby")
        m.process_control(r, self.store.settings)
        r.transmit.assert_not_called()
        m.status.update(power="on")
        self.press("mute")
        m.control_request["expires"] = time.monotonic()-1
        m.process_control(r, self.store.settings)
        r.transmit.assert_not_called()
        self.press("volume-down")
        r.transmit.side_effect = ConnectionError("lost")
        with self.assertRaises(ConnectionError):
            m.process_control(r, self.store.settings)
        self.assertIsNone(m.control_request)
        r.transmit.assert_called_once_with("MVLDOWN")

    def test_front_panel_dimmer_uses_native_cycle_only(self):
        wireless = self.store.wireless.copy()
        r = Mock()
        self.press("dimmer")
        self.manager.process_control(r, self.store.settings)
        r.transmit.assert_called_once_with("DIMDIM")
        self.assertEqual(self.store.wireless, wireless)
        self.assertIsNone(self.manager.control_request)

    def test_readback(self):
        status = self.manager.status
        status["display"] = "Surround -32.0"
        self.assertEqual(volume_db(status), "-32.0")
        status["display"] = "Surround  50.0"
        self.assertEqual(volume_db(status), "-32.0")
        for raw, expected in (("64","-32.0"), ("65","-31.5"), ("A4","0.0"), ("C8","18.0"), ("00","Min")):
            status["volume"] = raw
            self.assertEqual(volume_db(status), expected)
        status.update(volume="N/A", display="Setup")
        self.assertIsNone(volume_db(status))
        status.update(power="standby", volume="64")
        self.assertIsNone(volume_db(status))

    def test_keys_on_persistent_connection(self):
        avr = MockAVR()
        self.addCleanup(avr.close)
        avr.name = "Surround"
        avr.audio = "IFAHDMI 1,PCM,48 kHz,2.0 ch,Dolby Surround,5.1 ch,"
        self.store.settings.update(port=avr.port)
        m = self.manager
        stop = threading.Event()
        worker = threading.Thread(target=m.run, args=(stop,), daemon=True)
        worker.start()
        def shutdown():
            stop.set()
            worker.join(3)
        self.addCleanup(shutdown)
        self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
        def key(name, command):
            self.press(name)
            self.assertTrue(wait_for(lambda:command in avr.commands and not m.control_request, 1), command)
            self.assertEqual(avr.commands.count(command), 1)
        key("setup", "OSDMENU")
        avr.menu = "1.I/O Assign"
        avr.push(avr.display())
        self.assertTrue(wait_for(lambda:m.menu_busy))
        for name, command in (("up","OSDUP"), ("left","OSDLEFT"), ("right","OSDRIGHT"),
                              ("enter","OSDENTER"), ("down","OSDDOWN"), ("return","OSDEXIT")):
            key(name, command)
        avr.audio = avr.audio.replace("Dolby Surround", "Stereo")
        avr.push(avr.audio)
        self.assertTrue(wait_for(lambda:m.status["listening_mode"]=="Stereo"))
        self.assertEqual(avr.name,"Surround")
        avr.menu = None
        avr.push(avr.display())
        self.assertTrue(wait_for(lambda:avr.name=="Stereo" and not m.menu_busy))
        key("quick","OSDQUICK")
        key("info","DIFTG")
        key("mute","AMTTG")
        avr.push("AMT01")
        self.assertTrue(wait_for(lambda:"MUTING" in m.snapshot()["status"]["panel_indicators"]))
        key("volume-up","MVLUP")
        avr.push("MVL65")
        self.assertTrue(wait_for(lambda:m.snapshot()["status"]["volume_db"]=="-31.5"))
        key("volume-down","MVLDOWN")
        avr.push("MVL64")
        self.assertTrue(wait_for(lambda:m.snapshot()["status"]["volume_db"]=="-32.0"))
        key("input-up","SLIUP")
        avr.active = "2B"
        avr.push("SLI2B")
        self.assertTrue(wait_for(lambda:m.status["active"]=="2B"))
        key("input-down","SLIDOWN")
        avr.active = "10"
        avr.push("SLI10")
        avr.push(avr.display())
        self.assertTrue(wait_for(lambda:m.status["active"]=="10" and m.status["operation"]=="monitoring"))
        for group, selected in (("movie","Dolby Surround"),("music","Stereo"),("game","Direct")):
            key(group,"LMD"+group.upper())
            fields = avr.audio.split(",")
            fields[4] = selected
            avr.audio = ",".join(fields)
            avr.push(avr.audio)
            self.assertTrue(wait_for(lambda:m.snapshot()["status"]["current_listening_mode"]==selected))
        self.assertEqual(m.snapshot()["status"]["control_inputs"]["10"],"Volume")
        self.assertEqual(avr.connections,1)

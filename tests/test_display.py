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

    def test_old_font_falls_back_and_routine_notes_do_not_flood_logs(self):
        self.store.save("wireless.json",dict(self.store.wireless,font="inter",inactive_brightness=42))
        saved=Store(self.store.directory).wireless
        self.assertEqual((saved["font"],saved["inactive_brightness"]),("matrix",42))
        notes=("Monitoring receiver updates; dynamic input naming is off",
               "Monitoring receiver-pushed updates","Waiting for receiver audio confirmation")
        for _ in range(10):
            for message in notes: self.manager.note(message)
        self.assertEqual(self.manager.status["message"],notes[-1])
        self.manager.log("Receiver communication: lost")
        self.manager.note("Connected; listening for receiver-pushed updates")
        self.manager.note(notes[0])
        self.assertEqual([row["message"] for row in self.manager.logbuf],
                         [*notes,"Receiver communication: lost","Connected; listening for receiver-pushed updates",notes[0]])

    def test_dimmer_settings_and_receiver_reports(self):
        self.assertFalse(self.store.wireless["dimmer_integration"])
        for key in ("dim00","dim01","dim02"):
            for value in (-1,101,True,0.5,"50"):
                with self.assertRaises(ValueError): self.manager.update_wireless({key:value})
        with self.assertRaises(ValueError): self.manager.update_wireless({"dimmer_integration":1})
        settings=self.manager.update_wireless({"dimmer_integration":True,"dim00":5,"dim01":42,"dim02":100})
        self.assertEqual(Store(self.store.directory).wireless,settings)
        self.push("PWR01")
        self.assertEqual(self.push("DIM01")["dimmer"],"01")
        self.assertEqual(self.push("DIMN/A")["dimmer"],"01")
        self.assertEqual(self.push("DIM03")["dimmer"],"01")
        self.assertEqual(self.push("PWR00")["dimmer"],"01")
        self.assertNotIn("dimmer",self.push("PWR01"))

    def test_lamps_follow_reported_audio_not_wireless_label_or_input_channels(self):
        self.push("PWR01"); self.push("SLI10")
        speakers={"HL","HR","FL","FR","SL","SR","C","SW"}
        cases=[
            ("IFA,,,,Dolby Audio - Surr,5.1.4 ch,",speakers|{"SURR"}),
            ("IFAHDMI 1,PCM,48 kHz,2.0 ch,DD DSurr,5.1.4 ch,",speakers|{"HDMI","PCM","SURR"}),
            ("IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,",speakers|{"HDMI","DOLBY"}),
            ("IFAHDMI 1,DTS-HD,48 kHz,7.1 ch,DTS Neural:X,7.1 ch,",
             (speakers-{"HL","HR"})|{"HDMI","DTS","NEURAL:X","SBL","SBR"}),
            ("IFAHDMI 1,PCM,48 kHz,2.0 ch,Stereo,2.0 ch,",{"HDMI","PCM","FL","FR"}),
            ("IFA,,,,Dolby Atmos,5.1.4 ch,",speakers),
            ("IFA,,,,DTS:X,5.1.4 ch,",speakers),
            ("IFAN/A",set()),
        ]
        for mode in ("mirror","listening","codec","info"):
            self.manager.update_wireless({"mode":mode,"hide_volume":True})
            for packet,expected in cases:
                with self.subTest(mode=mode,packet=packet):
                    wireless=self.push(packet)
                    dashboard=self.manager.snapshot()["status"]
                    for panel in (wireless,dashboard):
                        self.assertCountEqual(panel["panel_indicators"],expected)
            self.push(cases[0][0])
            self.assertEqual(self.push("SLI01")["panel_indicators"],[])
            self.push("SLI10")
        self.push(cases[0][0])
        self.push("PWR00")
        self.assertEqual(self.manager.snapshot()["status"]["panel_indicators"],[])

    def test_rz50_dts_capture_output_changes_on_both_panels(self):
        self.manager.update_wireless({"mode":"mirror"})
        self.push("PWR01"); self.push("SLI10")
        front={"HDMI","DTS","FL","FR","SW"}
        bed=front|{"C","SL","SR"}
        for mode,output,lamps in [
            ("DTS Neural:X","5.1.4",bed|{"HL","HR","NEURAL:X"}),
            ("Direct","5.1",bed),
            ("Stereo","2.1",front),
            ("Dolby Audio - Surr","5.1.4",bed|{"SURR","HL","HR"}),
            ("Stereo","2.1",front)
        ]:
            packet=f"IFAHDMI 1,DTS-HD,48 kHz,7.1 ch B,{mode},{output} ch,"
            for panel in (self.push(packet),self.manager.snapshot()["status"]):
                self.assertCountEqual(panel["panel_indicators"],lamps,packet)
        self.assertCountEqual(self.push("IFAHDMI 1,DTS-HD,48 kHz,7.1 ch B,Stereo,,")["panel_indicators"],{"HDMI","DTS"})

    def test_secondary_lamps_and_cursors_require_receiver_reports(self):
        self.push("PWR01"); self.push("SLI2B")
        self.assertEqual(self.push("OSDUP")["panel_indicators"],[])
        self.push("NDSW--"); self.push("ZPW01"); self.push("PW301")
        self.push("SLP1E"); self.push("SPLAB")
        flags={"NET","WIFI","Z2","Z3","SLEEP","AB"}
        self.assertCountEqual(self.push("OSDLEFT")["panel_indicators"],flags)
        self.push("NLTF00100000002")
        state=self.push("NDSW--")
        self.assertCountEqual(state["panel_indicators"],flags|{"USB","CURSOR_UP","CURSOR_DOWN"})
        self.assertEqual(state["panel_blink"],["USB"])
        self.assertEqual(self.push("NDSWM-")["panel_blink"],[])
        self.assertEqual(self.push("NDS-M-")["panel_blink"],["NET"])
        self.assertCountEqual(self.push("NLTF00100000001")["panel_indicators"],flags-{"WIFI"}|{"USB"})
        self.push("ZPW00"); self.push("PW300"); self.push("SLPOFF"); self.push("SPLN/A")
        self.assertEqual(self.push("SLI10")["panel_indicators"],[])
        self.assertEqual(self.push("IFVHDMI 1,Unknown,,24bit,")["panel_indicators"],[])
        self.assertEqual(self.push("IFVHDMI 1,4K(3840x2160) 60 Hz,RGB,36bit,")["panel_indicators"],["HDMI"])
        self.assertEqual(self.push("SLI01")["panel_indicators"],[])

    def test_dd_plus_game_indicators(self):
        self.push("PWR01"); self.push("SLI10")
        for mode in ("Game-RPG","Game-Action","Game-Rock","Game-Sports","DTS Neural:X"):
            result=self.push(f"IFAHDMI 1,Dolby Digital Plus,48 kHz,5.1 ch,{mode},5.1.4 ch,")
            self.assertIn("DOLBY",result["panel_indicators"])
            self.assertIn("HL",result["panel_indicators"])
            self.assertIn("HR",result["panel_indicators"])
            self.assertEqual("SURR" in result["panel_indicators"],mode!="DTS Neural:X")
            self.assertEqual("NEURAL:X" in result["panel_indicators"],mode=="DTS Neural:X")
        self.assertNotIn("SURR",self.push("IFAHDMI 1,PCM,48 kHz,2.0 ch,Game-RPG,5.1.4 ch,")["panel_indicators"])

    def test_pure_audio_blackout_and_interaction(self):
        from unittest.mock import patch
        self.store.wireless.update(mode="codec",inactive_brightness=100)
        with patch("app.time.monotonic",return_value=1) as clock:
            def send(message):
                self.manager.handle_push(message,clock.return_value,self.store.settings,self.store.inputs)
                return self.manager.display_snapshot()
            send("PWR01"); send("SLI10")
            send("IFAHDMI 1,PCM,48 kHz,2.0 ch,Stereo,2.0 ch,")
            self.assertEqual(send("LMD11")["display"],"Pure Audio")
            clock.return_value=3
            send("IFAN/A"); send("IFAHDMI 1,PCM,48 kHz,2.0 ch,Pure Audio,2.0 ch,")
            clock.return_value=4
            for state in (send("FLD"+"20"*14),self.manager.snapshot()["status"]):
                self.assertTrue(state["blackout"])
                self.assertEqual(state["display"],"")
                self.assertEqual(state["panel_indicators"],[])
            self.assertEqual(self.manager.snapshot()["status"]["current_listening_mode"],"Pure Audio")
            self.assertEqual(send("MVL65")["display"],"Volume   -31.5")
            clock.return_value=6
            self.assertEqual(send("FLD566F6C756D652020202D33322E30")["native_display"],"Volume   -32.0")
            clock.return_value=9
            self.assertTrue(send("FLD566F6C756D652020202D33322E30")["blackout"])
            self.assertEqual(send("OSDUP")["display"],"Pure Audio")
            self.assertFalse(send("IFAHDMI 1,PCM,48 kHz,2.0 ch,Stereo,2.0 ch,")["blackout"])
            self.assertEqual(send("IFAHDMI 1,PCM,48 kHz,2.0 ch,Pure Audio,2.0 ch,")["display"],"Pure Audio")
            self.assertEqual(send("PWR00")["power"],"standby")

    def test_info_input_format_and_stop_fallback(self):
        self.manager.update_wireless({"mode":"info","hide_volume":True})
        self.store.inputs["10"].update(original_name="BD/DVD",current_name="Atmos")
        self.push("PWR01"); self.push("SLI10")
        for packet,expected in [
            ("DTS-HD,48 kHz,7.1 ch B,DTS Neural:X,5.1.4 ch,","DTS-HD     7.1"),
            ("Dolby Audio - DD,48 kHz,5.1 ch,Game-RPG,5.1.4 ch,","\x12\x13 DD      5.1"),
            ("Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,","\x12\x13Atmos/TrueHD"),
        ]:
            result=self.push("IFAHDMI 1,"+packet)
            self.assertEqual(result["info"],expected)
            self.assertEqual(len(result["info"]),14)
        self.push("FLD0000")
        result=self.push("IFAN/A")
        self.assertEqual((result["info"],result["codec"],result["listening"]),("","",""))
        self.assertEqual(result["fallback"],"BD/DVD -32.0")
        self.assertTrue(self.manager.menu_busy)
        self.assertEqual(self.manager.status["display"],"")
        result=self.push("IFAHDMI 1,PCM,48 kHz,2.0 ch,DD DSurr,5.1.4 ch,")
        self.assertEqual(result["info"],"PCM        2.0")
        self.assertEqual(result["listening"],"Dolby Surround")
        from unittest.mock import patch
        with patch("app.time.monotonic",return_value=1):
            result=self.push("MVL65")
        self.assertEqual(result["volume_ms"],3000)
        self.assertEqual(result["volume_input"],"BD/DVD")

    def test_factory_labels_are_distinct_from_info(self):
        from app import FACTORY_NAMES
        for kind,table in FACTORY_NAMES.items(): self.store.mappings[kind].update(table)
        self.store.inputs["10"].update(original_name="BD/DVD",current_name="Volume")
        self.push("PWR01");self.push("SLI10")
        self.push("FLD566F6C756D652020202D33322E30")
        snap=self.push("IFAHDMI 1,PCM,48 kHz,2.0 ch,Dolby Audio - Surr,5.1.4 ch,")
        self.assertEqual(snap["labels"],{"codec":"PCM","listening":"\x12\x13 DSur"})
        self.assertEqual(snap["info"],"PCM        2.0")
        self.assertFalse(snap["mirror_message"])
        snap=self.push("FLD2020202012132044537572202020")
        self.assertTrue(snap["mode_notice"])
        self.assertEqual(snap["native_display"],"    \x12\x13 DSur   ")
        snap=self.push("IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,")
        self.assertEqual(snap["labels"],{"codec":"\x12\x13 ATMOS","listening":"\x12\x13 Atmos"})
        self.assertEqual(snap["info"],"\x12\x13Atmos/TrueHD")
        self.store.mappings["listening_modes"]["Dolby Atmos"]="My Mix"
        self.assertEqual(self.manager.display_snapshot()["labels"]["listening"],"My Mix")

    def test_volume_changes_and_lamps(self):
        from unittest.mock import patch
        self.store.wireless.update(hide_volume=True,mode="codec")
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

    def test_native_frames_keep_cells_without_changing_guards(self):
        self.store.inputs["10"].update(current_name="Volume")
        self.store.wireless["hide_volume"]=True
        self.push("PWR01"); self.push("SLI10")
        self.assertNotIn("volume_ms",self.push("MVL65"))
        for raw,line in [
            ("2020202012132041746D6F732020","    \x12\x13 Atmos  "),
            ("121341746D6F732F547275654844","\x12\x13Atmos/TrueHD"),
            ("2020202012132044537572202020","    \x12\x13 DSur   "),
            ("1213204444202020202020352E31","\x12\x13 DD      5.1"),
            ("2020202012132044442020202020","    \x12\x13 DD     "),
            ("20445453204E657572616C3A5820"," DTS Neural:X "),
            ("2047616D652D416374696F6E2020"," Game-Action  "),
            ("4454532D48442020202020372E31","DTS-HD     7.1"),
            ("566F6C756D652020202D33322E30","Volume   -32.0"),
            ("32313630702F36302031363A3920","2160p/60 16:9 "),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(len(line),14)
                result=self.push("FLD"+raw)
                self.assertEqual(result["native_display"],line)
                self.assertEqual(self.manager.snapshot()["status"]["native_display"],line)
                self.assertEqual(self.manager.status["display"],line.strip())
                self.assertEqual(self.manager.menu_busy,not line.startswith("Volume"))
        self.assertNotIn("native_display",self.push("SLI11"))

    def test_malformed_frames_do_not_reuse_old_cells_or_clear_menu(self):
        self.store.inputs["10"].update(current_name="Volume")
        self.push("PWR01"); self.push("SLI10")
        for raw in ("","N/A","abc","0G","00","202020","00"*129):
            self.push("FLD566F6C756D652020202D33322E30")
            result=self.push("FLD"+raw)
            self.assertNotIn("native_display",result)
            self.assertTrue(self.manager.menu_busy)
        self.assertEqual(self.push("FLD121320121A13FF")["native_display"],"\x12\x13 ����")
        self.assertEqual(self.push("FLD"+"  ←↑↓→  ".encode().hex())["native_display"],"  ←↑↓→  ")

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
        self.push("SLI2B")
        result=self.push("FLD"+"←↑↓→".encode().hex())
        self.assertEqual(result["display"],"←↑↓→")
        self.assertCountEqual([i for i in result["panel_indicators"] if i.startswith("CURSOR_")],
                              ["CURSOR_LEFT","CURSOR_UP","CURSOR_DOWN","CURSOR_RIGHT"])
        self.assertIsNone(self.manager.blank_due)
        self.push("FLD"+"Custom -32.0".encode().hex())
        self.assertNotIn("CURSOR_RIGHT",self.push("OSDRIGHT")["panel_indicators"])
        self.assertNotIn("CURSOR_RIGHT",self.push("OSDENTER")["panel_indicators"])

    def test_wakeup_not_a_page_load_or_duplicate_power_message(self):
        self.assertEqual(self.push("PWR01")["wakeup"],0)
        self.assertEqual(self.push("PWR00"),{"power":"standby","wakeup":0})
        self.assertEqual(self.push("PWR01")["wakeup"],1)
        self.assertEqual(self.push("PWR01")["wakeup"],1)
        self.manager.status["connected"]=False
        self.assertEqual(self.manager.display_snapshot(),{"power":"unknown","wakeup":1})

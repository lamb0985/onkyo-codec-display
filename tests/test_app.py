import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from app import receiver_alias, FACTORY_NAMES, PREVIOUS_DEFAULT_MAPS, Store, desired_label, normal_display, valid_label, validate_settings, DEFAULT_SETTINGS, DEFAULT_MODES, DEFAULT_CODECS, Receiver, Manager, LEGACY_MAPS, DEFAULT_MAPS, mapped, safe_legacy_label
from unittest.mock import patch, MagicMock

class TestOCD(unittest.TestCase):
    def setUp(self):
        self.maps={"listening_modes":DEFAULT_MODES,"audio_codecs":DEFAULT_CODECS}
    def test_modes(self):
        for actual, expected in (("AllCh Stereo","AllCh Ste"),("Stereo","Stereo"),("Dolby Atmos","Atmos"),("Dolby Audio - Surr","Surround"),("DTS Neural:X","DTS NX")):
            audio=f"IFAHDMI 1,Dolby TrueHD,48 kHz,7.1 ch,{actual},5.1.4 ch,"
            self.assertEqual(desired_label(audio,self.maps,"LISTENING_MODE"),expected)
            self.assertEqual(desired_label(audio,self.maps,"CODEC"),"TrueHD")
    def test_approved_defaults_and_factory_names(self):
        self.assertEqual(DEFAULT_MODES["Game-RPG"],"RPG")
        self.assertEqual(DEFAULT_MODES["Studio-Mix"],"StudioMix")
        self.assertEqual(DEFAULT_MODES["Theater-Dimensional"],"T-D")
        self.assertEqual(DEFAULT_MODES["Dolby TrueHD"],"TrueHD")
        self.assertEqual(DEFAULT_CODECS["Dolby TrueHD"],"TrueHD")
        self.assertNotIn("Pure Audio",DEFAULT_MODES)
        self.assertEqual(FACTORY_NAMES["listening_modes"]["Dolby Surround"],"DSur")
        self.assertEqual(FACTORY_NAMES["listening_modes"]["All Channel Stereo"],"AllCh Stereo")
        self.assertEqual(FACTORY_NAMES["listening_modes"]["DTS-HD Master Audio"],"DTS-HD Master")
        self.assertEqual(FACTORY_NAMES["audio_codecs"]["DTS-HD Master Audio"],"DTS-HD MSTR")
        self.assertEqual(valid_label("Stereo    "),"Stereo")
    def test_upgrade_preserves_customizations(self):
        import copy,json
        with TemporaryDirectory() as td:
            d=Path(td)
            old=copy.deepcopy(PREVIOUS_DEFAULT_MAPS)
            old["listening_modes"]["DTS"]="Custom"
            old["listening_modes"]["Game-RPG"]="G- RPG"
            del old["audio_codecs"]["AAC"]
            (d/"mappings.json").write_text(json.dumps(old))
            (d/"config.json").write_text(json.dumps({"mapping_schema":2,"priority":"CODEC","add_padding":True}))
            s=Store(d)
            self.assertEqual(s.mappings["listening_modes"]["Dolby Surround"],"Surround")
            self.assertEqual(s.mappings["listening_modes"]["DTS"],"Custom")
            self.assertEqual(s.mappings["listening_modes"]["Game-RPG"],"RPG")
            self.assertNotIn("Pure Audio",s.mappings["listening_modes"])
            self.assertNotIn("AAC",s.mappings["audio_codecs"])
            self.assertEqual(s.settings["priority"],"CODEC")
            self.assertNotIn("add_padding",s.settings)
            self.assertEqual(json.loads((d/"mappings-pre-0.2.4.json").read_text()),old)
            self.assertEqual(Store(d).mappings,s.mappings)
    def test_current_saved_maps_preserved_and_guide_matches_defaults(self):
        import copy,json
        with TemporaryDirectory() as td:
            d=Path(td)
            initial=Store(d)
            self.assertEqual(initial.mappings,DEFAULT_MAPS)
            saved=copy.deepcopy(initial.mappings)
            saved["listening_modes"]["Dolby Atmos"]="DD Atmos"
            saved["audio_codecs"]["DTS"]="Custom"
            del saved["listening_modes"]["Stereo"]
            initial.save("mappings.json",saved)
            self.assertEqual(Store(d).mappings,saved)
        section=(Path(__file__).resolve().parents[1]/"docs"/"AUDIO_MAPPINGS.md").read_text(encoding="utf-8")
        for kind,heading in (("listening_modes","Listening Modes"),("audio_codecs","Audio Codecs")):
            table=section.split("## "+heading+"\n",1)[1].split("\n## ",1)[0]
            rows=[line.strip("|").split("|") for line in table.splitlines() if line.startswith("| ")][1:]
            self.assertEqual({k.strip():v.strip() for k,v in rows},DEFAULT_MAPS[kind])
    def test_pure_audio_no_rename(self):
        audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Pure Audio,5.1.4 ch,"
        for priority in ("CODEC","LISTENING_MODE"):
            self.assertIsNone(desired_label(audio,self.maps,priority))
            with TemporaryDirectory() as td:
                s=Store(Path(td));s.settings.update(host="test",priority=priority,menu_protection=False)
                m=Manager(s);m.identity="test";r=MagicMock()
                r.send.side_effect=lambda cmd:"SLI10" if cmd=="SLIQSTN" else audio
                with patch("app.Receiver",return_value=r):m.poll()
                r.rename.assert_not_called()
    def test_unpadded_write(self):
        r=Receiver("127.0.0.1",60128)
        with patch.object(r,"send") as send, patch.object(r,"name",return_value="Atmos        "):
            r.rename("10","Atmos")
            send.assert_called_once_with("sNMCSLBD NMAtmos",write=True)
    def test_no_audio(self):
        self.assertIsNone(desired_label("IFA,,,,Dolby Atmos,5.1.4 ch,",self.maps,"LISTENING_MODE"))
    def test_display(self):
        for display,name in (("All Stere-32.0","All Stereo"),("Atmos    -32.0","Atmos"),("THX Cinem-32.0","THX Cinema")):
            self.assertTrue(normal_display(display,name))
        for display,name in (("◗◖   -32.0","◗◖"),("DꓷAtmos-32.0","DꓷAtmos"),("◗◖Atm-32.0","◗◖Atmo")):
            self.assertTrue(normal_display(display,name))
        self.assertFalse(normal_display("1.I/O Assign","Atmos"))
        self.assertFalse(normal_display("1.I/O Assign","◗◖"))
    def test_labels(self):
        for name in DEFAULT_MODES.values():self.assertEqual(valid_label(name,9),name)
        for name in DEFAULT_CODECS.values():self.assertEqual(valid_label(name,9),name)
        with self.assertRaises(ValueError):valid_label("12345678901")
    def test_automatic_aliases_are_ascii_only(self):
        self.assertEqual(receiver_alias("0123456789",10),"012345678")
        self.assertEqual(receiver_alias("Atmos",4),"Atmo")
        self.assertEqual(receiver_alias("DꓷAtmos",9),"DDAtmos")
        for unsafe in ("\x12\x13 Atmos","Atmos\n","😀","é"):
            self.assertIsNone(receiver_alias(unsafe,10))

    def test_printable_unicode_and_byte_limit(self):
        self.assertEqual(valid_label("[DD] Atmos"),"[DD] Atmos")
        for value in ("◗◖","◗◖DD","DꓷAtmos","DԀAtmos","😀"):
            self.assertEqual(valid_label(value+"   ",9),value)
        self.assertEqual(safe_legacy_label("◗◖Atmos",9),"◗◖Atm")
        self.assertEqual(safe_legacy_label("DꓷAtmos",9),"DꓷAtmos")
        for invalid in ("\x12Atmos","\x13Atmos","\x12\x13 Atmos","\x1a","\nAtmos","\ud800","\u0085","\u202e","◗◖Atmos"):
            with self.assertRaises(ValueError):valid_label(invalid)
        r=Receiver("127.0.0.1",60128)
        with patch.object(r,"send") as send:
            with self.assertRaises(ValueError):r.rename("10","\x12\x13 Atmos")
            send.assert_not_called()
    def test_canonical_modes_and_strict_matching(self):
        self.assertEqual(len(DEFAULT_MODES),40)
        self.assertEqual(len(DEFAULT_CODECS),18)
        custom={**DEFAULT_MODES,"Dolby Atmos":"My Atmos"}
        for alias in ("Atmos","Dolby Atmos","Atmos 5.0/5.1","Dolby Atmos 2.0.2/2.1.2"):
            self.assertEqual(mapped(alias,custom),"My Atmos")
        self.assertEqual(mapped("DSurr 2.0/2.1",DEFAULT_MODES),"Surround")
        self.assertEqual(mapped("DTS-HD MSTR",DEFAULT_MODES),"DTS-HD MA")
        for unknown in ("AAC","DTS Unrecognized","Dolby Surround THX Cinema","DTS Neural:X + THX Cinema"):
            self.assertIsNone(mapped(unknown,DEFAULT_MODES))
        self.assertIsNone(desired_label("IFAHDMI 1,Dolby TrueHD,48 kHz,,Unknown mode,5.1.4 ch,",self.maps,"LISTENING_MODE"))
        self.assertIsNone(desired_label("IFAHDMI 1,Unrecognized,48 kHz,,Stereo,2.0 ch,",self.maps,"CODEC"))
    def test_legacy_migration(self):
        import json,copy
        with TemporaryDirectory() as td:
            d=Path(td); legacy=copy.deepcopy(LEGACY_MAPS)
            legacy["listening_modes"]["Atmos"]="Custom"
            legacy["listening_modes"]["Dolby Atmos"]="\x12\x13 Atmos"
            legacy["audio_codecs"]["Dolby Atmos/TrueHD"]="My Codec"
            (d/"mappings.json").write_text(json.dumps(legacy))
            s=Store(d)
            self.assertEqual(len(s.mappings["listening_modes"]),40)
            self.assertEqual(s.mappings["listening_modes"]["Dolby Atmos"],"Atmos")
            self.assertEqual(s.mappings["audio_codecs"]["Dolby Atmos"],"My Codec")
            self.assertEqual(json.loads((d/"mappings-pre-0.2.3.json").read_text()),legacy)
            self.assertEqual(Store(d).mappings,s.mappings)
            self.assertTrue(s.settings["glyph_repair_pending"])
    def test_glyph_repair_with_naming_disabled(self):
        with TemporaryDirectory() as td:
            s=Store(Path(td));s.settings["dynamic_naming"]=False
            m=Manager(s);r=MagicMock()
            r.name.return_value="\x12\x13 Atmos     ";r.display.return_value="\x12\x13 Atmos -32.0";r.send.return_value="SLI10"
            m.repair_glyph_names(r,s.settings,"10")
            r.rename.assert_called_once_with("10","DD Atmos")
    def test_store(self):
        with TemporaryDirectory() as td:
            s=Store(Path(td));s.inputs["10"]["original_name"]="Volume";s.save("inputs.json",s.inputs)
            self.assertEqual(Store(Path(td)).inputs["10"]["original_name"],"Volume")
    def test_monitoring_migration_and_independent_settings(self):
        import json
        with TemporaryDirectory() as td:
            path=Path(td)
            (path/"config.json").write_text(json.dumps({"paused":True}))
            s=Store(path)
            self.assertFalse(s.settings["paused"])
            self.assertFalse(s.settings["dynamic_naming"])
            settings=validate_settings({"paused":True,"dynamic_naming":True},s.settings)
            s.save("config.json",settings)
            self.assertTrue(Store(path).settings["paused"])
            self.assertTrue(Store(path).settings["dynamic_naming"])
            with self.assertRaises(ValueError):
                validate_settings({"dynamic_naming":"false"},settings)
    def test_audio_poll_settings(self):
        self.assertEqual(DEFAULT_SETTINGS["audio_poll_seconds"],2)
        for value in (2,60):
            self.assertEqual(validate_settings({"audio_poll_seconds":value},DEFAULT_SETTINGS)["audio_poll_seconds"],value)
        for value in (1,61,True,2.5,"2"):
            with self.assertRaises(ValueError):
                validate_settings({"audio_poll_seconds":value},DEFAULT_SETTINGS)
        with TemporaryDirectory() as td:
            s=Store(Path(td))
            s.save("config.json",dict(s.settings,audio_poll_seconds=60))
            self.assertEqual(Store(Path(td)).settings["audio_poll_seconds"],60)

    def test_setting_validation(self):
        self.assertNotIn("interval",validate_settings({"interval":300},DEFAULT_SETTINGS))
        self.assertNotIn("add_padding",validate_settings({"add_padding":True},dict(DEFAULT_SETTINGS,add_padding=True)))
        self.assertNotIn("interval",validate_settings({},dict(DEFAULT_SETTINGS,interval=300)))
        self.assertFalse(DEFAULT_SETTINGS["show_original_before_switch"])
        migrated=validate_settings({"restore_no_audio":True},dict(DEFAULT_SETTINGS,restore_no_audio=True))
        self.assertNotIn("restore_no_audio",migrated)
        self.assertFalse(migrated["show_original_before_switch"])
        self.assertTrue(validate_settings({"show_original_before_switch":True},DEFAULT_SETTINGS)["show_original_before_switch"])
        with self.assertRaises(ValueError):validate_settings({"show_original_before_switch":"True"},DEFAULT_SETTINGS)
        self.assertFalse(DEFAULT_SETTINGS["show_display_type_briefly"])
        self.assertEqual(DEFAULT_SETTINGS["original_name_seconds"],1)
        self.assertEqual(DEFAULT_SETTINGS["display_type_seconds"],1)
        selected=validate_settings({"show_display_type_briefly":True,"display_type_seconds":12},DEFAULT_SETTINGS)
        self.assertEqual(selected["display_type_seconds"],12)
        with self.assertRaises(ValueError):validate_settings({"show_original_before_switch":True},selected)
        for key in ("original_name_seconds","display_type_seconds"):
            for invalid in (0,-1,301,True,1.5,"2"):
                with self.assertRaises(ValueError):validate_settings({key:invalid},DEFAULT_SETTINGS)
        with self.assertRaises(ValueError):validate_settings({"port":0},DEFAULT_SETTINGS)
    def test_write_wire_strips_trailing_spaces(self):
        r=Receiver("127.0.0.1",60128)
        with patch.object(r,"send") as send, patch.object(r,"name",return_value="Atmos        "):
            r.rename("10","Atmos   ")
            send.assert_called_once_with("sNMCSLBD NMAtmos",write=True)
    def test_wireless_and_automatic_renames_work_together(self):
        with TemporaryDirectory() as td:
            path=Path(td)
            (path/"wireless.json").write_text('{"enabled":true,"font":"round","mode":"info"}')
            s=Store(path);s.settings["host"]="test"
            self.assertNotIn("enabled",s.wireless)
            self.assertEqual((s.wireless["font"],s.wireless["mode"],s.wireless["inactive_brightness"]),("round","info",0))
            m=Manager(s);m.identity="test"
            r=MagicMock();r.name.return_value="Volume";r.display.return_value="Volume   -32.0"
            r.send.side_effect=lambda cmd: "SLI10" if cmd=="SLIQSTN" else "IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,"
            s.settings["dynamic_naming"]=False
            m.update_wireless({"mode":"codec"})
            m.poll(r);m.poll(r);r.rename.assert_not_called()
            self.assertFalse(s.settings["dynamic_naming"])
            self.assertEqual(m.status["listening_mode"],"Dolby Atmos")
            s.settings["dynamic_naming"]=True
            m.poll(r)
            m.update_wireless({"inactive_brightness":42,"font":"round"})
            m.poll(r);r.rename.assert_called_once_with("10","Atmos")
            self.assertFalse(s.settings["paused"])

    def test_stable_rename_and_no_audio_leaves_name_unchanged(self):
        with TemporaryDirectory() as td:
            s=Store(Path(td));s.settings["host"]="test";s.inputs["10"]["original_name"]="Volume"
            m=Manager(s);m.identity="test"
            r=MagicMock(); r.name.return_value="Volume       "; r.display.return_value="Volume   -32.0"
            r.send.side_effect=lambda cmd: "SLI10" if cmd=="SLIQSTN" else "IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,"
            with patch("app.Receiver",return_value=r),patch("app.time.monotonic",return_value=0):
                m.poll();r.rename.assert_not_called()
                m.poll()
            r.rename.assert_called_once_with("10","Atmos")
            r.reset_mock();r.name.return_value="Atmos        ";r.display.return_value="Atmos    -32.0"
            r.send.side_effect=lambda cmd: "SLI10" if cmd=="SLIQSTN" else "IFA,,,,Dolby Atmos,5.1.4 ch,"
            with patch("app.Receiver",return_value=r),patch("app.time.monotonic",return_value=5) as clock:
                m.poll();clock.return_value=10;m.poll();r.rename.assert_not_called()
                clock.return_value=15;m.poll()
            r.rename.assert_not_called()

    def receiver_fixture(self,td):
        s=Store(Path(td)); s.settings["host"]="test"; s.inputs["10"]["original_name"]="Volume"
        m=Manager(s);m.identity="test"
        r=MagicMock()
        data={"name":"Volume","audio":"IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,","display":None}
        r.name.side_effect=lambda id:data["name"].ljust(13)
        r.display.side_effect=lambda:data["display"] if data["display"] is not None else data["name"].ljust(9)+"-32.0"
        r.send.side_effect=lambda cmd:"SLI10" if cmd=="SLIQSTN" else data["audio"]
        r.rename.side_effect=lambda id,label:data.update(name=label)
        return s,m,r,data

    def test_menu_and_mode_switch_debounce(self):
        with TemporaryDirectory() as td:
            s,m,r,data=self.receiver_fixture(td)
            with patch("app.Receiver",return_value=r):
                m.poll()
                data["display"]="1.I/O Assign"; m.poll(); m.poll()
                r.rename.assert_not_called()
                self.assertEqual(m.status["operation"],"menu_protection")
                data["display"]=None; m.poll()
                data["audio"]="IFAHDMI 1,Dolby TrueHD,48 kHz,,Direct,5.1.4 ch,";m.poll()
                r.rename.assert_not_called()
                m.poll()
                r.rename.assert_called_once_with("10","Direct")

    def test_final_display_and_audio_guard(self):
        for changed in ("display","audio"):
            with TemporaryDirectory() as td:
                s,m,r,data=self.receiver_fixture(td)
                with patch("app.Receiver",return_value=r):
                    m.poll()
                    if changed=="display":
                        r.display.side_effect=["Volume   -32.0","1.I/O Assign"]
                    else:
                        r.send.side_effect=["SLI10",data["audio"],"SLI10","IFAHDMI 1,Dolby TrueHD,48 kHz,,Direct,5.1.4 ch,"]
                    m.poll()
                    r.rename.assert_not_called()

    def test_transient_audio_loss_does_not_restore(self):
        with TemporaryDirectory() as td:
            s,m,r,data=self.receiver_fixture(td)
            data["name"]="Atmos"
            known=data["audio"]
            with patch("app.Receiver",return_value=r),patch("app.time.monotonic",return_value=0) as clock:
                m.poll();m.poll()
                data["audio"]="IFA,,,,Dolby Atmos,5.1.4 ch,"
                clock.return_value=5;m.poll();clock.return_value=10;m.poll()
                data["audio"]=known;clock.return_value=11;m.poll();clock.return_value=16;m.poll()
                r.rename.assert_not_called()

    def test_test_preview_and_resume(self):
        with TemporaryDirectory() as td:
            s,m,r,data=self.receiver_fixture(td)
            with patch("app.Receiver",return_value=r),patch("app.time.monotonic",return_value=0) as clock:
                m.queue_test({"id":"10","name":"Test","active_test":True})
                m.poll();m.poll()
                self.assertEqual(data["name"],"Test")
                self.assertFalse(s.settings["paused"])
                self.assertTrue(m.snapshot()["status"]["test_active"])
                clock.return_value=5;m.poll()
                self.assertEqual(data["name"],"Test")
                m.cancel_tests()
                self.assertFalse(m.snapshot()["status"]["test_active"])
                m.poll();m.poll()
                self.assertEqual(data["name"],"Atmos")
                self.assertIsNone(m.preview)

    def test_preview_expires_with_naming_disabled(self):
        with TemporaryDirectory() as td:
            s,m,r,data=self.receiver_fixture(td)
            s.settings["dynamic_naming"]=False
            with patch("app.Receiver",return_value=r),patch("app.time.monotonic",return_value=0) as clock:
                m.queue_test({"id":"10","name":"Test"})
                m.poll();m.poll();self.assertEqual(data["name"],"Test")
                clock.return_value=5;m.poll()
                clock.return_value=10;m.poll()
                self.assertEqual(data["name"],"Volume")
                self.assertFalse(s.settings["dynamic_naming"])
                self.assertIsNone(m.preview)

    def test_failed_preview_does_not_pause_or_repeat(self):
        with TemporaryDirectory() as td:
            s,m,r,data=self.receiver_fixture(td)
            data["name"]="Atmos"
            r.rename.side_effect=RuntimeError("Name write could not be verified")
            with patch("app.Receiver",return_value=r):
                m.queue_test({"id":"10","name":"Test"})
                m.poll();m.poll()
                self.assertEqual(m.status["operation"],"test_failed")
                self.assertFalse(s.settings["paused"])
                m.poll();m.poll()
                self.assertIsNone(m.preview)
                r.rename.assert_called_once()

    def test_cancel_queued_preview(self):
        with TemporaryDirectory() as td:
            s,m,r,data=self.receiver_fixture(td)
            data["name"]="Atmos"
            m.queue_test({"id":"10","name":"Test"})
            m.cancel_tests()
            with patch("app.Receiver",return_value=r):m.poll();m.poll()
            self.assertIsNone(m.pending_test);r.rename.assert_not_called()

if __name__=="__main__":unittest.main()


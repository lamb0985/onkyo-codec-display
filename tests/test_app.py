import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from app import FACTORY_NAMES, PREVIOUS_DEFAULT_MAPS, Store, desired_label, normal_display, valid_label, validate_settings, DEFAULT_SETTINGS, DEFAULT_MODES, DEFAULT_CODECS, Receiver, Manager, LEGACY_MAPS, DEFAULT_MAPS, mapped, safe_legacy_label
from unittest.mock import patch, MagicMock

class TestOCD(unittest.TestCase):
    def setUp(self):
        self.maps={"listening_modes":DEFAULT_MODES,"audio_codecs":DEFAULT_CODECS}
    def test_modes(self):
        for actual, expected in (("AllCh Stereo","All Stereo"),("Stereo","Stereo"),("Dolby Atmos","DD Atmos"),("Dolby Audio - Surr","Surround"),("DTS Neural:X","Neural:X")):
            audio=f"IFAHDMI 1,Dolby TrueHD,48 kHz,7.1 ch,{actual},5.1.4 ch,"
            self.assertEqual(desired_label(audio,self.maps,"LISTENING_MODE"),expected)
            self.assertEqual(desired_label(audio,self.maps,"CODEC"),"DD TrueHD")
    def test_approved_defaults_and_factory_names(self):
        self.assertEqual(DEFAULT_MODES["Game-RPG"],"G-RPG")
        self.assertEqual(DEFAULT_MODES["Studio-Mix"],"Studio-Mix")
        self.assertEqual(DEFAULT_MODES["Theater-Dimensional"],"T-D")
        self.assertEqual(DEFAULT_MODES["Dolby TrueHD"],"TrueHD")
        self.assertEqual(DEFAULT_CODECS["Dolby TrueHD"],"DD TrueHD")
        self.assertNotIn("Pure Audio",DEFAULT_MODES)
        self.assertEqual(FACTORY_NAMES["listening_modes"]["Dolby Surround"],"DSur")
        self.assertEqual(FACTORY_NAMES["listening_modes"]["All Channel Stereo"],"AllCh Stereo")
        self.assertEqual(FACTORY_NAMES["listening_modes"]["DTS-HD Master Audio"],"DTS-HD MSTR")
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
            (d/"config.json").write_text(json.dumps({"mapping_schema":2,"priority":"CODEC"}))
            s=Store(d)
            self.assertEqual(s.mappings["listening_modes"]["Dolby Surround"],"Surround")
            self.assertEqual(s.mappings["listening_modes"]["DTS"],"Custom")
            self.assertEqual(s.mappings["listening_modes"]["Game-RPG"],"G-RPG")
            self.assertNotIn("Pure Audio",s.mappings["listening_modes"])
            self.assertNotIn("AAC",s.mappings["audio_codecs"])
            self.assertEqual(s.settings["priority"],"CODEC")
            self.assertTrue(s.settings["add_padding"])
            self.assertEqual(json.loads((d/"mappings-pre-0.2.4.json").read_text()),old)
            self.assertEqual(Store(d).mappings,s.mappings)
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
            r.rename("10","Atmos","Volume       ",pad=False)
            send.assert_called_once_with("sNMCSLBD NMAtmos",write=True)
    def test_no_audio(self):
        self.assertIsNone(desired_label("IFA,,,,Dolby Atmos,5.1.4 ch,",self.maps,"LISTENING_MODE"))
    def test_display(self):
        for display,name in (("All Stere-32.0","All Stereo"),("Atmos    -32.0","Atmos"),("THX Cinem-32.0","THX Cinema")):
            self.assertTrue(normal_display(display,name))
        self.assertFalse(normal_display("1.I/O Assign","Atmos"))
    def test_labels(self):
        for name in DEFAULT_MODES.values():valid_label(name)
        for name in DEFAULT_CODECS.values():valid_label(name)
        with self.assertRaises(ValueError):valid_label("12345678901")
    def test_ascii_only(self):
        self.assertEqual(valid_label("[DD] Atmos"),"[DD] Atmos")
        for invalid in ("\x12Atmos","\x13Atmos","\x12\x13 Atmos","\x1a","\nAtmos","😀"):
            with self.assertRaises(ValueError):valid_label(invalid)
        r=Receiver("127.0.0.1",60128)
        with patch.object(r,"send") as send:
            with self.assertRaises(ValueError):r.rename("10","\x12\x13 Atmos","Dolby Surr   ")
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
            self.assertEqual(s.mappings["listening_modes"]["Dolby Atmos"],"DD Atmos")
            self.assertEqual(s.mappings["audio_codecs"]["Dolby Atmos"],"My Codec")
            self.assertEqual(json.loads((d/"mappings-pre-0.2.3.json").read_text()),legacy)
            self.assertEqual(Store(d).mappings,s.mappings)
            self.assertTrue(s.settings["glyph_repair_pending"])
    def test_glyph_repair_while_paused(self):
        with TemporaryDirectory() as td:
            s=Store(Path(td));s.settings["paused"]=True
            m=Manager(s);r=MagicMock()
            r.name.return_value="\x12\x13 Atmos     ";r.display.return_value="\x12\x13 Atmos -32.0";r.send.return_value="SLI10"
            m.repair_glyph_names(r,s.settings,"10")
            r.rename.assert_called_once_with("10","DD Atmos","\x12\x13 Atmos     ")
    def test_store(self):
        with TemporaryDirectory() as td:
            s=Store(Path(td));s.inputs["10"]["original_name"]="Volume";s.save("inputs.json",s.inputs)
            self.assertEqual(Store(Path(td)).inputs["10"]["original_name"],"Volume")
    def test_setting_validation(self):
        with self.assertRaises(ValueError):validate_settings({"interval":0},DEFAULT_SETTINGS)
        self.assertEqual(validate_settings({"interval":5},DEFAULT_SETTINGS)["interval"],5)
    def test_write_wire_padding(self):
        r=Receiver("127.0.0.1",60128)
        with patch.object(r,"send") as send, patch.object(r,"name",return_value="Atmos        "):
            r.rename("10","Atmos","Volume       ")
            send.assert_called_once_with("sNMCSLBD NMAtmos        ",write=True)
    def test_immediate_rename_and_restore(self):
        with TemporaryDirectory() as td:
            s=Store(Path(td));s.settings["host"]="test";s.inputs["10"]["original_name"]="Volume"
            m=Manager(s);m.identity="test"
            r=MagicMock(); r.name.return_value="Volume       "; r.display.return_value="Volume   -32.0"
            r.send.side_effect=lambda cmd: "SLI10" if cmd=="SLIQSTN" else "IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,"
            with patch("app.Receiver",return_value=r):m.poll()
            r.rename.assert_called_once_with("10","DD Atmos","Volume       ")
            r.reset_mock();r.name.return_value="DD Atmos     ";r.display.return_value="DD Atmos -32.0"
            r.send.side_effect=lambda cmd: "SLI10" if cmd=="SLIQSTN" else "IFA,,,,Dolby Atmos,5.1.4 ch,"
            with patch("app.Receiver",return_value=r):m.poll()
            r.rename.assert_called_once_with("10","Volume","DD Atmos     ")

if __name__=="__main__":unittest.main()


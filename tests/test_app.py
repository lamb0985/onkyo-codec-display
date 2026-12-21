import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from app import Store, desired_label, normal_display, valid_label, validate_settings, DEFAULT_SETTINGS, DEFAULT_MODES, DEFAULT_CODECS, Receiver, Manager, DOLBY_GLYPH, glyph_text
from unittest.mock import patch, MagicMock

class TestOCD(unittest.TestCase):
    def setUp(self):
        self.maps={"listening_modes":DEFAULT_MODES,"audio_codecs":DEFAULT_CODECS}
    def test_modes(self):
        for actual, expected in (("AllCh Stereo","All Stereo"),("Stereo","Stereo"),("Dolby Atmos","Atmos"),("Dolby Audio - Surr","Dolby Surr"),("DTS Neural:X","Neural:X")):
            audio=f"IFAHDMI 1,Dolby TrueHD,48 kHz,7.1 ch,{actual},5.1.4 ch,"
            self.assertEqual(desired_label(audio,self.maps,"LISTENING_MODE"),expected)
            self.assertEqual(desired_label(audio,self.maps,"CODEC"),"TrueHD")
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
    def test_native_dolby_glyph(self):
        glyph=DOLBY_GLYPH
        self.assertEqual(valid_label("[DD] Atmos"),glyph+" Atmos")
        self.assertEqual(valid_label(glyph+" TrueHD"),glyph+" TrueHD")
        self.assertEqual(glyph_text(glyph+" Atmos"),"[DD] Atmos")
        self.assertTrue(normal_display(glyph+" Atmos -32.0",glyph+" Atmos"))
        self.assertTrue(normal_display(glyph+" TrueHD-32.0",glyph+" TrueHD"))
        self.assertFalse(normal_display("1.I/O Assign",glyph+" Atmos"))
        for invalid in ("\x12Atmos","\x13Atmos","\x12\x13\x00","[DD] 12345678","\x1a","\nAtmos","😀"):
            with self.assertRaises(ValueError):valid_label(invalid)
        r=Receiver("127.0.0.1",60128)
        with patch.object(r,"send") as send, patch.object(r,"name",return_value=glyph+" Atmos     "):
            r.rename("10",valid_label("[DD] Atmos"),"Dolby Surr   ")
            send.assert_called_once_with("sNMCSLBD NM"+glyph+" Atmos     ",write=True)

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
            r.rename.assert_called_once_with("10","Atmos","Volume       ")
            r.reset_mock();r.name.return_value="Atmos        ";r.display.return_value="Atmos    -32.0"
            r.send.side_effect=lambda cmd: "SLI10" if cmd=="SLIQSTN" else "IFA,,,,Dolby Atmos,5.1.4 ch,"
            with patch("app.Receiver",return_value=r):m.poll()
            r.rename.assert_called_once_with("10","Volume","Atmos        ")

if __name__=="__main__":unittest.main()

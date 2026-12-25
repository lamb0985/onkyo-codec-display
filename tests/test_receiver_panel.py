import unittest
from app import FACTORY_NAMES, mirror_message, panel_indicators


class ReceiverPanelTests(unittest.TestCase):
    def test_input_vs_listening_mode(self):
        for codec, mode, lights in [
            ("Multich PCM", "DSur", {"PCM", "SURR"}),
            ("DD+", "Stereo", {"DOLBY"}),
            ("Dolby Atmos/TrueHD", "Atmos", {"DOLBY"}),
            ("DTS-HD MSTR", "DTS Neural:X", {"DTS", "NEURAL:X"}),
            ("PCM", "DTS Neural:X + THX Cinema", {"PCM", "NEURAL:X", "THX"}),
            ("DTHD", "THX Sel Gam", {"DOLBY", "THX"}),
            ("DSD", "Direct", {"DSD"}),
            ("N/A", "N/A", set()),
        ]:
            with self.subTest(codec=codec, mode=mode):
                status = dict(connected=True, power="on", active="10",
                              panel_audio=["HDMI 1", codec, "48 kHz", "2.0 ch", mode, ""])
                self.assertEqual(set(panel_indicators(status)), lights | ({"HDMI"} if lights else set()))
        status.update(active="2B", network_link="E", muted=True, panel_audio=["NET", "PCM", "", "", "Stereo", "2.1 ch"])
        self.assertEqual(set(panel_indicators(status)), {"NET", "PCM", "FL", "FR", "SW", "MUTING"})
        self.assertEqual(panel_indicators(dict(status, power="standby")), [])

    def test_no_invented_output_or_codec(self):
        status=dict(connected=True,power="on",active="10",panel_audio=["","","","7.1 ch","Dolby Atmos",""])
        self.assertEqual(panel_indicators(status),[])
        for layout in ("5.1.2 ch","5.1.4 ch"):
            status["panel_audio"][5]=layout
            self.assertCountEqual(panel_indicators(status),{"FL","C","FR","SL","SR","SW","HL","HR"})
        status["panel_audio"][4:]=["IMAX DTS","5.1 ch"]
        self.assertCountEqual(panel_indicators(status),{"FL","FR","C","SW"})

    def test_mirror_until_normal_display_returns(self):
        item = {"current_name": "Surround", "original_name": "DVD"}
        for text in ("Volume -32.0", "Setup", "Muting", "Stereo", "DialogNorm: +4 dB"):
            self.assertTrue(mirror_message({"display": text}, item, 14), text)
        for text in ("Surround", "Surround -32.0", "Surround -32.0 dB", ""):
            self.assertFalse(mirror_message({"display": text}, item, 14), text)
        self.assertFalse(mirror_message({"display": "123456789-32.0"}, {"current_name":"123456789"}, 14))
        self.assertTrue(mirror_message({"display": "Volume -32.0"}, {}, 14))
        self.assertFalse(mirror_message({"display": "Custom -32.0"}, {"factory_name":"DVD"}, 14))
        self.assertTrue(mirror_message({"display": "IMAX DTS:X","listening_mode":"IMAX DTS:X"}, {}, 14))

    def test_factory_labels(self):
        modes, codecs = FACTORY_NAMES["listening_modes"], FACTORY_NAMES["audio_codecs"]
        self.assertEqual((modes["Dolby Atmos"], codecs["Dolby Atmos"]), ("Atmos", "ATMOS"))
        self.assertEqual((modes["DTS-HD Master Audio"], codecs["DTS-HD Master Audio"]),
                         ("DTS-HD Master", "DTS-HD MSTR"))
        self.assertNotIn("AAC", codecs)

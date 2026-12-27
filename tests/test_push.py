import socket
import struct
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from app import Manager, Store, PushReceiver, Receiver
from unittest.mock import patch

def frame(message):
    payload=("!1"+message+"\x1a\r\n").encode()
    return struct.pack(">4sIIB3s", b"ISCP", 16, len(payload), 1, b"\0"*3)+payload

def wait_for(predicate, timeout=5):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if predicate(): return True
        time.sleep(.02)
    return bool(predicate())

class MockAVR:
    def __init__(self):
        self.server=socket.socket()
        self.server.bind(("127.0.0.1",0));self.server.listen()
        self.server.settimeout(.1)
        self.port=self.server.getsockname()[1]
        self.stop=threading.Event()
        self.conn=None;self.commands=[];self.command_times=[];self.connections=0;self.name="Atmos"
        self.audio="IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,"
        self.mode_accept=True; self.mode_transition=False; self.echo_name=True; self.mode_push_only=False; self.stale_name_reads=0; self.prior_name=None; self.menu=None; self.active="10"; self.power="01"; self.cable_name="CableBox"
        self.withhold=set()
        self.lock=threading.Lock()
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def display(self):
        if self.menu is not None: return "FLD"+self.menu.encode().hex()
        name=self.name if self.active=="10" else self.cable_name if self.active=="01" else "NET"
        return "FLD"+(name.encode()[:9].ljust(9,b" ")+b"-32.0").hex()

    def push(self,message):
        with self.lock:
            if self.conn: self.conn.sendall(frame(message))

    def run(self):
        while not self.stop.is_set():
            try: conn,_=self.server.accept()
            except (socket.timeout,OSError): continue
            self.connections+=1
            conn.settimeout(.1)
            self.conn=conn
            buf=bytearray()
            try:
                while not self.stop.is_set():
                    try: data=conn.recv(65536)
                    except socket.timeout: continue
                    if not data: break
                    buf.extend(data)
                    while len(buf)>=16:
                        _,h,n,_,_=struct.unpack(">4sIIB3s",buf[:16])
                        if len(buf)<h+n: break
                        cmd=bytes(buf[h:h+n]).decode()[2:].rstrip("\r")
                        del buf[:h+n]; self.commands.append(cmd); self.command_times.append((time.monotonic(),cmd))
                        response=None
                        if cmd=="PWRQSTN": response="PWR"+self.power
                        elif cmd in ("PWR00","PWR01"):
                            self.power=cmd[3:]; response=cmd
                        elif cmd=="SLIQSTN": response="SLI"+self.active
                        elif cmd in ("SLI10","SLI2B","SLI01"):
                            self.active=cmd[3:]; response=cmd
                        elif cmd=="DIMQSTN": response="DIM02"
                        elif cmd=="IFAQSTN": response=self.audio
                        elif cmd in ("LMD00","LMD01","LMD80","LMD82"):
                            if self.mode_accept:
                                fields=self.audio.split(",")
                                fields[4]={"LMD00":"Stereo","LMD01":"Direct","LMD80":"Dolby Atmos" if "Atmos" in fields[1] else "Dolby Surround","LMD82":"DTS:X" if fields[1]=="DTS:X" else "DTS Neural:X"}[cmd]
                                self.audio=",".join(fields)
                                if self.mode_transition:
                                    self.audio="IFAHDMI 1,,,,,,"
                                    self.menu="\x12\x13 DSur"
                                    self.push(self.display())
                                    self.push(self.audio)
                            if self.mode_push_only:
                                self.push(self.audio)
                            else: response=cmd
                        elif cmd=="FLDQSTN": response=self.display()
                        elif cmd=="NRIQSTN": response='NRI<response><model>TX-RZ50</model><selectorlist><selector id="10" name="BD/DVD" value="1" zone="07"/><selector id="2B" name="NET" value="1" zone="07"/><selector id="80" name="Source" value="1" zone="06"/></selectorlist></response>' 
                        elif cmd=="sNMCQSTNSLCBL": response="sNMCSLCBLNM"+self.cable_name.ljust(13)
                        elif cmd.startswith("sNMCQSTNSL"):
                            if self.stale_name_reads and self.prior_name:
                                self.stale_name_reads-=1
                                response="sNMCSLBD NM"+self.prior_name.ljust(13)
                            else: response="sNMCSLBD NM"+self.name.ljust(13)
                        elif cmd.startswith("sNMCSLCBLNM"):
                            self.cable_name=cmd[len("sNMCSLCBLNM"):].strip(); response=self.display()
                        elif cmd.startswith("sNMCSLBD NM"):
                            self.prior_name=self.name
                            self.name=cmd[len("sNMCSLBD NM"):].strip()
                            if self.echo_name: response=self.display()
                        if response and cmd not in self.withhold: self.push(response)
            except (ConnectionError,OSError): pass
            finally:
                self.conn=None;conn.close()

    def close(self):
        self.stop.set()
        self.server.close()
        if self.conn:
            try: self.conn.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        self.thread.join(2)

class TestPush(unittest.TestCase):
    def test_unicode_rename_both_transports(self):
        avr=MockAVR()
        try:
            for transport in (Receiver,PushReceiver):
                receiver=transport("127.0.0.1",avr.port)
                try:
                    receiver.rename("10","◗◖")
                    self.assertEqual((receiver.observed_name("10") if isinstance(receiver,PushReceiver) else receiver.name("10")).strip(),"◗◖")
                    self.assertIn("sNMCSLBD NM◗◖",avr.commands)
                finally:
                    if isinstance(receiver,PushReceiver): receiver.close()
        finally: avr.close()


    def test_blank_display_recovery_and_audio_transition(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            store=Store(Path(td)); store.settings.update(host="127.0.0.1",port=avr.port)
            store.inputs["10"].update(original_name="BD/DVD",current_name="Atmos")
            m=Manager(store); stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True); worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                avr.menu=""; avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.menu_busy))
                avr.audio="IFAHDMI 1,PCM,48 kHz,2.0 ch,DD DSurr,5.1.4 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:m.display_snapshot()["listening"]=="Dolby Surround"))
                self.assertEqual(m.display_snapshot()["codec"],"PCM")
                self.assertEqual(avr.name,"Atmos")
                avr.menu=None  # No normal FLD push or volume adjustment.
                self.assertTrue(wait_for(lambda:avr.name=="Surround" and m.status["display"].startswith("Surround"),2))
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                count=avr.commands.count("FLDQSTN")
                avr.menu=""; avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.blank_retries==2 and m.blank_due is None,2))
                time.sleep(.35)
                self.assertEqual(avr.commands.count("FLDQSTN"),count+2)
                self.assertEqual(avr.name,"Surround")
                self.assertEqual(avr.connections,1)
            finally:
                stop.set(); worker.join(3); avr.close()

    def test_wireless_recovers_after_blank_and_no_audio_without_writes(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port)
            s.inputs["10"].update(original_name="BD/DVD",current_name="Atmos")
            m=Manager(s); m.update_wireless({"mode":"info"})
            stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring" and m.status["connected"]))
                avr.menu=""; avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.menu_busy))
                avr.audio="IFAHDMI 1,PCM,48 kHz,2.0 ch,DD DSurr,5.1.4 ch,"
                avr.push("IFAN/A")
                self.assertTrue(wait_for(lambda:m.display_snapshot().get("info")=="PCM        2.0",2))
                self.assertEqual(m.display_snapshot()["listening"],"Dolby Surround")
                self.assertTrue(m.menu_busy)
                self.assertFalse(any(c.startswith("sNMCSL") for c in avr.commands))
                avr.menu="1.I/O Assign";avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.status["display"]==avr.menu))
                before=avr.commands.count("IFAQSTN")
                avr.push("IFAN/A")
                self.assertTrue(wait_for(lambda:m.status["audio_format"]==""))
                time.sleep(.5)
                self.assertEqual(avr.commands.count("IFAQSTN"),before)
            finally:
                stop.set();worker.join(3);avr.close()

    def test_incomplete_push_then_pcm_without_second_push(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            store=Store(Path(td)); store.settings.update(host="127.0.0.1",port=avr.port)
            store.inputs["10"].update(original_name="BD/DVD",current_name="Atmos")
            m=Manager(store); stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True); worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                avr.audio="IFAHDMI 1,PCM,48 kHz,2.0 ch,DD DSurr,5.1.4 ch,"
                avr.push("IFAHDMI 1,,,,,,")
                self.assertTrue(wait_for(lambda:avr.name=="Surround",2))
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                for volume in ("65","66"):
                    avr.menu="Volume -31.5"; avr.push(avr.display()); avr.push("MVL"+volume)
                    self.assertTrue(wait_for(lambda:m.overlay_due is not None,1))
                    avr.menu=None
                    self.assertTrue(wait_for(lambda:m.status["display"].startswith("Surround") and not m.menu_busy,2))
                    self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                avr.audio="IFAHDMI 1,,,,,,"; avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:m.status["operation"]=="waiting" and m.audio_retries==2,2))
                count=len(avr.commands); time.sleep(.4)
                self.assertEqual(len(avr.commands),count)
                self.assertEqual(avr.name,"Surround")
            finally:
                stop.set(); worker.join(3); avr.close()

    def test_wireless_dimmer_uses_one_initial_read_then_pushes(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,dynamic_naming=False)
            m=Manager(s);stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                self.assertNotIn("DIMQSTN",avr.commands)
                m.update_wireless({"dimmer_integration":True})
                self.assertTrue(wait_for(lambda:m.display_snapshot().get("dimmer")=="02"))
                for code in ("00","01","02","00"):
                    avr.push("DIM"+code)
                    self.assertTrue(wait_for(lambda:m.display_snapshot().get("dimmer")==code))
                self.assertEqual([cmd for cmd in avr.commands if cmd.startswith("DIM")],["DIMQSTN"])
                self.assertEqual(avr.connections,1)
                self.assertFalse(any(cmd.startswith("sNMCSL") for cmd in avr.commands))
            finally:
                stop.set();worker.join(2);avr.close()

    def test_audio_poll_without_push_keeps_last_format_until_pcm(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            avr.audio="IFAHDMI 1,Dolby Audio - DD+,48 kHz,5.1 ch,Dolby Audio - Surr,5.1.4 ch,"
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,priority="CODEC")
            s.inputs["10"].update(original_name="BD/DVD",current_name="Atmos")
            m=Manager(s);m.update_wireless({"mode":"info"})
            stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring" and m.status["audio_format"]=="Dolby Audio - DD+"))
                before=len(avr.commands)
                avr.audio="IFAN/A"
                self.assertTrue(wait_for(lambda:len(avr.commands)>before,3))
                self.assertTrue(wait_for(lambda:m.transport.last_audio_at>avr.command_times[before][0]))
                self.assertEqual(avr.commands[before:],["IFAQSTN"])
                self.assertEqual(m.status["audio_format"],"Dolby Audio - DD+")
                avr.audio="IFAHDMI 1,PCM,44.1 kHz,2.0 ch,Dolby Audio - Surr,5.1.4 ch,"
                self.assertTrue(wait_for(lambda:avr.name=="PCM" and m.status["operation"]=="monitoring",3))
                self.assertEqual(m.display_snapshot()["info"],"PCM        2.0")
                self.assertEqual(m.status["output_channels"],"5.1.4 ch")
                self.assertEqual(avr.connections,1)
                self.assertEqual([c for c in avr.commands[before:] if c.startswith("sNMCSL")],["sNMCSLBD NMPCM"])
            finally:
                stop.set();worker.join(2);avr.close()

    def test_persistent_session_idle_menu_resume_and_pause(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,interval=300)
            s.inputs["10"].update(original_name="BD/DVD",current_name="Atmos")
            m=Manager(s); stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                self.assertEqual(avr.connections,1)
                count=len(avr.commands)
                time.sleep(.6)
                self.assertEqual(len(avr.commands),count,"idle should send zero commands")
                avr.push("MVL25")
                time.sleep(.4)
                self.assertEqual(len(avr.commands),count,"volume update should not trigger queries")
                # A legacy five-minute interval must not delay an audio push.
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Stereo,2.0 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:avr.name=="Stereo",timeout=2),"audio push must rename immediately")
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                avr.menu="1.I/O Assign";avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.status["operation"]=="menu_protection"))
                self.assertIn("1.I/O Assign",m.status["message"])
                before=len(avr.commands)
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Direct,7.1 ch,"
                avr.push(avr.audio)
                time.sleep(.6)
                self.assertEqual(len(avr.commands),before,"menu protection should send zero commands")
                old_logs=len(m.logbuf)
                avr.menu=None;avr.push(avr.display())
                self.assertTrue(wait_for(lambda:avr.name=="Direct",timeout=.75),"menu exit must rename immediately")
                self.assertNotIn("Waiting for two stable receiver readings",[row["message"] for row in list(m.logbuf)[old_logs:]],"no repeated cached-read pass after menu closes")
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                self.assertEqual(avr.connections,1)
                self.assertEqual([x for x in avr.commands if x.startswith("sNMCSL")],["sNMCSLBD NMStereo","sNMCSLBD NMDirect"])
                with s.lock:
                    s.settings["paused"]=True;m.stop_communication()
                self.assertTrue(wait_for(lambda:avr.conn is None))
                self.assertFalse(m.snapshot()["status"]["connected"])
                self.assertTrue(s.settings["dynamic_naming"])
                self.assertEqual(m.display_snapshot()["power"],"unknown")
                with self.assertRaisesRegex(ValueError,"Resume"):
                    m.queue_control({"action":"power","value":"on"})
                before=len(avr.commands)
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Stereo,2.0 ch,"
                time.sleep(.35)
                self.assertEqual(len(avr.commands),before)
                self.assertEqual(avr.connections,1)
                with s.lock:
                    s.settings["paused"]=False;m.cancel_tests()
                self.assertTrue(wait_for(lambda:avr.name=="Stereo" and m.status["operation"]=="monitoring"))
                self.assertEqual(avr.connections,2)
                self.assertTrue(s.settings["dynamic_naming"])
            finally:
                stop.set()
                worker.join(3)
                avr.close()

    def test_optional_original_name_transition(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,show_original_before_switch=True,original_name_seconds=2)
            s.inputs["10"].update(original_name="CinemaBox",current_name="Atmos")
            m=Manager(s); stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            writes=lambda:[(t,c) for t,c in avr.command_times if c.startswith("sNMCSL")]
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                self.assertEqual(writes(),[])
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Stereo,2.0 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:avr.name=="CinemaBox",timeout=.75))
                self.assertTrue(wait_for(lambda:avr.name=="Stereo"))
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring" and m.original_transition is None))
                self.assertEqual([c for t,c in writes()],["sNMCSLBD NMCinemaBox","sNMCSLBD NMStereo"])
                self.assertGreaterEqual(writes()[1][0]-writes()[0][0],1.99)
                # An unrelated update with the same alias must not trigger a transition.
                avr.push("IFVHDMI 1,2160p")
                time.sleep(.5)
                self.assertEqual(len(writes()),2)
                # Open a menu during the hold and replace the intended alias.
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Direct,7.1 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:avr.name=="CinemaBox",timeout=.75))
                avr.menu="1.I/O Assign";avr.push(avr.display())
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Dolby Atmos,5.1.4 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:m.status["operation"]=="menu_protection"))
                count=len(avr.commands);time.sleep(2.2)
                self.assertEqual(len(avr.commands),count)
                self.assertEqual(len(writes()),3)
                avr.menu=None;avr.push(avr.display())
                self.assertTrue(wait_for(lambda:avr.name=="Atmos"))
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring" and m.original_transition is None))
                self.assertEqual([c for t,c in writes()][2:],["sNMCSLBD NMCinemaBox","sNMCSLBD NMAtmos"])
                # Disabling the feature restores immediate, single-write behavior.
                with s.lock:
                    s.settings["show_original_before_switch"]=False;m.control_generation+=1
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Direct,7.1 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:avr.name=="Direct",timeout=.75))
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                self.assertEqual([c for t,c in writes()][4:],["sNMCSLBD NMDirect"])
            finally:
                stop.set();worker.join(3);avr.close()

    def test_brief_display_type_once_and_restore(self):
        with TemporaryDirectory() as td:
            avr=MockAVR();avr.name="CinemaBox"
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,show_display_type_briefly=True,display_type_seconds=1)
            s.inputs["10"].update(original_name="CinemaBox",current_name="CinemaBox")
            m=Manager(s);stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            writes=lambda:[(t,c) for t,c in avr.command_times if c.startswith("sNMCSL")]
            try:
                self.assertTrue(wait_for(lambda:avr.name=="Atmos" and m.status["operation"]=="display_brief"))
                self.assertTrue(wait_for(lambda:avr.name=="CinemaBox" and m.brief_display is None))
                self.assertGreaterEqual(writes()[1][0]-writes()[0][0],.99)
                self.assertEqual([c for _,c in writes()],["sNMCSLBD NMAtmos","sNMCSLBD NMCinemaBox"])
                avr.push(avr.audio);avr.push("IFVHDMI 1,2160p");avr.push("MVL25")
                time.sleep(.4)
                self.assertEqual(len(writes()),2,"unchanged alias must not flash again")
                # Change the alias mid-hold. New duration starts after the new write.
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Stereo,2.0 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:avr.name=="Stereo"))
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Direct,7.1 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:avr.name=="Direct"))
                # Menu protection must defer expiration without sending queries.
                avr.menu="1.I/O Assign";avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.status["operation"]=="menu_protection"))
                count=len(avr.commands);time.sleep(1.2)
                self.assertEqual(len(avr.commands),count)
                self.assertEqual(avr.name,"Direct")
                avr.menu=None;avr.push(avr.display())
                self.assertTrue(wait_for(lambda:avr.name=="CinemaBox" and m.brief_display is None))
                self.assertEqual([c for _,c in writes()][2:],["sNMCSLBD NMStereo","sNMCSLBD NMDirect","sNMCSLBD NMCinemaBox"])
                avr.audio="IFAHDMI 1,Dolby TrueHD,48 kHz,,Stereo,2.0 ch,"
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:avr.name=="Stereo"))
                with s.lock:s.settings["paused"]=True;m.stop_communication()
                self.assertTrue(wait_for(lambda:avr.conn is None and not m.status["connected"]))
                time.sleep(1.2)
                self.assertEqual(avr.name,"Stereo")
                with s.lock:s.settings["paused"]=False;m.cancel_tests()
                self.assertTrue(wait_for(lambda:avr.name=="CinemaBox" and m.brief_display is None))
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                # Turning both off returns to ordinary continuous display.
                with s.lock:s.settings["show_display_type_briefly"]=False;m.control_generation+=1
                self.assertTrue(wait_for(lambda:avr.name=="Stereo"))
                time.sleep(1.2)
                self.assertEqual(avr.name,"Stereo")
            finally:
                stop.set();worker.join(3);avr.close()

    def test_brief_display_restores_previous_input_on_switch(self):
        with TemporaryDirectory() as td:
            avr=MockAVR();avr.name="CinemaBox"
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,show_display_type_briefly=True,display_type_seconds=2)
            s.inputs["10"].update(original_name="CinemaBox",current_name="CinemaBox")
            s.inputs["01"].update(original_name="CableBox",current_name="CableBox")
            m=Manager(s);stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:avr.name=="Atmos" and m.brief_display is not None))
                avr.active="01";avr.push("SLI01");avr.push(avr.display())
                self.assertTrue(wait_for(lambda:avr.name=="CinemaBox" and avr.cable_name=="Atmos"))
                self.assertTrue(wait_for(lambda:avr.cable_name=="CableBox" and m.brief_display is None))
                self.assertEqual(s.inputs["10"]["original_name"],"CinemaBox")
                self.assertEqual(s.inputs["01"]["original_name"],"CableBox")
            finally:
                stop.set();worker.join(3);avr.close()

    @patch("app.WAKE_RETRY",.08)
    def test_slow_wake_keeps_native_display_and_never_replays_power(self):
        with TemporaryDirectory() as td:
            avr=MockAVR(); avr.power="00"; avr.name="Volume"
            avr.audio="IFAHDMI 1,Multich PCM,48 kHz,2.0 ch,Dolby Audio - Surr,5.1.4 ch,"
            s=Store(Path(td)); s.settings.update(host="127.0.0.1",port=avr.port,dynamic_naming=False,menu_protection=True)
            m=Manager(s); m.update_wireless({"mode":"mirror"})
            stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True)
            try:
                worker.start()
                self.assertTrue(wait_for(lambda:m.status["power"]=="standby"))
                avr.withhold.update(("PWR01","PWRQSTN","IFAQSTN","SLIQSTN"))
                with s.lock: m.queue_control({"action":"power","value":"on"})
                self.assertTrue(wait_for(lambda:avr.commands.count("PWRQSTN")>=3,2))
                avr.push("DIM00")
                avr.push("FLD566F6C756D652020202D33322E30")
                self.assertTrue(wait_for(lambda:m.wake_line is not None,1))
                self.assertEqual(m.display_snapshot()["power"],"standby")
                avr.push("PWR01")
                self.assertTrue(wait_for(lambda:m.display_snapshot().get("native_display")=="Volume   -32.0",1))
                avr.push("SLI10")
                self.assertTrue(wait_for(lambda:avr.commands.count("IFAQSTN")>=2,2))
                for panel in (m.snapshot()["status"],m.display_snapshot()):
                    self.assertEqual(panel["native_display"],"Volume   -32.0")
                    self.assertEqual(panel["power"],"on")
                avr.push("MVL64")
                avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:m.status["audio_format"]=="Multich PCM" and not m.wake_until,1))
                self.assertEqual(m.display_snapshot()["native_display"],"Volume   -32.0")
                self.assertEqual(avr.commands.count("PWR01"),1)
                self.assertEqual(avr.connections,1)
                self.assertFalse(any(c.startswith("sNMCSL") for c in avr.commands))
            finally:
                stop.set(); worker.join(2); avr.close()

    def test_dashboard_controls_standby_input_and_pause(self):
        with TemporaryDirectory() as td:
            avr=MockAVR();avr.power="00"
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port)
            s.inputs["10"].update(original_name="CinemaBox",current_name="Atmos")
            m=Manager(s);stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            def control(action,value):
                with s.lock:m.queue_control({"action":action,"value":value})
            try:
                self.assertTrue(wait_for(lambda:m.status["power"]=="standby"))
                time.sleep(.4)
                self.assertEqual(avr.commands,["PWRQSTN"])
                control("power","on")
                self.assertTrue(wait_for(lambda:m.status["power"]=="on" and m.status["operation"]=="monitoring"))
                self.assertEqual(m.snapshot()["status"]["control_inputs"],{"10":"CinemaBox","2B":"NET"})
                with self.assertRaises(ValueError):control("input","80")
                control("input","2B")
                self.assertTrue(wait_for(lambda:m.status["active"]=="2B" and not m.control_request))
                self.assertEqual(avr.active,"2B")
                self.assertEqual([c for c in avr.commands if c.startswith("sNMCSL")],[])
                control("input","10")
                self.assertTrue(wait_for(lambda:m.status["active"]=="10" and m.status["operation"]=="monitoring"))
                avr.menu="1.I/O Assign";avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.status["operation"]=="menu_protection"))
                control("power","standby")
                self.assertTrue(wait_for(lambda:m.status["power"]=="standby" and not m.control_request))
                self.assertEqual(avr.power,"00")
                with s.lock:
                    s.settings["dynamic_naming"]=False;m.control_generation+=1
                self.assertTrue(wait_for(lambda:avr.conn is not None and m.status["connected"]))
                avr.menu=None
                control("power","on")
                self.assertTrue(wait_for(lambda:avr.power=="01" and not m.control_request))
                self.assertTrue(wait_for(lambda:avr.conn is not None and m.status["connected"]))
                self.assertFalse(s.settings["dynamic_naming"])
                self.assertEqual([c for c in avr.commands if c in ("PWR00","PWR01","SLI10","SLI2B")],["PWR01","SLI2B","SLI10","PWR00","PWR01"])
            finally:
                stop.set();worker.join(3);avr.close()

    def test_source_filtered_mode_control_and_confirmation(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            avr.audio="IFAHDMI 1,Dolby Atmos/TrueHD,48 kHz,7.1 ch,Dolby Atmos,5.1.4 ch,"
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,dynamic_naming=False)
            m=Manager(s);stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            def control(mode,source=None):
                with s.lock:
                    m.queue_control({"action":"listening-mode","value":mode,"source":source if source is not None else m.snapshot()["status"]["mode_source"]})
            try:
                self.assertTrue(wait_for(lambda: "Dolby Atmos" in m.snapshot()["status"]["listening_modes"]))
                with self.assertRaises(ValueError):control("DTS Neural:X")
                with self.assertRaises(ValueError):control("Stereo",["wrong"])
                control("Stereo")
                self.assertTrue(wait_for(lambda:not m.control_request and m.status["listening_mode"]=="Stereo"))
                self.assertEqual(m.status["control_result"],"Listening mode confirmed: Stereo")
                control("Dolby Atmos")
                self.assertTrue(wait_for(lambda:not m.control_request and m.status["listening_mode"]=="Dolby Atmos"))
                self.assertEqual(m.status["control_result"],"Listening mode confirmed: Dolby Atmos")
                avr.mode_accept=False
                control("Stereo")
                self.assertTrue(wait_for(lambda:not m.control_request,timeout=10))
                self.assertIn("not confirmed",m.status["control_result"])
                self.assertEqual(m.status["listening_mode"],"Dolby Atmos")
                self.assertEqual(avr.commands.count("LMD00"),2)
                # Audio changes without an unsolicited event. Preflight rejects
                # the stale option before sending another listening mode command.
                avr.audio="IFAHDMI 1,PCM,48 kHz,2.0 ch,Stereo,2.0 ch,"
                control("Dolby Atmos")
                self.assertTrue(wait_for(lambda:not m.control_request))
                self.assertIn("audio source changed",m.status["control_result"])
                self.assertEqual(avr.commands.count("LMD80"),1)
                self.assertFalse(s.settings["dynamic_naming"])
            finally:
                stop.set();worker.join(3);avr.close()

    def test_mode_transition_keeps_status_and_confirms_before_display_returns(self):
        with TemporaryDirectory() as td:
            avr=MockAVR();avr.name="Action";avr.mode_transition=True
            avr.audio="IFAHDMI 1,PCM,48 kHz,2.0 ch,Game-Action,5.1.4 ch,"
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port)
            s.inputs["10"].update(original_name="Volume",current_name="Action")
            m=Manager(s);stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                before=m.snapshot()["status"]
                self.assertEqual(before["control_inputs"]["10"],"Volume")
                self.assertEqual(s.inputs["10"]["original_name"],"Volume")
                with s.lock:m.queue_control({"action":"listening-mode","value":"Dolby Surround","source":before["mode_source"]})
                self.assertTrue(wait_for(lambda:m.overlay_due is not None or avr.menu is not None))
                self.assertTrue(wait_for(lambda:m.status["operation"]=="settling" and "DSur" in m.status["display"]))
                time.sleep(.35)
                status=m.snapshot()["status"]
                self.assertEqual(status["audio_format"],"PCM")
                self.assertEqual(status["current_listening_mode"],"Game-Action")
                self.assertEqual(status["output_channels"],"5.1.4 ch")
                self.assertIn("PCM",status["panel_indicators"])
                self.assertTrue(status["control_pending"])
                self.assertEqual(status["pending_mode"],"Dolby Surround")
                self.assertFalse(m.menu_busy)
                self.assertEqual(avr.name,"Action")
                # Valid receiver feedback arrives before the physical overlay clears.
                avr.audio="IFAHDMI 1,PCM,48 kHz,2.0 ch,Dolby Audio - Surr,5.1.4 ch,"
                started=time.monotonic();avr.push(avr.audio)
                self.assertTrue(wait_for(lambda:not m.control_request,timeout=1))
                self.assertLess(time.monotonic()-started,1)
                self.assertEqual(m.status["control_result"],"Listening mode confirmed: Dolby Surround")
                self.assertEqual(m.snapshot()["status"]["current_listening_mode"],"Dolby Surround")
                self.assertIsNone(m.snapshot()["status"]["pending_mode"])
                self.assertEqual(avr.name,"Action","never rename over a native notification")
                # A real menu entering during the notification stops all queries.
                avr.menu="1.I/O Assign";avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.menu_busy))
                count=len(avr.commands);time.sleep(.4)
                self.assertEqual(count,len(avr.commands))
                self.assertEqual(avr.name,"Action")
                # Menu exit is push-driven; active input rename is immediate.
                avr.menu=None;started=time.monotonic();avr.push(avr.display())
                self.assertTrue(wait_for(lambda:avr.name=="Surround",timeout=.75))
                self.assertTrue(wait_for(lambda:m.status["display"].startswith("Surround"),timeout=.75))
                self.assertLess(time.monotonic()-started,.75)
                self.assertEqual(avr.commands.count("LMD80"),1)
                self.assertEqual([c for c in avr.commands if c.startswith("sNMCSL")],["sNMCSLBD NMSurround"])
            finally:
                stop.set();worker.join(3);avr.close()

    def test_fast_mode_push_and_silent_name_write(self):
        with TemporaryDirectory() as td:
            avr=MockAVR();avr.name="Unplugged"
            avr.audio="IFAHDMI 1,PCM,48 kHz,2.0 ch,Unplugged,5.1.4 ch,"
            avr.mode_push_only=True;avr.echo_name=False;avr.stale_name_reads=1
            store=Store(Path(td));store.settings.update(host="127.0.0.1",port=avr.port)
            store.inputs["10"].update(original_name="Volume",current_name="Unplugged")
            store.save("inputs.json",store.inputs)
            m=Manager(store);stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring"))
                before=m.snapshot()["status"]
                self.assertEqual(before["control_inputs"]["10"],"Volume")
                started=time.monotonic()
                with store.lock:m.queue_control({"action":"listening-mode","value":"Dolby Surround","source":before["mode_source"]})
                self.assertTrue(wait_for(lambda:m.status.get("control_result")=="Listening mode confirmed: Dolby Surround",timeout=.5))
                self.assertTrue(wait_for(lambda:m.status["display"].startswith("Surround"),timeout=.5))
                elapsed=time.monotonic()-started
                self.assertLess(elapsed,.65,"no wait for optional LMD or FLD echoes")
                self.assertEqual(avr.commands.count("LMD80"),1)
                self.assertEqual(avr.commands.count("sNMCSLBD NMSurround"),1)
                write=avr.commands.index("sNMCSLBD NMSurround")
                self.assertEqual(avr.commands[write+1:write+3],["sNMCQSTNSLBD "]*2)
                self.assertEqual(m.snapshot()["status"]["control_inputs"]["10"],"Volume")
                self.assertEqual(Store(Path(td)).inputs["10"]["original_name"],"Volume")
                self.assertEqual(store.inputs["10"]["last_applied_name"],"Surround")
                print(f"Mode push to verified display, including one stale read: {elapsed*1000:.0f} ms")
            finally:
                stop.set();worker.join(3);avr.close()

    def test_naming_off_monitors_without_renaming(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,interval=300,dynamic_naming=False)
            m=Manager(s);stop=threading.Event()
            t=threading.Thread(target=m.run,args=(stop,),daemon=True);t.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring" and m.status["connected"]))
                self.assertEqual(avr.connections,1)
                with s.lock:
                    s.settings["paused"]=True;m.stop_communication()
                self.assertTrue(wait_for(lambda:avr.conn is None))
                with s.lock:
                    s.settings["paused"]=False;m.cancel_tests()
                self.assertTrue(wait_for(lambda:avr.connections==2 and m.status["operation"]=="monitoring"))
                self.assertFalse(s.settings["dynamic_naming"])
                avr.name="External";avr.push(avr.display())
                self.assertTrue(wait_for(lambda:m.status["display"].startswith("External")))
                self.assertEqual([c for c in avr.commands if c.startswith("sNMCSL")],[])
                self.assertTrue(m.status["connected"])
            finally:
                stop.set();t.join(2);avr.close()

    def test_read_only_cold_start_and_external_disconnect_with_partial_audio(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            avr.audio="IFA,,,,Dolby Audio - Surr,5.1.4 ch,"
            avr.menu="Volume   -32.0"
            speakers={"FL","C","FR","SL","SR","SW","HL","HR"}
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,dynamic_naming=False)
            m=Manager(s);m.update_wireless({"mode":"mirror","hide_volume":True})
            stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True)
            try:
                worker.start()
                self.assertTrue(wait_for(lambda:m.status["operation"]=="settling" and m.audio_retries==1))
                for panel in (m.snapshot()["status"],m.display_snapshot()):
                    self.assertEqual(panel["active"],"10")
                    self.assertEqual(panel["native_display"],"Volume   -32.0")
                    self.assertEqual(panel["volume_db"],"-32.0")
                    self.assertTrue(speakers <= set(panel["panel_indicators"]))
                    self.assertIn("SURR",panel["panel_indicators"])
                    self.assertNotIn("DOLBY",panel["panel_indicators"])
                self.assertLess(avr.commands.index("FLDQSTN"),avr.commands.index("IFAQSTN"))
                # The captured burst repeated the same incomplete IFA before FLD.
                with avr.lock:
                    avr.conn.sendall(frame(avr.audio)*5)
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring" and m.audio_retries==2))
                self.assertLessEqual(avr.commands.count("IFAQSTN"),3)
                self.assertEqual(avr.commands.count("FLDQSTN"),1)
                m.set_capture(True)
                with avr.lock: avr.conn.shutdown(socket.SHUT_RDWR)
                self.assertTrue(wait_for(lambda:not m.status["connected"],1))
                self.assertTrue(m.display_snapshot()["reconnecting"])
                avr.menu="    \x12\x13 DSur   "
                self.assertTrue(wait_for(lambda:avr.connections==2 and m.status["operation"]=="monitoring" and m.audio_retries==2))
                for panel in (m.snapshot()["status"],m.display_snapshot()):
                    self.assertEqual(panel["native_display"],avr.menu)
                    self.assertTrue(speakers | {"SURR"} <= set(panel["panel_indicators"]))
                self.assertNotIn("reconnecting",m.display_snapshot())
                self.assertTrue(m.snapshot()["status"]["capturing"])
                self.assertLessEqual(avr.commands.count("IFAQSTN"),6)
                self.assertEqual(avr.commands.count("FLDQSTN"),2)
                self.assertFalse(any(c.startswith("sNMCSL") for c in avr.commands))
                self.assertTrue(worker.is_alive())
                self.assertFalse(s.settings["dynamic_naming"])
            finally:
                stop.set();worker.join(3);avr.close()

    def test_partial_audio_does_not_drop_reconnecting_mirror(self):
        with TemporaryDirectory() as td:
            s=Store(Path(td));s.settings.update(dynamic_naming=False)
            m=Manager(s);m.update_wireless({"mode":"mirror"})
            m.status.update(connected=True,power="on",active="10")
            now=time.monotonic()
            m.handle_push("FLD566F6C756D652020202D33322E30",now,s.settings,s.inputs)
            m.reconnect_display=(now+5,m.display_snapshot())
            m.status.update(active=None,display="",display_hex="")
            m.audio_retries=1
            for _ in range(5):
                m.handle_push("IFA,,,,Dolby Audio - Surr,5.1.4 ch,",now,s.settings,s.inputs)
                self.assertEqual(m.audio_retries,1)
                self.assertEqual(m.display_snapshot()["native_display"],"Volume   -32.0")
            m.handle_push("SLI01",now,s.settings,s.inputs)
            self.assertNotIn("reconnecting",m.display_snapshot())
            self.assertIsNone(m.reconnect_display)
            self.assertEqual(m.status["display"],"")

    def test_capture_passive_and_disconnect_recovery(self):
        with TemporaryDirectory() as td:
            avr=MockAVR()
            s=Store(Path(td));s.settings.update(host="127.0.0.1",port=avr.port,dynamic_naming=False)
            s.inputs["10"].update(original_name="BD/DVD",current_name="Atmos")
            m=Manager(s);m.update_wireless({"mode":"info"})
            stop=threading.Event()
            worker=threading.Thread(target=m.run,args=(stop,),daemon=True);worker.start()
            try:
                self.assertTrue(wait_for(lambda:m.status["operation"]=="monitoring" and m.status["connected"]))
                sent=list(avr.commands)
                m.set_capture(True)
                raw="FLD2020202012132044537572202020"
                avr.push(raw);avr.push(raw)
                def captured():
                    return [x["message"] for x in m.snapshot()["logs"] if x["message"].startswith("RX "+raw)]
                self.assertTrue(wait_for(lambda:len(captured())==2))
                self.assertIn(r"\x12\x13 DSur",captured()[0])
                self.assertEqual(avr.commands,sent)
                self.assertEqual(avr.connections,1)
                m.set_capture(False)
                with avr.lock: avr.conn.shutdown(socket.SHUT_RDWR)
                self.assertTrue(wait_for(lambda:not m.status["connected"],1))
                self.assertTrue(m.display_snapshot()["reconnecting"])
                self.assertTrue(wait_for(lambda:avr.connections==2 and m.status["operation"]=="monitoring",3))
                self.assertTrue(worker.is_alive())
                self.assertEqual(m.display_snapshot()["info"],"\x12\x13Atmos/TrueHD")
                self.assertEqual(len(captured()),2)
                self.assertFalse(any(c.startswith("sNMCSL") for c in avr.commands))
                self.assertFalse(m.snapshot()["status"]["capturing"])
            finally:
                stop.set();worker.join(3);avr.close()

    def test_fragmented_push_and_unsolicited_reply(self):
        left,right=socket.socketpair()
        from unittest.mock import patch
        with patch("app.socket.create_connection",return_value=left):
            r=PushReceiver("test",60128)
        try:
            raw=frame("LMD01")
            right.sendall(raw[:9])
            r.receive(.02);self.assertFalse(r.events)
            right.sendall(raw[9:])
            r.receive(.1);self.assertEqual(r.events.popleft(),"LMD01")
            right.sendall(frame("MVL20")+frame("SLI10"))
            self.assertEqual(r.send("SLIQSTN"),"SLI10")
            self.assertEqual(r.events.popleft(),"MVL20")
            self.assertEqual(r.observed("SLI"),"SLI10")
            self.assertFalse(r.events)
        finally:
            r.close();right.close()

if __name__=="__main__":unittest.main()

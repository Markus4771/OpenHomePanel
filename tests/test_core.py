"""Hardware-independent regression tests."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from app import hardware_profile as hw, touch_calibration as cal, fleet_config as fc
from app import sensor_diagnostics as sd, panel_fleet as fleet
from app.panel_core import PanelCore
from app.mqtt_display import DisplayMQTT

class Hardware(unittest.TestCase):
    def test_default(self):
        self.assertEqual(hw.validate({})["display"],"ili9341")
    def test_invalid_profiles(self):
        for bad in ({"dc":18},{"touch_cs":0},{"brightness":0},{"pwm_hz":99},
                    {"display":"none","pwm_enabled":True},{"affine":[0]*6},{"width":320}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                hw.validate(bad)
    def test_sensor_conflict(self):
        with self.assertRaises(ValueError):
            hw.validate({},[{"enabled":True,"type":"motion","pin":18}])
    def test_headless(self):
        self.assertEqual(hw.validate({"display":"none","touch":"none"})["display"],"none")

class Calibration(unittest.TestCase):
    def test_affine(self):
        points=[(400+10*x,500+10*y) for x,y in cal.TARGETS]
        coeff,error=cal.fit(points)
        self.assertEqual(error,0)
        for actual,expected in zip(coeff,[.1,0,-40,0,.1,-50]):
            self.assertAlmostEqual(actual,expected,places=7)
    def test_degenerate(self):
        with self.assertRaises(ValueError):
            cal.fit([(100,100)]*5)

class Core(unittest.TestCase):
    def make(self,cfg):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"panel.json"
            p.write_text(json.dumps(cfg))
            return PanelCore(p)
    def test_duration_and_disabled(self):
        c=self.make({"rotate_seconds":12,"modules":[{"title":"A","duration":5},{"title":"B","enabled":False},{"title":"C"}]})
        self.assertEqual([x["title"] for x in c.modules],["A","C"])
        self.assertEqual([c.duration(i) for i in range(2)],[5,12])
    def test_invalid_duration(self):
        with self.assertRaises(ValueError):
            self.make({"modules":[{"title":"A","duration":2}]})
    def test_offline_control(self):
        c=self.make({"modules":[{"title":"Heat","entity":"climate.room","control":True}]})
        self.assertFalse(c.command(0,22))
        self.assertEqual(c.snapshot()[1][0]["controls"],[])
    def test_http_opt_in(self):
        with self.assertRaises(ValueError):
            self.make({"ha_url":"http://localhost:8123"})
    def test_climate_limits(self):
        c=self.make({})
        m={"entity":"climate.room","control":True}
        state={"state":"heat","attributes":{"temperature":25,"min_temp":10,"max_temp":25,"target_temp_step":.5}}
        self.assertEqual(c._controls(m,state),[{"label":"−","value":24.5}])

class FleetConfig(unittest.TestCase):
    def setUp(self):
        fc.PENDING=None
        self.bridge=SimpleNamespace(cfg={"fleet_receive":True,"tls":True,"username":"test"},base="openhomepanel/test")
    def tearDown(self):
        fc.PENDING=None
    def msg(self,kind="config",retain=False,expires=None):
        config={"modules":[{"title":"A","control":True}]} if kind=="config" else {"revision":"a"*40}
        data={"schema":1,"id":"b"*32,"sender":"other","kind":kind,"expires":int(time.time())+60 if expires is None else expires,"config":config}
        return SimpleNamespace(topic=self.bridge.base+"/config/proposal",payload=json.dumps(data).encode(),retain=retain)
    def test_no_remote_control(self):
        self.assertFalse(fc.validate({"modules":[{"title":"A","control":True}]})["modules"][0]["control"])
    def test_reject_retained_and_expired(self):
        fc.receive(self.bridge,self.msg(retain=True))
        fc.receive(self.bridge,self.msg(expires=1))
        self.assertIsNone(fc.PENDING)
    def test_approval(self):
        fc.receive(self.bridge,self.msg())
        apply=Mock()
        self.assertFalse(apply.called)
        fc.resolve("b"*32,True,apply)
        apply.assert_called_once()
        self.assertIsNone(fc.PENDING)
    def test_update_kind(self):
        fc.receive(self.bridge,self.msg(kind="update"))
        with self.assertRaises(ValueError):
            fc.resolve("b"*32,True,Mock())
        apply=Mock()
        fc.resolve("b"*32,True,apply,kind="update")
        apply.assert_called_once_with({"revision":"a"*40})

class Diagnostics(unittest.TestCase):
    def test_error_and_recovery(self):
        cfg={"id":"s","type":"motion","enabled":True}
        sd.configure([cfg])
        sd.record(cfg,True)
        sd.record(cfg,None,"IOError")
        row=sd.snapshot()["sensors"][0]
        self.assertEqual(row["state"],"error")
        self.assertEqual(row["consecutive_errors"],1)
        self.assertIs(row["value"],True)
        sd.record(cfg,False)
        self.assertEqual(sd.snapshot()["sensors"][0]["consecutive_errors"],0)
    def test_stale(self):
        cfg={"id":"s","type":"motion","enabled":True}
        sd.configure([cfg])
        with patch.object(sd.time,"monotonic",return_value=10):
            sd.record(cfg,True)
        with patch.object(sd.time,"monotonic",return_value=100):
            self.assertEqual(sd.snapshot()["sensors"][0]["state"],"stale")

class FleetInventory(unittest.TestCase):
    def setUp(self):
        fleet.PANELS.clear()
        fleet.connection(True,True)
    def test_retained_not_online(self):
        m=SimpleNamespace(topic="openhomepanel/test/fleet",payload=b'{"schema":1,"name":"Test"}',retain=True)
        fleet.receive(m)
        self.assertEqual(fleet.snapshot()["panels"][0]["state"],"unknown")
        m.retain=False
        fleet.receive(m)
        self.assertEqual(fleet.snapshot()["panels"][0]["state"],"online")
        fleet.receive(SimpleNamespace(topic="openhomepanel/test/status",payload=b"offline",retain=False))
        self.assertEqual(fleet.snapshot()["panels"][0]["state"],"offline")

class Display(unittest.TestCase):
    def test_commands(self):
        bridge=SimpleNamespace(client=Mock(),base="openhomepanel/test",connected=threading.Event())
        bridge.connected.set()
        d=DisplayMQTT(bridge,[{"title":"A"}],True)
        for value,retained in ((b"101",False),(b"20",True),(b"45",False)):
            d.receive(SimpleNamespace(topic=d.base+"/brightness/set",payload=value,retain=retained))
        self.assertEqual(list(d.drain()),[("brightness",45)])

if __name__=="__main__":
    unittest.main()

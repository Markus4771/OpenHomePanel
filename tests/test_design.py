"""Hardware-independent design and backup regression tests."""
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageChops
from app import design, design_profiles, design_effects, admin_backup

def write(path,content):
    path.write_text(content)

class DesignTests(unittest.TestCase):
    def test_defaults_and_presets(self):
        for preset in design.PRESETS.values():
            self.assertEqual(design.validate(preset)["effect"],"off")

    def test_invalid_settings(self):
        for value in ({"background":"red"},{"radius":17},{"font_scale":121},{"effect":"unknown"},{"effect_interval":1},{"effect_intensity":False}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                design.validate(value)

    def test_calendar(self):
        for day,effect in ((date(2026,12,20),"advent"),(date(2026,12,25),"tree"),(date(2026,12,31),"fireworks"),(date(2026,4,5),"rabbit"),(date(2026,10,31),"pumpkin"),(date(2026,2,14),"hearts")):
            with self.subTest(day=day):
                self.assertEqual(design_effects.resolve("auto",day),effect)

    def test_render_all_effects(self):
        for effect in design_effects.EFFECTS:
            if effect in ("off","auto"):
                continue
            with self.subTest(effect=effect):
                theme=design.validate({"effect":effect})
                base=Image.new("RGB",(320,240),theme["background"])
                frame=base.copy()
                design_effects.draw(frame,theme,datetime(2026,12,20,12,0,3))
                bounds=ImageChops.difference(base,frame).getbbox()
                self.assertIsNotNone(bounds)
                self.assertLessEqual(bounds[3],101)

    def test_inactive_phase(self):
        theme=design.validate({"effect":"snow"})
        self.assertFalse(design_effects.active(theme,datetime(2026,12,20,12,0,15)))
        self.assertTrue(design_effects.active(theme,datetime(2026,12,20,12,0,3)))

class PlaylistTests(unittest.TestCase):
    def test_sequence(self):
        theme=design.validate({"effect":"sequence","effect_list":["snow","tree","fish"]})
        now=datetime(2026,12,20,12,0,3)
        seen=[design_effects.phase(theme,now.replace(minute=i))[0] for i in range(3)]
        self.assertEqual(len(set(seen)),3)

    def test_random_stable(self):
        theme=design.validate({"effect":"random","effect_list":["snow","tree","fish"]})
        a=design_effects.phase(theme,datetime(2026,12,20,12,0,1))[0]
        b=design_effects.phase(theme,datetime(2026,12,20,12,0,5))[0]
        self.assertEqual(a,b)
        self.assertIn(a,theme["effect_list"])

    def test_overnight_window(self):
        theme=design.validate({"effect":"snow","effect_start":1320,"effect_end":360})
        for hour in (23,2):
            self.assertTrue(design_effects.active(theme,datetime(2026,12,20,hour,0,1)))
        self.assertFalse(design_effects.active(theme,datetime(2026,12,20,12,0,1)))

    def test_duration(self):
        theme=design.validate({"effect":"snow","effect_duration":20,"effect_speed":200})
        self.assertTrue(design_effects.active(theme,datetime(2026,12,20,12,0,19)))
        self.assertFalse(design_effects.active(theme,datetime(2026,12,20,12,0,20)))

    def test_invalid_playlist(self):
        for bad in ({"effect":"sequence"},{"effect_list":["snow","snow"]},{"effect_list":["unknown"]},{"effect_duration":31},{"effect_speed":201},{"effect_start":1440}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                design.validate(bad)

class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for p in (patch.object(design,"ROOT",self.root),patch.object(admin_backup,"ROOT",self.root),patch.object(admin_backup,"STORE",self.root/"backups")):
            p.start()
            self.addCleanup(p.stop)

    def test_export_import_roundtrip(self):
        design_profiles.handle("save",{"name":"Winter","profile":{"effect":"snow","background":"#112233"}},write)
        doc=design_profiles.handle("export",{"name":"Winter"},write)["document"]
        design_profiles.handle("import",{"name":"Kopie","document":doc},write)
        self.assertEqual(design_profiles.profiles()["Winter"],design_profiles.profiles()["Kopie"])
        self.assertFalse((self.root/"design.json").exists())

    def test_reject_overwrite_and_invalid_name(self):
        design_profiles.handle("save",{"name":"Winter","profile":{}},write)
        for name in ("Winter","../bad",""):
            with self.subTest(name=name),self.assertRaises(ValueError):
                design_profiles.handle("save",{"name":name,"profile":{}},write)

    def test_import_rejects_bad_envelope(self):
        with self.assertRaises(ValueError):
            design_profiles.handle("import",{"document":{"format":True,"kind":"openhomepanel-design","name":"X","design":{}}},write)

    def test_backup_roundtrip(self):
        design.save({"effect":"snow"},write)
        design_profiles.handle("save",{"name":"Winter","profile":{"effect":"snow"}},write)
        ident=admin_backup.create(write)["id"]
        design.save({"effect":"off"},write)
        admin_backup.restore(ident,write)
        self.assertEqual(design.load()["effect"],"snow")
        self.assertIn("Winter",design_profiles.profiles())

    def test_legacy_restore_preserves_new_files(self):
        design.save({"effect":"snow"},write)
        admin_backup.STORE.mkdir()
        ident="20261220T120000Z-12345678"
        write(admin_backup.STORE/(ident+".json"),json.dumps({"format":1,"files":{}}))
        admin_backup.restore(ident,write)
        self.assertEqual(design.load()["effect"],"snow")

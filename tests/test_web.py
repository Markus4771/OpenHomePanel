"""Loopback-only HTTP integration tests with isolated configuration."""
import base64
import http.client
import json
import socket
import ssl
import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from app import web_admin, web_display, web_settings, ha_dashboard
from app.panel_core import PanelCore

def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]

def request(port,path,method="GET",headers=None,data=None,context=None):
    conn=(http.client.HTTPSConnection("127.0.0.1",port,timeout=5,context=context)
          if context is not None else http.client.HTTPConnection("127.0.0.1",port,timeout=5))
    try:
        conn.request(method,path,body=data,headers=headers or {})
        response=conn.getresponse()
        return response.status,response.read()
    finally:
        conn.close()

class AdminHTTP(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        password=root/"admin.password"
        password.write_text("test-only-password-123456")
        password.chmod(0o600)
        self.port=free_port()
        for p in (patch.object(web_admin,"PASSWORD",password),
                  patch.object(web_admin,"CONFIG",root/"panel.json"),
                  patch.object(web_admin,"PORT",self.port),
                  patch.object(web_settings,"ROOT",root)):
            p.start()
            self.addCleanup(p.stop)
        self.server=web_admin.start_admin(PanelCore(root/"panel.json"))
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.auth={"Authorization":"Basic "+base64.b64encode(b"admin:test-only-password-123456").decode()}
    def test_authentication(self):
        self.assertEqual(request(self.port,"/api/session")[0],401)
        self.assertEqual(request(self.port,"/api/session",headers=self.auth)[0],200)
    def test_host_rejected(self):
        self.assertEqual(request(self.port,"/api/session",headers={**self.auth,"Host":"invalid.example"})[0],403)
    def test_csrf_and_origin(self):
        token=json.loads(request(self.port,"/api/session",headers=self.auth)[1])["csrf"]
        headers={**self.auth,"Origin":"http://127.0.0.1:"+str(self.port),"Content-Type":"application/json","X-Admin-Token":token}
        for change in ({"X-Admin-Token":"wrong"},{"Origin":"https://invalid.example"}):
            self.assertEqual(request(self.port,"/api/webdisplay/save","POST",{**headers,**change},b"{}")[0],403)
        self.assertEqual(request(self.port,"/api/webdisplay/save","POST",headers,b'{"port":8766}')[0],400)
        self.assertEqual(request(self.port,"/api/webdisplay/save","POST",headers,b'{"enabled":false}')[0],200)
    def test_restart_requires_confirmation(self):
        token=json.loads(request(self.port,"/api/session",headers=self.auth)[1])["csrf"]
        headers={**self.auth,"Origin":"http://127.0.0.1:"+str(self.port),"Content-Type":"application/json","X-Admin-Token":token}
        with patch.object(web_admin.admin_maintenance,"restart") as restart:
            self.assertEqual(request(self.port,"/api/maintenance/restart","POST",headers,b"{}")[0],400)
            restart.assert_not_called()

class DisplayHTTP(unittest.TestCase):
    def setup_display(self,tls=False,embed=False,ha_url=""):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.port=free_port()
        p=patch.object(web_settings,"ROOT",root)
        p.start()
        self.addCleanup(p.stop)
        (root/"web.json").write_text(json.dumps({"enabled":True,"bind":"127.0.0.1","port":self.port,"tls":tls,"ha_embed":embed}))
        context=None
        if tls:
            key=root/"web.key"
            cert=root/"web.crt"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-keyout",str(key),"-out",str(cert),"-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1"],check=True,capture_output=True,timeout=20)
            key.chmod(0o600)
            context=ssl.create_default_context(cafile=str(cert))
        core=PanelCore(root/"panel.json")
        core.url=ha_url
        core.modules=[{"title":"Wetter","dashboard_path":"/dashboard-panel/wetter"}]
        self.server=web_display.start_web(core)
        self.addCleanup(web_display.stop_web,self.server)
        return context
    def test_http_and_read_only(self):
        self.setup_display()
        code,body=request(self.port,"/api/panel")
        self.assertEqual(code,200)
        data=json.loads(body)
        self.assertFalse(data["control_enabled"])
        headers={"Origin":"http://127.0.0.1:"+str(self.port),"X-Panel-Token":data["csrf"],"Content-Type":"application/json"}
        self.assertEqual(request(self.port,"/api/command","POST",headers,b'{"index":0,"value":22}')[0],403)
    @unittest.skipUnless(shutil.which("openssl"),"OpenSSL CLI not installed")
    def test_https(self):
        context=self.setup_display(True)
        self.assertEqual(request(self.port,"/api/panel",context=context)[0],200)
    def test_dashboard_disabled(self):
        self.setup_display(ha_url="https://ha.example.org")
        data=json.loads(request(self.port,"/api/panel")[1])
        self.assertEqual(data["cards"][0]["dashboard_url"],"")
        self.assertEqual(data["dashboard"]["state"],"disabled")
    def test_dashboard_enabled(self):
        self.setup_display(embed=True,ha_url="https://ha.example.org")
        data=json.loads(request(self.port,"/api/panel")[1])
        self.assertEqual(data["cards"][0]["dashboard_url"],"https://ha.example.org/dashboard-panel/wetter")
        self.assertFalse(data["dashboard"]["frame_policy_verified"])
        self.assertFalse(data["control_enabled"])
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            conn.request("GET","/")
            response=conn.getresponse()
            self.assertIn("frame-src https://ha.example.org",response.getheader("Content-Security-Policy"))
            response.read()
        finally:
            conn.close()
    def test_invalid_settings(self):
        for bad in ({"bind":"0.0.0.0"},{"bind":"8.8.8.8"},{"bind":"192.168.1.5","control":True},{"port":8766},{"tls":"true"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                web_settings.validate(bad)

class DashboardValidation(unittest.TestCase):
    def test_relative_and_absolute(self):
        self.assertEqual(ha_dashboard.normalize_path("/lovelace/0","https://ha.example.org"),"/lovelace/0")
        self.assertEqual(ha_dashboard.normalize_path("https://ha.example.org/dashboard-panel/wetter","https://ha.example.org"),"/dashboard-panel/wetter")
    def test_invalid_paths(self):
        for path in ("//other.example/lovelace/0","https://other.example/lovelace/0","/api/states","/lovelace/../secret","/lovelace/0?token=x","/lovelace/0#x","/lovelace/%2f"):
            with self.subTest(path=path),self.assertRaises(ValueError):
                ha_dashboard.normalize_path(path,"https://ha.example.org")
    def test_mixed_content(self):
        info=ha_dashboard.status("http://ha.example.org:8123",{"enabled":True,"tls":True,"ha_embed":True})
        self.assertEqual(info["state"],"mixed_content")
        self.assertEqual(info["origin"],"")
    def test_bad_origin(self):
        for url in ("https://user:pass@ha.example.org","https://ha.example.org:99999","https://ha.example.org/path","https://ha.example.org/?token=x"):
            self.assertEqual(ha_dashboard.origin(url),"")

if __name__=="__main__":
    unittest.main()

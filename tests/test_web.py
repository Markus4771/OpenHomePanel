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
from app import web_admin, web_display, web_settings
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
    def setup_display(self,tls=False):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.port=free_port()
        p=patch.object(web_settings,"ROOT",root)
        p.start()
        self.addCleanup(p.stop)
        (root/"web.json").write_text(json.dumps({"enabled":True,"bind":"127.0.0.1","port":self.port,"tls":tls}))
        context=None
        if tls:
            key=root/"web.key"
            cert=root/"web.crt"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-keyout",str(key),"-out",str(cert),"-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1"],check=True,capture_output=True,timeout=20)
            key.chmod(0o600)
            context=ssl.create_default_context(cafile=str(cert))
        core=PanelCore(root/"panel.json")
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
    def test_invalid_settings(self):
        for bad in ({"bind":"0.0.0.0"},{"bind":"8.8.8.8"},{"bind":"192.168.1.5","control":True},{"port":8766},{"tls":"true"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                web_settings.validate(bad)

if __name__=="__main__":
    unittest.main()

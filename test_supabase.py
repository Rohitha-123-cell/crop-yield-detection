"""Exercise the real Python SDK and Streamlit UI with intercepted HTTP only."""
import json
import unittest
from unittest.mock import patch
import httpx
from streamlit.testing.v1 import AppTest
from src import supa


class SupabaseTests(unittest.TestCase):
    def test_auth(self):
        uid = "00000000-0000-4000-8000-000000000001"
        email = "visitor@example.org"
        stamp = "2026-01-01T00:00:00Z"
        user = dict(id=uid, email=email, aud="authenticated",created_at=stamp,
                    email_confirmed_at=stamp,app_metadata={},user_metadata={})
        profile = dict(id=uid,email=email,name="Visitor",phone="1234567890",created_at=stamp)
        session = dict(access_token="test-access",refresh_token="test-refresh",
                       token_type="bearer",expires_in=3600,user=user)
        requests = []
        def respond(req):
            path = req.url.path.split("/")[-1]
            requests.append(path)
            body = json.loads(req.content or b"{}")
            if path == "token" and body["password"]=="wrong":
                return httpx.Response(400,json={"error_code":"invalid_credentials","msg":"invalid"})
            if path in ("signup","token","verify","recover"):
                self.assertEqual(body["email"],email)
            if path in ("predictions","profiles"):
                self.assertEqual(req.headers["authorization"], "Bearer test-access")
            return httpx.Response(200,json={"signup":user,"token":session,"profiles":[profile],
                    "predictions":[],"logout":{},"recover":{},"verify":session,"user":user}[path])
        def send(self,request,**kw):
            response = respond(request)
            response.request = request
            return response
        settings = ("https://example.supabase.co","sb_publishable_test")
        with patch.object(supa,"config",return_value=settings),patch.object(httpx.Client,"send",send):
            def click(label,expect_error=False):
                next(w for w in app.button if w.label==label).click().run()
                self.assertFalse(app.exception)
                self.assertEqual(bool(app.error),expect_error,[w.value for w in app.error])
            def fill(*args):
                for w,v in zip(app.text_input,args,strict=True):
                    w.set_value(v)
            password = "LocalFixturePass42"
            app = AppTest.from_file("app.py",default_timeout=45).run()
            click("Create account")
            fill(email.upper(),"Visitor","1234567890",password,password)
            click("Create account")
            fill(email,"wrong")
            click("Login",True)
            click("Forgot password?")
            fill(email,"","","")
            click("Email me a reset code")
            fill(email,"123456",password,password)
            click("Reset password")
            for i in range(11):
                if i==10:
                    app=AppTest.from_file("app.py",default_timeout=45).run()
                fill(email,password)
                click("Login")
                self.assertEqual(app.session_state.uid,uid)
                app.run()
                self.assertTrue(app.radio)
                click("Logout")
                self.assertFalse(app.radio)
                self.assertNotIn("cloud",app.session_state)
            for key in ("signup","token","logout","recover","verify","user","profiles"):
                self.assertIn(key,requests)


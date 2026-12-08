import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from services.access import initialize, protect, router


class AccessTest(unittest.TestCase):
    def test_sessions_and_permissions(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "GRIDSENSE_AUTH_DB": str(Path(folder) / "identity.db"), "GRIDSENSE_HTTPS": "0"
        }):
            initialize("first", "admin-test-password")
            app = FastAPI()
            app.include_router(router)
            protect(app, "operations")
            admin = TestClient(app, headers={"X-GridSense-Client":"console"})
            viewer = TestClient(app, headers={"X-GridSense-Client":"console"})
            base = "/api/v1/auth"
            self.assertEqual(viewer.get(base+"/directory").status_code, 401)
            self.assertEqual(admin.post(base+"/login",json={"name":"first","password":"admin-test-password"}).status_code,200)
            self.assertEqual(admin.post(base+"/roles",json={"name":"planner","permissions":["forecast"]}).status_code,201)
            self.assertEqual(admin.post(base+"/users",json={"name":"second","password":"viewer-test-password","role":"planner"}).status_code,201)
            self.assertEqual(viewer.post(base+"/login",json={"name":"second","password":"viewer-test-password"}).status_code,200)
            self.assertEqual(viewer.get(base+"/me").json()["permissions"],["forecast"])
            self.assertEqual(viewer.get(base+"/directory").status_code,403)
            self.assertEqual(viewer.post("/api/v1/runs/demo/approve",json={}).status_code,403)
            self.assertEqual(admin.put(base+"/users/first",json={"role":"viewer"}).status_code,409)
            self.assertEqual(admin.put(base+"/users/second",json={"role":"planner","enabled":False}).status_code,200)
            self.assertEqual(viewer.get(base+"/me").status_code,401)

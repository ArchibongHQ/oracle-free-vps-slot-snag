import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from oracle_free_vps_slot_snag import *

def cfg(**over):
    c={"shape":FREE_SHAPE,"ocpus":2,"memory_gb":12,"interval_seconds":60,
       "max_duration_seconds":100000,"ssh_public_key":"ssh-ed25519 AAAA test",
       "targets":[{"region":"eu-frankfurt-1","compartment_id":"ocid1.compartment.x",
                   "subnet_id":"ocid1.subnet.x","image_ids":["img1","img2"],
                   "availability_domains":["AD-1","AD-2"]},
                  {"region":"eu-london-1","compartment_id":"ocid1.compartment.y",
                   "subnet_id":"ocid1.subnet.y","image_id":"img3",
                   "availability_domains":["AD-1"]}]}
    c.update(over); return c

class Scripted:
    def __init__(self, outcomes): self.outcomes=list(outcomes); self.calls=[]
    def launch(self,c,t,ad,img):
        self.calls.append((t["region"],ad,img))
        o=self.outcomes.pop(0)
        if isinstance(o,Exception): raise o
        return o

CAP=OciError(500,"InternalError","Out of host capacity.")
OK={"id":"ocid1.instance.1","lifecycle_state":"PROVISIONING"}

class T(unittest.TestCase):
    def run_it(self,c,client):
        d=tempfile.mkdtemp(); notes=[]
        r=run_loop(c,client,base=d,sleep=lambda s:None,notify=notes.append,jitter=lambda:0)
        return r,notes,Path(d)
    def test_success_rotates_regions_ads_images(self):
        cl=Scripted([CAP,CAP,CAP,CAP,OK]); r,n,d=self.run_it(cfg(),cl)
        self.assertEqual(r["status"],"success"); self.assertEqual(r["attempts"],5)
        self.assertEqual(cl.calls[0],("eu-frankfurt-1","AD-1","img1"))
        self.assertTrue((d/"result.json").exists()); self.assertTrue((d/"metrics.jsonl").exists())
    def test_auth_stops(self):
        r,n,d=self.run_it(cfg(),Scripted([OciError(401,"NotAuthenticated","bad")]))
        self.assertEqual(r["status"],"auth_error"); self.assertEqual(r["attempts"],1)
    def test_config_error_stops(self):
        r,n,d=self.run_it(cfg(),Scripted([OciError(404,"NotAuthorizedOrNotFound","no")]))
        self.assertIn(r["status"],("auth_error","config_error"))
    def test_rate_backoff_then_success(self):
        waits=[]; d=tempfile.mkdtemp()
        r=run_loop(cfg(),Scripted([OciError(429,"TooManyRequests","slow"),OK]),
                   base=d,sleep=waits.append,notify=lambda m:None,jitter=lambda:0)
        self.assertEqual(r["status"],"success"); self.assertGreaterEqual(waits[0],120)
    def test_error_limit(self):
        r,n,d=self.run_it(cfg(),Scripted([OciError(500,"Weird","x")]*10))
        self.assertEqual(r["status"],"error_limit")
    def test_timeout(self):
        r,n,d=self.run_it(cfg(max_duration_seconds=120),Scripted([CAP]*10))
        self.assertEqual(r["status"],"timeout")
    def test_free_guard_shape(self):
        with self.assertRaises(ConfigError): validate_config(cfg(shape="VM.Standard.E4.Flex"))
    def test_free_guard_size(self):
        with self.assertRaises(ConfigError): validate_config(cfg(ocpus=4))
        with self.assertRaises(ConfigError): validate_config(cfg(memory_gb=24))
        with self.assertRaises(ConfigError): validate_config(cfg(boot_volume_gb=500))
    def test_paid_needs_both_optins(self):
        c=cfg(ocpus=4,memory_gb=24,allow_paid=True)
        with self.assertRaises(ConfigError): validate_config(c,allow_paid=False)
        validate_config(c,allow_paid=True)
    def test_interval_floor(self):
        with self.assertRaises(ConfigError): validate_config(cfg(interval_seconds=1))
    def test_missing_fields(self):
        c=cfg(); del c["ssh_public_key"]
        with self.assertRaises(ConfigError): validate_config(c)
    def test_classify(self):
        self.assertEqual(classify(CAP),"capacity")
        self.assertEqual(classify(OciError(429,"","")),"rate")
        self.assertEqual(classify(OciError(403,"NotAuthorized","")),"auth")
    def test_mock_dry_run(self):
        r,n,d=self.run_it(cfg(mock_succeed_on=3),MockClient(cfg(mock_succeed_on=3)))
        self.assertEqual((r["status"],r["attempts"]),("success",3))
    def test_single_region_shorthand(self):
        c={"ssh_public_key":"k","region":"eu-frankfurt-1","compartment_id":"c",
           "subnet_id":"s","image_id":"i","availability_domains":["AD-1"]}
        validate_config(c)
    def test_status_empty(self):
        self.assertIn("status",status(tempfile.mkdtemp()))
if __name__=="__main__": unittest.main()

#!/usr/bin/env python3
"""oracle-free-vps-slot-snag: retry Oracle Cloud Always Free Ampere A1 launches until capacity appears.

Clean-room implementation. Safety first:
- Always-Free-only by default: shape VM.Standard.A1.Flex, <=2 OCPU, <=12 GB.
  Anything larger/other requires the explicit --allow-paid flag in config AND CLI.
- Credentials only from environment variables at runtime. Never from config,
  never logged. Notification tokens likewise.
- Auth/config errors stop immediately. Rate limits back off exponentially.
  Capacity errors retry across regions/availability domains/images.
"""
import argparse, json, os, random, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

__version__ = "0.1.0"
FREE_SHAPE = "VM.Standard.A1.Flex"
FREE_MAX_OCPUS, FREE_MAX_MEMORY_GB = 2.0, 12.0
MAX_CONSECUTIVE_ERRORS, RATE_BACKOFF_CAP = 10, 900

class ConfigError(ValueError): pass

class OciError(Exception):
    def __init__(self, status, code, message):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message

def utcnow(): return datetime.now(timezone.utc).isoformat()

def targets(cfg):
    """Normalise single-region shorthand or multi-region targets list."""
    if cfg.get("targets"):
        return cfg["targets"]
    return [{k: cfg.get(k) for k in ("region","compartment_id","subnet_id","image_id","image_ids","availability_domains")}]

def validate_config(cfg, allow_paid=False):
    paid = bool(cfg.get("allow_paid")) and allow_paid
    if cfg.get("allow_paid") and not allow_paid:
        raise ConfigError("config sets allow_paid but CLI --allow-paid not given; refusing")
    shape = cfg.get("shape", FREE_SHAPE)
    if not paid:
        if shape != FREE_SHAPE:
            raise ConfigError(f"shape must be {FREE_SHAPE} unless paid opt-in (got {shape!r})")
        if not (0 < float(cfg.get("ocpus", 2)) <= FREE_MAX_OCPUS):
            raise ConfigError(f"ocpus must be <= {FREE_MAX_OCPUS} (Always Free ceiling, Jun 2026)")
        if not (0 < float(cfg.get("memory_gb", 12)) <= FREE_MAX_MEMORY_GB):
            raise ConfigError(f"memory_gb must be <= {FREE_MAX_MEMORY_GB} (Always Free ceiling, Jun 2026)")
        if float(cfg.get("boot_volume_gb", 50)) > 200:
            raise ConfigError("boot_volume_gb must be <= 200 (Always Free block storage total)")
    if not cfg.get("ssh_public_key"):
        raise ConfigError("missing config value: ssh_public_key")
    for i, t in enumerate(targets(cfg)):
        for key in ("region","compartment_id","subnet_id","availability_domains"):
            if not t.get(key):
                raise ConfigError(f"target {i}: missing {key}")
        if not (t.get("image_id") or t.get("image_ids")):
            raise ConfigError(f"target {i}: missing image_id or image_ids")
    interval = float(cfg.get("interval_seconds", 60))
    if interval < 10:
        raise ConfigError("interval_seconds must be >= 10 (polite polling floor)")
    return cfg

def classify(err):
    text = f"{err.code} {err.message}".lower().replace("_","").replace(" ","")
    if err.status in (401,403) or "notauthenticated" in text or "notauthorized" in text:
        return "auth"
    if err.status == 429 or "toomanyrequests" in text:
        return "rate"
    if "outofhostcapacity" in text or "outofcapacity" in text or "capacity" in text:
        return "capacity"
    if err.status in (400,404) or "limitexceeded" in text or "invalidparameter" in text:
        return "config"
    return "other"

class Notifier:
    """File always; Telegram/Discord/webhook when env tokens present. Never logs secrets."""
    def __init__(self, cfg, base):
        self.cfg, self.base = cfg, Path(base)
    def _post(self, url, payload):
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type":"application/json"})
        urllib.request.urlopen(req, timeout=15)
    def send(self, msg):
        with open(self.base/"notifications.log","a") as fh:
            fh.write(f"{utcnow()} {msg}\n")
        chans = self.cfg.get("notifications", {})
        try:
            if chans.get("telegram") and os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
                self._post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                           {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": msg})
            if chans.get("discord") and os.environ.get("DISCORD_WEBHOOK_URL"):
                self._post(os.environ["DISCORD_WEBHOOK_URL"], {"content": msg})
            if chans.get("webhook") and os.environ.get("SNAG_WEBHOOK_URL"):
                self._post(os.environ["SNAG_WEBHOOK_URL"], {"text": msg, "at": utcnow()})
        except Exception as exc:
            self._log(f"notify channel failed: {type(exc).__name__}")
    def _log(self, msg):
        with open(self.base/"snag.log","a") as fh: fh.write(f"{utcnow()} {msg}\n")

class Metrics:
    def __init__(self, base): self.path = Path(base)/"metrics.jsonl"
    def record(self, **kw):
        kw["at"] = utcnow()
        with open(self.path,"a") as fh: fh.write(json.dumps(kw)+"\n")

def run_loop(cfg, client, base=".", sleep=time.sleep, notify=None,
             jitter=lambda: random.uniform(-10,10), clock=time.monotonic, allow_paid=False):
    validate_config(cfg, allow_paid=allow_paid)
    base = Path(base); base.mkdir(parents=True, exist_ok=True)
    notify = notify or Notifier(cfg, base).send
    metrics = Metrics(base)
    interval = float(cfg.get("interval_seconds",60))
    budget = float(cfg.get("max_duration_seconds",7*24*3600))
    # Flatten rotation: (target, ad, image) round-robin across everything.
    rotation = []
    for t in targets(cfg):
        images = t.get("image_ids") or [t["image_id"]]
        for ad in t["availability_domains"]:
            for img in images:
                rotation.append((t, ad, img))
    start, attempt, errors, rate_streak, waited = clock(),0,0,0,0.0
    counts = {"capacity":0,"rate":0,"other":0}
    def nap(s):
        nonlocal waited; waited += s; sleep(s)
    notify(f"oracle-free-vps-slot-snag started: {len(rotation)} target(s), every ~{interval:.0f}s, "
           f"{'PAID opt-in' if cfg.get('allow_paid') else 'Always Free only'}")
    while True:
        if max(clock()-start, waited) >= budget:
            notify("oracle-free-vps-slot-snag: time budget exhausted, no capacity found. Stopped.")
            metrics.record(event="timeout", attempts=attempt, **counts)
            return {"status":"timeout","attempts":attempt}
        t, ad, img = rotation[attempt % len(rotation)]
        attempt += 1
        try:
            inst = client.launch(cfg, t, ad, img)
        except OciError as err:
            kind = classify(err)
            metrics.record(event=kind, attempt=attempt, region=t["region"], ad=ad, code=err.code)
            if kind in ("auth","config"):
                notify(f"oracle-free-vps-slot-snag: {kind.upper()} error ({err.code}). Stopped — fix config/credentials.")
                return {"status":f"{kind}_error","attempts":attempt,"code":err.code}
            if kind == "rate":
                counts["rate"] += 1; rate_streak += 1
                wait = min(interval*(2**rate_streak), RATE_BACKOFF_CAP)
                nap(wait); continue
            if kind == "capacity":
                counts["capacity"] += 1; errors, rate_streak = 0,0
                nap(max(5, interval+jitter())); continue
            counts["other"] += 1; errors += 1
            if errors >= MAX_CONSECUTIVE_ERRORS:
                notify(f"oracle-free-vps-slot-snag: {errors} consecutive errors ({err.code}). Stopped for review.")
                return {"status":"error_limit","attempts":attempt,"code":err.code}
            nap(max(5, interval+jitter())); continue
        result = {"status":"success","attempts":attempt,"instance_id":inst.get("id"),
                  "lifecycle_state":inst.get("lifecycle_state"),"region":t["region"],
                  "availability_domain":ad,"image_id":img,"shape":cfg.get("shape",FREE_SHAPE),
                  "ocpus":cfg.get("ocpus",2),"memory_gb":cfg.get("memory_gb",12),"at":utcnow()}
        (base/"result.json").write_text(json.dumps(result,indent=2))
        metrics.record(event="success", attempt=attempt, region=t["region"], ad=ad)
        notify(f"oracle-free-vps-slot-snag SUCCESS: instance {inst.get('id')} in {t['region']} ({ad}) after {attempt} attempt(s).")
        return result

class MockClient:
    """Dry-run client: capacity errors, then success on attempt N (config mock_succeed_on)."""
    def __init__(self, cfg): self.n, self.on = 0, int(cfg.get("mock_succeed_on",3))
    def launch(self, cfg, target, ad, img):
        self.n += 1
        if self.n < self.on:
            raise OciError(500,"InternalError","Out of host capacity.")
        return {"id":"ocid1.instance.mock","lifecycle_state":"PROVISIONING"}

class OciSdkClient:
    """Official OCI SDK. Credentials from env: OCI_TENANCY_OCID, OCI_USER_OCID,
    OCI_FINGERPRINT, OCI_PRIVATE_KEY_PATH. Region set per target."""
    def __init__(self):
        import oci
        missing=[k for k in ("OCI_TENANCY_OCID","OCI_USER_OCID","OCI_FINGERPRINT","OCI_PRIVATE_KEY_PATH")
                 if not os.environ.get(k)]
        if missing: raise ConfigError(f"missing credential env vars: {', '.join(missing)}")
        self._oci=oci; self._clients={}
    def _compute(self, region):
        if region not in self._clients:
            cfg={"tenancy":os.environ["OCI_TENANCY_OCID"],"user":os.environ["OCI_USER_OCID"],
                 "fingerprint":os.environ["OCI_FINGERPRINT"],
                 "key_file":os.environ["OCI_PRIVATE_KEY_PATH"],"region":region}
            self._oci.config.validate_config(cfg)
            self._clients[region]=self._oci.core.ComputeClient(cfg)
        return self._clients[region]
    def launch(self, cfg, target, ad, img):
        oci=self._oci
        details=oci.core.models.LaunchInstanceDetails(
            compartment_id=target["compartment_id"], availability_domain=ad,
            shape=cfg.get("shape",FREE_SHAPE),
            shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
                ocpus=float(cfg.get("ocpus",2)), memory_in_gbs=float(cfg.get("memory_gb",12))),
            display_name=cfg.get("display_name","oracle-free-vps-slot-snag"),
            source_details=oci.core.models.InstanceSourceViaImageDetails(
                image_id=img, boot_volume_size_in_gbs=int(cfg.get("boot_volume_gb",50))),
            create_vnic_details=oci.core.models.CreateVnicDetails(
                subnet_id=target["subnet_id"], assign_public_ip=bool(cfg.get("assign_public_ip",True))),
            metadata={"ssh_authorized_keys":cfg["ssh_public_key"]})
        try:
            resp=self._compute(target["region"]).launch_instance(details)
        except oci.exceptions.ServiceError as exc:
            raise OciError(exc.status, exc.code or "", exc.message or "") from None
        return {"id":resp.data.id,"lifecycle_state":resp.data.lifecycle_state}
    def subscribed_regions(self):
        oci=self._oci
        cfg={"tenancy":os.environ["OCI_TENANCY_OCID"],"user":os.environ["OCI_USER_OCID"],
             "fingerprint":os.environ["OCI_FINGERPRINT"],
             "key_file":os.environ["OCI_PRIVATE_KEY_PATH"],"region":"us-ashburn-1"}
        ident=oci.identity.IdentityClient(cfg)
        return [r.region_name for r in ident.list_region_subscriptions(os.environ["OCI_TENANCY_OCID"]).data]
    def discover(self, region):
        """List ADs/compartments/subnets/images to help fill config (read-only)."""
        oci=self._oci
        cfg={"tenancy":os.environ["OCI_TENANCY_OCID"],"user":os.environ["OCI_USER_OCID"],
             "fingerprint":os.environ["OCI_FINGERPRINT"],
             "key_file":os.environ["OCI_PRIVATE_KEY_PATH"],"region":region}
        ident=oci.identity.IdentityClient(cfg); net=oci.core.VirtualNetworkClient(cfg)
        comp=oci.core.ComputeClient(cfg); tenancy=os.environ["OCI_TENANCY_OCID"]
        return {
          "availability_domains":[a.name for a in ident.list_availability_domains(tenancy).data],
          "compartments":[{"id":c.id,"name":c.name} for c in ident.list_compartments(tenancy).data],
          "subnets":[{"id":s.id,"name":s.display_name} for s in net.list_subnets(tenancy).data],
          "arm_images":[{"id":i.id,"name":i.display_name} for i in comp.list_images(
              tenancy, shape=FREE_SHAPE, sort_by="TIMECREATED", sort_order="DESC").data[:10]]}

def load_config(path, allow_paid=False):
    return validate_config(json.loads(Path(path).read_text()), allow_paid=allow_paid)

def wizard(path):
    print("oracle-free-vps-slot-snag config wizard (no secrets asked; credentials stay in env vars)")
    def ask(label, default=""):
        v=input(f"{label}{' ['+default+']' if default else ''}: ").strip()
        return v or default
    cfg={"shape":FREE_SHAPE,"ocpus":2,"memory_gb":12,"boot_volume_gb":50,
         "interval_seconds":60,"max_duration_seconds":7*24*3600,
         "display_name":ask("Instance display name","oracle-free-vps-slot-snag"),
         "ssh_public_key":ask("SSH public key (contents of .pub)"),
         "notifications":{"telegram":True,"discord":False,"webhook":False},
         "targets":[{"region":ask("Region (home region for Always Free)","eu-frankfurt-1"),
                     "compartment_id":ask("Compartment OCID"),
                     "subnet_id":ask("Subnet OCID"),
                     "image_id":ask("ARM image OCID"),
                     "availability_domains":[a.strip() for a in ask("Availability domains, comma-separated").split(",") if a.strip()]}]}
    validate_config(cfg)
    Path(path).write_text(json.dumps(cfg,indent=2)); os.chmod(path,0o600)
    print(f"wrote {path} (chmod 600)")

def status(base):
    base=Path(base); out={}
    for name in ("result.json",):
        if (base/name).exists(): out[name]=json.loads((base/name).read_text())
    m=base/"metrics.jsonl"
    if m.exists():
        lines=m.read_text().strip().splitlines()
        out["attempts_logged"]=len(lines)
        out["last_events"]=[json.loads(l) for l in lines[-5:]]
    return out or {"status":"no runs recorded yet"}

def main(argv=None):
    ap=argparse.ArgumentParser(prog="oracle-free-vps-slot-snag", description=__doc__)
    ap.add_argument("command",choices=["run","check-config","init","discover","discover-all","dry-run","status","version"])
    ap.add_argument("--config",default="config.json")
    ap.add_argument("--state-dir",default=".")
    ap.add_argument("--region",default="eu-frankfurt-1")
    ap.add_argument("--allow-paid",action="store_true",help="explicit opt-in to non-Always-Free shapes/sizes")
    args=ap.parse_args(argv)
    if args.command=="version": print(__version__); return 0
    if args.command=="init": wizard(args.config); return 0
    if args.command=="status": print(json.dumps(status(args.state_dir),indent=2)); return 0
    if args.command=="discover":
        print(json.dumps(OciSdkClient().discover(args.region),indent=2)); return 0
    if args.command=="discover-all":
        # Any-slot mode: template targets for EVERY region subscribed in the tenancy.
        client=OciSdkClient(); out={}
        for region in client.subscribed_regions():
            try: out[region]=client.discover(region)
            except Exception as exc: out[region]={"error":type(exc).__name__}
        print(json.dumps(out,indent=2)); return 0
    cfg=load_config(args.config, allow_paid=args.allow_paid)
    if args.command=="check-config":
        ts=targets(cfg)
        print(f"config OK: {len(ts)} region target(s) {[t['region'] for t in ts]}, "
              f"{cfg.get('shape',FREE_SHAPE)} {cfg.get('ocpus',2)} OCPU/{cfg.get('memory_gb',12)}GB, "
              f"every {cfg.get('interval_seconds',60)}s, "
              f"{'PAID opt-in' if cfg.get('allow_paid') else 'Always Free only'}")
        return 0
    client=MockClient(cfg) if args.command=="dry-run" else OciSdkClient()
    nap=(lambda s: time.sleep(min(s,0.1))) if args.command=="dry-run" else time.sleep
    result=run_loop(cfg,client,base=args.state_dir,allow_paid=args.allow_paid,sleep=nap)
    print(json.dumps(result,indent=2))
    return 0 if result["status"]=="success" else 1

if __name__=="__main__":
    try: sys.exit(main())
    except ConfigError as e: print(f"config error: {e}",file=sys.stderr); sys.exit(2)

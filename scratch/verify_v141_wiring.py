"""Corvus Corax v1.4.1 — End-to-End Wiring Verification.

Tests the full chain (no network calls, temp dirs only):
  PerceptionPipeline (Eligibility Gate) -> InvestigationEngine
    -> BayesianUpdater -> MuninnStore (snapshot + drift) -> HuginnExplainer
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.context import ContextManager
from core.perception.model import SourceDeclaration
from core.perception.adapter import SourceAdapter
from core.perception.pipeline import PerceptionPipeline
from core.agent.agent import Agent
from core.agent.policy import Approval
from core.muninn.store import MuninnStore
from core.huginn.explainer import HuginnExplainer
from core.investigation.engine import InvestigationEngine

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"   OK   {name} {detail}")
    else:
        FAIL += 1
        print(f"   FAIL {name} {detail}")


# Fake module classes claiming modules.* origin to test perception routing path
class StubDnsModule:
    __module__ = "modules.dns_intel"
    def __init__(self, target, config=None, logger=None, context=None):
        self.target = target
    def execute(self):
        return {"status": "success", "data": {}, "notes": [], "relationships": []}


class StubWhoisModule:
    __module__ = "modules.whois_lookup"
    def __init__(self, target, config=None, logger=None, context=None):
        self.target = target
    def execute(self):
        return {"status": "success", "data": {}, "notes": [], "relationships": []}


class StubDnsAdapter(SourceAdapter):
    def __init__(self, ips=None, include_bad_ip=False):
        self.source = SourceDeclaration(source_id="dns", kind="dns", auth_level="public", base_url="8.8.8.8")
        self.ips = ips if ips is not None else ["93.184.216.34"]
        self.include_bad_ip = include_bad_ip

    def fetch(self, target, **params):
        return {"status": "success", "data": {"A": self.ips}}

    def normalize(self, raw, target):
        entities = [
            {"type": "domain", "value": target, "provenance": {"source": "corvus", "status": "discovered"}}
        ]
        relations = []
        for ip in self.ips:
            entities.append({"type": "ip", "value": ip, "provenance": {"source": "corvus", "status": "discovered"}})
            relations.append({
                "src": {"type": "domain", "value": target},
                "relation": "resolves_to",
                "dst": {"type": "ip", "value": ip},
                "confidence": 1.0,
            })
        if self.include_bad_ip:
            entities.append({"type": "ip", "value": "not-an-ip", "provenance": {"source": "corvus", "status": "discovered"}})
            relations.append({
                "src": {"type": "domain", "value": target},
                "relation": "resolves_to",
                "dst": {"type": "ip", "value": "not-an-ip"},
                "confidence": 1.0,
            })
        # Also include a seed entity that must be rejected by Eligibility Gate
        entities.append({"type": "domain", "value": "seed-only.local", "provenance": {"source": "user_input", "status": "seed"}})
        return {
            "entities": entities,
            "relations": relations,
            "notes": [{"text": f"Resolved {len(self.ips)} IP(s)"}],
            "data": {"A": self.ips},
        }


class StubWhoisAdapter(SourceAdapter):
    def __init__(self):
        self.source = SourceDeclaration(source_id="whois", kind="registry", auth_level="public", base_url="whois.iana.org")

    def fetch(self, target, **params):
        return {"status": "success", "data": {"server_used": "whois.iana.org"}}

    def normalize(self, raw, target):
        return {
            "entities": [{"type": "domain", "value": target, "provenance": {"source": "corvus", "status": "discovered"}}],
            "relations": [{
                "src": {"type": "domain", "value": target},
                "relation": "queried_via_whois",
                "dst": {"type": "whois_server", "value": "whois.iana.org"},
                "confidence": 1.0,
            }],
            "notes": [{"text": "WHOIS queried"}],
            "data": {"server_used": "whois.iana.org"},
        }


print("=" * 72)
print("[1] PerceptionPipeline config forwarding & adapter isolation")
print("=" * 72)
default_pipe = PerceptionPipeline(context=ContextManager(), config={"test_key": "abc"})
check("builtin adapters loaded", len(default_pipe.adapters) >= 18, f"({len(default_pipe.adapters)})")
whois_ad = default_pipe.adapters.get("whois")
check("config forwarded to adapter", whois_ad is not None and whois_ad.config.get("test_key") == "abc")
check("builtin adapter isolated (context=None)", whois_ad is not None and whois_ad.context is None)

print()
print("=" * 72)
print("[2] End-to-End: Perception -> Gate -> Bayesian -> Muninn -> Huginn")
print("=" * 72)
with tempfile.TemporaryDirectory() as tmpdir:
    ctx = ContextManager()
    pipe = PerceptionPipeline(context=ctx, register_defaults=False)
    pipe.register(StubDnsAdapter(ips=["93.184.216.34"], include_bad_ip=True))
    pipe.register(StubWhoisAdapter())

    muninn = MuninnStore(base_dir=os.path.join(tmpdir, "muninn"))
    agent = Agent(
        module_registry={"dns": StubDnsModule, "whois": StubWhoisModule},
        context=ctx,
        approval_mode=Approval.AUTO,
        dry_run=False,
        learning=False,
        storage_dir=tmpdir,
        perception_pipeline=pipe,
        use_perception=True,
        muninn_store=muninn,
    )

    report = agent.investigate("example.com")

    # Perception Gate checks
    check("perception written > 0", report["perception"]["written"] >= 3, str(report["perception"]))
    check("perception rejected >= 3 (bad ip + bad rel + seed)", report["perception"]["rejected"] >= 3, str(report["perception"]))
    check("gaps logged gate rejections", any("Eligibility Gate" in g for g in report["gaps"]), str(report["gaps"]))
    all_ent_vals = {
        e.get("value") for e in ctx.data.get("entities", {}).values() if isinstance(e, dict)
    } if isinstance(ctx.data.get("entities"), dict) else {
        e.get("value") for e in ctx.data.get("entities", []) if isinstance(e, dict)
    }
    check("bad IP NOT written to context", "not-an-ip" not in all_ent_vals)
    check("seed entity NOT written to context", "seed-only.local" not in all_ent_vals)
    check("valid IP written to context", "93.184.216.34" in all_ent_vals)
    check("rejected IP NOT in executed obs new_entities",
          all("ip:not-an-ip" not in o.get("new_entities", []) for o in report["observations"]))

    # Bayesian checks
    hyps = {h["id"]: h for h in report["hypotheses"]}
    check("HYP-01 uses domain->ip prior (0.65)", hyps["HYP-01"]["prior"] == 0.65, str(hyps["HYP-01"]["prior"]))
    check("HYP-01 posterior increased with evidence", hyps["HYP-01"]["posterior"] > hyps["HYP-01"]["prior"],
          f"{hyps['HYP-01']['prior']} -> {hyps['HYP-01']['posterior']}")
    check("HYP-02 posterior increased with 2 sources", hyps["HYP-02"]["posterior"] > hyps["HYP-02"]["prior"],
          f"{hyps['HYP-02']['prior']} -> {hyps['HYP-02']['posterior']}")
    check("HYP-01 trail has real update steps", "->" in hyps["HYP-01"]["trail"], hyps["HYP-01"]["trail"])
    check("hypotheses persisted to context", len(ctx.data.get("hypotheses", [])) == 2)

    # Huginn checks (real ContextManager {src, relation, dst} schema!)
    trace = report["reasoning_trace"]
    obs_steps = [s for s in trace.get("steps", []) if s.get("step_type") == "OBSERVATION"]
    hyp_steps = [s for s in trace.get("steps", []) if s.get("step_type") == "HYPOTHESIS"]
    check("Huginn read ContextManager relations", any("Relation Observed:" in s["title"] for s in obs_steps),
          str([s["title"] for s in obs_steps]))
    check("Huginn used real Bayesian hypotheses", len(hyp_steps) == 2)
    expected_conf = round(max(hyps["HYP-01"]["posterior"], hyps["HYP-02"]["posterior"]), 2)
    check("Huginn final_confidence matches Bayesian posterior",
          round(trace.get("final_confidence", 0), 2) == expected_conf,
          f"{trace.get('final_confidence')} vs {expected_conf}")

    # Muninn Run 1 checks
    mem1 = report["memory_summary"]
    check("Muninn recorded snapshot #1", mem1["recorded"] is True and mem1["observation_count"] == 1, str(mem1))

    # Muninn Run 2 with changed DNS IP -> drift detected!
    pipe2 = PerceptionPipeline(context=ctx, register_defaults=False)
    pipe2.register(StubDnsAdapter(ips=["1.2.3.4", "5.6.7.8"]))
    pipe2.register(StubWhoisAdapter())
    agent2 = Agent(
        module_registry={"dns": StubDnsModule, "whois": StubWhoisModule},
        context=ctx,
        approval_mode=Approval.AUTO,
        dry_run=False,
        learning=False,
        storage_dir=tmpdir,
        perception_pipeline=pipe2,
        use_perception=True,
        muninn_store=muninn,
    )
    report2 = agent2.investigate("example.com")
    mem2 = report2["memory_summary"]
    check("Muninn recorded snapshot #2", mem2["observation_count"] == 2, str(mem2))
    check("Muninn detected attribute drift on run #2", len(mem2["changes"]) >= 1, str(mem2["changes"]))
    check("context hypotheses deduplicated on run #2", len(ctx.data.get("hypotheses", [])) == 2,
          f"got {len(ctx.data.get('hypotheses', []))}")

print()
print("=" * 72)
print("[3] HuginnExplainer legacy schema & InvestigationEngine._classify fallback")
print("=" * 72)
legacy_ctx = ContextManager()
legacy_ctx.data["relations"] = [
    {"source": "LegacyHost", "target": "10.0.0.1", "type": "resolves_to", "source_module": "dns"}
]
exp = HuginnExplainer(context_manager=legacy_ctx)
legacy_trace = exp.build_trace_for_target("legacyhost")
check("Huginn handles legacy {source,target,type} case-insensitively",
      any("LegacyHost -> 10.0.0.1" in s.title for s in legacy_trace.steps))

class BrokenPlanner:
    def classify(self, referent):
        raise RuntimeError("boom")
class BrokenAgent:
    planner = BrokenPlanner()
eng = InvestigationEngine(agent=BrokenAgent())
check("_classify fallback returns 'person'", eng._classify("alice") == "person")

print()
print("=" * 72)
print(f"RESULT: {PASS} PASS / {FAIL} FAIL")
print("=" * 72)
sys.exit(1 if FAIL else 0)

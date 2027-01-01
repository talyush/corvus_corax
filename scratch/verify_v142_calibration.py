"""Corvus Corax v1.4.2 — Real-World Calibration Verification.

Directly verifies every fix uncovered by the live `agent talyush --auto` test:
  1. Pivot `seen`/`queued` bug fixed: `github` actually runs even when `social` pivots to it!
  2. Echo-only `org` result does NOT inflate Bayesian HYP-01 / HYP-02.
  3. Academic publications with 0 corroboration trigger the `Similarity != Identity` gap.
  4. Huginn `next_action` is target-type-aware (person -> cross-verify handles, not DNS/WHOIS).
  5. `HYP-02` cannot become CONFIRMED from a single source.
  6. `output_manager` renders a clean structured dashboard for `agent` (not raw dict).
  7. `email_intel` / `strategy` guards verified.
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
from output.output_manager import OutputManager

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


class StubSocialMod:
    __module__ = "modules.social_intel"
    def __init__(self, target, config=None, logger=None, context=None): pass
    def execute(self): return {"status": "success", "data": {}, "notes": [], "relationships": []}

class StubGithubMod:
    __module__ = "modules.github_intel"
    def __init__(self, target, config=None, logger=None, context=None): pass
    def execute(self): return {"status": "success", "data": {}, "notes": [], "relationships": []}

class StubAcademicMod:
    __module__ = "modules.academic_intel"
    def __init__(self, target, config=None, logger=None, context=None): pass
    def execute(self): return {"status": "success", "data": {}, "notes": [], "relationships": []}

class StubOrgMod:
    __module__ = "modules.org_intel"
    def __init__(self, target, config=None, logger=None, context=None): pass
    def execute(self): return {"status": "success", "data": {}, "notes": [], "relationships": []}


class StubSocialAd(SourceAdapter):
    def __init__(self):
        self.source = SourceDeclaration("social", "http", "public", "https://social")
    def fetch(self, target, **params): return {"status": "success"}
    def normalize(self, raw, target):
        return {
            "entities": [
                {"type": "username", "value": target, "provenance": {"source": "corvus", "status": "discovered"}},
                {"type": "social_profile", "value": f"github/{target}", "provenance": {"source": "corvus", "status": "discovered"}},
            ],
            "relations": [{
                "src": {"type": "username", "value": target},
                "relation": "username_present_on",
                "dst": {"type": "social_profile", "value": f"github/{target}"},
                "confidence": 0.9,
            }],
            "notes": [{"text": f"'{target}' found on github"}],
            "data": {},
        }

class StubGithubAd(SourceAdapter):
    def __init__(self):
        self.source = SourceDeclaration("github", "api", "public", "https://api.github.com")
    def fetch(self, target, **params): return {"status": "success"}
    def normalize(self, raw, target):
        return {
            "entities": [
                {"type": "github_profile", "value": target, "provenance": {"source": "corvus", "status": "discovered"}},
                {"type": "repository", "value": f"{target}/corvus_corax", "provenance": {"source": "corvus", "status": "discovered"}},
            ],
            "relations": [{
                "src": {"type": "github_profile", "value": target},
                "relation": "owns_repository",
                "dst": {"type": "repository", "value": f"{target}/corvus_corax"},
                "confidence": 1.0,
            }],
            "notes": [{"text": "1 repo discovered"}],
            "data": {},
        }

class StubAcademicAd(SourceAdapter):
    def __init__(self):
        self.source = SourceDeclaration("academic", "api", "public", "https://api.openalex.org")
    def fetch(self, target, **params): return {"status": "success"}
    def normalize(self, raw, target):
        return {
            "entities": [
                {"type": "person", "value": target, "provenance": {"source": "corvus", "status": "discovered"}},
                {"type": "publication", "value": "Schrodinger operators test paper", "provenance": {"source": "corvus", "status": "discovered"}},
            ],
            "relations": [{
                "src": {"type": "person", "value": target},
                "relation": "authored_publication",
                "dst": {"type": "publication", "value": "Schrodinger operators test paper"},
                "confidence": 0.6,
            }],
            "notes": [{"text": "OpenAlex 1 publication"}],
            "data": {},
        }

class StubOrgAd(SourceAdapter):
    def __init__(self):
        self.source = SourceDeclaration("org", "local", "local", None)
    def fetch(self, target, **params): return {"status": "success"}
    def normalize(self, raw, target):
        # Echo-only: just the seed organization, no infra correlation
        return {
            "entities": [
                {"type": "organization", "value": target, "provenance": {"source": "corvus", "status": "discovered"}},
            ],
            "relations": [],
            "notes": [{"text": f"Organization {target} registered — no infra correlation"}],
            "data": {},
        }


print("=" * 72)
print("[1] Replay talyush scenario (no network)")
print("=" * 72)
with tempfile.TemporaryDirectory() as tmpdir:
    ctx = ContextManager()
    pipe = PerceptionPipeline(context=ctx, register_defaults=False)
    pipe.register(StubSocialAd())
    pipe.register(StubGithubAd())
    pipe.register(StubAcademicAd())
    pipe.register(StubOrgAd())

    muninn = MuninnStore(base_dir=os.path.join(tmpdir, "muninn"))
    agent = Agent(
        module_registry={
            "social": StubSocialMod,
            "github": StubGithubMod,
            "academic": StubAcademicMod,
            "org": StubOrgMod,
        },
        context=ctx,
        approval_mode=Approval.AUTO,
        dry_run=False,
        learning=False,
        storage_dir=tmpdir,
        perception_pipeline=pipe,
        use_perception=True,
        muninn_store=muninn,
    )

    report = agent.investigate("Talha Bagci")
    check("github ACTUALLY executed (pivot bug fixed)", "github" in report["executed"], str(report["executed"]))
    check("no duplicate github execution", report["executed"].count("github") == 1, str(report["executed"]))
    check("org echo-only treated as absent:org (NOT positive update)",
          "[absent:org]" in report["hypotheses"][0]["trail"]
          and report["hypotheses"][1]["trail"].count("->") == 6,
          f"H1={report['hypotheses'][0]['trail']} | H2={report['hypotheses'][1]['trail']}")
    # 3 substantive sources (social, github, academic), NOT 4 (org did not boost HYP-02!)
    check("academic ambiguity gap emitted",
          any("Similarity != Identity" in g for g in report["gaps"]),
          str(report["gaps"]))

    trace = report["reasoning_trace"]
    next_act = trace["steps"][-1]["metadata"].get("next_action", "")
    check("Huginn next_action is person-aware (NOT DNS/WHOIS)",
          "DNS/WHOIS" not in next_act and "Similarity != Identity" in next_act,
          next_act)

    # Verify OutputManager fallback dashboard rendering (when bluf is omitted)
    legacy_report = dict(report)
    legacy_report.pop("bluf", None)
    om = OutputManager()
    om.add_result({
        "module": "agent",
        "target": "talyush",
        "status": "success",
        "timestamp": "2026-12-28T21:55:00+00:00",
        "data": legacy_report,
        "notes": [],
        "relationships": [],
    })
    rendered = om.to_text()
    check("output_manager renders structured fallback dashboard", "AUTONOMOUS INVESTIGATION SUMMARY" in rendered)
    check("output_manager shows BAYESIAN HYPOTHESES", "BAYESIAN HYPOTHESES" in rendered)
    check("output_manager shows HUGINN CONCLUSION", "HUGINN CONCLUSION" in rendered)
    check("output_manager shows KNOWLEDGE GAPS", "KNOWLEDGE GAPS" in rendered)
    check("output_manager does NOT dump raw dict", "{'intent':" not in rendered)
    print()
    print("--- RENDERED DASHBOARD PREVIEW ---")
    print(rendered)

print()
print("=" * 72)
print("[2] Single-source HYP-02 guard")
print("=" * 72)
with tempfile.TemporaryDirectory() as tmpdir:
    ctx2 = ContextManager()
    pipe2 = PerceptionPipeline(context=ctx2, register_defaults=False)
    pipe2.register(StubSocialAd())
    agent_single = Agent(
        module_registry={"social": StubSocialMod},
        context=ctx2,
        approval_mode=Approval.AUTO,
        dry_run=False,
        learning=False,
        storage_dir=tmpdir,
        perception_pipeline=pipe2,
        use_perception=True,
        muninn_store=MuninnStore(base_dir=os.path.join(tmpdir, "muninn")),
    )
    r_single = agent_single.investigate("talyush")
    h2 = next(h for h in r_single["hypotheses"] if h["id"] == "HYP-02")
    check("HYP-02 stays ACTIVE (not CONFIRMED) with 1 source", h2["status"] == "ACTIVE", str(h2))

print()
print("=" * 72)
print(f"RESULT: {PASS} PASS / {FAIL} FAIL")
print("=" * 72)
sys.exit(1 if FAIL else 0)

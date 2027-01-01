"""Corvus Corax v1.5 — "The Machine" Full Verification Suite.

Tests all 4 pillars + fixes (no network, temp dirs only):
  [1] quiet_investigation_ui() & CognitivePulse
  [2] SignalBridge (real GitHub signals -> HumanIntelligenceEngine + INSUFFICIENT_SIGNAL)
  [3] InfraFingerprintEngine & SimilarityEngine empty-data bug fixes
  [4] IntentGraphRouter (entities, anchors, objectives, DAG nodes)
  [5] End-to-End: academic homonym warning stays ON even when global corroboration > 0
  [6] BLUF "The Machine" 5-section briefing + Proactive Pivot + OutputManager render
"""
import io
import os
import sys
import tempfile
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.investigation_flow import InvestigationSession, quiet_investigation_ui, is_quiet_ui
from core.ui.cognitive_pulse import CognitivePulse
from core.human.signal_bridge import SignalBridge
from core.human.infra_fp import InfraFingerprintEngine
from core.human.similarity import SimilarityEngine
from core.decision.intent_graph import IntentGraphRouter
from core.decision.bluf import format_bluf_text
from core.context import ContextManager
from core.perception.model import SourceDeclaration
from core.perception.adapter import SourceAdapter
from core.perception.pipeline import PerceptionPipeline
from core.agent.agent import Agent
from core.agent.policy import Approval
from core.muninn.store import MuninnStore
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


print("=" * 72)
print("[1] Quiet Investigation Flow & Live Cognitive Ticker")
print("=" * 72)
buf = io.StringIO()
with redirect_stdout(buf):
    with quiet_investigation_ui():
        check("is_quiet_ui active", is_quiet_ui())
        sess = InvestigationSession("test", "Hidden Goal", ["PHASE 1"])
        sess.begin()
        with sess.phase(0):
            val = sess.run_step("Hidden step", work=lambda: 42)
        sess.finish()
check("work return value preserved", val == 42)
check("quiet mode suppressed banners", "INVESTIGATION GOAL" not in buf.getvalue() and "Hidden step" not in buf.getvalue())
check("is_quiet_ui restored after exit", not is_quiet_ui())

pulse_stream = io.StringIO()
with CognitivePulse(total_steps=3, stream=pulse_stream, use_rich=False) as pulse:
    pulse.update("Step A", step=1)
    pulse.advance("Step B")
    pulse.advance("Step C")
check("pulse recorded 3 events", len(pulse.events) == 3, str([e["message"] for e in pulse.events]))


print()
print("=" * 72)
print("[2] SignalBridge — real signals vs INSUFFICIENT_SIGNAL")
print("=" * 72)
bridge_empty = SignalBridge()
empty_prof = bridge_empty.build_profile("ghost_user")
check("empty target returns INSUFFICIENT_SIGNAL", empty_prof["status"] == "INSUFFICIENT_SIGNAL", empty_prof.get("reason", ""))

bridge = SignalBridge()
bridge.ingest_tool_output("github", "talyush", {
    "user_info": {
        "login": "talyush",
        "bio": "Building autonomous OSINT cognitive systems and Bayesian inference pipelines in Python.",
        "created_at": "2024-03-10T12:00:00Z",
    },
    "repos": [
        {"name": "corvus_corax", "language": "Python", "description": "Epistemic OSINT intelligence framework with perception gates and memory drift."},
        {"name": "bayes_lab", "language": "Python", "description": "Probabilistic reasoning and stylometry experiments for digital footprint analysis."},
    ],
    "commit_messages": [
        "feat(v1.4): wire PerceptionPipeline and Eligibility Gate into InvestigationEngine",
        "fix(v1.4.2): prevent pivot seen collision and calibrate Bayesian updates",
        "docs(v1.5): specify Intent-to-DAG Router and Signal Bridge architecture",
    ],
    "activity_timestamps": [
        "2026-12-28T13:10:00Z",
        "2026-12-28T14:20:00Z",
        "2026-12-28T15:30:00Z",
        "2026-12-28T19:45:00Z",
        "2026-12-28T20:15:00Z",
        "2026-12-28T21:05:00Z",
    ],
    "commit_emails": ["dev@proton.me"],
})
real_prof = bridge.build_profile("talyush")
check("real github data produces OK profile", real_prof["status"] == "OK")
check("style signal active", real_prof["has_style_signal"] is True, f"words={real_prof['signal_counts']['words']}")
check("timing signal active", real_prof["has_timing_signal"] is True, f"ts={real_prof['signal_counts']['timestamps']}")
check("languages preserved", "Python" in real_prof["languages"])
check("privacy email archetype detected", "Privacy-Centric" in real_prof["infrastructure"]["email_provider_archetype"],
      real_prof["infrastructure"]["email_provider_archetype"])


print()
print("=" * 72)
print("[3] InfraFingerprint & Similarity empty-data bug fixes")
print("=" * 72)
infra_empty = InfraFingerprintEngine().profile_infrastructure_habits([], [], [])
check("empty emails -> Yetersiz Veri", infra_empty["email_provider_archetype"] == "Yetersiz Veri / Gözlemlenmedi")
check("empty infra -> has_signal False", infra_empty["has_signal"] is False)

sim_empty = SimilarityEngine().compare_profiles(
    {"stylometry": {"status": "INSUFFICIENT_SIGNAL"}, "timing": {"peak_hours_utc": []}, "infrastructure": infra_empty},
    {"stylometry": {"status": "INSUFFICIENT_SIGNAL"}, "timing": {"peak_hours_utc": []}, "infrastructure": infra_empty},
)
check("empty similarity returns INSUFFICIENT_SIGNAL (not 1.0!)",
      sim_empty["status"] == "INSUFFICIENT_SIGNAL" and "infrastructure_similarity" not in sim_empty["dimension_scores"],
      str(sim_empty))


print()
print("=" * 72)
print("[4] IntentGraphRouter — Entities, Anchors, Objective, DAG")
print("=" * 72)
router = IntentGraphRouter()
plan1 = router.route("Amasya'daki Ahmet Yılmaz ile Acme şirketinin bağını çöz")
check("objective link_discovery", plan1.objective == "link_discovery", plan1.objective)
check("location anchor Amasya extracted", any(a.type == "location" and a.value == "Amasya" for a in plan1.anchors),
      str([a.to_dict() for a in plan1.anchors]))
check("organization entity Acme extracted (exact)", any(e.type == "organization" and e.value == "Acme" for e in plan1.entities),
      str([e.to_dict() for e in plan1.entities]))
check("person entity Ahmet Yılmaz extracted (exact)", any(e.type == "person" and e.value == "Ahmet Yılmaz" for e in plan1.entities),
      str([e.to_dict() for e in plan1.entities]))
check("DAG contains nexus bridge node", any(n.engine == "nexus" for n in plan1.nodes),
      str([n.engine for n in plan1.nodes]))

plan2 = router.route("talyush öncekine göre ne değişti?")
check("objective compare_drift", plan2.objective == "compare_drift", plan2.objective)
check("muninn node in drift DAG", any(n.engine == "muninn" for n in plan2.nodes))

plan3 = router.route("talyush neden böyle düşündün?")
check("objective explain_why", plan3.objective == "explain_why", plan3.objective)


print()
print("=" * 72)
print("[5] End-to-End v1.5: Homonym Guard + SignalBridge + BLUF Briefing")
print("=" * 72)
class StubSocialMod:
    __module__ = "modules.social_intel"
    def __init__(self, target, config=None, logger=None, context=None): pass
    def execute(self): return {"status": "success"}

class StubGithubMod:
    __module__ = "modules.github_intel"
    def __init__(self, target, config=None, logger=None, context=None): pass
    def execute(self): return {"status": "success"}

class StubAcademicMod:
    __module__ = "modules.academic_intel"
    def __init__(self, target, config=None, logger=None, context=None): pass
    def execute(self): return {"status": "success"}

class StubSocialAd(SourceAdapter):
    def __init__(self): self.source = SourceDeclaration("social", "http", "public", "https://social")
    def fetch(self, target, **p): return {"status": "success"}
    def normalize(self, raw, target):
        return {
            "entities": [{"type": "social_profile", "value": f"github/{target}", "provenance": {"source": "corvus", "status": "discovered"}}],
            "relations": [],
            "notes": [{"text": f"'{target}' found on github"}],
            "data": {"username": target, "verified_profiles": [{"platform": "github"}]},
        }

class StubGithubAd(SourceAdapter):
    def __init__(self): self.source = SourceDeclaration("github", "api", "public", "https://api.github.com")
    def fetch(self, target, **p): return {"status": "success"}
    def normalize(self, raw, target):
        return {
            "entities": [
                {"type": "social_profile", "value": f"github/{target}", "provenance": {"source": "corvus", "status": "discovered"}},
                {"type": "email", "value": "talha@proton.me", "provenance": {"source": "corvus", "status": "discovered"}},
            ],
            "relations": [],
            "notes": [{"text": "1 repo, 1 commit email"}],
            "data": {
                "username": target,
                "user_info": {"login": target, "bio": "Cybersecurity student building autonomous epistemic intelligence engines in Python."},
                "repos": [{"name": "corvus_corax", "language": "Python", "description": "OSINT platform with Bayesian inference, Muninn memory and Huginn reasoning."}],
                "commit_messages": ["feat(v1.5): add Signal Bridge and BLUF briefing renderer"],
                "activity_timestamps": ["2026-12-28T13:00:00Z", "2026-12-28T14:00:00Z", "2026-12-28T15:00:00Z", "2026-12-28T19:00:00Z", "2026-12-28T20:00:00Z"],
                "commit_emails": ["talha@proton.me"],
            },
        }

class StubAcademicAd(SourceAdapter):
    def __init__(self): self.source = SourceDeclaration("academic", "api", "public", "https://api.openalex.org")
    def fetch(self, target, **p): return {"status": "success"}
    def normalize(self, raw, target):
        return {
            "entities": [
                {"type": "academic_profile", "value": target, "provenance": {"source": "corvus", "status": "discovered"}},
                {"type": "publication", "value": "Schrodinger operators test", "provenance": {"source": "corvus", "status": "discovered"}},
            ],
            "relations": [],
            "notes": [{"text": "OpenAlex 1 publication"}],
            "data": {},
        }

with tempfile.TemporaryDirectory() as tmpdir:
    ctx = ContextManager()
    pipe = PerceptionPipeline(context=ctx, register_defaults=False)
    pipe.register(StubSocialAd())
    pipe.register(StubGithubAd())
    pipe.register(StubAcademicAd())

    muninn = MuninnStore(base_dir=os.path.join(tmpdir, "muninn"))
    intent_plan = router.route("github Talha Bagci")
    agent = Agent(
        module_registry={"social": StubSocialMod, "github": StubGithubMod, "academic": StubAcademicMod},
        context=ctx,
        approval_mode=Approval.AUTO,
        dry_run=False,
        learning=False,
        storage_dir=tmpdir,
        perception_pipeline=pipe,
        use_perception=True,
        muninn_store=muninn,
    )
    rep = agent.investigate("Talha Bagci", intent_plan=intent_plan)

    # github + social both returned social_profile:github/talyush -> global corroboration_count >= 1!
    check("global corroboration_count >= 1", rep["evidence"]["corroboration_count"] >= 1, str(rep["evidence"]["corroborated"]))
    check("academic homonym warning STILL emitted despite github corroboration!",
          any("academic: OpenAlex" in g for g in rep["gaps"]),
          str(rep["gaps"]))
    check("SignalBridge built OK human_profile inside engine", rep["human_profile"]["status"] == "OK")
    check("BLUF briefing built", isinstance(rep.get("bluf"), dict) and bool(rep["bluf"].get("bluf")))
    check("BLUF proactive pivot suggests breach on real email",
          rep["bluf"]["proactive_pivot"] is not None and rep["bluf"]["proactive_pivot"]["tool"] == "breach",
          str(rep["bluf"]["proactive_pivot"]))

    om = OutputManager()
    om.add_result({
        "module": "agent", "target": "talyush", "status": "success",
        "timestamp": "2027-01-01T20:15:00+00:00",
        "data": rep, "notes": [], "relationships": [],
    })
    rendered = om.to_text()
    check("OutputManager renders BLUF 5-section briefing",
          "THE MACHINE // BLUF BRIEFING" in rendered
          and "[1] KARAR / ÖZET (BLUF)" in rendered
          and "[2] DOĞRULANAN BULGULAR" in rendered
          and "[3] ZAMANSAL DEĞİŞİM" in rendered
          and "[4] AKIL YÜRÜTME" in rendered
          and "[5] ÖNERİLEN SONRAKİ HAMLE" in rendered)
    print()
    print(rendered)

print()
print("=" * 72)
print(f"RESULT: {PASS} PASS / {FAIL} FAIL")
print("=" * 72)
sys.exit(1 if FAIL else 0)

"""Corvus Corax v1.5.1 — Zero-Command Experience & DOC_EXAMPLE Filter Verification."""
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.planner import Planner
from core.decision.intent_graph import IntentGraphRouter, should_route_to_machine
from core.decision.bluf import build_bluf_briefing
from core.perception.adapters.github import GithubAdapter
from modules.github_intel import GithubIntelModule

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
print("[1] DOC_EXAMPLE filtering (README fenced code blocks + placeholder domains)")
print("=" * 72)
fake_readme = (
    "Contact: real.maintainer@corvus-project.io\n\n"
    "Example usage:\n"
    "```bash\n"
    "academic ahmet@itu.edu.tr\n"
    "breach ahmet@example.com\n"
    "```\n"
    "Also ignore bob@test.com outside code blocks.\n"
)
encoded = base64.b64encode(fake_readme.encode("utf-8")).decode("ascii")

mod = GithubIntelModule(target=["talyush"])
mod._fetch_json = lambda url, timeout=10: {"content": encoded}
findings = mod._scan_repo_for_secrets("talyush/corvus_corax")
by_val = {f["value"]: f for f in findings}

check("real email NOT marked DOC_EXAMPLE",
      "real.maintainer@corvus-project.io" in by_val
      and by_val["real.maintainer@corvus-project.io"].get("classification") != "DOC_EXAMPLE",
      str(by_val.get("real.maintainer@corvus-project.io")))
check("code-block ahmet@itu.edu.tr marked DOC_EXAMPLE (conf=0.20)",
      by_val.get("ahmet@itu.edu.tr", {}).get("classification") == "DOC_EXAMPLE"
      and by_val.get("ahmet@itu.edu.tr", {}).get("confidence") == 0.20,
      str(by_val.get("ahmet@itu.edu.tr")))
check("placeholder ahmet@example.com marked DOC_EXAMPLE",
      by_val.get("ahmet@example.com", {}).get("classification") == "DOC_EXAMPLE",
      str(by_val.get("ahmet@example.com")))
check("outside placeholder bob@test.com marked DOC_EXAMPLE",
      by_val.get("bob@test.com", {}).get("classification") == "DOC_EXAMPLE",
      str(by_val.get("bob@test.com")))

ad = GithubAdapter()
norm = ad.normalize({"data": {"username": "talyush", "secret_findings": [
    {**f, "repo": "talyush/corvus_corax"} for f in findings
]}}, "talyush")
doc_notes = [n for n in norm["notes"] if n["text"].startswith("[DOC_EXAMPLE]")]
check("GithubAdapter emits [DOC_EXAMPLE] notes with confidence=0.20",
      len(doc_notes) == 3 and all(n["confidence"] == 0.20 for n in doc_notes),
      str(doc_notes))

bluf = build_bluf_briefing({
    "target": "talyush",
    "target_type": "username",
    "observations": [{
        "tool": "github",
        "target": "talyush",
        "status": "success",
        "summary": "github [perception]: 3 varlık",
        "new_entities": ["social_profile:github/talyush", "repository:corvus_corax"],
        "notes": [n["text"] for n in norm["notes"]],
    }],
    "evidence": {
        "entities_found": ["email:ahmet@example.com", "email:bob@test.com"],
        "corroboration_count": 0,
    },
    "executed": ["social", "github"],
    "summary": {"success": 2},
    "hypotheses": [],
    "memory_summary": {},
    "gaps": [],
    "reasoning_trace": {},
})
gh_notes_in_bluf = bluf["findings"][0]["notes"] if bluf["findings"] else []
check("BLUF findings hide [DOC_EXAMPLE] notes",
      all("[DOC_EXAMPLE]" not in n for n in gh_notes_in_bluf),
      str(gh_notes_in_bluf))
check("BLUF proactive pivot skips placeholder emails and falls back to nexus infer",
      bluf["proactive_pivot"] and bluf["proactive_pivot"]["command"] == "nexus infer talyush",
      str(bluf["proactive_pivot"]))


print()
print("=" * 72)
print("[2] Planner classification: username vs person")
print("=" * 72)
p = Planner()
check("talyush -> username", p.classify("talyush") == "username", p.classify("talyush"))
check("octocat -> username", p.classify("octocat") == "username", p.classify("octocat"))
check("@tbagci -> username", p.classify("@tbagci") == "username", p.classify("@tbagci"))
check("Ahmet Yılmaz -> person", p.classify("Ahmet Yılmaz") == "person", p.classify("Ahmet Yılmaz"))
check("Ahmet -> person", p.classify("Ahmet") == "person", p.classify("Ahmet"))
check("acme inc -> organization", p.classify("acme inc") == "organization", p.classify("acme inc"))
check("example.com -> domain", p.classify("example.com") == "domain", p.classify("example.com"))
check("8.8.8.8 -> ip", p.classify("8.8.8.8") == "ip", p.classify("8.8.8.8"))


print()
print("=" * 72)
print("[3] Zero-Command Routing (The Machine vs Chat)")
print("=" * 72)
check("bare handle 'talyush' -> Machine", should_route_to_machine("talyush") is True)
check("natural query 'talyush hakkında ne biliyorsun?' -> Machine",
      should_route_to_machine("talyush hakkında ne biliyorsun?") is True)
check("bare domain 'example.com' -> Machine", should_route_to_machine("example.com") is True)
check("link query 'Amasya\\'daki Ahmet Yılmaz ile Acme şirketinin bağını çöz' -> Machine",
      should_route_to_machine("Amasya'daki Ahmet Yılmaz ile Acme şirketinin bağını çöz") is True)
check("greeting 'selam' -> Chat", should_route_to_machine("selam") is False)
check("meta 'sen kimsin?' -> Chat", should_route_to_machine("sen kimsin?") is False)
check("meta 'cevapların statik mi dinamik mi' -> Chat",
      should_route_to_machine("cevapların statik mi dinamik mi") is False)

plan = IntentGraphRouter().route("talyush hakkında ne biliyorsun?")
check("IntentGraph extracts primary_target='talyush', primary_type='username'",
      plan.primary_target == "talyush" and plan.primary_type == "username",
      f"{plan.primary_target} ({plan.primary_type})")

print()
print("=" * 72)
print(f"RESULT: {PASS} PASS / {FAIL} FAIL")
print("=" * 72)
sys.exit(1 if FAIL else 0)

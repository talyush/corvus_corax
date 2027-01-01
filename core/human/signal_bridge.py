"""Corvus Corax v1.5 — Signal Bridge (Event-Driven Human Enrichment).

Doğrulanmış Perception / ToolResult çıktılarından (özellikle github, social,
academic) GERÇEK metin, zaman damgası ve dil/konu sinyallerini toplayıp
HumanIntelligenceEngine'e aktarır.

KRİTİK KURAL:
  Sahte / varsayılan placeholder metin ASLA üretilmez.
  Minimum eşik sağlanmıyorsa ilgili bölüm `INSUFFICIENT_SIGNAL` döner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.human.engine import HumanIntelligenceEngine


@dataclass
class SignalBucket:
    """Bir hedef için toplanan gerçek insan sinyalleri."""
    target: str
    texts: List[str] = field(default_factory=list)
    timestamps: List[str] = field(default_factory=list)
    languages: List[str] = field(default_factory=list)
    platforms: List[Dict[str, Any]] = field(default_factory=list)
    domains: List[Dict[str, Any]] = field(default_factory=list)
    ips: List[Dict[str, Any]] = field(default_factory=list)
    emails: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)

    def add_text(self, value: Optional[str]) -> None:
        if not value:
            return
        cleaned = str(value).strip()
        if len(cleaned) >= 3 and cleaned not in self.texts:
            self.texts.append(cleaned)

    def add_timestamp(self, value: Optional[str]) -> None:
        if not value:
            return
        cleaned = str(value).strip()
        if cleaned and cleaned not in self.timestamps:
            self.timestamps.append(cleaned)

    def word_count(self) -> int:
        return sum(len(t.split()) for t in self.texts)


class SignalBridge:
    """Perception çıktıları -> HumanIntelligenceEngine köprüsü."""

    MIN_WORDS_FOR_STYLE = 20
    MIN_TIMESTAMPS_FOR_TIMING = 5
    MIN_ITEMS_FOR_SEMANTIC = 2

    def __init__(self, human_engine: Optional[HumanIntelligenceEngine] = None):
        self.engine = human_engine or HumanIntelligenceEngine()
        self.buckets: Dict[str, SignalBucket] = {}

    def _bucket(self, target: str) -> SignalBucket:
        key = (target or "").strip().lower()
        if key not in self.buckets:
            self.buckets[key] = SignalBucket(target=target)
        return self.buckets[key]

    def ingest_tool_output(self, tool_name: str, target: str, data: Optional[Dict[str, Any]]) -> None:
        """Bir aracın/adaptörün doğrulanmış data payload'ından gerçek sinyalleri çıkarır."""
        if not isinstance(data, dict) or not data:
            return
        b = self._bucket(target)
        if tool_name not in b.sources:
            b.sources.append(tool_name)

        if tool_name == "github":
            user_info = data.get("user_info") or {}
            b.add_text(user_info.get("bio"))
            if user_info.get("company"):
                b.add_text(user_info.get("company"))
            if user_info.get("created_at"):
                b.add_timestamp(user_info.get("created_at"))
            if user_info.get("login"):
                b.platforms.append({"platform": "github", "handle": user_info.get("login")})

            for repo in (data.get("repos") or []):
                if not isinstance(repo, dict):
                    continue
                b.add_text(repo.get("description"))
                lang = repo.get("language")
                if lang and str(lang) not in b.languages:
                    b.languages.append(str(lang))
                    b.add_text(f"{repo.get('name', '')} {lang}".strip())

            for msg in (data.get("commit_messages") or []):
                b.add_text(msg)

            for ts in (data.get("activity_timestamps") or []):
                b.add_timestamp(ts)

            for em in (data.get("commit_emails") or []):
                if em and "@" in str(em) and str(em) not in b.emails:
                    b.emails.append(str(em))

        elif tool_name == "social":
            handle = data.get("username") or target
            for pr in (data.get("verified_profiles") or []):
                if isinstance(pr, dict) and pr.get("platform"):
                    entry = {"platform": pr.get("platform"), "handle": handle}
                    if entry not in b.platforms:
                        b.platforms.append(entry)

        elif tool_name == "academic":
            for pub in (data.get("publications") or []):
                if isinstance(pub, dict) and pub.get("title"):
                    # Sadece yayın başlıklarını sakla (kimlik doğrulama uyarısı korunur)
                    if pub.get("corroborated"):
                        b.add_text(pub.get("title"))

        elif tool_name == "dns":
            if data.get("domain"):
                b.domains.append({
                    "domain": data.get("domain"),
                    "has_dmarc_reject": "p=reject" in str(data.get("dmarc", "")).lower(),
                })

    def build_profile(self, target: str) -> Dict[str, Any]:
        """Toplanan gerçek sinyallerden insan profili üretir; yetersizse INSUFFICIENT_SIGNAL döner."""
        b = self._bucket(target)
        words = b.word_count()
        ts_count = len(b.timestamps)
        has_style = words >= self.MIN_WORDS_FOR_STYLE
        has_timing = ts_count >= self.MIN_TIMESTAMPS_FOR_TIMING
        has_semantic = (len(b.texts) + len(b.languages)) >= self.MIN_ITEMS_FOR_SEMANTIC
        has_infra = bool(b.domains or b.ips or b.emails)
        has_social = bool(b.platforms)

        if not any((has_style, has_timing, has_semantic, has_infra)):
            return {
                "target": target,
                "status": "INSUFFICIENT_SIGNAL",
                "reason": (
                    f"Yetersiz gerçek sinyal (kelime={words}/{self.MIN_WORDS_FOR_STYLE}, "
                    f"zaman_damgası={ts_count}/{self.MIN_TIMESTAMPS_FOR_TIMING}, "
                    f"kaynak={b.sources or 'yok'})"
                ),
                "signal_counts": {
                    "words": words,
                    "texts": len(b.texts),
                    "timestamps": ts_count,
                    "languages": len(b.languages),
                    "platforms": len(b.platforms),
                    "emails": len(b.emails),
                },
                "sources": list(b.sources),
            }

        semantic_inputs = list(b.texts)
        if b.languages:
            semantic_inputs.append(" ".join(b.languages))

        profile = self.engine.generate_human_profile(
            target=target,
            texts=b.texts if has_style else (semantic_inputs if has_semantic else []),
            timestamps=b.timestamps if has_timing else [],
            platforms_data=b.platforms if has_social else [],
            domains_data=b.domains if b.domains else [],
            ips_data=b.ips if b.ips else [],
            emails=b.emails if b.emails else [],
        )

        # Yetersiz alt katmanları açıkça işaretle (BLUF gizleyebilsin)
        if not has_style:
            profile["stylometry"] = {"status": "INSUFFICIENT_SIGNAL", "words": words}
            profile["textual_psychology"] = {"status": "INSUFFICIENT_SIGNAL", "words": words}
            profile["persona"] = {"status": "INSUFFICIENT_SIGNAL", "words": words}
        if not has_timing:
            profile["timing"] = {"status": "INSUFFICIENT_SIGNAL", "samples": ts_count}
        if not has_semantic:
            profile["dominant_topics"] = []

        profile["status"] = "OK"
        profile["sources"] = list(b.sources)
        profile["languages"] = list(b.languages)
        profile["signal_counts"] = {
            "words": words,
            "texts": len(b.texts),
            "timestamps": ts_count,
            "languages": len(b.languages),
            "platforms": len(b.platforms),
            "emails": len(b.emails),
        }
        profile["has_style_signal"] = has_style
        profile["has_timing_signal"] = has_timing
        profile["has_semantic_signal"] = has_semantic
        profile["has_infra_signal"] = has_infra
        return profile

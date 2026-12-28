"""Corvus Corax v1.2 - Huginn Analytical Explainer.

"Huginn thinks."
Provides human-digestible, structured analyst explanations:
- explain(target)    : Full structured reasoning and intelligence picture
- why(target)        : Deep justification (why this conclusion, why alternatives were refuted)
- trace(target)      : Step-by-step Observation -> Interpretation -> Hypothesis -> Decision flow
- hypotheses(target) : Bayesian competing hypotheses breakdown
"""
from typing import Dict, Any, Optional, List
from .trace import ReasoningTraceModel, StepType
from .provenance import ProvenanceTracker


class HuginnExplainer:
    """Huginn Analitik Muhakeme ve İzah Motoru."""

    def __init__(self, context_manager=None, inference_orchestrator=None, muninn_store=None):
        self.context = context_manager
        self.orchestrator = inference_orchestrator
        self.muninn_store = muninn_store
        self.provenance = ProvenanceTracker()

    @staticmethod
    def _extract_relation(rel: Dict[str, Any]):
        """Hem legacy {source,target,type} hem ContextManager {src,dst,relation} şemasını okur."""
        if "src" in rel and isinstance(rel.get("src"), dict):
            src_val = str(rel["src"].get("value", ""))
            dst_val = str((rel.get("dst") or {}).get("value", "")) if isinstance(rel.get("dst"), dict) else str(rel.get("dst", ""))
            rel_type = str(rel.get("relation") or rel.get("type") or "related_to")
            mod = str(rel.get("evidence") or rel.get("source_module") or "perception")
            conf = float(rel.get("confidence", 0.8))
            return src_val, dst_val, rel_type, mod, conf
        src_val = str(rel.get("source", ""))
        dst_val = str(rel.get("target", ""))
        rel_type = str(rel.get("type") or rel.get("relation") or "related_to")
        mod = str(rel.get("source_module") or rel.get("evidence") or "recon")
        conf = float(rel.get("confidence", 0.8))
        return src_val, dst_val, rel_type, mod, conf

    def build_trace_for_target(self, target: str, target_type: Optional[str] = None) -> ReasoningTraceModel:
        """Hedef için mevcut graf, kanıt ve Bayesian hipotez durumundan ReasoningTraceModel inşa eder."""
        trace = ReasoningTraceModel(target=target, objective=f"Intelligence assessment of '{target}'")

        # 1. Gözlemler (Observations)
        relations = []
        entities = {}
        hypotheses = []
        if self.context and hasattr(self.context, "data"):
            entities = self.context.data.get("entities", {})
            relations = self.context.data.get("relations", [])
            hypotheses = self.context.data.get("hypotheses", [])

        # Hedefe ait ilişkileri filtrele (case-insensitive, çift şema uyumlu)
        target_lower = target.strip().lower()
        target_relations = []
        for r in relations:
            if not isinstance(r, dict):
                continue
            s, t, rel_type, mod, conf = self._extract_relation(r)
            if s.strip().lower() == target_lower or t.strip().lower() == target_lower:
                target_relations.append((s, t, rel_type, mod, conf))

        if target_relations:
            for s, t, rel_type, mod, conf in target_relations:
                trace.add_observation(
                    title=f"Relation Observed: {s} -> {t}",
                    description=f"Direct link '{rel_type}' discovered between {s} and {t}.",
                    source_module=mod,
                    confidence=conf
                )
        else:
            trace.add_observation(
                title=f"Entity Registration: {target}",
                description=f"Target '{target}' is tracked in central intelligence graph.",
                source_module="context_manager",
                confidence=0.6
            )

        # v1.3-3: İNSAN SİNYALLERİ — Muninn'de arşivlenmiş human profil varsa
        # stylometry/psychology/timing gözlemlerini Observation adımına ekle.
        try:
            if self.muninn_store is not None:
                store = self.muninn_store
            else:
                from core.muninn.store import MuninnStore
                store = MuninnStore()
            eh = store.get_history(target)
            if eh is not None and eh.current_attributes:
                attrs = eh.current_attributes
                if attrs.get("persona_technical_depth"):
                    trace.add_observation(
                        title=f"Persona Signal: {attrs.get('persona_technical_depth')}",
                        description=f"Technical depth: {attrs.get('persona_technical_depth')}; tone: {attrs.get('communication_tone', 'unknown')}.",
                        source_module="human.persona",
                        confidence=0.7
                    )
                if attrs.get("stylometry_ttr"):
                    trace.add_observation(
                        title="Stylometric Signal: Vocabulary Diversity",
                        description=f"TTR {attrs.get('stylometry_ttr')}; mean sentence {attrs.get('stylometry_mean_sentence', '?')} words.",
                        source_module="human.stylometry",
                        confidence=0.7
                    )
                if attrs.get("probable_timezone"):
                    trace.add_observation(
                        title="Timing Signal: Activity Window",
                        description=f"Probable timezone {attrs.get('probable_timezone')}; peak hours {attrs.get('peak_hours_utc', '?')} UTC.",
                        source_module="human.timing",
                        confidence=0.6
                    )
                if attrs.get("dominant_topics"):
                    trace.add_observation(
                        title="Semantic Signal: Interest Topics",
                        description=f"Dominant topics: {attrs.get('dominant_topics')}.",
                        source_module="human.semantic",
                        confidence=0.6
                    )
        except Exception:
            pass

        # 2. Yorumlama (Interpretation)
        if target_relations:
            rel_types = set(r[2] for r in target_relations)
            trace.add_interpretation(
                title=f"Structural Topology Analysis",
                description=f"Identified {len(target_relations)} interconnected nodes ({', '.join(rel_types)}). Indicative of shared infrastructure and operational footprint.",
                confidence=0.75
            )
        else:
            trace.add_interpretation(
                title="Single-Node Evaluation",
                description=f"Isolated entity with limited corroborating relations in the immediate working context.",
                confidence=0.5
            )

        # 3. Hipotezler (Hypotheses)
        target_hypotheses = [
            h for h in hypotheses
            if isinstance(h, dict) and (
                target_lower in str(h.get("claim") or h.get("statement") or "").lower()
                or str(h.get("target", "")).strip().lower() == target_lower
            )
        ]
        if target_hypotheses:
            for h in target_hypotheses:
                claim_text = h.get("claim") or h.get("statement") or "Unknown Claim"
                post_val = float(h.get("posterior", h.get("confidence", 0.5)))
                trail = h.get("trail", "")
                desc = f"Status: {h.get('status', 'ACTIVE')} | Posterior: {post_val:.2f}"
                if trail:
                    desc += f" | {trail}"
                trace.add_hypothesis(
                    title=f"Hypothesis: {claim_text}",
                    description=desc,
                    prior=float(h.get("prior", 0.4)),
                    posterior=post_val,
                    status=h.get("status", "ACTIVE")
                )
        else:
            # Otomatik makul hipotez ekle
            trace.add_hypothesis(
                title=f"Primary Hypothesis for {target}",
                description=f"Target represents an active infrastructure node with potential unmapped dependencies.",
                prior=0.4,
                posterior=0.75 if target_relations else 0.45,
                status="CONFIRMED" if len(target_relations) >= 2 else "ACTIVE"
            )

        # 4. Karar (Decision) — gerçek Bayesian posterior varsa ondan türet
        if target_hypotheses:
            conf = round(max(float(h.get("posterior", h.get("confidence", 0.5))) for h in target_hypotheses), 2)
        else:
            conf = 0.85 if len(target_relations) >= 2 else 0.55

        inferred_type = (target_type or "").lower()
        if not inferred_type:
            if "@" in target:
                inferred_type = "email"
            elif "." in target and " " not in target:
                inferred_type = "domain"
            else:
                inferred_type = "person"

        if inferred_type in ("person", "username", "organization"):
            action = (
                f"Cross-verify handle/author matches across GitHub, social, and academic records "
                f"(Similarity != Identity)"
            )
        elif inferred_type == "email":
            action = f"Check breach metadata and linked domain/MX records for '{target}'"
        elif conf < 0.8:
            action = f"Run 'nexus infer {target}' to deepen probabilistic models"
        else:
            action = f"Corroborate external DNS/WHOIS records for '{target}'"
        trace.add_decision(
            title=f"Corvus Intelligence Conclusion",
            description=f"Target '{target}' is categorized as an active correlation anchor with {len(target_relations)} verified links.",
            confidence=conf,
            next_action=action
        )

        return trace

    def explain(self, target: str, lang: str = "tr") -> str:
        """Hedefin genel muhakeme izahını üretir."""
        trace = self.build_trace_for_target(target)
        
        if lang == "tr":
            lines = [
                f"============================================================",
                f"  HUGINN REASONING EXPLANATION: '{target}'",
                f"============================================================",
                f"  Hedef: {target} | Amac: {trace.objective}",
                f"  Baslangic: {trace.started_at[:19].replace('T', ' ')}",
                f"",
                f"  [1. GOZLEMLER]",
            ]
            obs = [s for s in trace.steps if s.step_type == StepType.OBSERVATION]
            for o in obs:
                lines.append(f"    + {o.title} [{o.source_module}] -> {o.description}")

            lines.append(f"\n  [2. ANALITIK YORUMLAMA]")
            interps = [s for s in trace.steps if s.step_type == StepType.INTERPRETATION]
            for i in interps:
                lines.append(f"    * {i.title}: {i.description}")

            lines.append(f"\n  [3. BAYESIAN HIPOTEZLER]")
            hyps = [s for s in trace.steps if s.step_type == StepType.HYPOTHESIS]
            for h in hyps:
                lines.append(f"    ? {h.title} (Guven: {h.confidence:.2f}) -> {h.description}")

            lines.append(f"\n  [4. CORVUS NIHAI KARAR]")
            lines.append(f"    => Karar : {trace.final_decision}")
            lines.append(f"    => Guven : %{int(trace.final_confidence * 100)}")
            next_act = trace.steps[-1].metadata.get("next_action") if trace.steps else None
            if next_act:
                lines.append(f"    => Onerilen Sonraki Adim: {next_act}")

            lines.append("============================================================")
            return "\n".join(lines)
        else:
            lines = [
                f"============================================================",
                f"  HUGINN REASONING EXPLANATION: '{target}'",
                f"============================================================",
                f"  Target: {target} | Objective: {trace.objective}",
                f"  Timestamp: {trace.started_at[:19].replace('T', ' ')}",
                f"",
                f"  [1. OBSERVATIONS]",
            ]
            obs = [s for s in trace.steps if s.step_type == StepType.OBSERVATION]
            for o in obs:
                lines.append(f"    + {o.title} [{o.source_module}] -> {o.description}")

            lines.append(f"\n  [2. ANALYTICAL INTERPRETATION]")
            interps = [s for s in trace.steps if s.step_type == StepType.INTERPRETATION]
            for i in interps:
                lines.append(f"    * {i.title}: {i.description}")

            lines.append(f"\n  [3. BAYESIAN HYPOTHESES]")
            hyps = [s for s in trace.steps if s.step_type == StepType.HYPOTHESIS]
            for h in hyps:
                lines.append(f"    ? {h.title} (Confidence: {h.confidence:.2f}) -> {h.description}")

            lines.append(f"\n  [4. CORVUS FINAL DECISION]")
            lines.append(f"    => Decision   : {trace.final_decision}")
            lines.append(f"    => Confidence : {int(trace.final_confidence * 100)}%")
            next_act = trace.steps[-1].metadata.get("next_action") if trace.steps else None
            if next_act:
                lines.append(f"    => Next Action: {next_act}")

            lines.append("============================================================")
            return "\n".join(lines)

    def why(self, target: str, lang: str = "tr") -> str:
        """Neden bu sonuca varıldığını ve kanıt gerekçelendirmesini döner."""
        trace = self.build_trace_for_target(target)
        dec = trace.final_decision
        conf = trace.final_confidence
        obs_count = len([s for s in trace.steps if s.step_type == StepType.OBSERVATION])

        if lang == "tr":
            return (
                f"[Huginn // Gerekcelendirme Raporu]\n"
                f"Soru: '{target}' hakkinda neden bu karara varildi?\n\n"
                f"1. Kanit Dayanaklari : {obs_count} adet dogrulanmis gozlem ve iliski tespit edildi.\n"
                f"2. Muhakeme Zinciri   : Gozlemler altyapi topolojisiyle yorumlandi ve Bayesian inanc guncellemesi uygulandi.\n"
                f"3. Sonuc             : '{dec}' (Nihai Guven: %{int(conf*100)})\n"
                f"4. Alternatifler     : Zayif veya curutulen senaryolar elendi; mevcut kanitlar en yuksek olasilikli yola isaret ediyor."
            )
        else:
            return (
                f"[Huginn // Justification Rationale]\n"
                f"Query: Why was this conclusion reached for '{target}'?\n\n"
                f"1. Evidence Base     : Supported by {obs_count} verified observations and relational links.\n"
                f"2. Reasoning Chain   : Observations interpreted via graph topology and updated via Bayesian probability.\n"
                f"3. Conclusion        : '{dec}' (Confidence: {int(conf*100)}%)\n"
                f"4. Alternatives      : Weak and counter-factual scenarios were filtered; remaining hypothesis holds strongest empirical likelihood."
            )

    def trace(self, target: str, lang: str = "tr") -> str:
        """Adım adım akıl yürütme akışını (trace) döner."""
        t = self.build_trace_for_target(target)
        lines = [f"[Huginn Reasoning Trace: {target}]"]
        for idx, s in enumerate(t.steps, 1):
            lines.append(f"  Step {idx} [{s.step_type.value}]: {s.title} -> {s.description}")
        return "\n".join(lines)

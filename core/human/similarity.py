"""Corvus Corax v1.3 - Similarity Engine.

Multi-dimensional profile and fingerprint comparison:
Crucial Principle: Similarity Score != Same Identity Claim
Calculates observed similarity while maintaining strict distinction from identity attribution.
"""
from typing import Dict, Any, List, Optional


class SimilarityEngine:
    """Çok Boyutlu Benzerlik ve Ayak İzi Karşılaştırma Motoru."""

    def compare_profiles(self, profile_a: Dict[str, Any], profile_b: Dict[str, Any]) -> Dict[str, Any]:
        """
        İki insan/varlık profilini çoklu boyutlarda karşılaştırır.
        v1.5: Boş/yetersiz sinyalli boyutlar 'eşit (1.0)' sayılmaz — atlanır
        ve ağırlıklar yalnızca gözlemlenen boyutlar üzerinde yeniden normalize edilir.
        """
        dimension_scores = {}
        active_weights = {}
        corroborating_factors = []
        conflicting_factors = []

        # 1. Stilometrik Benzerlik (ağırlık: 0.35)
        sty_a = profile_a.get("stylometry", {})
        sty_b = profile_b.get("stylometry", {})
        if (sty_a and sty_b
                and sty_a.get("status") != "INSUFFICIENT_SIGNAL"
                and sty_b.get("status") != "INSUFFICIENT_SIGNAL"):
            from .stylometry import StylometryEngine
            sty_engine = StylometryEngine()
            sty_sim = sty_engine.compute_stylometric_similarity(sty_a, sty_b)
            dimension_scores["stylometric_similarity"] = sty_sim
            active_weights["stylometric_similarity"] = 0.35
            if sty_sim > 0.70:
                corroborating_factors.append(f"Yüksek dilsel stil ve sözcük çeşitliliği benzerliği (%{int(sty_sim*100)})")
            elif sty_sim < 0.40:
                conflicting_factors.append(f"Belirgin biçimde farklı cümle yapısı ve sözcük dağarcığı (%{int(sty_sim*100)})")

        # 2. Zamanlama / Aktivite Ritmi (ağırlık: 0.30)
        timing_a = profile_a.get("timing", {})
        timing_b = profile_b.get("timing", {})
        peaks_a = set(timing_a.get("peak_hours_utc", [])) if timing_a and timing_a.get("status") != "INSUFFICIENT_SIGNAL" else set()
        peaks_b = set(timing_b.get("peak_hours_utc", [])) if timing_b and timing_b.get("status") != "INSUFFICIENT_SIGNAL" else set()
        if peaks_a and peaks_b:
            overlap_peaks = len(peaks_a.intersection(peaks_b)) / max(1, len(peaks_a.union(peaks_b)))
            dimension_scores["timing_overlap"] = round(overlap_peaks, 2)
            active_weights["timing_overlap"] = 0.30
            if overlap_peaks >= 0.5:
                corroborating_factors.append("Örtüşen aktif saat pencereleri (UTC)")
            else:
                conflicting_factors.append("Farklı aktivite saatleri ve ritim pencereleri")

        # 3. Altyapı ve Teknik Tercihler (ağırlık: 0.35)
        infra_a = profile_a.get("infrastructure", {})
        infra_b = profile_b.get("infrastructure", {})
        arch_a = infra_a.get("email_provider_archetype") if infra_a else None
        arch_b = infra_b.get("email_provider_archetype") if infra_b else None
        unknown_markers = {None, "", "Yetersiz Veri / Gözlemlenmedi"}
        if arch_a not in unknown_markers and arch_b not in unknown_markers:
            infra_match = 1.0 if arch_a == arch_b else 0.3
            dimension_scores["infrastructure_similarity"] = infra_match
            active_weights["infrastructure_similarity"] = 0.35
            if infra_match == 1.0:
                corroborating_factors.append(f"Benzer e-posta ve altyapı sertleştirme modeli: '{arch_a}'")

        # 4. Ağırlıkları gözlemlenen boyutlara göre normalize et
        total_weight = sum(active_weights.values())
        if total_weight <= 0:
            overall_similarity = 0.0
            assessment = "INSUFFICIENT_SIGNAL: Karşılaştırmak için ortak gözlemlenen boyut bulunamadı."
        else:
            overall_similarity = sum(
                dimension_scores[k] * (w / total_weight) for k, w in active_weights.items()
            )
            overall_similarity = round(overall_similarity, 3)
            if overall_similarity >= 0.80:
                assessment = "Yüksek Örüntü Benzerliği (Benzer alışkanlıklara ve yazım stiline sahip bağımsız profiller veya aynı operatör hipotezi)."
            elif overall_similarity >= 0.50:
                assessment = "Orta Düzey Kısmi Örtüşme (Belirli alanlarda benzerlik, ancak ayrışan karakteristikler mevcut)."
            else:
                assessment = "Düşük Benzerlik (Farklı dilsel ve davranışsal profillere işaret ediyor)."

        return {
            "status": "INSUFFICIENT_SIGNAL" if total_weight <= 0 else "OK",
            "overall_similarity_score": overall_similarity,
            "overall_similarity_percentage": f"%{int(overall_similarity * 100)}",
            "dimension_scores": dimension_scores,
            "corroborating_factors": corroborating_factors,
            "conflicting_factors": conflicting_factors,
            "epistemic_assessment": assessment,
            "identity_claim_disclaimer": (
                "ÖNEMLİ: Benzerlik skoru (%{}), aynı kişi olduğunu KANITLAMAZ. "
                "Benzer demografik, profesyonel veya teknik geçmişe sahip farklı bireyler de "
                "yüksek benzerlik gösterebilir."
            ).format(int(overall_similarity * 100)),
        }

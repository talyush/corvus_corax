"""Corvus Corax v1.5 — BLUF ("Bottom Line Up Front") Briefing Formatter.

Standart 5 bölümlü "The Machine" sentez formatı:
  1. KARAR / ÖZET (BLUF)
  2. DOĞRULANAN BULGULAR & İNSAN İZİ (salience > 0.6; INSUFFICIENT_SIGNAL gizlenir)
  3. ZAMANSAL DEĞİŞİM (MUNINN DRIFT)
  4. AKIL YÜRÜTME VE BELİRSİZLİKLER (HUGINN & GAPS)
  5. ÖNERİLEN SONRAKİ HAMLE (PROACTIVE PIVOT — E/H onaylı)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _compute_salience(obs: Dict[str, Any]) -> float:
    """Bir gözlem kaydının brifing öncelik (salience) skorunu hesaplar [0.0 - 1.0]."""
    tool = str(obs.get("tool", "")).lower()
    if obs.get("status") != "success":
        return 0.2
    new_cnt = len(obs.get("new_entities") or [])
    if new_cnt == 0:
        return 0.3
    base = {
        "github": 0.90,
        "social": 0.80,
        "dns": 0.85,
        "whois": 0.78,
        "cert": 0.82,
        "breach": 0.92,
        "asn": 0.75,
        "geoip": 0.70,
        "academic": 0.55,   # İsim çakışması riski — düşük salience (teyitsizse öne çıkmasın)
        "org": 0.45,
    }.get(tool, 0.65)
    # Tek bir 'echo' varlık varsa salience düşür
    if new_cnt == 1 and str(obs.get("new_entities")[0]).lower().endswith(f":{str(obs.get('target', '')).lower()}"):
        return 0.35
    return base


def _suggest_proactive_pivot(report: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """Rapor bulgularından tek tuşla onaylanabilir proaktif sonraki hamle üretir."""
    target = str(report.get("target") or "")
    target_type = str(report.get("target_type") or "person")
    ev = report.get("evidence") or {}
    entities = ev.get("entities_found") or []
    executed = set(report.get("executed") or [])

    # 1. Bulunan e-posta varsa breach kontrolü öner
    emails = [e.partition(":")[2] for e in entities if isinstance(e, str) and e.startswith("email:")]
    _placeholders = ("example.com", "example.org", "example.net", "test.com", "domain.com", "localhost", "foo.com", "bar.com")
    real_emails = [e for e in emails if not any(e.lower().endswith("@" + p) for p in _placeholders)]
    if real_emails and "breach" not in executed:
        em = real_emails[0]
        return {
            "prompt": f"Tespit edilen '{em}' e-postasını sızıntı meta-verileriyle çapraz sorgulayayım mı? [E/h]",
            "command": f"breach {em}",
            "tool": "breach",
            "target": em,
        }

    # 2. Domain bulundysa DNS/WHOIS/Cert öner
    domains = [e.partition(":")[2] for e in entities if isinstance(e, str) and e.startswith("domain:")]
    if domains and "dns" not in executed:
        dom = domains[0]
        return {
            "prompt": f"Bağlantılı '{dom}' alan adını DNS/WHOIS/TLS açısından derinleştireyim mi? [E/h]",
            "command": f"agent {dom} --auto",
            "tool": "dns",
            "target": dom,
        }

    # 3. Kişi/username için nexus çıkarımı öner
    if target_type in ("person", "username") and "nexus" not in executed:
        return {
            "prompt": f"'{target}' için Nexus korelasyon ve olasılıksal köprü analizini çalıştırayım mı? [E/h]",
            "command": f"nexus infer {target}",
            "tool": "nexus",
            "target": target,
        }

    return None


def build_bluf_briefing(
    report: Dict[str, Any],
    intent_plan: Optional[Dict[str, Any]] = None,
    human_profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Yapılandırılmış BLUF sözlüğü + okunaklı metin brifingi üretir."""
    target = str(report.get("target") or "?")
    target_type = str(report.get("target_type") or "unknown")
    hyps = report.get("hypotheses") or []
    summary = report.get("summary") or {}
    perc = report.get("perception") or {}
    ev = report.get("evidence") or {}
    mem = report.get("memory_summary") or {}
    gaps = list(report.get("gaps") or [])
    trace = report.get("reasoning_trace") or {}
    observations = report.get("observations") or []

    max_conf = max((float(h.get("posterior", h.get("confidence", 0.0))) for h in hyps), default=float(trace.get("final_confidence", 0.0)))
    conf_pct = int(round(max_conf * 100))
    ok_sources = int(summary.get("success", 0))
    corrob_cnt = int(ev.get("corroboration_count", 0))
    changes = list(mem.get("changes") or [])

    # 1. BLUF
    drift_clause = (
        f"Önceki gözleme göre {len(changes)} zamansal değişim tespit edildi."
        if changes else
        ("İlk gözlem olarak temel profil oluşturuldu." if mem.get("observation_count", 1) <= 1 else "Önceki gözleme göre yapısal sapma görülmedi.")
    )
    bluf_text = (
        f"%{conf_pct} olasılıkla '{target}' ({target_type}) üzerinde {ok_sources} kaynaktan "
        f"doğrulanabilir izler elde edildi ({corrob_cnt} çapraz teyit, {perc.get('written', 0)} kabul / {perc.get('rejected', 0)} red). "
        f"{drift_clause}"
    )

    # 2. High-salience findings (> 0.6)
    findings: List[Dict[str, Any]] = []
    for obs in observations:
        sal = _compute_salience(obs)
        if sal > 0.60:
            real_notes = [n for n in (obs.get("notes") or []) if not str(n).startswith("[DOC_EXAMPLE]")]
            findings.append({
                "tool": obs.get("tool"),
                "salience": sal,
                "summary": obs.get("summary"),
                "notes": real_notes[:2],
            })
    findings.sort(key=lambda x: x["salience"], reverse=True)

    # Human Signal section (strict INSUFFICIENT_SIGNAL rule)
    human_section: Optional[Dict[str, Any]] = None
    hp = human_profile if human_profile is not None else report.get("human_profile")
    if isinstance(hp, dict):
        if hp.get("status") == "OK":
            timing = hp.get("timing") or {}
            sty = hp.get("stylometry") or {}
            persona = hp.get("persona") or {}
            human_section = {
                "sources": hp.get("sources") or [],
                "languages": (hp.get("languages") or [])[:6],
                "dominant_topics": (hp.get("dominant_topics") or [])[:4],
                "timezone": timing.get("probable_timezone_estimate") if timing.get("status") != "INSUFFICIENT_SIGNAL" else None,
                "peak_hours_utc": timing.get("peak_hours_utc") if timing.get("status") != "INSUFFICIENT_SIGNAL" else None,
                "ttr": (sty.get("vocabulary_diversity") or {}).get("ttr") if sty.get("status") != "INSUFFICIENT_SIGNAL" else None,
                "technical_depth": persona.get("technical_depth") if persona.get("status") != "INSUFFICIENT_SIGNAL" else None,
                "signal_counts": hp.get("signal_counts") or {},
            }
        elif hp.get("status") == "INSUFFICIENT_SIGNAL" and hp.get("reason"):
            gaps.append(f"human: {hp['reason']}")

    # 3. Pivot suggestion
    pivot = _suggest_proactive_pivot(report)

    return {
        "target": target,
        "target_type": target_type,
        "confidence_pct": conf_pct,
        "bluf": bluf_text,
        "anchors": (intent_plan or {}).get("anchors", []),
        "objective": (intent_plan or {}).get("objective", "profile_target"),
        "findings": findings,
        "human_trace": human_section,
        "muninn_drift": {
            "recorded": bool(mem.get("recorded")),
            "observation_count": mem.get("observation_count", 0),
            "changes": changes,
        },
        "hypotheses": hyps,
        "gaps": gaps,
        "huginn_decision": trace.get("final_decision", ""),
        "huginn_next_step": (trace.get("steps") or [{}])[-1].get("metadata", {}).get("next_action") if trace.get("steps") else "",
        "proactive_pivot": pivot,
    }


def format_bluf_text(brief: Dict[str, Any]) -> str:
    """BLUF sözlüğünü temiz, okunabilir 5 bölümlü terminal metnine çevirir."""
    W = 68
    sep = "=" * W
    lines = [
        sep,
        f"  THE MACHINE // BLUF BRIEFING — '{brief['target']}' ({brief['target_type']})",
        sep,
    ]
    anchors = brief.get("anchors") or []
    if anchors:
        a_str = ", ".join(f"{a['type']}:{a['value']}" for a in anchors)
        lines.append(f"  Anchors : {a_str} | Objective: {brief.get('objective')}")
        lines.append("")

    # 1. BLUF
    lines.append("  [1] KARAR / ÖZET (BLUF)")
    lines.append(f"      {brief['bluf']}")
    lines.append("")

    # 2. Doğrulanan Bulgular & İnsan İzi
    lines.append("  [2] DOĞRULANAN BULGULAR & İNSAN İZİ (Salience > 0.60)")
    findings = brief.get("findings") or []
    if findings:
        for f in findings:
            lines.append(f"      + [{f['tool']} | sal={f['salience']:.2f}] {f['summary']}")
            for n in f.get("notes") or []:
                lines.append(f"          · {n}")
    else:
        lines.append("      (Yüksek salience eşiğinin üstünde bulgu yok)")

    ht = brief.get("human_trace")
    if ht:
        lines.append("      -- Gerçek İnsan İzi (Signal Bridge) --")
        if ht.get("timezone"):
            lines.append(f"      · Çalışma Ritmi : {ht['timezone']} | Yoğun UTC: {ht.get('peak_hours_utc')}")
        if ht.get("ttr") is not None:
            lines.append(f"      · Stilometri    : TTR={ht['ttr']} | Teknik Seviye: {ht.get('technical_depth') or '-'}")
        if ht.get("languages"):
            lines.append(f"      · Diller        : {', '.join(ht['languages'])}")
        if ht.get("dominant_topics"):
            lines.append(f"      · Konular       : {', '.join(ht['dominant_topics'])}")
    lines.append("")

    # 3. Muninn Drift
    md = brief.get("muninn_drift") or {}
    lines.append("  [3] ZAMANSAL DEĞİŞİM (MUNINN DRIFT)")
    if md.get("changes"):
        lines.append(f"      Gözlem #{md.get('observation_count', 1)} | {len(md['changes'])} değişim:")
        for ch in md["changes"][:5]:
            lines.append(f"      Δ {ch.get('attribute')}: '{ch.get('old_value')}' -> '{ch.get('new_value')}'")
    elif md.get("recorded"):
        lines.append(f"      Gözlem #{md.get('observation_count', 1)} — Önceki kayda göre değişim yok (baseline güncel).")
    else:
        lines.append("      (Kalıcı hafıza kaydı bu koşumda yapılmadı)")
    lines.append("")

    # 4. Huginn & Gaps
    lines.append("  [4] AKIL YÜRÜTME VE BELİRSİZLİKLER (HUGINN & GAPS)")
    for h in brief.get("hypotheses") or []:
        post = float(h.get("posterior", h.get("confidence", 0.0)))
        lines.append(f"      ? {h.get('id')} [{h.get('status')}] P={post:.2f} — {h.get('claim') or h.get('statement')}")
        if h.get("trail"):
            lines.append(f"          {h.get('trail')}")
    if brief.get("gaps"):
        lines.append("      -- Eksikler & Etik Uyarılar --")
        for g in brief["gaps"]:
            lines.append(f"      ! {g}")
    lines.append("")

    # 5. Proactive Pivot
    lines.append("  [5] ÖNERİLEN SONRAKİ HAMLE (PROACTIVE PIVOT)")
    pv = brief.get("proactive_pivot")
    if pv:
        lines.append(f"      > {pv['prompt']}")
        lines.append(f"        (Komut: {pv['command']})")
    elif brief.get("huginn_next_step"):
        lines.append(f"      > {brief['huginn_next_step']}")
    else:
        lines.append("      > Yeni pivot önerisi yok.")
    lines.append(sep)
    return "\n".join(lines)

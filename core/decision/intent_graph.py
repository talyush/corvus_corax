"""Corvus Corax v1.5 — Intent-to-Plan Graph (Intent-to-DAG Router).

Doğal dil cümlesini tek bir string hedefe indirgemek yerine yapılandırılmış
bir yürütme planına (DAG) çözer:
  - entities  : [{"type": "person"|"organization"|"username"|"domain"|"ip"|"email", "value": ...}]
  - anchors   : [{"type": "location"|"platform", "value": ...}]  (isim gürültüsünü keser)
  - objective : "link_discovery" | "profile_target" | "explain_why" | "compare_drift" | "deepen_evidence"
  - nodes     : [PlanNode(id, engine, target, depends_on, params)]

Tasarım kuralı: Deterministik ayrıştırma önce gelir; isteğe bağlı LLM önerisi
yalnızca belirsiz durumlarda şema doğrulamasından geçerse kabul edilir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


_TR_LOC_RE = re.compile(
    r"\b([A-ZÇĞİÖŞÜa-zçğıöşü]{3,})'(?:d[ae]|t[ae])(?:ki)?\b"
)
_EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
_IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_DOMAIN_RE = re.compile(r"\b(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}\b")
_ORG_SUFFIX_RE = re.compile(
    r"(?:^|\b(?:ile|ve|with|and)\s+|\s+)"
    r"((?:(?!(?:ile|ve|with|and)\b)[A-ZÇĞİÖŞÜa-zçğıöşü0-9&\-\.]+(?:\s+(?!(?:ile|ve|with|and)\b)[A-ZÇĞİÖŞÜa-zçğıöşü0-9&\-\.]+)?))"
    r"\s+(?:şirketi(?:nin|ni|ne|nde)?|sirketi(?:nin|ni|ne|nde)?|firması(?:nın|nı|na)?|"
    r"firmasi(?:nin|ni|na)?|holding(?:i|in)?|corp|inc|ltd|a\.ş\.|aş|company|org)\b",
    re.IGNORECASE,
)

_KNOWN_PLATFORMS = {
    "github": "github",
    "twitter": "twitter",
    "x": "twitter",
    "reddit": "reddit",
    "instagram": "instagram",
    "telegram": "telegram",
    "linkedin": "linkedin",
    "openalex": "openalex",
}

_STOP_VERBS = {
    "araştır", "arastir", "incele", "tara", "bul", "analiz", "et", "çöz", "coz",
    "bak", "getir", "profille", "profili", "göster", "goster", "bağını", "bagini",
    "bağı", "bagi", "ilişkisi", "iliskisi", "ilişkisini", "iliskisini", "ile", "ve",
    "hakkında", "hakkinda", "için", "icin", "kimdir", "nedir", "nasıl", "nasil",
    "biliyorsun", "biliyor", "musun", "misin", "mısın", "anlat", "söyle", "soyle",
    "neden", "değişti", "degisti", "önceki", "onceki", "öncekine", "oncekine",
    "göre", "gore", "ne", "böyle", "boyle", "düşündün", "dusundun", "hatırlıyorsun",
    "hatirliyor", "olarak", "bir", "bu", "şu", "o", "mi", "mı", "mu", "mü",
    "investigate", "analyze", "scan", "profile", "check", "link", "between", "and",
    "about", "why", "what", "changed", "compare", "with", "from", "the", "of", "in",
    "on", "who", "is", "are", "for",
}


@dataclass
class EntityRef:
    type: str
    value: str

    def to_dict(self) -> Dict[str, str]:
        return {"type": self.type, "value": self.value}


@dataclass
class Anchor:
    type: str   # "location" | "platform"
    value: str

    def to_dict(self) -> Dict[str, str]:
        return {"type": self.type, "value": self.value}


@dataclass
class PlanNode:
    id: str
    engine: str                     # "investigation" | "org_cross" | "muninn" | "signal_bridge" | "nexus" | "huginn" | "bluf"
    target: str
    depends_on: List[str] = field(default_factory=list)
    params: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "engine": self.engine,
            "target": self.target,
            "depends_on": list(self.depends_on),
            "params": dict(self.params),
        }


@dataclass
class IntentPlan:
    raw_query: str
    objective: str
    entities: List[EntityRef] = field(default_factory=list)
    anchors: List[Anchor] = field(default_factory=list)
    nodes: List[PlanNode] = field(default_factory=list)

    @property
    def primary_target(self) -> str:
        return self.entities[0].value if self.entities else self.raw_query.strip()

    @property
    def primary_type(self) -> str:
        return self.entities[0].type if self.entities else "person"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "raw_query": self.raw_query,
            "objective": self.objective,
            "primary_target": self.primary_target,
            "primary_type": self.primary_type,
            "entities": [e.to_dict() for e in self.entities],
            "anchors": [a.to_dict() for a in self.anchors],
            "nodes": [n.to_dict() for n in self.nodes],
        }


class IntentGraphRouter:
    """Doğal dil sorgusunu yapılandırılmış IntentPlan DAG'ına dönüştürür."""

    def route(self, query: str) -> IntentPlan:
        text = (query or "").strip()
        lower = text.lower()
        entities: List[EntityRef] = []
        anchors: List[Anchor] = []
        consumed_spans: List[str] = []

        # 1. Kesin formatlı varlıklar (email, IP, domain)
        for m in _EMAIL_RE.finditer(text):
            val = m.group(0)
            self._add_entity(entities, "email", val)
            consumed_spans.append(val)

        for m in _IP_RE.finditer(text):
            val = m.group(0)
            self._add_entity(entities, "ip", val)
            consumed_spans.append(val)

        for m in _DOMAIN_RE.finditer(text):
            val = m.group(0)
            if any(val in s for s in consumed_spans):
                continue
            self._add_entity(entities, "domain", val)
            consumed_spans.append(val)

        # 2. Çapalar (Konum & Platform)
        for m in _TR_LOC_RE.finditer(text):
            loc = m.group(1)
            if loc.lower() not in _STOP_VERBS and loc.lower() not in _KNOWN_PLATFORMS:
                self._add_anchor(anchors, "location", loc)
                consumed_spans.append(m.group(0))

        for token in re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9_-]+", lower):
            if token in _KNOWN_PLATFORMS and len(token) >= 4:
                self._add_anchor(anchors, "platform", _KNOWN_PLATFORMS[token])

        # 3. Şirket / Organizasyon varlıkları
        for m in _ORG_SUFFIX_RE.finditer(text):
            raw_org = m.group(1).strip()
            # Başta "ile / ve" gibi bağlaçları temizle
            org_words = [w for w in raw_org.split() if w.lower() not in _STOP_VERBS]
            if org_words:
                org_name = " ".join(org_words)
                self._add_entity(entities, "organization", org_name)
                consumed_spans.append(m.group(0))

        # 4. Kişi / Handle adayları (kalan metinden)
        residual = text
        for span in consumed_spans:
            residual = residual.replace(span, " ")
        # Platform adlarını ve noktalama işaretlerini ayır
        residual_clean = re.sub(r"[,;:!?\"'()\[\]{}]", " ", residual)
        words = [w for w in residual_clean.split() if w.strip()]
        # "ile" / "ve" / "with" üzerinden bölerek çoklu aday yakala
        chunks: List[List[str]] = [[]]
        for w in words:
            wl = w.lower()
            if wl in ("ile", "ve", "with", "and"):
                chunks.append([])
                continue
            if wl in _STOP_VERBS or wl in _KNOWN_PLATFORMS:
                continue
            # Türkçe belirtme/ilgi ekini sadece tekil/uzun kelimede soy
            chunks[-1].append(w.rstrip(".'\""))

        for ch in chunks:
            # Sadece anlamlı isim/handle parçaları
            ch = [w for w in ch if len(w) >= 2 and w.lower() not in _STOP_VERBS]
            if not ch:
                continue
            candidate = " ".join(ch[:3])
            if len(ch) == 1 and re.match(r"^[a-zA-Z0-9_.-]{3,32}$", ch[0]) and ch[0].islower():
                self._add_entity(entities, "username", ch[0])
            else:
                self._add_entity(entities, "person", candidate)

        # Fallback: hiç varlık çıkmadıysa tüm temiz metni al
        if not entities and text:
            if " " not in text and re.match(r"^[a-zA-Z0-9_.-]{2,40}$", text):
                entities.append(EntityRef("username", text))
            else:
                entities.append(EntityRef("person", text))

        # 5. Amaç (Objective) tespiti
        objective = self._detect_objective(lower, entities)

        # 6. DAG Düğümleri
        nodes = self._build_dag(objective, entities, anchors)
        return IntentPlan(
            raw_query=text,
            objective=objective,
            entities=entities,
            anchors=anchors,
            nodes=nodes,
        )

    def _detect_objective(self, lower: str, entities: List[EntityRef]) -> str:
        if any(k in lower for k in ("ne değişti", "ne degisti", "değişim", "degisim", "drift", "öncekine göre", "oncekine gore", "what changed")):
            return "compare_drift"
        if any(k in lower for k in ("neden böyle", "neden boyle", "neden", "gerekçe", "gerekce", "kanıt zinciri", "why")):
            return "explain_why"
        if (any(k in lower for k in ("bağını", "bagini", "bağı", "bagi", "ilişki", "iliski", "arasındaki", "link", "connection"))
                or len(entities) >= 2):
            return "link_discovery"
        if any(k in lower for k in ("derinleştir", "derinlestir", "sızıntı", "sizinti", "breach", "deepen")):
            return "deepen_evidence"
        return "profile_target"

    def _build_dag(self, objective: str, entities: List[EntityRef], anchors: List[Anchor]) -> List[PlanNode]:
        nodes: List[PlanNode] = []
        anchor_dicts = [a.to_dict() for a in anchors]
        primary = entities[0]

        if objective == "explain_why":
            nodes.append(PlanNode("muninn_1", "muninn", primary.value, [], {"action": "recall"}))
            nodes.append(PlanNode("huginn_1", "huginn", primary.value, ["muninn_1"], {"action": "why"}))
            nodes.append(PlanNode("bluf_1", "bluf", primary.value, ["huginn_1"], {"objective": objective}))
            return nodes

        if objective == "compare_drift":
            nodes.append(PlanNode("muninn_1", "muninn", primary.value, [], {"action": "recall"}))
            nodes.append(PlanNode("corvus_1", "huginn", primary.value, ["muninn_1"], {"action": "why_changed"}))
            nodes.append(PlanNode("bluf_1", "bluf", primary.value, ["corvus_1"], {"objective": objective}))
            return nodes

        if objective == "link_discovery" and len(entities) >= 2:
            inv_ids = []
            for idx, ent in enumerate(entities[:3], 1):
                nid = f"inv_{idx}"
                nodes.append(PlanNode(nid, "investigation", ent.value, [], {
                    "target_type": ent.type,
                    "anchors": anchor_dicts,
                }))
                inv_ids.append(nid)
            nodes.append(PlanNode("muninn_1", "muninn", primary.value, list(inv_ids), {"action": "recall"}))
            nodes.append(PlanNode("signal_1", "signal_bridge", primary.value, list(inv_ids), {"anchors": anchor_dicts}))
            nodes.append(PlanNode("nexus_1", "nexus", f"{entities[0].value}<->{entities[1].value}", inv_ids + ["muninn_1"], {"action": "bridge"}))
            nodes.append(PlanNode("bluf_1", "bluf", primary.value, ["nexus_1", "signal_1"], {"objective": objective, "anchors": anchor_dicts}))
            return nodes

        # Varsayılan: profile_target / deepen_evidence
        nodes.append(PlanNode("inv_1", "investigation", primary.value, [], {
            "target_type": primary.type,
            "anchors": anchor_dicts,
        }))
        nodes.append(PlanNode("signal_1", "signal_bridge", primary.value, ["inv_1"], {"anchors": anchor_dicts}))
        nodes.append(PlanNode("muninn_1", "muninn", primary.value, ["inv_1"], {"action": "recall"}))
        nodes.append(PlanNode("huginn_1", "huginn", primary.value, ["inv_1", "muninn_1", "signal_1"], {"action": "trace"}))
        nodes.append(PlanNode("bluf_1", "bluf", primary.value, ["huginn_1"], {"objective": objective, "anchors": anchor_dicts}))
        return nodes

    @staticmethod
    def _add_entity(entities: List[EntityRef], etype: str, value: str) -> None:
        clean = value.strip()
        if not clean:
            return
        if not any(e.type == etype and e.value.lower() == clean.lower() for e in entities):
            entities.append(EntityRef(etype, clean))

    @staticmethod
    def _add_anchor(anchors: List[Anchor], atype: str, value: str) -> None:
        clean = value.strip()
        if not clean:
            return
        if not any(a.type == atype and a.value.lower() == clean.lower() for a in anchors):
            anchors.append(Anchor(atype, clean))


_CONVERSATIONAL_PREFIXES = (
    "selam", "merhaba", "naber", "nasilsin", "nasılsın", "günaydın", "gunaydin",
    "iyi akşamlar", "teşekkür", "tesekkur", "sağol", "sagol", "hello", "hi ",
    "hey ", "kimsin", "sen kimsin", "who are you", "what are you", "yardım",
    "yardim", "cevapların", "cevaplarin", "ben kimim", "who am i",
)
_INVESTIGATE_TRIGGERS = (
    "araştır", "arastir", "incele", "tara", "analiz", "bağını", "bagini",
    "ilişkisini", "iliskisini", "hakkında", "hakkinda", "ne biliyorsun",
    "ne değişti", "ne degisti", "drift", "öncekine göre", "oncekine gore",
    "kimdir", "profille", "profili", "investigate", "analyze", "profile",
    "what changed", "link between", "connection between",
)


def should_route_to_machine(raw_input: str) -> bool:
    """True ise sıfır-komut girdisi doğrudan 'The Machine' (BLUF) motoruna gider;
    False ise sohbet/felsefe motoruna (chat) düşer."""
    text = (raw_input or "").strip()
    if not text:
        return False
    lower = text.lower().rstrip("?!.")

    if lower in ("hi", "hey", "ok", "tamam", "evet", "hayır", "hayir", "y", "n", "e", "h"):
        return False
    if any(lower.startswith(p) for p in _CONVERSATIONAL_PREFIXES):
        return False
    if any(k in lower for k in _INVESTIGATE_TRIGGERS):
        return True
    # Çıplak domain / IP / email / @handle / tek kelimelik lowercase kullanıcı adı
    if _EMAIL_RE.fullmatch(text) or _IP_RE.fullmatch(text) or _DOMAIN_RE.fullmatch(text):
        return True
    if " " not in text and text.startswith("@") and len(text) >= 3:
        return True
    if " " not in text and text == text.lower() and re.match(r"^[a-z0-9][a-z0-9_.-]{2,31}$", text):
        return True
    return False

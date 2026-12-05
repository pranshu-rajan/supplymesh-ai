"""Grounded Hybrid RAG Copilot combining tenant SQL, TF-IDF docs, and Groq synthesis."""

from __future__ import annotations

import os
import threading
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.auth import Organization
from app.models.catalog import Product, Supplier, SupplierPerformance, Warehouse
from app.models.intelligence import ModelVersion, Recommendation, RiskAlert, ShipmentPrediction
from app.models.operations import Inventory, Order, OrderItem, Shipment
from app.services.external_intel_service import fetch_weather_risk, search_disruptions_smart

_DOCS_DIR = Path(__file__).resolve().parents[3] / "docs"
_RATE_LOCK = threading.Lock()
_USER_TIMESTAMPS: dict[str, list[float]] = {}
_MAX_ASK_PER_MINUTE = 15


def check_copilot_rate_limit(user_id: uuid.UUID) -> bool:
    """Allow up to 15 Copilot requests per user per sliding 60-second window."""
    key = str(user_id)
    now = time.monotonic()
    with _RATE_LOCK:
        recent = [t for t in _USER_TIMESTAMPS.get(key, []) if now - t < 60.0]
        if len(recent) >= _MAX_ASK_PER_MINUTE:
            _USER_TIMESTAMPS[key] = recent
            return False
        recent.append(now)
        _USER_TIMESTAMPS[key] = recent
        return True


def _chunk_markdown(path: Path) -> list[dict[str, str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    sections = text.split("\n## ")
    chunks: list[dict[str, str]] = []
    for idx, sec in enumerate(sections):
        clean = sec.strip()
        if not clean:
            continue
        title = clean.splitlines()[0].lstrip("# ").strip()
        body = clean[:900]
        chunks.append(
            {
                "doc": path.name,
                "title": title if idx > 0 else f"{path.stem} overview",
                "content": body,
            }
        )
    return chunks


@lru_cache(maxsize=1)
def _load_docs_index() -> tuple[list[dict[str, str]], TfidfVectorizer | None, Any]:
    if not _DOCS_DIR.exists():
        return [], None, None
    chunks: list[dict[str, str]] = []
    for fname in ["algorithms.md", "ml-methodology.md", "model-card.md", "user-guide.md"]:
        fpath = _DOCS_DIR / fname
        if fpath.exists():
            chunks.extend(_chunk_markdown(fpath))
    if not chunks:
        return [], None, None
    vectorizer = TfidfVectorizer(stop_words="english", max_features=3000)
    matrix = vectorizer.fit_transform([f"{c['title']}\n{c['content']}" for c in chunks])
    return chunks, vectorizer, matrix


def retrieve_doc_chunks(question: str, top_k: int = 3) -> list[dict[str, str]]:
    """Retrieve relevant local documentation chunks via lightweight TF-IDF (<5 MB RAM)."""
    chunks, vectorizer, matrix = _load_docs_index()
    if not chunks or vectorizer is None or matrix is None:
        return []
    q_vec = vectorizer.transform([question])
    scores = cosine_similarity(q_vec, matrix).flatten()
    ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
    return [chunks[idx] for idx, score in ranked[:top_k] if score > 0.05]


def _gather_tenant_snapshot(db: Session, org: Organization) -> dict[str, Any]:
    org_id = org.id
    low_stock_rows = db.execute(
        select(
            Product.sku,
            Product.name,
            Product.reorder_level,
            Warehouse.warehouse_code,
            Inventory.quantity_on_hand,
            Inventory.quantity_reserved,
        )
        .join(Product, Product.id == Inventory.product_id)
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .where(
            Inventory.organization_id == org_id,
            (Inventory.quantity_on_hand - Inventory.quantity_reserved) <= Product.reorder_level,
        )
        .order_by((Inventory.quantity_on_hand - Inventory.quantity_reserved).asc())
        .limit(6)
    ).all()

    open_alerts = (
        db.execute(
            select(RiskAlert)
            .where(RiskAlert.organization_id == org_id, RiskAlert.status == "open")
            .order_by(RiskAlert.created_at.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )

    pending_recs = (
        db.execute(
            select(Recommendation)
            .where(Recommendation.organization_id == org_id, Recommendation.status == "pending")
            .order_by(Recommendation.created_at.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )

    risky_shipments = db.execute(
        select(
            Shipment.tracking_number,
            Shipment.status,
            Shipment.shipping_mode,
            ShipmentPrediction.delay_probability,
            ShipmentPrediction.risk_level,
        )
        .join(Shipment, Shipment.id == ShipmentPrediction.shipment_id)
        .where(ShipmentPrediction.organization_id == org_id)
        .order_by(ShipmentPrediction.delay_probability.desc())
        .limit(5)
    ).all()

    supplier_rows = db.execute(
        select(
            Supplier.name,
            Supplier.region,
            Supplier.expected_lead_time_days,
            SupplierPerformance.reliability_score,
        )
        .outerjoin(SupplierPerformance, SupplierPerformance.supplier_id == Supplier.id)
        .where(Supplier.organization_id == org_id)
        .order_by(SupplierPerformance.reliability_score.asc().nulls_last())
        .limit(5)
    ).all()

    warehouses = (
        db.execute(
            select(Warehouse)
            .where(Warehouse.organization_id == org_id, Warehouse.operating_status == "active")
            .order_by(Warehouse.warehouse_code.asc())
            .limit(5)
        )
        .scalars()
        .all()
    )

    order_count = int(
        db.execute(
            select(func.count(Order.id)).where(
                Order.organization_id == org_id, Order.status != "cancelled"
            )
        ).scalar_one()
    )
    revenue = float(
        db.execute(
            select(func.coalesce(func.sum(OrderItem.line_total), 0))
            .join(Order, Order.id == OrderItem.order_id)
            .where(Order.organization_id == org_id, Order.status != "cancelled")
        ).scalar_one()
    )

    active_models = (
        db.execute(select(ModelVersion).where(ModelVersion.is_active.is_(True)).limit(4))
        .scalars()
        .all()
    )

    return {
        "organization": {
            "name": org.name,
            "slug": org.slug,
            "base_currency": org.base_currency,
            "is_demo": org.is_demo,
            "active_orders": order_count,
            "revenue": round(revenue, 2),
        },
        "low_stock": [
            {
                "sku": r.sku,
                "name": r.name,
                "warehouse": r.warehouse_code,
                "available": int(r.quantity_on_hand) - int(r.quantity_reserved),
                "reorder_level": int(r.reorder_level),
            }
            for r in low_stock_rows
        ],
        "open_alerts": [
            {"severity": a.severity, "title": a.title, "recommendation": a.recommendation}
            for a in open_alerts
        ],
        "pending_recommendations": [
            {"priority": r.priority, "explanation": r.explanation[:180]} for r in pending_recs
        ],
        "top_delay_risk_shipments": [
            {
                "tracking_number": s.tracking_number,
                "status": s.status,
                "mode": s.shipping_mode,
                "delay_prob": round(float(s.delay_probability), 3),
                "risk": s.risk_level,
            }
            for s in risky_shipments
        ],
        "suppliers": [
            {
                "name": s.name,
                "region": s.region,
                "lead_time_days": int(s.expected_lead_time_days),
                "reliability": float(s.reliability_score)
                if s.reliability_score is not None
                else None,
            }
            for s in supplier_rows
        ],
        "warehouses": [
            {
                "code": w.warehouse_code,
                "name": w.name,
                "city": w.city,
                "lat": float(w.latitude),
                "lon": float(w.longitude),
            }
            for w in warehouses
        ],
        "ml_models": [
            {
                "name": m.model_name,
                "type": m.model_type,
                "test_metrics": (m.metrics_json or {}).get("test_metrics", {}),
            }
            for m in active_models
        ],
    }


def _format_compact_prompt_context(
    snapshot: dict[str, Any],
    doc_chunks: list[dict[str, str]],
    weather_notes: list[dict[str, Any]],
    web_articles: list[dict[str, Any]],
) -> str:
    org = snapshot["organization"]
    lines = [
        (
            f"[LIVE ORG DB] {org['name']} (currency={org['base_currency']}, "
            f"orders={org['active_orders']}, revenue={org['revenue']})"
        ),
        f"[LOW STOCK] {snapshot['low_stock'] or 'None currently below reorder threshold'}",
        f"[OPEN ALERTS] {snapshot['open_alerts'] or 'None'}",
        f"[PENDING RECOMMENDATIONS] {snapshot['pending_recommendations'] or 'None'}",
        f"[AT-RISK SHIPMENTS] {snapshot['top_delay_risk_shipments'] or 'None'}",
        f"[SUPPLIERS] {snapshot['suppliers'] or 'None'}",
        f"[ML MODELS] {snapshot['ml_models'] or 'None'}",
    ]
    if weather_notes:
        lines.append(f"[OPEN-METEO WEATHER] {weather_notes}")
    if web_articles:
        lines.append(f"[EXTERNAL WEB INTEL] {web_articles}")
    if doc_chunks:
        lines.append("[SYSTEM DOCS]")
        for c in doc_chunks:
            lines.append(f"- ({c['doc']} :: {c['title']}): {c['content'][:420]}")
    return "\n".join(lines)[:9500]


def _clean_doc_excerpt(raw: str, max_chars: int = 340) -> str:
    """Extract clean, complete lines from a markdown chunk without mid-word truncation."""
    lines: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        cleaned = stripped.lstrip("-* ").replace("**", "").replace("`", "")
        if cleaned:
            lines.append(cleaned)
        if sum(len(x) for x in lines) >= max_chars:
            break
    joined = " ".join(lines)
    if len(joined) > max_chars:
        cut = joined[:max_chars].rsplit(" ", 1)[0].rstrip(",;:-")
        return f"{cut}."
    return joined


def _build_deterministic_fallback(
    question: str,
    snapshot: dict[str, Any],
    doc_chunks: list[dict[str, str]],
    weather_notes: list[dict[str, Any]],
    web_articles: list[dict[str, Any]],
) -> str:
    org = snapshot["organization"]
    parts = [
        f"### Operational Briefing — {org['name']} (`{org['base_currency']}`)",
        (
            f"- **Active Orders:** {org['active_orders']} | "
            f"**Observed Revenue:** {org['base_currency']} {org['revenue']:,.2f}"
        ),
    ]

    if snapshot["low_stock"]:
        parts.append("")
        parts.append("#### Priority Low-Stock Items")
        for x in snapshot["low_stock"][:5]:
            parts.append(
                f"- `{x['sku']}` at `{x['warehouse']}` — "
                f"**{x['available']}** available (ROP `{x['reorder_level']}`)"
            )
    else:
        parts.append("- **Low-Stock Items:** No SKUs currently below reorder threshold.")

    if snapshot["open_alerts"]:
        parts.append("")
        parts.append("#### Open Risk Alerts")
        for a in snapshot["open_alerts"][:4]:
            parts.append(f"- **[{a['severity'].upper()}]** {a['title']}")

    if snapshot["top_delay_risk_shipments"]:
        parts.append("")
        parts.append("#### Highest Delay-Risk Shipments")
        for s in snapshot["top_delay_risk_shipments"][:4]:
            parts.append(
                f"- `{s['tracking_number']}` ({s['mode']}) — "
                f"**{int(s['delay_prob'] * 100)}%** (`{s['risk']}`)"
            )

    if weather_notes:
        parts.append("")
        parts.append("#### Warehouse Weather (Open-Meteo)")
        for w in weather_notes[:4]:
            parts.append(
                f"- `{w['warehouse']}` ({w['city']}): {w['condition']}, "
                f"{w['temp_c']}°C (`{w['severity']}`)"
            )

    if web_articles:
        parts.append("")
        parts.append("#### External Disruption Intel")
        for art in web_articles[:4]:
            parts.append(f"- {art['title']} ({art['source']})")

    if doc_chunks and any(
        kw in question.lower()
        for kw in [
            "how",
            "eoq",
            "rop",
            "ml",
            "model",
            "algorithm",
            "vrp",
            "milp",
            "forecast",
            "delay",
            "risk",
        ]
    ):
        top = doc_chunks[0]
        excerpt = _clean_doc_excerpt(top["content"])
        if excerpt:
            parts.append("")
            parts.append(f"#### Reference (`{top['doc']}`)")
            parts.append(excerpt)

    return "\n".join(parts)


def answer_copilot_question(
    *,
    db: Session,
    organization: Organization,
    question: str,
    include_web_intel: bool = False,
    include_weather: bool = True,
    conversation_history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Retrieve strictly tenant-scoped context and synthesize grounded Copilot response."""
    settings = get_settings()
    snapshot = _gather_tenant_snapshot(db, organization)
    doc_chunks = retrieve_doc_chunks(question, top_k=3)

    is_pytest = "PYTEST_CURRENT_TEST" in os.environ
    weather_notes: list[dict[str, Any]] = []
    if include_weather and snapshot["warehouses"] and not is_pytest:
        for wh in snapshot["warehouses"][:3]:
            wx = fetch_weather_risk(wh["lat"], wh["lon"])
            if wx.get("status") == "live":
                weather_notes.append(
                    {
                        "warehouse": wh["code"],
                        "city": wh["city"],
                        "condition": wx["condition"],
                        "severity": wx["severity"],
                        "temp_c": wx["temperature_c"],
                    }
                )

    web_articles: list[dict[str, Any]] = []
    web_provider = None
    if include_web_intel and (not is_pytest or settings.tavily_api_key.strip()):
        intel = search_disruptions_smart(question, prefer_tavily=True, max_results=4)
        web_provider = intel.get("provider")
        for art in intel.get("articles", [])[:4]:
            web_articles.append(
                {
                    "title": art["title"],
                    "source": art["source"],
                    "url": art["url"],
                    "snippet": art.get("snippet") or "",
                }
            )

    citations: list[dict[str, Any]] = [
        {
            "label": f"Live DB: {organization.name}",
            "source_type": "database",
            "route": "/app/dashboard",
        }
    ]
    if snapshot["low_stock"]:
        citations.append(
            {"label": "Low-Stock Inventory", "source_type": "database", "route": "/app/inventory"}
        )
    if snapshot["open_alerts"]:
        citations.append(
            {"label": "Risk Center Alerts", "source_type": "database", "route": "/app/risk-center"}
        )
    for d in doc_chunks[:2]:
        citations.append(
            {
                "label": f"Docs: {d['doc']}",
                "source_type": "documentation",
                "route": "/app/model-insights",
            }
        )
    for a in web_articles[:3]:
        if a.get("url"):
            citations.append({"label": a["title"][:60], "source_type": "web", "url": a["url"]})

    grounded_sources = ["tenant_sql_db"]
    if doc_chunks:
        grounded_sources.append("docs_tfidf")
    if weather_notes:
        grounded_sources.append("open_meteo_weather")
    if web_articles and web_provider:
        grounded_sources.append(web_provider)

    context_text = _format_compact_prompt_context(snapshot, doc_chunks, weather_notes, web_articles)

    groq_key = settings.groq_api_key.strip()
    if not groq_key:
        return {
            "answer": _build_deterministic_fallback(
                question, snapshot, doc_chunks, weather_notes, web_articles
            ),
            "provider": "local_grounded_fallback",
            "model": "deterministic-sql-tfidf",
            "grounded_sources": grounded_sources,
            "citations": citations,
            "warning": (
                "GROQ_API_KEY is not set; showing grounded SQL/Docs/Intel briefing "
                "without LLM synthesis."
            ),
        }

    system_prompt = (
        "You are SupplyMesh AI Copilot, a supply-chain decision-support assistant. "
        "Answer strictly from the provided CONTEXT block. Never invent SKUs, metrics, prices, "
        "or order IDs. If data is missing, state exactly what is missing. Keep responses concise, "
        "structured with bullets, and cite concrete SKUs, warehouses, alert titles, or document "
        "names present in CONTEXT."
    )
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": f"CONTEXT:\n{context_text}"},
    ]
    for turn in (conversation_history or [])[-4:]:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()[:500]
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": question})

    candidate_models = [settings.groq_model, "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
    last_err = ""
    for model_name in dict.fromkeys(candidate_models):
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {groq_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model_name,
                        "messages": messages,
                        "temperature": 0.15,
                        "max_tokens": 650,
                    },
                )
                if resp.status_code == 429:
                    last_err = "Groq rate limit reached (429)"
                    continue
                resp.raise_for_status()
                data = resp.json()
                answer_text = data["choices"][0]["message"]["content"].strip()
                return {
                    "answer": answer_text,
                    "provider": "groq",
                    "model": model_name,
                    "grounded_sources": grounded_sources,
                    "citations": citations,
                    "warning": None,
                }
        except Exception as exc:
            last_err = f"{type(exc).__name__}"

    return {
        "answer": _build_deterministic_fallback(
            question, snapshot, doc_chunks, weather_notes, web_articles
        ),
        "provider": "local_grounded_fallback",
        "model": "deterministic-sql-tfidf",
        "grounded_sources": grounded_sources,
        "citations": citations,
        "warning": f"Groq unavailable ({last_err}); served grounded local retrieval briefing.",
    }

"""Exact source fragments selected by ID, with no model-written coordinates."""
import hashlib

NAME = "evidence-ids-v1"
MAX_CHARS = 800
MAX_BLOCKS = 700
MAX_CITATIONS = 8
PROMPT = """
La evidencia está dividida en bloques con identificadores permitidos por el esquema.
citations contiene únicamente esos IDs, nunca números de línea ni texto transcrito.
Cita todos los bloques necesarios para sostener cada afirmación y sus condiciones;
una frase o tabla puede continuar en el siguiente bloque. No supongas que el corte
de un bloque es el final de una regla. Máximo 8 citas por afirmación, sin duplicados.
Un monto fijo de financiamiento por proyecto también fija su máximo. Un intervalo
obligatorio de subvención permite extraer su extremo superior aunque no diga 'máximo'.
Un presupuesto admisible por proyecto delimita el apoyo si las bases financian ese
proyecto; no lo confundas con el presupuesto anual de la institución. Los rangos
descritos como habituales, ideales o promedios siguen siendo cash_guidance.
Financiar la compra de equipos mediante transferencia monetaria es dinero para un
proyecto; entregar directamente equipos como aporte en especie es equipment_value.
No infieras moneda a partir de $ o pesos sin denominación inequívoca en las citas.
"""


def catalogue(case):
    blocks = []
    for segment in case["segments"]:
        text = segment["text"]
        source_hash = hashlib.sha256(text.encode()).hexdigest()
        if source_hash != segment["textSha256"]:
            raise ValueError("Source hash changed")
        start = 0
        while start < len(text):
            end = min(start + MAX_CHARS, len(text))
            if end < len(text):
                # Prefer line boundaries, then word boundaries. Never rewrite or
                # drop whitespace; joining all fragments recovers the full source.
                for separator in ("\n", " "):
                    cut = text.rfind(separator, start + MAX_CHARS // 2, end)
                    if cut >= 0:
                        end = cut + 1
                        break
            identity = f"{segment['id']}:{source_hash}:{start}:{end}"
            identifier = "e" + hashlib.sha256(identity.encode()).hexdigest()[:16]
            blocks.append({"id": identifier, "segmentId": segment["id"], "start": start, "end": end,
                           "quote": text[start:end], "textSha256": source_hash})
            start = end
    if not blocks or len(blocks) > MAX_BLOCKS or len({b["id"] for b in blocks}) != len(blocks):
        raise ValueError("Invalid evidence catalogue size or collision")
    return blocks


def document(case):
    blocks = catalogue(case)
    return {"documentId": case["documentId"], "inputKind": case["inputKind"],
            "segments": [{"id": s["id"], "blocks": [{"id": b["id"], "text": b["quote"]}
                          for b in blocks if b["segmentId"] == s["id"]]} for s in case["segments"]]}


def allowed_ids(case):
    return [b["id"] for b in catalogue(case) if b["quote"].strip()]


def resolve(case, citations):
    if not isinstance(citations, list) or not 1 <= len(citations) <= MAX_CITATIONS:
        raise ValueError("Invalid evidence ID count")
    if any(not isinstance(x, str) for x in citations) or len(set(citations)) != len(citations):
        raise ValueError("Invalid or duplicate evidence IDs")
    known = {b["id"]: b for b in catalogue(case) if b["quote"].strip()}
    if any(x not in known for x in citations):
        raise ValueError("Evidence ID outside this source")
    return [dict(known[x]) for x in citations]

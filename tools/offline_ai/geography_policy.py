"""Country-parameterized editorial questions; never an organization's eligibility verdict."""
import hashlib
import json
from pathlib import Path
import re

NAME = "country-eligibility-v1"
VERSION = "global-claim-evaluation-2026-12-06-v1"
ROOT = Path(__file__).resolve().parents[2]
CATALOG_FILES = (
    "database/Migrations/048_world_country_catalog.sql",
    "frontend/funding-platform-web/src/i18n/catalogs/countries-es.ts",
    "frontend/funding-platform-web/src/i18n/catalogs/countries-en.ts",
)
FIELDS = {
    "applicantCountryEligible": ("boolean", "Admisión del país de registro de la entidad postulante, no del país del proyecto, socios o financiador. No acredita elegibilidad de una organización concreta."),
    "projectCountryEligible": ("boolean", "Admisión del país de ejecución del proyecto, no del país de registro de la entidad, socios o financiador. Conserva requisitos subnacionales; no acredita elegibilidad de cualquier proyecto en ese país."),
}
CONTEXT_KEYS = {"applicantCountryEligible": "applicantCountry", "projectCountryEligible": "projectCountry"}
DIMENSIONS = {"applicantCountryEligible": "applicant_registration", "projectCountryEligible": "project_location"}
ALL_DIMENSIONS = ("applicant_registration", "project_location", "partner_location", "funder_location", "unclear")
BASES = ("named_country", "worldwide", "closed_country_list", "regional_rule", "external_country_rule", "incidental_country", "unclear")
PROMPT = """
Política country-eligibility-v1: usa los países explícitos de geographyContext, sin país
predeterminado. applicantCountryEligible pregunta por el PAÍS DE REGISTRO de la entidad;
projectCountryEligible pregunta por el PAÍS DE EJECUCIÓN del proyecto. Ninguno pregunta
por sede del financiador, socios, nacionalidad de una persona ni país de una noticia.
geographyDimension identifica a quién o qué limita la regla. Una regla solo sobre proyectos
no demuestra admisión de entidades extranjeras; una sede del financiador no restringe
por sí sola ni entidades ni proyectos. Si una regla aplica a ambas dimensiones, crea una
afirmación separada para cada campo. Si no hay evidencia de una dimensión, claims=[].
countryCode siempre es el código del país consultado en ese campo. Conserva cada regla,
excepción y condición en sus citas; no certifiques elegibilidad completa de ninguna ONG.
ruleBasis=named_country exige que la fuente mencione expresamente el país consultado.
worldwide significa cobertura mundial expresa para ESA dimensión y valor true. No
conviertas el silencio, una frase promocional o un sitio accesible mundialmente en admisión.
closed_country_list describe una lista aparentemente exhaustiva que no nombra al país
consultado; regional_rule una región/grupo sin país nombrado; external_country_rule una
lista, sanción, categoría económica o definición ausente. Estas tres bases se retienen
para revisión: no uses tu memoria para expandir miembros de grupos o listas externas.
El valor de esas afirmaciones es la hipótesis de inclusión/exclusión que se está revisando,
no una decisión validada. incidental_country identifica menús, noticias, direcciones e idiomas.
conditions conserva requisitos geográficos, locales, legales y temáticos relevantes que
aparezcan en las citas (máximo 6 frases); no es una lista exhaustiva de requisitos.
Una regla global y una exclusión del mismo ámbito deben conservarse como discrepancia.
"""


def catalog():
    """Reuse the existing versioned catalog; do not invent a second country list."""
    data = {name: (ROOT / name).read_bytes() for name in CATALOG_FILES}
    rows = re.findall(r"\(\d+, '([A-Z]{2})', '[A-Z]{3}', N'", data[CATALOG_FILES[0]].decode())
    labels = []
    for name in CATALOG_FILES[1:]:
        pairs = re.findall(r'^  ([A-Z]{2}): \{ current: ("(?:[^"\\]|\\.)*")', data[name].decode(), re.M)
        labels.append({code: json.loads(label) for code, label in pairs})
    if len(rows) != 249 or len(set(rows)) != 249 or any(set(x) != set(rows) for x in labels):
        raise ValueError("Country catalog snapshot is inconsistent")
    countries = {code: {"es": labels[0][code], "en": labels[1][code]} for code in rows}
    fingerprints = {name: hashlib.sha256(value).hexdigest() for name, value in data.items()}
    digest = hashlib.sha256(json.dumps(fingerprints, sort_keys=True).encode()).hexdigest()
    return countries, digest


def validate_case(case):
    fields = set(case["fields"]) & FIELDS.keys()
    if not fields or "eligibleForChile" in case["fields"]:
        raise ValueError("Country policy requires generic fields, not the legacy Chile question")
    context = case.get("geographyContext")
    if not isinstance(context, dict) or set(context) != {CONTEXT_KEYS[f] for f in fields}:
        raise ValueError("Each geographic question requires its explicit country; no defaults")
    countries, _ = catalog()
    if any(not isinstance(code, str) or code not in countries for code in context.values()):
        raise ValueError("Unknown country code")


def context(case):
    countries, digest = catalog()
    return {"countries": {key: {"code": code, "names": countries[code]} for key, code in case["geographyContext"].items()},
            "catalogSha256": digest, "scope": "country-admission-only-not-full-eligibility"}


def claim_schema(case, field):
    return {
        "countryCode": {"type": "string", "enum": [case["geographyContext"][CONTEXT_KEYS[field]]]},
        "geographyDimension": {"type": "string", "enum": list(ALL_DIMENSIONS)},
        "ruleBasis": {"type": "string", "enum": list(BASES)},
        "conditions": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
    }


def effective_scope(case, field, claim, spans, *, check_wording=True):
    code = case["geographyContext"][CONTEXT_KEYS[field]]
    if claim["countryCode"] != code or claim["geographyDimension"] not in ALL_DIMENSIONS or claim["ruleBasis"] not in BASES:
        raise ValueError("Country, geographic dimension or rule basis is invalid")
    conditions = claim["conditions"]
    if not isinstance(conditions, list) or len(conditions) > 6 or any(not isinstance(x, str) or not 1 <= len(x) <= 500 for x in conditions):
        raise ValueError("Invalid geographic conditions")
    scope, dimension, basis = claim["scope"], claim["geographyDimension"], claim["ruleBasis"]
    if scope == "other" or basis == "incidental_country":
        return "other"
    if dimension == "unclear":
        return "ambiguous"
    if dimension != DIMENSIONS[field]:
        return "other"
    if basis in {"closed_country_list", "regional_rule", "external_country_rule", "unclear"}:
        return "ambiguous"
    if basis == "worldwide" and claim["value"] is not True:
        raise ValueError("Worldwide inclusion cannot establish an exclusion")
    if scope == "requested" and check_wording:
        quotes = [s["quote"] for s in spans]
        if basis == "named_country":
            countries, _ = catalog()
            patterns = [r"(?<!\w)" + re.escape(name) + r"(?!\w)" for name in countries[code].values()]
        else:
            patterns = [r"\bworldwide\b", r"\ball countries\b", r"\bany country\b", r"\baround the world\b", r"\banywhere in the world\b",
                        r"\bregardless of where (?:the applicant|an organi[sz]ation) is registered\b",
                        r"\bacross the globe\b", r"\btodo el mundo\b", r"\bcualquier país\b", r"\btodos los países\b"]
        if not any(re.search(pattern, quote, re.I) for pattern in patterns for quote in quotes):
            raise ValueError("Country or worldwide wording absent from cited evidence")
    return scope

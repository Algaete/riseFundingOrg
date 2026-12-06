"""Explicit support categories for editorial extraction, never publication approval."""
import re

NAME = "support-scope-v1"
ROLES = {
    "cashMax": ("cash_hard_cap", "cash_guidance", "equipment_value", "organization_budget",
                "aggregate_budget", "historical_award", "other", "unclear"),
    "currency": ("support_currency", "unrelated_currency", "unclear"),
    "eligibleForChile": ("explicit_inclusion", "explicit_exclusion", "external_country_rule",
                         "incidental_country", "unclear"),
}
DEFINITIONS = {
    "cashMax": "Tope rígido de dinero por proyecto en el ámbito solicitado. Clasifica por separado equipo en especie, rangos orientativos, presupuestos institucionales, montos históricos y totales del programa.",
    "currency": "Moneda inequívoca del apoyo en el ámbito solicitado, aunque no exista tope monetario o el apoyo sea equipamiento. US$/USD/US dollars=USD, €/euros=EUR, £/sterling=GBP. No inferir de $, pesos, país o donaciones al financiador.",
    "eligibleForChile": "Admisión geográfica de Chile, sin certificar una ONG. Inclusión expresa de Chile, Latinoamérica, Sudamérica o todos los países permite true; exclusión expresa permite false. Una lista externa o sanciones no verificadas requieren external_country_rule, no una conclusión conocida.",
}
PROMPT = """
Política support-scope-v1: antes de asignar el ámbito, clasifica evidenceRole.
cashMax: cash_hard_cap solo para un máximo obligatorio de DINERO otorgado por proyecto.
cash_guidance para cifras típicas, promedios o límites generalmente aplicables; equipment_value
para valor de equipo; organization_budget para presupuesto/requisitos de la entidad;
aggregate_budget para total del programa; historical_award para aportes anteriores.
Una cifra de equipo nunca establece el máximo de efectivo, aunque el mismo programa
excepcionalmente entregue efectivo. No inventes una cifra al citar una regla sin monto.
currency: support_currency incluye moneda explícita de equipo, solicitud, presupuesto del
apoyo o rango orientativo, incluso si cashMax queda sin valor. unrelated_currency excluye
donaciones que recibe el financiador y requisitos financieros ajenos al apoyo.
eligibleForChile: lee también excepciones y notas al pie; cobertura mundial o latinoamericana
puede admitir Chile con condiciones temáticas que debes conservar en conditions. No confundas
esas condiciones con una exclusión geográfica. external_country_rule significa que hace falta
consultar una lista externa de países, sanciones u otra regla geográfica ausente. Usa valor
true para la inclusión condicional alegada, pero el sistema la retendrá para revisión.
explicit_exclusion exige una exclusión geográfica expresa aplicable a Chile y valor false.
incidental_country incluye menús, formularios, noticias, idiomas y direcciones, no admisión.
conditions contiene las condiciones relevantes respaldadas por las citas (máximo 6 frases).
Para fechas sin año inequívoco o simples recurrencias devuelve claims=[], nunca 'unknown'
como valor. Para límites máximos expresamente inexistentes también devuelve claims=[].
Las categorías no sustituyen citas completas: cita la regla y las condiciones que la acotan.
"""


def effective_scope(field, claim):
    """Apply category exclusions even when the model labels the claim requested."""
    role = claim["evidenceRole"]
    scope = claim["scope"]
    if role == "unclear" or (field == "eligibleForChile" and role == "external_country_rule"):
        return "other" if scope == "other" else "ambiguous"
    applicable = {"cashMax": {"cash_hard_cap"}, "currency": {"support_currency"},
                  "eligibleForChile": {"explicit_inclusion", "explicit_exclusion"}}[field]
    return scope if role in applicable else "other"


def contains_amount(value, quotes):
    """Conservative literal check, not semantic entailment or number-word parsing.

    Accept ungrouped integers and consistent 3-digit groups with comma, period,
    spaces or nonbreaking spaces. Do not read 1.500,50 as either 1 or 1500.
    Unhandled formats stay on hold; they never become a guessed amount.
    """
    for quote in quotes:
        for match in re.finditer(r"(?<![\w.,])\d+(?:[.,\s\u00a0\u202f]\d+)*(?!\w|[.,]\d)", quote):
            token = match.group()
            if token.isdigit():
                candidate = int(token)
            elif re.fullmatch(r"\d{1,3}([.,\s\u00a0\u202f])\d{3}(?:\1\d{3})*", token):
                candidate = int(re.sub(r"\D", "", token))
            else:
                continue
            if candidate == value:
                return True
    return False


def contains_currency(code, quotes):
    """Require an explicit denomination, not country inference or bare symbols.

    This is a lexical gate only. It cannot prove the money belongs to the grant.
    Unknown denominations remain on hold instead of guessing a currency.
    """
    aliases = {
        "USD": r"(?<!\w)US\$|(?<!\w)U\.S\.\s*dollars?\b|\bUS\s+dollars?\b|\bUnited States dollars?\b|\bdólares estadounidenses\b|\$\s*\d[\d., ]*\s*U\.S\.",
        "CLP": r"\bpesos chilenos\b",
        "EUR": r"€|\beuros?\b",
        "GBP": r"£|\bpounds? sterling\b|\bBritish pounds?\b|\blibras esterlinas\b",
    }
    # Match the entire code (not USDC, a URL path, or a word ending with USD).
    exact = rf"(?<![\w/]){re.escape(code)}(?![\w/])"
    return any(re.search(exact, quote, re.IGNORECASE) or
               (code in aliases and re.search(aliases[code], quote, re.IGNORECASE))
               for quote in quotes)

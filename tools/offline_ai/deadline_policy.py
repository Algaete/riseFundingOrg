"""Calendar-date evidence checks. Presence of a date is not proof of its purpose."""
from datetime import date
import re

NAME = "explicit-calendar-v1"
ISO_PATTERN = r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$"
DEFINITION = "Fecha completa de cierre de la etapa solicitada, en YYYY-MM-DD, respaldada por una expresión con día, mes y año en las citas. Sin fecha completa, claims=[]; nunca usar 'unknown' como valor ni completar el año por intuición."
PROMPT = """
Política explicit-calendar-v1 para closeDate: solo crea afirmaciones cuando la fuente
contiene una fecha de calendario completa. Si falta el año, hay una recurrencia anual,
postulación permanente o una fecha numérica ambigua, devuelve claims=[] para esa regla.
No uses el año actual, el de una noticia, el de la URL ni el nombre del ciclo para
rellenar una fecha incompleta. No conviertas 'unknown' en una fecha inventada.
Cita la expresión completa de día, mes y año y el contexto que la identifica como
cierre de la etapa solicitada. Apertura, consultas, resultados y ejecución son otros
eventos. Conserva cierres contradictorios, sin elegir uno salvo derogación expresa.
"""

MONTHS = {
    1: r"january|jan|enero|ene", 2: r"february|febrero|feb", 3: r"march|marzo|mar",
    4: r"april|apr|abril|abr", 5: r"may|mayo", 6: r"june|junio|jun",
    7: r"july|julio|jul", 8: r"august|aug|agosto|ago", 9: r"september|septiembre|setiembre|sept|sep|set",
    10: r"october|octubre|oct", 11: r"november|noviembre|nov", 12: r"december|dec|diciembre|dic",
}


def contiguous_quotes(spans):
    """Reassemble only adjacent original spans, never skip text or join pages."""
    joined = []
    for span in sorted(spans, key=lambda s: (s["segmentId"], s["textSha256"], s["start"])):
        if (joined and joined[-1]["segmentId"] == span["segmentId"] and
                joined[-1]["textSha256"] == span["textSha256"] and joined[-1]["end"] == span["start"]):
            joined[-1]["quote"] += span["quote"]
            joined[-1]["end"] = span["end"]
        else:
            joined.append(dict(span))
    return [s["quote"] for s in joined]


def dates_in_text(text):
    """Recognize complete common English/Spanish dates without guessing a year.

    Numeric dates with day/month both <= 12 are rejected unless both orders give
    the same date. No locale, current time, URL or nearby year fills missing parts.
    This deliberately does not handle every date grammar or establish event scope.
    """
    found = set()

    def add(year, month, day):
        try:
            found.add(date(int(year), int(month), int(day)).isoformat())
        except ValueError:
            pass

    for m in re.finditer(r"(?<![\w/.-])([1-9][0-9]{3})([-/.])([0-9]{1,2})\2([0-9]{1,2})(?![0-9])", text):
        add(m[1], m[3], m[4])
    for m in re.finditer(r"(?<![\w/.-])([0-9]{1,2})([-/.])([0-9]{1,2})\2([1-9][0-9]{3})(?![0-9])", text):
        candidates = set()
        for month, day in ((m[1], m[3]), (m[3], m[1])):
            try:
                candidates.add(date(int(m[4]), int(month), int(day)).isoformat())
            except ValueError:
                pass
        if len(candidates) == 1:
            found.update(candidates)
    for month, names in MONTHS.items():
        # HTML extraction may join a table label to the capitalized month, as
        # in DeadlineJanuary. Keep normal word boundaries in other situations.
        left = r"(?:(?<!\w)|(?<=[a-z])(?=[A-Z]))"
        month_first = left + rf"(?i:{names})\.?\s+([0-9]{{1,2}})(?i:st|nd|rd|th)?(?:,\s*|\s+)([1-9][0-9]{{3}})(?![0-9])"
        day_first = rf"(?<![0-9])([0-9]{{1,2}})(?i:st|nd|rd|th)?\s+(?i:de\s+|of\s+)?(?i:{names})\.?(?:,\s*|\s+)(?i:del?\s+)?([1-9][0-9]{{3}})(?![0-9])"
        for pattern in (month_first, day_first):
            for m in re.finditer(pattern, text):
                add(m[2], month, m[1])
    return found


def supported(value, spans):
    if not isinstance(value, str) or not re.fullmatch(ISO_PATTERN, value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return any(value in dates_in_text(text) for text in contiguous_quotes(spans))

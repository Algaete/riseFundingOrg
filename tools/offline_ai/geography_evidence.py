"""Conservative, opt-in binding of a geographic rule to its subject in the source.

This recognizes a small set of explicit ES/EN formulations, not arbitrary natural
language. Unsupported wording stays ambiguous with its original citations.
"""
import re

import geography_policy as geography

NAME = "dimension-bound-geography-v1"
PROMPT = """
Política dimension-bound-geography-v1: contrasta geographyDimension con la redacción
de las citas, no con tu interpretación del nombre del campo. Para registro exige
evidencia sobre dónde está registrada o constituida la entidad. Alcance global del
fondo, cobertura de proyectos, sede, nacionalidad, socios o beneficiarios no bastan.
Para ejecución exige evidencia sobre proyectos o iniciativas financiables en ese
territorio. Una frase de misión global, una estadística o un ejemplo pasado no basta.
No etiquetes requested una hipótesis cuya explicación reconoce falta de evidencia:
usa ambiguous si la regla existe pero su dimensión es incierta, o claims=[] si falta.
Cita completas las reglas, excepciones y condiciones, incluidos los bloques contiguos
si la oración continúa. No uses una frase sobre entidades y otra sobre proyectos para
atribuir el país de una a la otra. Una coincidencia repetida no sustituye la evidencia.
"""

# Full sentences are obtained from the original segment before inspecting the
# selected offsets. A block ending before an exception cannot become a new rule.
SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)")
LIMITER = re.compile(
    r"\b(?:except|excluding|excluded|unless|only|subject to|provided that|not all|not necessarily|"
    r"false|incorrect|formerly|previously|historically|used to|last year|for example|if|"
    r"excepto|salvo|excluid[oa]s?|únicamente|solamente|solo|sólo|sujeto a|sujeta a|"
    r"siempre que|si|no tod[oa]s|no necesariamente|fals[oa]|anteriormente|históricamente|por ejemplo)\b", re.I)
NEGATION = re.compile(r"\b(?:not|no|never|cannot|can't|don't|doesn't|won't|neither|nor|nunca)\b", re.I)
NARROWING_TAIL = re.compile(r"\b(?:in|en|within|dentro de|based|registered|located|registrad[oa]s?|ubicad[oa]s?)\b", re.I)

ENTITY_EN = r"(?:organi[sz]ations?|entities|legal entities|ngos?|nonprofits?|non-profits?|charities|foundations?|applicants?)"
ENTITY_ES = r"(?:organizaciones?|entidades|ong|fundaciones?|postulantes)"
PROJECT_EN = r"(?:projects?|initiatives?)"
PROJECT_ES = r"(?:proyectos?|iniciativas?)"
WORLD = r"(?:any country|all countries|anywhere in the world|worldwide|cualquier país|todos los países|todo el mundo)"


def _place(case, field, basis):
    if basis == "worldwide":
        return WORLD
    code = case['geographyContext'][geography.CONTEXT_KEYS[field]]
    names = geography.catalog()[0][code].values()
    return r"(?:" + "|".join(re.escape(name) for name in names) + r")"


def _patterns(case, field, claim):
    place = _place(case, field, claim['ruleBasis'])
    # Boundaries prevent e.g. 'India' being read out of 'Indiana'.
    place = rf"{place}(?!\w)"
    positive_en = r"(?:may apply|can apply|are eligible|is eligible|are supported|is supported)"
    negative_en = r"(?:cannot apply|may not apply|can not apply|are not eligible|is not eligible|are excluded|is excluded)"
    positive_es = r"(?:pueden postular|puede postular|pueden solicitar|puede solicitar|son elegibles|es elegible|son admisibles|es admisible)"
    negative_es = r"(?:no pueden postular|no puede postular|no son elegibles|no es elegible|no son admisibles|no es admisible)"
    en = positive_en if claim['value'] else negative_en
    es = positive_es if claim['value'] else negative_es
    if field == 'applicantCountryEligible':
        patterns = [
            rf"{ENTITY_EN} (?:registered|incorporated|legally established) in {place} {en}",
            rf"{ENTITY_ES} (?:registradas|registrados|constituidas|constituidos) en {place} {es}",
        ]
        if claim['value'] and claim['ruleBasis'] == 'worldwide':
            patterns += [
                rf"{ENTITY_EN} (?:may|can) be (?:registered|incorporated) (?:in )?{place}",
                r"applications (?:may|can) be submitted regardless of where (?:the applicant|an organi[sz]ation) is registered",
                rf"{ENTITY_ES} pueden estar (?:registradas|registrados|constituidas|constituidos) en {place}",
            ]
    else:
        patterns = [
            rf"{PROJECT_EN} (?:implemented |carried out |located |conducted )?in {place} {en}",
            rf"{PROJECT_ES} (?:ejecutados |ejecutadas |realizados |realizadas |ubicados |ubicadas )?en {place} {es}",
        ]
        if claim['value']:
            patterns += [
                rf"(?:we|this fund|the fund|this programme|this program) (?:support|supports|fund|funds) {PROJECT_EN} (?:implemented |carried out |located |conducted )?in {place}",
                rf"(?:financiamos|apoyamos|se financian|se apoyan) {PROJECT_ES} (?:ejecutados |ejecutadas |realizados |realizadas )?en {place}",
            ]
            if claim['ruleBasis'] == 'worldwide':
                patterns += [
                    rf"(?:we|this fund|the fund|this programme|this program) (?:support|supports|fund|funds) (?:global|worldwide) {PROJECT_EN}",
                    rf"(?:we|this fund|the fund|this programme|this program) (?:support|supports|fund|funds) {PROJECT_EN} (?:worldwide|anywhere in the world|across the globe)",
                    rf"{PROJECT_EN} (?:worldwide|anywhere in the world) {en}",
                    rf"(?:financiamos|apoyamos|se financian|se apoyan) {PROJECT_ES} (?:globales|en todo el mundo)",
                ]
    # Allow conditions to remain visible, but never arbitrary text before the
    # subject. Qualifiers/exceptions are checked separately and stay held.
    return [re.compile(rf"(?:{pattern})(?P<tail>(?:,? (?:with|con) .*)?)", re.I) for pattern in patterns]


def _covered_sentences(case, spans):
    for segment in case['segments']:
        ranges = sorted((s['start'], s['end']) for s in spans if s['segmentId'] == segment['id'])
        merged = []
        for start, end in ranges:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        for match in SENTENCE.finditer(segment['text']):
            if match[0].rstrip().endswith('?'):
                continue
            start, end = match.span()
            # Leading whitespace belongs to neither the subject nor its context.
            start += len(match[0]) - len(match[0].lstrip())
            if not any(a <= start and end <= b for a, b in merged):
                continue
            text = re.sub(r"\s+", " ", segment['text'][start:end]).strip().rstrip('.!?').strip()
            if text and len(text) <= 1200:
                yield text


def effective_scope(case, field, claim, spans):
    scope = geography.effective_scope(case, field, claim, spans, check_wording=False)
    if scope != 'requested':
        return scope
    patterns = _patterns(case, field, claim)
    opposite = _patterns(case, field, dict(claim, value=not claim['value'])) if claim['ruleBasis'] == 'named_country' else []
    units = list(_covered_sentences(case, spans))
    # A broad worldwide statement plus a geographic exception cannot establish
    # inclusion. Require editorial resolution instead of expanding exceptions.
    # A following exception need not repeat the subject ("Except India.").
    # Conservatively retain any qualification in the cited context for review.
    if claim['ruleBasis'] == 'worldwide' and any(LIMITER.search(u) or NEGATION.search(u) for u in units):
        return 'ambiguous'
    supported = []
    opposed = []
    for unit in units:
        matches = [m for p in patterns if (m := p.fullmatch(unit))]
        counter = any(p.fullmatch(unit) for p in opposite)
        # 'excluded' is allowed only in an explicit negative registration/location
        # rule. Other uncertain or limiting wording remains ambiguous.
        checked = re.sub(r"\b(?:are|is) excluded\b", '', unit, flags=re.I) if not claim['value'] else unit
        if (matches and not LIMITER.search(checked) and
                (not claim['value'] or not NEGATION.search(unit)) and
                not any(NARROWING_TAIL.search(m['tail']) for m in matches)):
            supported.append(unit)
        if counter:
            opposed.append(unit)
    return 'requested' if supported and not opposed else 'ambiguous'

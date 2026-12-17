"""Visible-text evidence. A claim is accepted only when the reader of the page could see it.

Each verifier returns an evidence item or raises Unproven with one of three statuses:
rejected (the page does not support it), needs_review (ambiguous) or unreadable (could not be read).
"""
import hashlib
import re
import unicodedata
from datetime import date
from html.parser import HTMLParser

from .domain import MARKETS, domain, evidence
from .extract import HTML_VOID, REQUEST_CLOSED

MIN_QUOTE = 12
SIGNALS = ('launch', 'campaign', 'hiring')
SKIPPED = {'script', 'style', 'noscript', 'template', 'svg', 'iframe'}
BLOCKS = {'p', 'div', 'li', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'td', 'section', 'article', 'header',
          'footer', 'nav', 'aside', 'main', 'ul', 'ol', 'figure', 'figcaption', 'option', 'time', 'title'}
BOILERPLATE_NAMES = {'nav', 'navbar', 'navigation', 'menu', 'main-menu', 'footer', 'site-footer', 'sidebar', 'breadcrumb',
                     'breadcrumbs'}
HIDDEN_STYLE = re.compile(r'display\s*:\s*none|visibility\s*:\s*hidden', re.I)
DATE_REACH = 12  # Blocks searched for the date that belongs to a statement.

# German, French, Italian, Spanish and Dutch country names. MARKETS holds the English and local ones.
EXONYMS = {
    'AT': 'Autriche', 'BE': 'Belgien|Belgio|Bélgica', 'BG': 'Bulgarien|Bulgarie|Bulgarije',
    'HR': 'Kroatien|Croatie|Croazia|Croacia|Kroatië', 'CY': 'Zypern|Chypre|Cipro|Chipre',
    'CZ': 'Tschechien|Tschechische Republik|Tchéquie|République tchèque|Repubblica Ceca|República Checa|Tsjechië',
    'DK': 'Dänemark|Danemark|Danimarca|Dinamarca|Denemarken', 'EE': 'Estland|Estonie',
    'FI': 'Finnland|Finlande|Finlandia', 'FR': 'Frankreich|Francia|Frankrijk',
    'DE': 'Allemagne|Germania|Alemania|Duitsland', 'GR': 'Griechenland|Grèce|Grecia|Griekenland',
    'HU': 'Ungarn|Hongrie|Ungheria|Hungría|Hongarije', 'IE': 'Irland|Irlande|Irlanda|Ierland',
    'IT': 'Italien|Italie|Italië', 'LV': 'Lettland|Lettonie|Lettonia|Letonia|Letland',
    'LT': 'Litauen|Lituanie|Lituania|Litouwen', 'LU': 'Luxemburg|Lussemburgo|Luxemburgo', 'MT': 'Malte',
    'NL': 'Niederlande|Pays-Bas|Paesi Bassi|Países Bajos', 'PL': 'Polen|Pologne|Polonia', 'PT': 'Portogallo',
    'RO': 'Rumänien|Roumanie|Rumania|Rumanía|Roemenië', 'SK': 'Slowakei|Slovaquie|Slovacchia|Eslovaquia|Slowakije',
    'SI': 'Slowenien|Slovénie|Eslovenia|Slovenië', 'ES': 'Spanien|Espagne|Spagna|Spanje',
    'SE': 'Schweden|Suède|Svezia|Suecia|Zweden',
}
# Imprints often give the country only as a postal prefix.
POSTAL = {'DE': r'\bD-\d{5}\b', 'AT': r'\bA-\d{4}\b'}
# "B-4700" also looks like a model number, so Belgium needs the town, the company and a street around it.
BELGIAN_POSTAL = re.compile(r'\bB-\d{4}\s+[A-ZÀ-Ý][\w\'-]+')
STREET = re.compile(r'(?:straat|weg|laan|plein|steenweg|stra(?:ß|ss)e|rue|street|avenue|chauss[ée]e|road)\w*\.?,?\s+\d+|'
                    r'\b(?:rue|avenue|chauss[ée]e)\b[^,]*\d+', re.I)
OTHERS_ADDRESS = re.compile(r'dealer|reseller|distribut|händler|revendeur|verdeler|partner', re.I)
PRODUCTION = re.compile(
    r'manufactur|\bproduc(?:e|es|ed|ing|tion|er|ers)\b|\bmak(?:e|es|ing|er|ers)\b|\bmade\b|factor(?:y|ies)|workshop|'
    r'handcraft|fertig|herstell|produzier|produktion|werkstatt|werkstätt|manufaktur|werke\b|fabri[ckqs]|fabrica|usine|'
    r'atelier|\bproduzione\b|produ[cz]iamo|produttor|stabiliment|taller|elaboramos|producimos|producent|produceren|'
    r'producenten|werkplaats|wytwarz|produkuj|tillverk|fremstill|valmist|vyráb|gyárt', re.I)
FIRST_PERSON = re.compile(
    r'\b(?:we|our|wir|unser\w*|wij|onze|ons|nous|notre|nos|nosotros|nuestr\w+|noi|nostr\w+|nasz\w*|vår\w*|vores|'
    r'verwelkomen we)\b|\b\w{4,}(?:amos|emos|iamo|ujemy)\b', re.I)
NOT_OWN_PRODUCTION = re.compile(r'partner|supplier|subcontract|outsourc|third.part|on our behalf|zulieferer|lohnfertig|'
                                r'fornitor|proveedor|fournisseur|leverancier|factory (?:outlet|store|price|direct)', re.I)
NOT_AN_ADDRESS = re.compile(r'show\s?room|\bexport|dealer|händler|rivenditor|distribut|revendeur|flagship|\bstore\b', re.I)
MEDIUM_WORDS = {'photo': re.compile(r'photo|foto|image|bild|picture|shoot|visual|imagen', re.I),
                'video': re.compile(r'video|vidéo|vídeo|film|clip', re.I)}
CLOSED_MORE = re.compile(r'\b(?:now (?:available|online|live)|is (?:ready|online|live)|ist (?:fertig|online)|'
                         r'jetzt (?:ansehen|online)|disponible dès maintenant|ya disponible|ora disponibile)\b', re.I)
RELEVANT_ROLE = re.compile(r'social|content|marketing|photo|foto|video|film|kommunikation|communication|comunica|'
                           r'e-?commerce|brand', re.I)

# English, German, French, Italian, Spanish, Dutch and Portuguese month names and abbreviations.
MONTHS = ('january|jan|januar|jänner|janvier|gennaio|enero|januari|janeiro',
          'february|feb|februar|février|febbraio|febrero|februari|fevereiro',
          'march|mar|märz|mars|marzo|maart|março', 'april|apr|avril|aprile|abril', 'may|mai|maggio|mayo|mei|maio',
          'june|jun|juni|juin|giugno|junio|junho', 'july|jul|juli|juillet|luglio|julio|julho',
          'august|aug|août|agosto|augustus', 'september|sep|sept|septembre|settembre|septiembre|setembro',
          'october|oct|okt|oktober|octobre|ottobre|octubre|outubro', 'november|nov|novembre|noviembre|novembro',
          'december|dec|dez|dezember|décembre|dicembre|diciembre|dezembro')
MONTH_NUMBER = {name: number for number, names in enumerate(MONTHS, 1) for name in names.split('|')}
_NAMES = '|'.join(sorted(map(re.escape, MONTH_NUMBER), key=len, reverse=True))
DATE_FORMS = (
    (re.compile(r'(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)'), ('y', 'm', 'd')),
    (re.compile(r'(?<![\d./])(\d{1,2})[./](\d{1,2})[./](20\d\d)(?!\d)'), ('d', 'm', 'y')),
    (re.compile(rf'(?<!\d)(\d{{1,2}})(?:st|nd|rd|th|er|º)?\.?\s+(?:de\s+|di\s+)?({_NAMES})\b\.?,?\s+(?:de\s+|del\s+)?(20\d\d)'),
     ('d', 'm', 'y')),
    (re.compile(rf'\b({_NAMES})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)'), ('m', 'd', 'y')),
)


class Unproven(Exception):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status, self.reason = status, reason


def normal(value):
    return ' '.join(unicodedata.normalize('NFKC', value).replace('­', '').casefold().split())


def loose(value):
    return ' '.join(re.findall(r'[^\W_]+', normal(value)))


def names(haystack, needle):
    return bool(loose(needle)) and f' {loose(needle)} ' in f' {loose(haystack)} '


def dates_in(text):
    found = set()
    value = normal(text)
    for pattern, order in DATE_FORMS:
        for match in pattern.finditer(value):
            parts = dict(zip(order, match.groups()))
            month = MONTH_NUMBER.get(parts['m']) or int(parts['m'])
            try:
                found.add(date(int(parts['y']), month, int(parts['d'])))
            except ValueError:
                continue
    return found


class Document(HTMLParser):
    """Visible text split into blocks that remember their article and whether they are page furniture."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.blocks, self.headings, self.title = [], [], ''
        self._stack, self._parts, self._articles = [], [], 0
        self.feed(html)
        self._flush()
        self.text = '\n'.join(block['text'] for block in self.blocks)
        self.hash = hashlib.sha256(self.text.encode()).hexdigest()[:16]

    def _state(self, name):
        return self._stack[-1][name] if self._stack else {'hidden': False, 'furniture': False, 'article': 0}[name]

    def _flush(self):
        text = ' '.join(''.join(self._parts).split())
        self._parts = []
        if not text:
            return
        tags = [entry['tag'] for entry in self._stack]
        self.blocks.append(dict(text=text, furniture=self._state('furniture'), article=self._state('article'),
                                title='title' in tags))
        if 'title' in tags:
            self.title = text
        if 'h1' in tags:
            self.headings.append(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in BLOCKS:
            self._flush()
        if tag in HTML_VOID:
            return
        if tag in {'p', 'li'} and self._stack and self._stack[-1]['tag'] == tag:
            self._stack.pop()
        hidden = (self._state('hidden') or tag in SKIPPED or 'hidden' in attrs or attrs.get('aria-hidden') == 'true'
                  or bool(HIDDEN_STYLE.search(attrs.get('style') or '')))
        article = self._state('article')
        if tag == 'article':
            self._articles += 1
            article = self._articles
        classes = set((attrs.get('class') or '').lower().split()) | {(attrs.get('id') or '').lower()}
        # Themes often put the byline and date in an aside inside the article's own header.
        article_header = bool(article) and any(entry['tag'] == 'header' and entry['article'] == article
                                               for entry in self._stack)
        furniture = (self._state('furniture') or tag == 'nav' or (tag == 'aside' and not article_header)
                     or (tag in {'header', 'footer'} and not article)
                     or attrs.get('role') in {'navigation', 'contentinfo', 'menu'}
                     or (tag in {'div', 'ul', 'section'} and bool(classes & BOILERPLATE_NAMES)))
        self._stack.append(dict(tag=tag, hidden=hidden, furniture=furniture, article=article))

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCKS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in BLOCKS:
            self._flush()
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index]['tag'] == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        if not self._state('hidden'):
            self._parts.append(data)

    def locate(self, quote, content_only=False):
        """Indexes of the blocks where the quotation starts."""
        wanted = normal(quote)
        starts, joined = [], ''
        for index, block in enumerate(self.blocks):
            if content_only and (block['furniture'] or block['title']):
                joined += ' \x00 '
                continue
            starts.append((len(joined), index))
            joined += normal(block['text']) + ' '
        found, position = [], joined.find(wanted)
        while position >= 0 and wanted:
            found.append(max((item for item in starts if item[0] <= position), default=(0, 0))[1])
            position = joined.find(wanted, position + 1)
        return found

    def date_for(self, index):
        """Dates shown for the statement at this block: its own, else the nearest above, else the nearest below."""
        article = self.blocks[index]['article']

        def usable(position):
            if not 0 <= position < len(self.blocks):
                return set()
            block = self.blocks[position]
            if block['furniture'] or block['title'] or block['article'] != article:
                return set()
            return dates_in(block['text'])

        for positions in ([index], range(index - 1, index - DATE_REACH - 1, -1), range(index + 1, index + DATE_REACH + 1)):
            for position in positions:
                found = usable(position)
                if found:
                    return found, self.blocks[position]['text']
        return set(), ''


def text_field(claim, name, limit=300):
    value = claim.get(name)
    return value.strip()[:limit] if isinstance(value, str) else ''


def says_it_produces(quote, company, host):
    """The quotation itself must tie production to this company, not to quality or design in general."""
    if not PRODUCTION.search(quote) or NOT_OWN_PRODUCTION.search(quote):
        return False
    if FIRST_PERSON.search(quote):
        return True
    squeezed = loose(quote).replace(' ', '')
    label = loose(host.split('.')[0]).replace(' ', '')
    first = loose(company).split(' ')[0] if loose(company) else ''
    return (len(label) >= 4 and label in squeezed) or names(quote, company) or (len(first) >= 4 and names(quote, first))


def belgian_address(document, positions, company, host):
    label = host.split('.')[0]
    for position in positions:
        around = ' '.join(block['text'] for block in document.blocks[max(0, position - 2):position + 3])
        line = document.blocks[position]['text']
        if (BELGIAN_POSTAL.search(around) and STREET.search(around) and not OTHERS_ADDRESS.search(line)
                and any(len(word) >= 4 and names(around, word) for word in (loose(company).split(' ')[0], label))):
            return True
    return False


def open_page(load, claim, host):
    """Return (requested, page, document) for a claim's address on the company website."""
    address = claim.get('url') if isinstance(claim, dict) else None
    try:
        page, document = load(address)
    except Exception as exc:
        raise Unproven('unreadable', str(exc) or type(exc).__name__) from exc
    if domain(page.source) != host and not getattr(load, 'accepts', lambda other: False)(domain(page.source)):
        raise Unproven('rejected', 'source is not on the company website')
    if not document.blocks:
        raise Unproven('unreadable', 'the page has no readable text; it may need JavaScript')
    return address, page, document


def quoted(claim, document, content_only):
    quote = text_field(claim, 'quote', 600)
    if len(normal(quote)) < MIN_QUOTE:
        raise Unproven('rejected', f'quote is missing or shorter than {MIN_QUOTE} characters')
    positions = document.locate(quote, content_only)
    if not positions:
        where = 'in the main content of' if content_only else 'on'
        raise Unproven('rejected', f'quote was not found {where} the cited page')
    return ' '.join(quote.split()), positions


def interpretation(claim):
    """The model's short reading of the quotation, kept with the proof."""
    why = text_field(claim, 'why')
    if not why:
        raise Unproven('needs_review', 'no explanation of why the quotation supports the claim')
    if claim.get('certain') is False:
        raise Unproven('needs_review', why)
    return why


def item(kind, claim, requested, page, document, quote, stamp, scope, **facts):
    stored = {name: value for name, value in claim.items() if isinstance(value, (str, bool, list))}
    return evidence(kind, page.source, quote, stamp, scope, claim=stored, requested=requested,
                    page_hash=document.hash, why=text_field(claim, 'why'), **facts)


def company_proof(load, claim, host, stamp, country, company='', status=''):
    kind = claim.get('claim')
    if kind not in ('status', 'country'):
        raise Unproven('rejected', 'claim must be "status" or "country"')
    requested, page, document = open_page(load, claim, host)
    quote, positions = quoted(claim, document, content_only=False)
    if kind == 'status':
        if status == 'manufacturer' and not says_it_produces(quote, company, host):
            raise Unproven('rejected', 'the quotation does not say that this company itself produces')
        interpretation(claim)
    else:
        labels = f"{MARKETS[country][1]}|{EXONYMS.get(country, '')}".split('|') if country in MARKETS else []
        if not (any(names(quote, label) for label in labels if label)
                or (country in POSTAL and re.search(POSTAL[country], quote))
                or (country == 'BE' and re.search(r'\bB-\d{4}\b', quote)
                    and belgian_address(document, positions, company, host))):
            raise Unproven('rejected', 'quote does not name the claimed EU country')
        if NOT_AN_ADDRESS.search(quote):
            raise Unproven('rejected', 'a showroom, store, dealer or export market is not the company address')
    return item('official profile', claim, requested, page, document, quote, stamp, host, claim_kind=kind)


def product_proof(load, claim, host, stamp, identifier_for):
    name = text_field(claim, 'name', 200)
    if not name:
        raise Unproven('rejected', 'product name is missing')
    requested, page, document = open_page(load, claim, host)
    quote, _ = quoted(claim, document, content_only=True)
    # The model must be what the page is about: its title or main heading, not a menu or listing entry.
    if not any(names(heading, name) for heading in [document.title, *document.headings, page.meta.get('og:title', '')]):
        raise Unproven('rejected', 'the page title or main heading does not name this product')
    interpretation(claim)
    identifier = identifier_for(page.source)
    return page, item('product', claim, requested, page, document, quote, stamp, identifier, name=name)


def signal_proof(load, claim, host, stamp, identifier, name, product_url):
    kind = claim.get('kind') if isinstance(claim, dict) else None
    if kind not in SIGNALS:
        raise Unproven('rejected', 'kind must be launch, campaign or hiring')
    requested, page, document = open_page(load, claim, host)
    quote, positions = quoted(claim, document, content_only=True)
    if page.source != product_url and not names(quote, name):
        raise Unproven('rejected', 'quote does not name the product')
    if REQUEST_CLOSED.search(quote) and kind == 'campaign':
        raise Unproven('rejected', 'the campaign is described as finished')
    if kind == 'hiring' and not RELEVANT_ROLE.search(quote):
        raise Unproven('rejected', 'the role is not related to marketing or content')
    try:
        day = date.fromisoformat(claim.get('event_date') or '')
    except (TypeError, ValueError) as exc:
        raise Unproven('rejected', 'event_date must be YYYY-MM-DD') from exc
    shown = text_field(claim, 'date_quote', 200)
    if not shown or day not in dates_in(shown):
        raise Unproven('rejected', 'date_quote does not show event_date')
    if not document.locate(shown, content_only=True):
        raise Unproven('rejected', 'date_quote is not visible in the main content of the page')
    if not any(day in document.date_for(position)[0] for position in positions):
        raise Unproven('rejected', 'that date does not belong to the quoted statement')
    interpretation(claim)
    return item(kind, claim, requested, page, document, quote, stamp, identifier, event_date=day.isoformat(),
                date_quote=shown)


def campaign_proof(load, claim, host, stamp, identifier, name):
    if not isinstance(claim, dict) or claim.get('medium') not in ('photo', 'video'):
        raise Unproven('rejected', 'medium must be photo or video')
    requested, page, document = open_page(load, claim, host)
    quote, _ = quoted(claim, document, content_only=True)
    if not names(quote, name):
        raise Unproven('rejected', 'quote does not name the product')
    if not MEDIUM_WORDS[claim['medium']].search(quote):
        raise Unproven('rejected', 'quote does not mention that kind of asset')
    if REQUEST_CLOSED.search(quote) or CLOSED_MORE.search(quote):
        raise Unproven('rejected', 'the need is no longer open')
    interpretation(claim)
    # Placement and format reach the offer text, so each must appear in the quoted request.
    placement = text_field(claim, 'placement', 80)
    if placement and normal(placement) not in normal(quote):
        placement = ''
    formats = [value for value in claim.get('format') or [] if isinstance(value, str) and value
               and normal(value) in normal(quote)] if isinstance(claim.get('format'), list) else []
    return item('campaign gap', claim, requested, page, document, quote, stamp, identifier, medium=claim['medium'],
                placement=placement or None, format=formats)

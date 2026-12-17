import hashlib
import json
from datetime import date
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def key(*parts):
    return hashlib.sha256(dumps(parts).encode()).hexdigest()[:24]


def url(value):
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
            return ''
        host = parsed.hostname.rstrip('.').encode('idna').decode().lower()
        port = parsed.port
        netloc = f'[{host}]' if ':' in host else host
        if port and (parsed.scheme, port) not in [('http', 80), ('https', 443)]:
            netloc += f':{port}'
        ignored = {'gclid', 'fbclid', 'msclkid', 'srsltid', 'token', 'access_token', 'api_key', 'apikey', 'password', 'signature',
                   'sig', 'credential', 'authorization', 'key-pair-id', 'policy', 'auth', 'secret', 'session_token'}
        query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
                 if not k.lower().startswith(('utm_', 'x-amz-', 'x-goog-')) and k.lower() not in ignored]
        return urlunsplit((parsed.scheme, netloc, parsed.path.rstrip('/') or '/', urlencode(sorted(query)), ''))
    except (AttributeError, UnicodeError, ValueError):
        return ''


def domain(value):
    return (urlsplit(url(value)).hostname or '').removeprefix('www.')


# ISO market code, interface language, country labels and localized search terms.
MARKETS = {
    'AT': ('de', 'Austria|Österreich', 'Möbelhersteller Sofa Stuhl Tisch'),
    'BE': ('nl', 'Belgium|België|Belgique', 'meubelfabrikant bank stoel tafel'),
    'BG': ('bg', 'Bulgaria|България', 'производител мебели диван стол маса'),
    'HR': ('hr', 'Croatia|Hrvatska', 'proizvođač namještaja sofa stolica stol'),
    'CY': ('el', 'Cyprus|Κύπρος', 'κατασκευαστής επίπλων καναπές καρέκλα τραπέζι'),
    'CZ': ('cs', 'Czechia|Czech Republic|Česko', 'výrobce nábytku pohovka židle stůl'),
    'DK': ('da', 'Denmark|Danmark', 'møbelproducent sofa stol bord'),
    'EE': ('et', 'Estonia|Eesti', 'mööblitootja diivan tool laud'),
    'FI': ('fi', 'Finland|Suomi', 'huonekaluvalmistaja sohva tuoli pöytä'),
    'FR': ('fr', 'France', 'fabricant de meubles canapé chaise table'),
    'DE': ('de', 'Germany|Deutschland', 'Möbelhersteller Sofa Stuhl Tisch'),
    'GR': ('el', 'Greece|Ελλάδα', 'κατασκευαστής επίπλων καναπές καρέκλα τραπέζι'),
    'HU': ('hu', 'Hungary|Magyarország', 'bútorgyártó kanapé szék asztal'),
    'IE': ('en', 'Ireland|Éire', 'furniture manufacturer sofa chair table'),
    'IT': ('it', 'Italy|Italia', 'produttore mobili divano sedia tavolo'),
    'LV': ('lv', 'Latvia|Latvija', 'mēbeļu ražotājs dīvāns krēsls galds'),
    'LT': ('lt', 'Lithuania|Lietuva', 'baldų gamintojas sofa kėdė stalas'),
    'LU': ('fr', 'Luxembourg|Lëtzebuerg', 'fabricant de meubles canapé chaise table'),
    'MT': ('en', 'Malta', 'furniture manufacturer sofa chair table'),
    'NL': ('nl', 'Netherlands|Nederland', 'meubelfabrikant bank stoel tafel'),
    'PL': ('pl', 'Poland|Polska', 'producent mebli sofa krzesło stół'),
    'PT': ('pt', 'Portugal', 'fabricante de móveis sofá cadeira mesa'),
    'RO': ('ro', 'Romania|România', 'producător mobilier canapea scaun masă'),
    'SK': ('sk', 'Slovakia|Slovensko', 'výrobca nábytku pohovka stolička stôl'),
    'SI': ('sl', 'Slovenia|Slovenija', 'proizvajalec pohištva kavč stol miza'),
    'ES': ('es', 'Spain|España', 'fabricante de muebles sofá silla mesa'),
    'SE': ('sv', 'Sweden|Sverige', 'möbeltillverkare soffa stol bord'),
}

FRESHNESS = {'launch': 21, 'campaign': 14, 'hiring': 30}
RUBRIC = '1.1'
SIGNAL_RUBRIC = '2.0'  # A current dated signal is enough; a documented gap only raises the rank.
CATEGORY = {'sofa', 'chair', 'table'}
OUTCOMES = ('No reply as of', 'Reply received', 'Sample requested', 'Paid order')


def evidence(kind, source, detail, observed, scope, **facts):
    return dict(id=key(kind, source, detail, observed, scope, facts), kind=kind,
                url=source, detail=detail, observed=observed, scope=scope, **facts)


def meets_threshold(points):
    return points >= 50


def score(company, product, evaluation, windows, require_gap=True):
    parts = []
    product_id = product['id']
    product_items = [item for item in product['evidence'] if item['scope'] == product_id]
    items = {item['kind']: item for item in product_items}
    company_items = {item['kind']: item for item in company['evidence'] if item['scope'] == company['domain']}
    websites = {company['domain'], *company.get('aliases', [])}
    profile = company_items.get('profile')
    catalog = items.get('product')
    gallery = items.get('gallery')

    def award(group, name, maximum, condition, item):
        parts.append(dict(group=group, name=name, maximum=maximum,
                          points=maximum if condition and item else 0,
                          evidence_id=item['id'] if condition and item else None))

    award('Brand fit', 'Official manufacturer confirmed', 10, company['status'] == 'manufacturer', profile)
    award('Brand fit', 'EU location confirmed', 5, company['country'] in MARKETS, profile)
    award('Brand fit', 'Relevant home furniture model', 5, product['category'] in CATEGORY, catalog)
    missing = []
    if gallery and gallery['coverage'] == 'complete':
        missing = sorted(set(gallery['offered']) - set(gallery['pictured']))
    gallery_bands = [('At least one finish has no product image', 20, bool(missing)),
                     ('At least three finishes have no product image', 10, len(missing) >= 3),
                     ('At least half of four or more finishes lack product images', 10,
                      bool(missing and len(gallery['offered']) >= 4 and len(missing) * 2 >= len(gallery['offered'])))]
    campaigns = [item for item in product_items if item['kind'] == 'campaign gap'
                 and item.get('medium') in {'photo', 'video'} and item.get('detail')
                 and domain(item.get('url')) in websites]
    campaign = max(campaigns, key=lambda item: (bool(item.get('placement')) + bool(item.get('format')),
                                               item['url'], item['id']), default=None)
    campaign_bands = [('Product-specific campaign asset explicitly needed', 20, bool(campaign)),
                      ('Campaign placement specified', 10, bool(campaign and campaign.get('placement'))),
                      ('Campaign format specified', 10, bool(campaign and campaign.get('format')))]
    # Count the stronger documented gap once. Keep the gallery proposal on a tie.
    use_campaign = sum(points for _, points, earned in campaign_bands if earned) > sum(
        points for _, points, earned in gallery_bands if earned)
    for name, points, earned in campaign_bands if use_campaign else gallery_bands:
        award('Documented gap', name, points, earned, campaign if use_campaign else gallery)

    signals = []
    for kind, points in [('launch', 20), ('campaign', 15), ('hiring', 5)]:
        eligible = []
        for item in product['evidence']:
            if item['scope'] != product_id or item['kind'] != kind or not item.get('event_date'):
                continue
            try:
                age = (evaluation - date.fromisoformat(item['event_date'])).days
            except (TypeError, ValueError):
                continue
            if 0 <= age <= windows[kind]:
                eligible.append(item)
        signal = max(eligible, key=lambda e: (e['event_date'], e['url']), default=None)
        award('Current demand', f'Dated {kind} (≤ {windows[kind]} days)', points, signal, signal)
        if signal:
            signals.append(signal)

    total = sum(p['points'] for p in parts)
    gates = []
    if company['status'] != 'manufacturer':
        gates.append('Manufacturer status: ' + company['status'])
    if company['country'] not in MARKETS:
        gates.append('EU manufacturing market unconfirmed')
    if not catalog or not url(product['url']) or domain(product['url']) not in websites:
        gates.append('Direct official product page missing')
    if product['category'] not in CATEGORY:
        gates.append('Product category outside scope or unknown')
    if require_gap and not missing and not campaign:
        gallery_reason = ('No documented finish-image gap' if gallery and gallery['coverage'] == 'complete'
                          else 'Finish-image coverage unknown')
        gates.extend([gallery_reason, 'No documented product-specific campaign content gap'])
    if not signals:
        gates.append('No current dated product-specific signal')
    if require_gap and not meets_threshold(total):
        gates.append('Below 50 points')
    best = next((signal for signal in signals if use_campaign and signal['kind'] == 'campaign'
                 and signal['url'] == campaign['url']), signals[0] if signals else None)
    offer = ''
    if use_campaign:
        placement = campaign.get('placement') or 'the campaign'
        format_text = ' '.join(campaign.get('format') or [])
        format_text = f'{format_text} ' if format_text else ''
        if campaign['medium'] == 'video':
            offer = f"Produce a {format_text}product video of {product['name']} for {placement}, with a full-product reveal and a finish close-up."
        else:
            offer = f"Shoot a {format_text}hero photo of {product['name']} for {placement}, framed to leave space for the campaign headline."
    elif missing:
        offer = f"Create matched website product photos of {product['name']} in {', '.join(missing)}, using the same camera angle and lighting."
        if best:
            use = {'launch': 'the collection launch product page', 'campaign': 'the campaign landing page',
                   'hiring': 'the product page linked in the hiring announcement'}[best['kind']]
            offer += f' Supply the images for {use}.'
    elif best and not require_gap:
        occasion = {'launch': 'its launch', 'campaign': 'its current campaign',
                    'hiring': 'the social and marketing work the company is hiring for'}[best['kind']]
        offer = f"Propose product photos and video of {product['name']} for {occasion}. No content gap has been verified."
    return dict(company=company['name'], country=company['country'], domain=company['domain'],
                product=product['name'], product_id=product_id, product_url=product['url'],
                score=total, breakdown=parts, exclusions=gates,
                rubric=RUBRIC if require_gap else SIGNAL_RUBRIC, evaluated=evaluation.isoformat(), windows=windows,
                gap=gallery, campaign_gap=campaign,
                gap_type='campaign' if use_campaign else 'gallery' if missing else None,
                signal=best, offer=offer,
                evidence=list(company['evidence']) + list(product['evidence']))


def rank(cards):
    ordered = sorted((card | {'exclusions': list(card['exclusions'])} for card in cards),
                     key=lambda c: (-c['score'], c['domain'], c['product_url'], c['product_id']))
    shortlist = []
    chosen = set()
    for card in ordered:
        if card['exclusions']:
            continue
        if card['domain'] in chosen:
            card['exclusions'].append('Higher-ranked product from the same company')
        elif len(shortlist) == 3:
            card['exclusions'].append('Outside the top three companies')
        else:
            shortlist.append(card)
            chosen.add(card['domain'])
    return ordered, shortlist


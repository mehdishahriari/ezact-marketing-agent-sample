"""Two constants the evidence checker shares with the agent's page extractor (excerpt; the extractor itself is not part of this sample)."""
import re

HTML_VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}

REQUEST_CLOSED = re.compile(r'\b(?:no longer need|already (?:completed|finished|produced|published)|bereits fertig|'
                            r'déjà (?:terminé|réalisé|publié)|ya (?:terminado|completado|publicado)|'
                            r'già (?:completato|realizzato|pubblicato))\b', re.I)

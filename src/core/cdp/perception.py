import json
from typing import Any
from src.schema.cdp_models import PageState
from src.core.cdp.client import CDPClient

_OBSERVE_JS = """
(function() {
  function sel(el) {
    if (el.id) return '#' + el.id;
    let path = el.tagName.toLowerCase();
    if (el.className) path += '.' + [...el.classList].slice(0,2).join('.');
    return path;
  }
  function visible(el) {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.top < window.innerHeight;
  }

  const inputs = [...document.querySelectorAll('input,textarea,select')]
    .filter(visible)
    .map(el => ({
      selector: sel(el), type: el.type || el.tagName.toLowerCase(),
      placeholder: [...(el.placeholder || '')].slice(0, 40).join(''),
      value: [...(el.value || '')].slice(0, 40).join(''),
      name: el.name || el.id || ''
    }));

  const buttons = [...document.querySelectorAll('button,[role=button]')]
    .filter(el => visible(el) && el.innerText.trim())
    .map(el => ({ text: [...el.innerText.trim()].slice(0, 60).join(''), selector: sel(el) }));

  const links = [...document.querySelectorAll('a[href]')]
    .filter(el => visible(el) && el.innerText.trim())
    .map(el => ({
      text: [...el.innerText.trim()].slice(0, 60).join(''),
      href: el.href.slice(0, 500),
      selector: sel(el)
    }));

  const headings = [...document.querySelectorAll('h1,h2,h3')]
    .filter(visible)
    .map(el => [...el.innerText.trim()].slice(0, 80).join(''));

  const bodyText = [...(document.body.innerText || '').replace(/\\s+/g,' ').trim()]
    .slice(0, 800).join('');

  return JSON.stringify({ inputs, buttons, links, headings, bodyText });
})()
"""

async def observe_page(client: CDPClient) -> PageState:
    def clean(s: Any) -> Any:
        if isinstance(s, str):
            return s.encode('utf-16', 'surrogatepass').decode('utf-16', 'ignore')
        if isinstance(s, list):
            return [clean(x) for x in s]
        if isinstance(s, dict):
            return {k: clean(v) for k, v in s.items()}
        return s

    raw = await client.evaluate(_OBSERVE_JS)
    data = clean(json.loads(raw if raw else '{}'))
    url_result = clean(await client.evaluate("location.href"))
    title_result = clean(await client.evaluate("document.title"))

    return PageState(
        url=url_result or "",
        title=title_result or "",
        inputs=data.get("inputs", []),
        buttons=data.get("buttons", []),
        links=data.get("links", []),
        headings=data.get("headings", []),
        body_preview=data.get("bodyText", ""),
    )

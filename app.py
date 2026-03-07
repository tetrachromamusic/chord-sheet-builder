import os
from flask import Flask, render_template, request, jsonify
import requests as req
from bs4 import BeautifulSoup

# When packaged with PyInstaller, templates are extracted to _MEIPASS.
# In normal dev mode, Flask finds templates next to this file as usual.
_meipass = os.environ.get('_MEIPASS')
if _meipass:
    app = Flask(__name__, template_folder=os.path.join(_meipass, 'templates'))
else:
    app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/fetch-url")
def fetch_url():
    url = request.args.get('url', '').strip()
    if not url:
        return jsonify({'error': 'No URL provided'})
    if not url.startswith(('http://', 'https://')):
        return jsonify({'error': 'Invalid URL — must start with http:// or https://'})
    try:
        resp = req.get(url, headers={
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                          'AppleWebKit/537.36 (KHTML, like Gecko) '
                          'Chrome/120.0.0.0 Safari/537.36'
        }, timeout=12)
        resp.raise_for_status()
        lyrics = extract_lyrics(resp.text, url)
        if not lyrics:
            return jsonify({'error': 'No lyrics found. The page may require JavaScript rendering (e.g. Musixmatch).'})
        return jsonify({'lyrics': lyrics})
    except req.exceptions.Timeout:
        return jsonify({'error': 'Request timed out'})
    except req.exceptions.HTTPError as e:
        return jsonify({'error': f'HTTP {e.response.status_code} from that URL'})
    except Exception as e:
        return jsonify({'error': str(e)})


def extract_lyrics(html, url):
    soup = BeautifulSoup(html, 'html.parser')
    for tag in soup(['script', 'style', 'nav', 'header', 'footer',
                     'aside', 'iframe', 'noscript', 'form']):
        tag.decompose()

    text = None

    if 'azlyrics.com' in url:
        for c in soup.select('.col-xs-12.col-lg-8.text-center, .col-xs-12.col-lg-8'):
            plain_divs = [d for d in c.find_all('div', recursive=False)
                          if not d.get('class') and not d.get('id')]
            if plain_divs:
                for br in plain_divs[0].find_all('br'):
                    br.replace_with('\n')
                text = plain_divs[0].get_text('\n')
                break

    elif 'genius.com' in url:
        containers = soup.select('[data-lyrics-container]')
        if containers:
            parts = []
            for c in containers:
                for br in c.find_all('br'):
                    br.replace_with('\n')
                parts.append(c.get_text('\n'))
            text = '\n\n'.join(parts)

    elif 'lyrics.com' in url:
        el = soup.select_one('#lyric-body-text')
        if el:
            for br in el.find_all('br'):
                br.replace_with('\n')
            text = el.get_text('\n')

    # Try <pre> blocks (common on chord/tab sites like Chordie, 4chords, etc.)
    if not text:
        for pre in soup.find_all('pre'):
            t = pre.get_text('\n')
            if len(t.split()) > 20:
                text = t
                break

    # Generic fallback: element with most <br> tags (typical lyrics pattern)
    if not text:
        best_el, best_score = None, 0
        for el in soup.find_all(['div', 'article', 'section', 'pre']):
            score = len(el.find_all('br')) * 3 + len(el.find_all('p'))
            word_count = len(el.get_text().split())
            if score > best_score and 30 < word_count < 3000:
                best_score = score
                best_el = el
        if best_el and best_score >= 6:
            for br in best_el.find_all('br'):
                br.replace_with('\n')
            text = best_el.get_text('\n')

    return clean_text(text) if text else None


def clean_text(text):
    lines = [l.strip() for l in text.splitlines()]
    result, blanks = [], 0
    for line in lines:
        if line == '':
            blanks += 1
            if blanks == 1:
                result.append('')
        else:
            blanks = 0
            result.append(line)
    return '\n'.join(result).strip()


if __name__ == "__main__":
    app.run(debug=True, port=5001)
